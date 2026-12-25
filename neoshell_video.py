"""NeoShell: vídeo da tela em H.265 ou H.264, codificado pela placa de vídeo (biblioteca PyAV, do FFmpeg).

O vídeo vai em um WebSocket próprio, preso à sessão da tela (neoshell_screen.py), que continua cuidando
do mouse, do teclado e do JPEG. O celular testa o vídeo por trás do JPEG e avisa quando o primeiro quadro
aparece; só então o PC para de mandar JPEG. Se algo falhar, o vídeo fecha e o JPEG volta.

Com a tela parada, a imagem nítida vai por cima do vídeo, em blocos JPEG 4:4:4. Mudança pequena (digitação,
cursor piscando) também sai em blocos: um quadro de vídeo tiraria a nitidez da tela inteira.

PC -> celular: texto com {codec, encoder, width, height, sharp} ou {delay}; binário com 1 byte: 0 ou 1 (chave),
4 bytes com o número do quadro e o quadro em Annex B; ou 2, x e y com 2 bytes cada e o bloco em JPEG.
Celular -> PC: 1 + número do último quadro aceito + número do último mostrado; 2 = o vídeo assumiu;
3 = um bloco nítido tratado; 4 + número do quadro que acabou de chegar.
"""
import importlib.util
import io
import json
import struct
import time
from collections import deque
from fractions import Fraction

from PIL import Image

FORMATS = ('h265', 'h264')
# Em ordem de preferência. Os que não existem neste PC falham ao abrir e são pulados.
_GPU = [
    ('NVENC', 'nvenc', {'preset': 'p2', 'tune': 'ull', 'zerolatency': '1', 'delay': '0', 'rc': 'cbr', 'forced-idr': '1'}),
    ('AMF', 'amf', {'usage': 'ultralowlatency', 'quality': 'speed', 'rc': 'cbr', 'forced_idr': '1'}),
    ('Quick Sync', 'qsv', {'preset': 'veryfast', 'async_depth': '1', 'look_ahead': '0', 'forced_idr': '1'}),
    ('Media Foundation', 'mf', {'hw_encoding': '1', 'rate_control': 'cbr', 'scenario': 'display_remoting'})]
ENCODERS = {
    # H.265 pelo processador é pesado demais: sem placa que o faça, vale o H.264.
    'h265': [(label, 'hevc_' + name, options) for label, name, options in _GPU],
    'h264': [(label, 'h264_' + name, options) for label, name, options in _GPU]
    + [('processador', 'libx264', {'preset': 'ultrafast', 'tune': 'zerolatency', 'forced-idr': '1'})]}
BITS = {'fast': .10, 'balanced': .12, 'sharp': .12}     # bits por pixel, a 60 quadros por segundo
MAX_RATE = 40_000_000
MAX_FLIGHT = 3              # quadros a caminho; acima disso espera, em vez de acumular atraso
SETTLE = .3                 # segundos repetindo a imagem parada, para o decodificador soltar o último quadro
FLUSH = 3                   # idem, enquanto o celular segura o último quadro dentro do decodificador
SHARP_AFTER = .4            # segundos parado até mandar a imagem nítida
SHARP_QUALITY = 92
BLOCK = (512, 128)          # bloco nítido: pequeno, para parar logo quando a tela se mexe
SMALL = .06                 # fração da tela que ainda conta como mudança pequena
MIN_SCALE = .12             # menor taxa, em relação à da qualidade escolhida
LIVE_RATE = ('NVENC', 'Quick Sync', 'processador')      # mudam a taxa em uso; os outros reabrem
SLOW = 1 / 30               # se codificar demora mais que isso, o JPEG é melhor

_works = {}                 # (formato, tamanho) -> codificador que abriu: procurar de novo pode levar segundos


def formats():
    """Formatos que este PC pode oferecer. Se o codificador abre mesmo, só se sabe ao usar."""
    return list(FORMATS) if importlib.util.find_spec('av') else []


class Frame:
    """Imagem da tela: os bytes BGRX da captura, para o vídeo, e a imagem RGB do Pillow, só se o JPEG precisar."""

    def __init__(self, size, data=None, stride=0, image=None):
        self.size, self.data, self.stride, self._image = size, data, stride, image

    @property
    def image(self):
        if self._image is None:
            self._image = Image.frombytes('RGB', self.size, self.data, 'raw', 'BGRX', self.stride, 1)
        return self._image

    def pixels(self, stride):
        """Bytes BGRX com o tamanho de linha pedido."""
        if self.data is None:
            self.data, self.stride = self._image.tobytes('raw', 'BGRX'), self.size[0] * 4
        if self.stride == stride:
            return self.data
        width, pad = self.size[0] * 4, bytes(stride - self.size[0] * 4)
        return b''.join(self.data[y * self.stride:y * self.stride + width] + pad for y in range(self.size[1]))


def nal_units(data):
    """Unidades NAL de um fluxo Annex B, sem o código de início."""
    return [part.rstrip(b'\0') for part in data.split(b'\0\0\1')[1:]]


def sps(kind, data):
    """O cabeçalho SPS de um quadro-chave, ou None se ele não veio."""
    is_sps = (lambda n: n[0] >> 1 & 63 == 33) if kind == 'h265' else (lambda n: n[0] & 31 == 7)
    return next((n for n in nal_units(data) if n and is_sps(n)), None)


def codec_name(kind, header):
    """Nome do formato para o decodificador do celular, como avc1.64002a ou hev1.1.6.L153.90."""
    if kind == 'h264':
        return 'avc1.' + header[1:4].hex()
    raw = header.replace(b'\0\0\3', b'\0\0')          # tira os bytes de escape do Annex B
    profile, compat, limits, level = raw[3], int.from_bytes(raw[4:8], 'big'), raw[8:14].rstrip(b'\0'), raw[14]
    space = ('', 'A', 'B', 'C')[profile >> 6]
    return '.'.join([f'hev1.{space}{profile & 31}', f'{int(f"{compat:032b}"[::-1], 2):X}',
                     f'{"H" if profile & 32 else "L"}{level}', *(f'{b:X}' for b in limits)])


class Encoder:
    def __init__(self, kind, label, name, options, size, bits):
        import av
        from av.video.reformatter import Colorspace, ColorRange, VideoReformatter
        self.kind, self.label, self.size = kind, label, size
        self.av, self.reformatter = av, VideoReformatter()
        self.color = {'format': 'nv12', 'dst_colorspace': Colorspace.ITU709, 'dst_color_range': ColorRange.MPEG}
        self.context = c = av.CodecContext.create(name, 'w')
        c.width, c.height = size
        c.pix_fmt = 'bgr0' if label == 'NVENC' else 'nv12'      # a NVENC converte as cores na própria placa
        c.time_base, c.framerate = Fraction(1, 60), Fraction(60)
        c.bit_rate = min(MAX_RATE, int(size[0] * size[1] * 60 * bits))
        c.gop_size = 100_000            # o TCP não perde quadros: chave só no início e quando pedida
        c.colorspace = c.color_primaries = c.color_trc = 1      # BT.709, igual à conversão acima
        c.color_range = 1               # faixa limitada
        self.rate = c.bit_rate
        c.options = {**options, 'bf': '0', 'maxrate': str(c.bit_rate), 'bufsize': str(c.bit_rate // 8)}
        c.open()
        self.count = 0
        self.times = deque(maxlen=20)

    def encode(self, shot, key):
        """(dados, é_chave), ou (b'', False) se o codificador ainda não soltou nada."""
        started = time.perf_counter()
        frame = self.av.VideoFrame(*self.size, 'bgr0')
        plane = frame.planes[0]
        plane.update(shot.pixels(plane.line_size))
        if self.context.pix_fmt != 'bgr0':
            frame = self.reformatter.reformat(frame, **self.color)
        frame.pts, self.count = self.count, self.count + 1
        frame.pict_type = 1 if key else 0
        packets = self.context.encode(frame)
        self.times.append(time.perf_counter() - started)
        if len(self.times) == 20 and sorted(self.times)[10] > SLOW:
            raise OSError('codificador lento demais')
        data = b''.join(bytes(p) for p in packets)
        is_key = any(p.is_keyframe for p in packets)
        if is_key and not sps(self.kind, data):
            data = bytes(self.context.extradata or b'') + data      # o celular precisa dos cabeçalhos em toda chave
        return data, is_key


class Video:
    """Vídeo de uma sessão da tela. push() roda na thread da captura; read_loop(), na da requisição."""

    def __init__(self, ws, kind, mode):
        self.ws, self.bits = ws, BITS.get(mode, BITS['balanced'])
        self.kind, self.candidates = kind, list(ENCODERS[kind])
        self.encoder = None
        self.active = False         # o celular já mostra o vídeo
        self.seq = self.got = self.shown = self.change = 0
        self.fresh = self.key = True
        self.announce = False
        self.changed_at = time.monotonic()
        self.silent = 0
        self.sent = deque(maxlen=120)
        # Ajuste à rede: tempo que cada quadro leva até o celular.
        self.arrived = 0
        self.scale = 1
        self.trips = deque(maxlen=60)
        self.best_trip = None
        self.waits = self.turns = self.calm = 0
        self.adapted_at = self.changed_at
        self.cuts = []              # tempo de chegada em cada redução seguida
        self.hold_until = 0
        # Imagem nítida: a que o celular terá depois de receber os blocos da fila.
        self.sharp = None
        self.can_sharp = False
        self.blocks = deque()
        self.block_sent = deque()
        self.window = 2
        self.small = deque()

    def prepare(self, size):
        """Abre o primeiro codificador que funcionar neste PC."""
        self.encoder = None
        known = _works.get((self.kind, size))
        if known in self.candidates:
            del self.candidates[:self.candidates.index(known)]
        while self.candidates:
            try:
                live = self.candidates[0][0] in LIVE_RATE
                self.encoder = Encoder(self.kind, *self.candidates[0], size, self.bits * (1 if live else self.scale))
                if live and self.scale < 1:
                    self._set_rate()
                self.key = self.announce = True
                _works[self.kind, size] = self.candidates[0]
                return
            except Exception:           # cada codificador ausente falha de um jeito
                self.candidates.pop(0)
        raise OSError('Nenhum codificador de vídeo funcionou neste PC')

    def push(self, shot, changed):
        now = time.monotonic()
        if changed and not self._patch(shot, now):
            self.changed_at, self.fresh, self.sharp = now, True, None
        if self.sharp or self._still(shot, now):
            return self._send_blocks(now)
        self._adapt(now)
        hold = SETTLE if self.shown >= self.change else FLUSH
        if self.seq - self.got >= MAX_FLIGHT or not (self.fresh or self.key or now - self.changed_at < hold):
            return
        while True:
            if not self.encoder or self.encoder.size != shot.size:
                self.prepare(shot.size)
            try:
                data, key = self.encoder.encode(shot, self.key)
                self.silent = 0 if data else self.silent + 1
                if self.silent > 30:
                    raise OSError('codificador não devolve quadros')
                break
            except Exception:           # parou no meio do uso: tenta o próximo
                _works.pop((self.kind, shot.size), None)
                self.encoder, self.silent = None, 0
                self.candidates.pop(0)
        if not data:
            return
        if self.announce:
            if not key:
                return
            self.ws.send(json.dumps({'codec': codec_name(self.kind, sps(self.kind, data)), 'encoder': self.encoder.label,
                                     'width': shot.size[0], 'height': shot.size[1],
                                     'sharp': True}).encode(), 1)
            self.announce = False
        self.seq += 1
        if self.fresh:
            self.change = self.seq
        self.fresh = self.key = False
        self.sent.append((self.seq, now))
        self.ws.send(struct.pack('>BI', key, self.seq) + data)

    # ---------- imagem nítida ----------

    def _still(self, shot, now):
        """A tela parou e o celular já mostrou o último quadro: começa a mandar a imagem nítida."""
        waited = now - self.changed_at
        if not (self.can_sharp and self.active) or self.fresh or self.key or waited < SHARP_AFTER \
                or self.shown < self.seq and waited < FLUSH:
            return False
        (w, h), (bw, bh) = shot.size, BLOCK
        self.sharp = shot
        self.blocks = deque((x, y, min(bw, w - x), min(bh, h - y)) for y in range(0, h, bh) for x in range(0, w, bw))
        return True

    def _patch(self, shot, now):
        """Com a imagem nítida na tela, põe uma mudança pequena na fila. False: é caso de vídeo."""
        if not self.sharp or self.sharp.size != shot.size:
            return False
        from neoshell_screen import TILE, changed_tiles, split_tall, tiles_to_rects     # ele importa este módulo
        tiles = changed_tiles(shot.image, self.sharp.image)
        while self.small and now - self.small[0] > 1:
            self.small.popleft()
        # Muitas mudanças seguidas já são movimento, mesmo pequenas.
        if len(tiles) * TILE * TILE > SMALL * shot.size[0] * shot.size[1] or len(self.small) >= 15 \
                or len(self.blocks) > 200:
            return False
        if tiles:
            self.small.append(now)
            self.blocks.extend(split_tall(tiles_to_rects(tiles, *shot.size)))
        self.sharp = shot
        return True

    def _send_blocks(self, now):
        if self.block_sent and now - self.block_sent[0] > 2:
            # O celular não confirma: volta ao vídeo e não insiste, senão a imagem ficaria velha.
            self.can_sharp, self.sharp, self.fresh, self.changed_at = False, None, True, now
            self.blocks.clear()
            return
        for _ in range(4):                  # poucos por vez, para não prender a captura
            if not self.blocks or len(self.block_sent) >= self.window:
                return
            x, y, w, h = self.blocks.popleft()
            out = io.BytesIO()
            self.sharp.image.crop((x, y, x + w, y + h)).save(out, 'JPEG', quality=SHARP_QUALITY, subsampling=0)
            self.block_sent.append(time.monotonic())
            self.ws.send(struct.pack('>BHH', 2, x, y) + out.getvalue())

    def _block_done(self):
        if self.block_sent:
            took = time.monotonic() - self.block_sent.popleft()
            self.window = min(24, self.window + 1) if took < .08 else max(1, self.window // 2) if took > .15 \
                else self.window

    # ---------- ajuste à rede ----------

    def _set_rate(self):
        self.encoder.context.bit_rate = int(self.encoder.rate * self.scale)

    def _adapt(self, now):
        """Baixa a taxa quando os quadros demoram a chegar e sobe devagar quando a rede folga."""
        self.turns += 1
        self.waits += self.arrived > 0 and self.seq - self.arrived >= MAX_FLIGHT
        if now - self.adapted_at < .5:
            return
        trips, turns, waits = sorted(self.trips), self.turns, self.waits
        self.trips.clear()
        self.adapted_at, self.turns, self.waits = now, 0, 0
        if len(trips) < 5 or now < self.hold_until:
            return
        trip = trips[len(trips) // 2]
        self.best_trip = min(trip, self.best_trip or trip)
        scale = self.scale
        if trip > self.best_trip + .05 or waits > turns * .3:
            self.calm = 0
            self.cuts.append(trip)
            if len(self.cuts) > 3 and trip > self.cuts[-4] * .7:
                # Um terço da taxa e nada melhorou: a demora é do celular, não da rede. Reduzir só borraria.
                self.cuts, self.hold_until, scale = [], now + 20, 1
            else:
                scale = max(MIN_SCALE, scale * .7)
        elif trip < self.best_trip + .025:
            self.calm += 1
            self.cuts = []
            if self.calm >= 4:              # 2 s de folga
                self.calm = 0
                scale = min(1, scale * 1.25)
        if scale != self.scale and self.encoder:
            self.scale = scale
            if self.encoder.label in LIVE_RATE:
                self._set_rate()
            else:
                self.encoder = None         # reabre em push(), já com a taxa nova

    # ---------- celular ----------

    def read_loop(self):
        told = 0
        while True:
            kind = self.ws.read(1)[0]
            if kind == 1:
                before = self.shown
                self.got, self.shown = struct.unpack('>II', self.ws.read(8))
                now = time.monotonic()
                if self.shown != before and now - told > 1:
                    delay = next((now - at for seq, at in list(self.sent) if seq == self.shown), None)
                    if delay is not None:
                        told = now
                        self.ws.send(json.dumps({'delay': round(delay * 1000)}).encode(), 1)
            elif kind == 2:
                self.active = True
            elif kind == 3:
                self._block_done()
            elif kind == 4:
                self.arrived = struct.unpack('>I', self.ws.read(4))[0]
                self.can_sharp = self.can_sharp or self.arrived == 1    # app que entende os blocos
                sent = next((at for seq, at in list(self.sent) if seq == self.arrived), None)
                if sent is not None:
                    self.trips.append(time.monotonic() - sent)
            else:
                return
