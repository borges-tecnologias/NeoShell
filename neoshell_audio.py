"""NeoShell: som do computador no celular.

Captura o que a saída de som padrão está tocando (nunca o microfone) e envia por WebSocket, em PCM de
16 bits, 48 kHz, estéreo. Enquanto o celular toca, a saída do PC fica muda; o mudo não afeta a captura.
A chave de acesso é conferida em neoshell_core antes de chegar aqui. Quem toca é apk/www/audio.js.

O PC nunca pode ficar mudo por engano: Mute grava em disco o que silenciou e só apaga depois de devolver.
"""
import collections
import json
import socket
import sys
import threading
import time

from neoshell_ws import CLOSE_BY_PC, CLOSE_FAILED, CLOSE_REPLACED, Closed

RATE, FRAME = 48000, 4                      # FRAME: bytes por amostra (dois canais de 16 bits)
BLOCK = RATE // 50 * FRAME                  # 20 ms
QUEUE = 10                                  # blocos esperando a rede; além disso, o mais antigo é descartado
SEND_BUFFER = 32 * 1024                     # o sistema também guarda pouco, para o atraso não se esconder nele
GRACE = 5                                   # segundos sem notícia do celular até o som voltar ao PC
END, ALIVE, PLAYING = 0, 1, 2               # o que o celular manda, um byte por mensagem


# ============================================================
# WINDOWS: captura (WASAPI loopback) e mudo
#
# COM exige inicialização por thread: tudo aqui roda só na thread de Stream ou na de recover().
# ============================================================

def prepare_thread():
    import comtypes
    comtypes.CoInitialize()


def _com(fn):
    """Transforma erro do COM em OSError, para quem chama não depender do Windows."""
    def call(*args):
        import comtypes
        try:
            return fn(*args)
        except comtypes.COMError as e:
            raise OSError(e.text or f'erro {e.hresult & 0xffffffff:#x}') from None
    return call


def _devices():
    import comtypes
    from pycaw.api.mmdeviceapi import IMMDeviceEnumerator
    from pycaw.constants import CLSID_MMDeviceEnumerator
    return comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER)


def _activate(output, interface):
    import comtypes
    unknown = _devices().GetDevice(output).Activate(interface._iid_, comtypes.CLSCTX_ALL, None)
    return unknown.QueryInterface(interface)


@_com
def default_output():
    """Identificador da saída de som padrão."""
    return _devices().GetDefaultAudioEndpoint(0, 1).GetId()         # eRender, eMultimedia


@_com
def is_muted(output):
    from pycaw.api.endpointvolume import IAudioEndpointVolume
    return bool(_activate(output, IAudioEndpointVolume).GetMute())


@_com
def set_muted(output, muted):
    from pycaw.api.endpointvolume import IAudioEndpointVolume
    _activate(output, IAudioEndpointVolume).SetMute(muted, None)


def _capture_interface():
    from ctypes import HRESULT, POINTER, c_ubyte, c_uint32, c_uint64
    from ctypes.wintypes import DWORD
    from comtypes import COMMETHOD, GUID, IUnknown

    class IAudioCaptureClient(IUnknown):            # o pycaw não traz esta
        _iid_ = GUID('{C8ADBD64-E71E-48A0-A4DE-185C395CD317}')
        _methods_ = (
            COMMETHOD([], HRESULT, 'GetBuffer', (['out'], POINTER(POINTER(c_ubyte)), 'data'),
                      (['out'], POINTER(c_uint32), 'frames'), (['out'], POINTER(DWORD), 'flags'),
                      (['out'], POINTER(c_uint64), 'position'), (['out'], POINTER(c_uint64), 'counter')),
            COMMETHOD([], HRESULT, 'ReleaseBuffer', (['in'], c_uint32, 'frames')),
            COMMETHOD([], HRESULT, 'GetNextPacketSize', (['out'], POINTER(c_uint32), 'frames')),
        )
    return IAudioCaptureClient


class Loopback:
    """O que uma saída está tocando. O Windows converte qualquer formato (44,1 kHz, 5.1, float) para o nosso."""
    # LOOPBACK | AUTOCONVERTPCM | SRC_DEFAULT_QUALITY
    FLAGS = 0x00020000 | 0x80000000 | 0x08000000
    SILENT = 2

    @_com
    def __init__(self, output):
        from pycaw.api.audioclient import IAudioClient
        from pycaw.api.audioclient.depend import WAVEFORMATEX
        self.output = output
        capture = _capture_interface()
        self.client = _activate(output, IAudioClient)
        wave = WAVEFORMATEX(1, 2, RATE, RATE * FRAME, FRAME, 16, 0)
        self.client.Initialize(0, self.FLAGS, 2_000_000, 0, wave, None)     # compartilhado, 200 ms
        self.capture = self.client.GetService(capture._iid_).QueryInterface(capture)
        self.client.Start()

    @_com
    def read(self):
        """Tudo o que chegou desde a última leitura. Vazio quando nada está tocando."""
        import ctypes
        out = bytearray()
        while self.capture.GetNextPacketSize():
            data, frames, flags, _, _ = self.capture.GetBuffer()
            try:
                out += bytes(frames * FRAME) if flags & self.SILENT else ctypes.string_at(data, frames * FRAME)
            finally:
                self.capture.ReleaseBuffer(frames)
        return out

    def close(self):
        try:
            _com(self.client.Stop)()
        except OSError:
            pass


if sys.platform != 'win32':
    from neoshell_linux import Loopback, default_output, is_muted, set_muted  # noqa: F811

    def prepare_thread():
        pass


# ============================================================
# MUDO DO PC
# ============================================================

class Mute:
    """Silencia saídas e lembra, também em disco, quais precisam voltar."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        try:
            self.outputs = [str(o) for o in json.loads(path.read_text(encoding='utf-8'))]
        except (OSError, ValueError, TypeError):
            self.outputs = []

    def _save(self):
        if self.outputs:
            tmp = self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.outputs), encoding='utf-8')
            tmp.replace(self.path)
        else:
            self.path.unlink(missing_ok=True)

    def mute(self, output):
        with self.lock:
            if output in self.outputs or is_muted(output):      # já estava mudo: continua mudo no fim
                return
            self.outputs.append(output)
            self._save()                                        # antes de silenciar: vale se o PC desligar agora
            set_muted(output, True)

    def restore(self, keep=None):
        with self.lock:
            for output in [o for o in self.outputs if o != keep]:
                try:
                    set_muted(output, False)
                except OSError:             # saída desconectada: fica anotada para a próxima tentativa
                    continue
                self.outputs.remove(output)
                try:
                    self._save()
                except OSError:             # o som já voltou; a anotação velha só repete a devolução
                    pass


# ============================================================
# TRANSMISSÃO
# ============================================================

class Stream(threading.Thread):
    """Captura, mudo e fila de envio. Sobrevive a uma troca de conexão: a do Wi-Fi que oscilou ou outro celular."""

    def __init__(self, mute, previous):
        super().__init__(daemon=True, name='som')
        self.mute, self.previous = mute, previous
        self.ws, self.ip, self.started = None, '', time.time()
        self.alive_at = time.monotonic()
        self.playing = False
        self.ending = False                 # não aceita mais ninguém
        self.retired = threading.Event()    # outra transmissão começou: ela cuida do mudo
        self.finished = threading.Event()   # o som já voltou ao PC
        self.code, self.reason = 1000, ''
        self.queue = collections.deque(maxlen=QUEUE)
        self.ready = threading.Event()

    def finish(self, code=1000, reason=''):
        if not self.ending:
            self.code, self.reason, self.ending = code, reason, True

    def run(self):
        if self.previous:
            self.previous.retired.set()
            self.previous.finished.wait(5)
            self.previous = None
        try:
            prepare_thread()
            self._loop()
        except Exception as e:              # qualquer falha precisa devolver o som ao PC
            self.finish(CLOSE_FAILED, str(e) or type(e).__name__)
        finally:
            self.ending = True
            self.mute.restore()
            self.finished.set()
            self.ready.set()
            if self.ws:
                self.ws.close(self.code, self.reason)
        while self.mute.outputs and not self.retired.wait(3):       # fone desconectado enquanto estava mudo
            self.mute.restore()

    def _loop(self):
        capture = output = silenced = None
        buffer = bytearray()
        opened = False
        checked = retry_at = 0
        covered = time.monotonic()          # até que instante já houve som ou silêncio enviado
        try:
            while not self.ending and time.monotonic() - self.alive_at < GRACE:
                now = time.monotonic()
                try:
                    if now - checked > 1:
                        checked = now
                        output = default_output()
                        if capture and capture.output != output:
                            capture.close()
                            capture = None
                    if not capture and output and now >= retry_at:
                        capture = Loopback(output)
                        opened = True
                    if capture:
                        buffer += capture.read()
                except OSError as e:
                    if not opened:
                        return self.finish(CLOSE_FAILED, f'O PC não deixou capturar o som: {e}')
                    if capture:
                        capture.close()
                    capture, retry_at = None, now + 1

                if self.playing and capture and silenced != output:
                    silenced = output
                    self.mute.restore(keep=output)
                    try:
                        self.mute.mute(output)
                    except OSError as e:
                        return self.finish(CLOSE_FAILED, f'Não foi possível silenciar o PC: {e}')

                while len(buffer) >= BLOCK:
                    self._push(bytes(buffer[:BLOCK]))
                    del buffer[:BLOCK]
                    covered = now
                while now - covered > .06:          # nada tocando: a captura não entrega dados
                    self._push(bytes(buffer).ljust(BLOCK, b'\0'))
                    buffer.clear()
                    covered += .02
                time.sleep(.01)
        finally:
            if capture:
                capture.close()

    def _push(self, block):
        self.queue.append(block)
        self.ready.set()

    def send_loop(self, ws):
        try:
            while self.ws is ws and not self.ending:
                self.ready.wait(1)
                self.ready.clear()
                while self.queue and self.ws is ws:
                    ws.send(self.queue.popleft())
        except (Closed, OSError, IndexError):
            ws.close()


_stream = None
_mute = None
_lock = threading.Lock()


def _load_mute(folder):
    global _mute
    if not _mute:
        _mute = Mute(folder / 'som-mudo.json')
    return _mute


def recover(folder):
    """Ao abrir o NeoShell: devolve o som se ele, ou o PC, desligou de repente."""
    global _stream
    with _lock:
        if _stream or not _load_mute(folder).outputs:
            return
        _stream = Stream(_mute, None)
        _stream.ending = True               # só a parte de devolver
        _stream.start()


def serve(ws, ip, folder):
    """Atende um celular até ele sair. Roda na thread da requisição HTTP."""
    global _stream
    ws.sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SEND_BUFFER)
    with _lock:
        stream = _stream
        new = not stream or stream.ending or not stream.is_alive()
        if new:
            stream = _stream = Stream(_load_mute(folder), stream)
        replaced, stream.ws, stream.ip = stream.ws, ws, ip
        stream.alive_at = time.monotonic()
        stream.queue.clear()
        if new:
            stream.start()
    if replaced:
        replaced.close(CLOSE_REPLACED)
    threading.Thread(target=stream.send_loop, args=(ws,), daemon=True, name='som-envio').start()
    try:
        while True:
            message = ws.read(1)[0]
            with _lock:
                if stream.ws is not ws:
                    break
                stream.alive_at = time.monotonic()
                if message == END:
                    stream.finish()
                    break
                if message == PLAYING:
                    stream.playing = True
    except (Closed, OSError):
        pass
    finally:
        with _lock:
            if stream.ws is ws and not stream.ending:
                stream.ws = None            # começa a tolerância: ele pode voltar
        if not stream.ending or stream.ws is not ws:
            ws.close()


def current():
    """(ip, segundos) do celular que está com o som, ou None."""
    s = _stream
    return (s.ip, time.time() - s.started) if s and not s.ending and s.is_alive() else None


def close(wait=False):
    s = _stream
    if s:
        s.finish(CLOSE_BY_PC)
        if wait and s.is_alive():
            s.finished.wait(4)
