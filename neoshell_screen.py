"""NeoShell: servidor de tela remota (VNC) dentro do próprio programa.

Implementa o protocolo RFB 3.8 (RFC 6143, o mesmo do VNC) sobre WebSocket, na porta do NeoShell.
A autenticação é a chave de acesso, conferida em neoshell_core antes de chegar aqui.
O visualizador é o noVNC (apk/www/vendor/novnc.js) com os gestos de apk/www/screen.js.

Fluxo: o cliente pede um quadro; o servidor captura, acha os blocos que mudaram e manda cada
região em JPEG (codificação Tight). Quando a tela para, reenvia o que saiu em qualidade baixa.
Se o celular aceitar, o vídeo de neoshell_video.py entra no lugar do JPEG, com a mesma captura.
"""
import ctypes
import io
import struct
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes

from PIL import Image, ImageChops, ImageDraw, ImageFont

from neoshell_video import Frame
from neoshell_ws import CLOSE_BUSY, CLOSE_BY_PC, CLOSE_FAILED, CLOSE_REPLACED, Closed

TILE = 32
MAX_FPS = 60
IDLE_FPS = 8                # sem toques nem mudanças grandes, para poupar o processador
VIDEO_IDLE_FPS = 20         # idem, com o vídeo ligado: procurar mudança custa menos que no JPEG
PING_EVERY = 8              # segundos; o celular que some da rede é derrubado em SOCKET_TIMEOUT
SOCKET_TIMEOUT = 30
MAX_SESSIONS = 2
REFINE_AFTER = .4           # segundos parado até melhorar a nitidez

# modo -> (lado maior da imagem, qualidade em movimento, qualidade parado)
MODES = {'fast': (1280, 45, 70), 'balanced': (1920, 62, 86), 'sharp': (0, 75, 93)}

ENC_TIGHT, ENC_DESKTOP_SIZE = 7, -223


# ============================================================
# WINDOWS: monitores, captura, mouse e teclado
# ============================================================

class _RECT(ctypes.Structure):
    _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long), ('right', ctypes.c_long), ('bottom', ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', _RECT), ('rcWork', _RECT), ('dwFlags', wintypes.DWORD)]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [('biSize', wintypes.DWORD), ('biWidth', ctypes.c_long), ('biHeight', ctypes.c_long),
                ('biPlanes', wintypes.WORD), ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD),
                ('biSizeImage', wintypes.DWORD), ('biXPelsPerMeter', ctypes.c_long),
                ('biYPelsPerMeter', ctypes.c_long), ('biClrUsed', wintypes.DWORD), ('biClrImportant', wintypes.DWORD)]


class _CURSORINFO(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('flags', wintypes.DWORD), ('hCursor', wintypes.HANDLE),
                ('x', ctypes.c_long), ('y', ctypes.c_long)]


class _ICONINFO(ctypes.Structure):
    _fields_ = [('fIcon', wintypes.BOOL), ('xHotspot', wintypes.DWORD), ('yHotspot', wintypes.DWORD),
                ('hbmMask', wintypes.HANDLE), ('hbmColor', wintypes.HANDLE)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', ctypes.c_long), ('dy', ctypes.c_long), ('mouseData', wintypes.DWORD),
                ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD), ('dwExtraInfo', ctypes.c_size_t)]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wintypes.WORD), ('wScan', wintypes.WORD), ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD), ('dwExtraInfo', ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [('mi', _MOUSEINPUT), ('ki', _KEYBDINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [('type', wintypes.DWORD), ('u', _INPUTUNION)]


_dll = None


def _win():
    """user32 e gdi32 próprios, com tipos declarados (sem eles, handles de 64 bits seriam cortados)."""
    global _dll
    if _dll is None:
        user32, gdi32 = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
        H, I, D = wintypes.HANDLE, ctypes.c_int, wintypes.DWORD
        for lib, name, res, args in (
                (user32, 'GetDC', H, [H]), (user32, 'ReleaseDC', I, [H, H]),
                (user32, 'GetCursorInfo', wintypes.BOOL, [ctypes.POINTER(_CURSORINFO)]),
                (user32, 'GetIconInfo', wintypes.BOOL, [H, ctypes.POINTER(_ICONINFO)]),
                (user32, 'DrawIconEx', wintypes.BOOL, [H, I, I, H, I, I, wintypes.UINT, H, wintypes.UINT]),
                (user32, 'GetMonitorInfoW', wintypes.BOOL, [H, ctypes.POINTER(_MONITORINFO)]),
                (user32, 'SendInput', wintypes.UINT, [wintypes.UINT, ctypes.POINTER(_INPUT), I]),
                (user32, 'VkKeyScanW', ctypes.c_short, [wintypes.WCHAR]),
                (user32, 'MapVirtualKeyW', wintypes.UINT, [wintypes.UINT, wintypes.UINT]),
                (user32, 'CreateWindowExW', H, [D, wintypes.LPCWSTR, wintypes.LPCWSTR, D, I, I, I, I, H, H, H,
                                                ctypes.c_void_p]),
                (user32, 'DestroyWindow', wintypes.BOOL, [H]),
                (user32, 'OpenInputDesktop', H, [D, wintypes.BOOL, D]),
                (user32, 'SwitchDesktop', wintypes.BOOL, [H]), (user32, 'CloseDesktop', wintypes.BOOL, [H]),
                (gdi32, 'CreateCompatibleDC', H, [H]), (gdi32, 'DeleteDC', wintypes.BOOL, [H]),
                (gdi32, 'CreateDIBSection', H, [H, ctypes.POINTER(_BITMAPINFOHEADER), wintypes.UINT,
                                                ctypes.POINTER(ctypes.c_void_p), H, D]),
                (gdi32, 'SelectObject', H, [H, H]), (gdi32, 'DeleteObject', wintypes.BOOL, [H]),
                (gdi32, 'BitBlt', wintypes.BOOL, [H, I, I, I, I, H, I, I, D])):
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = res, args
        _dll = (user32, gdi32)
    return _dll


def monitors():
    """Lista de (x, y, largura, altura) em pixels reais; o principal vem primeiro."""
    user32, _ = _win()
    found = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(_RECT), wintypes.LPARAM)

    def each(handle, _dc, _rect, _data):
        info = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
        if user32.GetMonitorInfoW(handle, ctypes.byref(info)):
            r = info.rcMonitor
            found.append((not info.dwFlags & 1, r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True
    user32.EnumDisplayMonitors(None, None, proc(each), 0)
    return [m[1:] for m in sorted(found)]


class _OUTPUTDESC(ctypes.Structure):        # DXGI_OUTPUT_DESC
    _fields_ = [('name', wintypes.WCHAR * 32), ('rect', _RECT), ('attached', wintypes.BOOL),
                ('rotation', wintypes.UINT), ('monitor', wintypes.HANDLE)]


class GdiCapture:
    """Copia um monitor para a memória (GDI), já com o ponteiro do mouse desenhado. É a reserva de Capture."""

    def __init__(self, rect):
        self.user32, self.gdi32 = _win()
        self.rect = rect
        self.raw = self.last = None
        _, _, w, h = rect
        self.screen = self.user32.GetDC(None)
        self.dc = self.gdi32.CreateCompatibleDC(self.screen)
        header = _BITMAPINFOHEADER(biSize=ctypes.sizeof(_BITMAPINFOHEADER), biWidth=w, biHeight=-h, biPlanes=1,
                                   biBitCount=32)
        bits = ctypes.c_void_p()
        self.bitmap = self.gdi32.CreateDIBSection(self.dc, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
        if not self.bitmap:
            self.close()
            raise OSError('Não foi possível preparar a captura da tela')
        self.old = self.gdi32.SelectObject(self.dc, self.bitmap)
        self.buffer = (ctypes.c_ubyte * (w * h * 4)).from_address(bits.value)

    def desktop_available(self):
        """Falso com o PC bloqueado ou no aviso de administrador, telas que o Windows protege."""
        desk = self.user32.OpenInputDesktop(0, False, 0x0100)   # DESKTOP_SWITCHDESKTOP
        if not desk:
            return False
        ok = self.user32.SwitchDesktop(desk)
        self.user32.CloseDesktop(desk)
        return bool(ok)

    def grab(self):
        """Frame do monitor, ou None se o Windows não deixar capturar."""
        x, y, w, h = self.rect
        SRCCOPY_CAPTUREBLT = 0x00CC0020 | 0x40000000
        if not self.desktop_available() or \
                not self.gdi32.BitBlt(self.dc, 0, 0, w, h, self.screen, x, y, SRCCOPY_CAPTUREBLT):
            return None
        self._draw_cursor()
        raw = bytes(self.buffer)
        if raw != self.raw:             # sem mudança, devolve o mesmo objeto, como em Capture
            self.raw, self.last = raw, Frame((w, h), raw, w * 4)
        return self.last

    def _draw_cursor(self):
        info = _CURSORINFO(cbSize=ctypes.sizeof(_CURSORINFO))
        if not self.user32.GetCursorInfo(ctypes.byref(info)) or not info.flags & 1 or not info.hCursor:
            return
        icon = _ICONINFO()
        if not self.user32.GetIconInfo(info.hCursor, ctypes.byref(icon)):
            return
        for bmp in (icon.hbmMask, icon.hbmColor):
            if bmp:
                self.gdi32.DeleteObject(bmp)
        self.user32.DrawIconEx(self.dc, info.x - self.rect[0] - icon.xHotspot, info.y - self.rect[1] - icon.yHotspot,
                               info.hCursor, 0, 0, 0, None, 3)

    def close(self):
        if self.dc:
            if getattr(self, 'old', None):
                self.gdi32.SelectObject(self.dc, self.old)
            if getattr(self, 'bitmap', None):
                self.gdi32.DeleteObject(self.bitmap)
            self.gdi32.DeleteDC(self.dc)
            self.user32.ReleaseDC(None, self.screen)
        self.dc = None


class Capture(GdiCapture):
    """Desktop Duplication, pelo filtro ddagrab do FFmpeg: a placa de vídeo copia a tela e desenha o ponteiro.

    Devolve a imagem já no tamanho pedido, e o mesmo objeto enquanto nada muda. Se falhar, vale a GDI, e
    a cada RETRY segundos tenta de novo: o acesso se perde no UAC, no bloqueio e na troca de resolução.
    O ddagrab só termina de abrir quando algo muda na tela, e o ponteiro não conta. Por isso abre em outra
    thread, com a GDI mostrando a tela enquanto isso.
    """
    RETRY = 2

    def __init__(self, rect, size):
        super().__init__(rect)
        self.size = size
        self.graph = self.pixels = self.image = None
        self.opening = False
        self.retry_at = 0
        self.error = ''         # por que a GDI está em uso; teste_windows.py mostra

    def _output(self):
        """(placa, saída) do monitor no DXGI. Em notebook com duas placas, cada uma tem as suas saídas."""
        from neoshell_core import com_items, com_method, dxgi_adapters
        x, y, w, h = self.rect
        for a, adapter in enumerate(dxgi_adapters()):
            for o, output in enumerate(com_items(adapter, 7)):                              # EnumOutputs
                desc = _OUTPUTDESC()
                if com_method(output, 7, ctypes.c_void_p)(ctypes.byref(desc)):              # GetDesc
                    continue
                r = desc.rect
                if (r.left, r.top, r.right - r.left, r.bottom - r.top) == (x, y, w, h):
                    if desc.rotation > 1:
                        raise OSError('tela girada')        # a imagem viria deitada
                    return a, o
        raise OSError('monitor não encontrado no DXGI')

    def _open(self):
        import av
        from av.codec.hwaccel import HWDevice
        adapter, output = self._output()
        graph = av.filter.Graph(HWDevice('d3d11va', str(adapter) if adapter else None))
        graph.link_nodes(graph.add('ddagrab', f'output_idx={output}:framerate={MAX_FPS}'), graph.add('hwdownload'),
                         graph.add('format', 'bgra'), graph.add('scale', f'{self.size[0]}:{self.size[1]}:flags=bilinear'),
                         graph.add('format', 'bgr0'), graph.add('buffersink')).configure()
        return graph

    def _open_later(self):
        try:
            self.graph = self._open()
            self.error = ''
        except Exception as e:              # biblioteca ausente, placa sem suporte, saída girada...
            self.error = str(e) or type(e).__name__
            self.retry_at = time.monotonic() + self.RETRY
        self.opening = False

    def _blink(self):
        """Põe e tira um pixel no canto do monitor: é a mudança que o ddagrab espera para abrir."""
        NOACTIVATE_TOOL_TOPMOST, POPUP_VISIBLE = 0x08000088, 0x90000000
        pixel = self.user32.CreateWindowExW(NOACTIVATE_TOOL_TOPMOST, 'Static', None, POPUP_VISIBLE,
                                            *self.rect[:2], 1, 1, None, None, None, None)
        time.sleep(.03)                     # dois quadros a 60 Hz, para o Windows chegar a desenhá-lo
        self.user32.DestroyWindow(pixel)

    def grab(self):
        if not self.desktop_available():
            self.graph = None
            return None
        if self.opening:
            self._blink()
        elif not self.graph and time.monotonic() >= self.retry_at:
            self.opening = True
            threading.Thread(target=self._open_later, daemon=True).start()
        if self.graph:
            try:
                plane = self.graph.vpull().planes[0]
            except Exception as e:
                self.graph = None
                self.error = str(e) or type(e).__name__
            else:
                pixels = bytes(plane)
                if pixels != self.pixels:
                    self.pixels = pixels
                    self.image = Frame(self.size, pixels, plane.line_size)
                return self.image
        return super().grab()

    def close(self):
        self.graph = None
        super().close()


# Teclas especiais: keysym do X11 (usado pelo VNC) -> código virtual do Windows.
KEYSYMS = {
    0xff08: 0x08, 0xff09: 0x09, 0xfe20: 0x09, 0xff0d: 0x0d, 0xff13: 0x13, 0xff14: 0x91, 0xff1b: 0x1b, 0xffff: 0x2e,
    0xff50: 0x24, 0xff51: 0x25, 0xff52: 0x26, 0xff53: 0x27, 0xff54: 0x28, 0xff55: 0x21, 0xff56: 0x22, 0xff57: 0x23,
    0xff61: 0x2c, 0xff63: 0x2d, 0xff67: 0x5d, 0xff7f: 0x90, 0xff8d: 0x0d,
    0xffe1: 0xa0, 0xffe2: 0xa1, 0xffe3: 0xa2, 0xffe4: 0xa3, 0xffe5: 0x14, 0xffe7: 0x5b, 0xffe8: 0x5c,
    0xffe9: 0xa4, 0xffea: 0xa5, 0xfe03: 0xa5, 0xffeb: 0x5b, 0xffec: 0x5c,
    0xffaa: 0x6a, 0xffab: 0x6b, 0xffad: 0x6d, 0xffae: 0x6e, 0xffaf: 0x6f,
    **{0xffbe + i: 0x70 + i for i in range(24)},        # F1 a F24
    **{0xffb0 + i: 0x60 + i for i in range(10)},        # teclado numérico
}
# Setas, Home, Win e outras precisam da marca de "tecla estendida".
EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2c, 0x2d, 0x2e, 0x5b, 0x5c, 0x5d, 0x6f, 0x90, 0xa3, 0xa5}
COMMAND_KEYS = {0xa2, 0xa3, 0xa4, 0xa5, 0x5b, 0x5c}     # Ctrl, Alt e Win


class Input:
    """Transforma eventos do VNC em mouse e teclado do Windows."""

    def __init__(self, _session=None):
        self.user32, _ = _win()
        self.mask = 0
        self.pos = None
        self.down = {}          # keysym -> (código, é_unicode)

    def _send(self, *items):
        batch = (_INPUT * len(items))(*items)
        self.user32.SendInput(len(items), batch, ctypes.sizeof(_INPUT))

    def pointer(self, mask, x, y):
        """x e y em pixels da área de trabalho inteira."""
        left, top, width, height = (self.user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        MOVE, ABSOLUTE, VIRTUALDESK = 0x1, 0x8000, 0x4000
        events = []

        def add(flags, data=0):
            events.append(_INPUT(0, _INPUTUNION(mi=_MOUSEINPUT(
                round((x - left) * 65535 / max(1, width - 1)), round((y - top) * 65535 / max(1, height - 1)),
                data & 0xffffffff, flags | ABSOLUTE | VIRTUALDESK, 0, 0))))
        if (x, y) != self.pos:
            add(MOVE)
            self.pos = (x, y)
        for bit, down, up in ((1, 0x2, 0x4), (2, 0x20, 0x40), (4, 0x8, 0x10)):
            if (mask ^ self.mask) & bit:
                add(down if mask & bit else up)
        for bit, flag, delta in ((8, 0x800, 120), (16, 0x800, -120), (32, 0x1000, -120), (64, 0x1000, 120)):
            if mask & bit and not self.mask & bit:
                add(flag, delta)
        self.mask = mask
        if events:
            self._send(*events)

    def _key(self, code, unicode, down):
        KEYUP, UNICODE = 0x2, 0x4
        if unicode:
            units = struct.unpack(f'<{len(chr(code).encode("utf-16-le")) // 2}H', chr(code).encode('utf-16-le'))
            return [_INPUT(1, _INPUTUNION(ki=_KEYBDINPUT(0, u, UNICODE | (0 if down else KEYUP), 0, 0))) for u in units]
        flags = (0 if down else KEYUP) | (1 if code in EXTENDED else 0)
        return [_INPUT(1, _INPUTUNION(ki=_KEYBDINPUT(code, self.user32.MapVirtualKeyW(code, 0), flags, 0, 0)))]

    def key(self, keysym, down):
        if not down:
            if keysym in self.down:
                self._send(*self._key(*self.down.pop(keysym), False))
            return
        if keysym in self.down:                         # repetição de tecla segurada
            return self._send(*self._key(*self.down[keysym], True))
        if keysym in KEYSYMS:
            entry = (KEYSYMS[keysym], False)
        else:
            code = keysym & 0xffffff if keysym >= 0x01000000 else keysym
            if not (0x20 <= code <= 0xff or keysym >= 0x01000000) or code > 0x10ffff or 0xd800 <= code < 0xe000:
                return
            entry = (code, True)
            # Com Ctrl, Alt ou Win apertado é atalho: precisa ser tecla de verdade, não caractere.
            if any(c in COMMAND_KEYS and not u for c, u in self.down.values()) and code < 0x10000:
                vk = self.user32.VkKeyScanW(chr(code).lower())
                if vk != -1:
                    entry = (vk & 0xff, False)
        self.down[keysym] = entry
        self._send(*self._key(*entry, True))

    def release_all(self):
        for keysym in list(self.down):
            self.key(keysym, False)
        if self.mask and self.pos:
            self.pointer(0, *self.pos)


if sys.platform != 'win32':
    from neoshell_linux import Capture, Input, monitors  # noqa: F811

# ============================================================
# QUADROS: o que mudou e como comprimir
# ============================================================

_ANY = [0] + [255] * 255        # tabela: qualquer valor acima de zero vira 255


def changed_tiles(new, old):
    """Conjunto de blocos (linha, coluna) de TILE x TILE que diferem entre duas imagens RGB."""
    cols, rows = -(-new.width // TILE), -(-new.height // TILE)
    if old is None or old.size != new.size:
        return {(r, c) for r in range(rows) for c in range(cols)}
    r, g, b = ImageChops.difference(new, old).split()
    diff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    if not diff.getbbox():
        return set()
    # Reduz em duas etapas (8 x 4 = TILE): numa só, a média de um único pixel mudado daria zero.
    small = diff.point(_ANY).reduce(8).point(_ANY).reduce(4)
    return {divmod(i, cols) for i, v in enumerate(small.tobytes()) if v}


def tiles_to_rects(tiles, width, height):
    """Junta blocos vizinhos em retângulos (x, y, largura, altura)."""
    runs_by_row = {}
    for r, c in sorted(tiles):
        runs = runs_by_row.setdefault(r, [])
        if runs and runs[-1][1] == c:
            runs[-1][1] = c + 1
        else:
            runs.append([c, c + 1])
    rects, open_runs = [], {}
    for r in range(max(runs_by_row, default=-1) + 2):
        runs = {tuple(run) for run in runs_by_row.get(r, ())}
        for run in [k for k in open_runs if k not in runs]:
            rects.append((run, open_runs.pop(run), r))
        for run in runs:
            open_runs.setdefault(run, r)
    out = []
    for (a, b), r0, r1 in rects:
        x, y = a * TILE, r0 * TILE
        out.append((x, y, min(b * TILE, width) - x, min(r1 * TILE, height) - y))
    return out


def split_tall(rects, limit=256):
    """Divide regiões altas em faixas, para comprimir em paralelo."""
    return [(x, top, w, min(limit, y + h - top)) for x, y, w, h in rects for top in range(y, y + h, limit)]


def encode_rect(frame, rect, quality):
    x, y, w, h = rect
    part = frame.crop((x, y, x + w, y + h))
    head = struct.pack('>HHHHi', x, y, w, h, ENC_TIGHT)
    ranges = part.getextrema()
    if all(low == high for low, high in ranges):            # Tight "fill": uma cor só
        return head + b'\x80' + bytes(low for low, _ in ranges)
    out = io.BytesIO()
    part.save(out, 'JPEG', quality=quality, subsampling=0 if quality >= 80 else 2)
    data = out.getvalue()
    n = len(data)
    size = bytes([n & 0x7f | 0x80, n >> 7 & 0x7f | 0x80, n >> 14]) if n > 0x3fff else \
        bytes([n & 0x7f | 0x80, n >> 7]) if n > 0x7f else bytes([n])
    return head + b'\x90' + size + data                     # Tight "jpeg"


def notice_image(size, font_path):
    """Quadro com aviso, para quando o sistema não deixa capturar."""
    title, reason = ('Tela protegida pelo Windows', 'O PC está bloqueado ou pedindo permissão de administrador.') \
        if sys.platform == 'win32' else ('Tela indisponível', 'O PC está bloqueado ou o GNOME recusou a captura.')
    w, h = size
    img = Image.new('RGB', size, (13, 15, 18))
    draw = ImageDraw.Draw(img)
    for text, dy, scale, color in ((title, -.04, .04, (241, 242, 244)),
                                   (reason, .03, .024, (178, 183, 191)),
                                   ('Isso só pode ser resolvido no próprio PC.', .075, .024, (178, 183, 191))):
        try:
            font = ImageFont.truetype(str(font_path), max(12, int(w * scale)))
        except OSError:
            font = ImageFont.load_default()
        draw.text((w / 2, h / 2 + w * dy), text, font=font, fill=color, anchor='mm')
    return img


# ============================================================
# SESSÃO
# ============================================================

sessions = []
_sessions_lock = threading.Lock()
_encoders = ThreadPoolExecutor(3, 'jpeg')


class Session:
    def __init__(self, ws, ip, monitor, mode, view_only, font_path, link=''):
        self.ws, self.ip, self.view_only, self.font_path = ws, ip, view_only, font_path
        self.max_side, self.q_motion, self.q_still = MODES.get(mode, MODES['balanced'])
        self.monitor, self.mode, self.link = monitor, mode, link
        self.video = None                   # neoshell_video.Video, se o celular pediu
        self.started = time.time()
        self.wanted = threading.Event()     # o cliente pediu um quadro
        self.nudge = threading.Event()      # houve toque ou tecla: capture já
        self.full = True                    # o próximo quadro vai inteiro
        self.tight = False
        self.closed = False
        self.capture = None                 # no Linux, a entrada usa a mesma sessão da captura
        self.close_lock = threading.Lock()
        self._geometry()

    def _geometry(self):
        """Lê a posição do monitor. Devolve True se o tamanho mudou."""
        found = monitors()
        if not found:
            raise OSError('Nenhum monitor encontrado')
        rect = found[self.monitor if self.monitor < len(found) else 0]
        if rect == getattr(self, 'rect', None):
            return False
        self.rect = rect
        w, h = rect[2:]
        scale = min(1, self.max_side / max(w, h)) if self.max_side else 1
        self.size = (max(2, round(w * scale) & ~1), max(2, round(h * scale) & ~1))     # o vídeo exige números pares
        return True

    def close(self, code=1000):
        with self.close_lock:
            if self.closed:
                return
            self.closed = True
        self.wanted.set()
        self.nudge.set()
        self.ws.close(code)
        self.drop_video(self.video, code)

    def drop_video(self, video, code=CLOSE_FAILED):
        """Encerra este vídeo; a tela continua em JPEG, ou no vídeo novo que já tomou o lugar dele."""
        if self.video is video:
            self.video = None
            self.full = True
            self.nudge.set()
        if video:
            video.ws.close(code)

    # ---------- entrada ----------

    def handshake(self, name):
        ws = self.ws
        ws.send(b'RFB 003.008\n')
        if not ws.read(12).startswith(b'RFB 003.'):
            raise Closed
        ws.send(b'\x01\x01')            # um tipo de segurança: "nenhuma" (a chave já foi conferida no HTTP)
        ws.read(1)
        ws.send(struct.pack('>I', 0))
        ws.read(1)                      # ClientInit
        pixel = struct.pack('>BBBBHHHBBB3x', 32, 24, 0, 1, 255, 255, 255, 16, 8, 0)
        title = name.encode('utf-8')
        ws.send(struct.pack('>HH', *self.size) + pixel + struct.pack('>I', len(title)) + title)

    def read_loop(self):
        ws, inp = self.ws, Input(self)
        try:
            while not self.closed:
                kind = ws.read(1)[0]
                if kind == 0:                                           # SetPixelFormat: JPEG não depende dele
                    ws.read(19)
                elif kind == 2:                                         # SetEncodings
                    count = struct.unpack('>xH', ws.read(3))[0]
                    self.tight = ENC_TIGHT in struct.unpack(f'>{count}i', ws.read(4 * count))
                elif kind == 3:                                         # FramebufferUpdateRequest
                    if not ws.read(9)[0]:
                        self.full = True
                    self.wanted.set()
                elif kind == 4:                                         # KeyEvent
                    down, keysym = struct.unpack('>B2xI', ws.read(7))
                    if not self.view_only:
                        inp.key(keysym, bool(down))
                        self.nudge.set()
                elif kind == 5:                                         # PointerEvent
                    mask, x, y = struct.unpack('>BHH', ws.read(5))
                    if not self.view_only:
                        left, top, w, h = self.rect
                        x, y = min(x, self.size[0] - 1), min(y, self.size[1] - 1)
                        inp.pointer(mask, left + round((x + .5) * w / self.size[0] - .5),
                                    top + round((y + .5) * h / self.size[1] - .5))
                        self.nudge.set()
                elif kind == 6:                                         # ClientCutText: ignorado
                    ws.read(abs(struct.unpack('>3xi', ws.read(7))[0]))
                else:
                    raise Closed
        finally:
            inp.release_all()
            self.close()

    # ---------- saída ----------

    def write_loop(self):
        """Captura e envia. Só manda quadro quando o cliente pede, o que ajusta o ritmo à rede."""
        capture = self.capture = Capture(self.rect, self.size)
        previous = None         # último quadro enviado
        grabbed = shot = notice = None      # última imagem da captura, ela reduzida, e aviso de tela indisponível
        blurry = set()          # blocos que saíram em qualidade baixa
        last_change = last_check = busy_until = 0
        last_ping = time.monotonic()
        try:
            while not self.closed:
                video = self.video
                asked = self.wanted.wait(0 if video else PING_EVERY)
                started = time.monotonic()
                if self.closed:
                    break
                if started - last_ping > PING_EVERY:
                    last_ping = started
                    self.ws.send(b'', 9)
                    if video:
                        try:
                            video.ws.send(b'', 9)
                        except Closed:
                            self.drop_video(video)
                if not asked and not video:
                    continue
                header = b''
                if asked and started - last_check > 1:
                    last_check = started
                    if self._geometry():        # resolução mudou ou monitor foi desligado
                        capture.close()
                        capture = self.capture = Capture(self.rect, self.size)
                        previous = grabbed = shot = notice = None
                        self.full = True
                        header = struct.pack('>HHHHi', 0, 0, *self.size, ENC_DESKTOP_SIZE)
                frame = capture.grab()
                fresh = frame is not grabbed
                same = frame is not None and not fresh and previous is not None and not self.full
                grabbed = frame
                if frame is None:
                    frame = notice = notice or Frame(self.size, image=notice_image(self.size, self.font_path))
                if getattr(capture, 'ended', False):        # encerrado na barra do GNOME
                    self.close(CLOSE_BY_PC)
                    break
                if frame.size != self.size:
                    if fresh or shot is None:
                        shot = Frame(self.size, image=frame.image.resize(self.size, Image.Resampling.BILINEAR,
                                                                         reducing_gap=2))
                    frame = shot

                if video:
                    if fresh:
                        busy_until = started + 1.5
                    try:
                        video.push(frame, fresh)
                    except (Closed, OSError):
                        self.drop_video(video)
                if not asked:
                    tiles = set()           # o JPEG só sai a pedido do celular
                elif video and video.active and video is self.video:
                    tiles, blurry, previous, self.full = set(), set(), None, True      # o JPEG recomeça inteiro
                else:
                    tiles = set() if same else changed_tiles(frame.image, None if self.full else previous)
                    if self.full:
                        blurry = set()
                    self.full = False
                quality = self.q_motion
                if tiles:
                    last_change = started
                    # Mudança pequena (digitação, menus) já sai nítida; vídeo e rolagem saem leves.
                    if len(tiles) * TILE * TILE < .06 * self.size[0] * self.size[1]:
                        quality = self.q_still
                        blurry -= tiles
                    else:
                        blurry |= tiles
                        busy_until = started + 1.5
                elif asked and blurry and started - last_change > REFINE_AFTER:
                    tiles, quality = blurry, self.q_still
                    blurry = set()

                if tiles or header:
                    rects = split_tall(tiles_to_rects(tiles, *self.size))
                    if not self.tight:
                        raise Closed
                    parts = list(_encoders.map(lambda r: encode_rect(frame.image, r, quality), rects))
                    self.wanted.clear()
                    self.ws.send(struct.pack('>BxH', 0, len(parts) + bool(header)) + header + b''.join(parts))
                    previous = frame.image
                fps = MAX_FPS if started < busy_until else VIDEO_IDLE_FPS if video else IDLE_FPS
                time.sleep(.004)
                if self.nudge.wait(max(0, 1 / fps - (time.monotonic() - started))):
                    self.nudge.clear()
                    busy_until = max(busy_until, time.monotonic() + 1)
        finally:
            capture.close()


def serve(ws, ip, name, monitor=0, mode='balanced', view_only=False, font_path='', link=''):
    """Atende um celular até ele sair. Roda na thread da requisição HTTP."""
    session = Session(ws, ip, monitor, mode, view_only, font_path, link)
    with _sessions_lock:
        # O mesmo aparelho voltando (Wi-Fi caiu, app reabriu) toma o lugar da sessão antiga dele.
        old = [s for s in sessions if s.ip == ip]
        if len(sessions) - len(old) >= MAX_SESSIONS:
            session.close(CLOSE_BUSY)
            return
        sessions.append(session)
    for s in old:
        s.close(CLOSE_REPLACED)
    try:
        session.handshake(name)

        def write():
            try:
                session.write_loop()
            except (Closed, OSError):
                pass
            finally:
                session.close()
        threading.Thread(target=write, daemon=True, name='tela').start()
        session.read_loop()
    finally:
        session.close()
        with _sessions_lock:
            sessions.remove(session)


def serve_video(ws, link, kind):
    """Liga o vídeo à sessão da tela com o mesmo identificador e atende até ele fechar."""
    from neoshell_video import FORMATS, Video
    session = next((s for s in list(sessions) if link and s.link == link and not s.closed), None)
    if not session or kind not in FORMATS:
        return ws.close(CLOSE_FAILED)
    video = Video(ws, kind, session.mode)
    try:
        video.prepare(session.size)
    except OSError:
        return ws.close(CLOSE_FAILED)
    old, session.video = session.video, video
    session.drop_video(old, CLOSE_REPLACED)
    try:
        if not session.closed:
            video.read_loop()
    finally:
        session.drop_video(video)


def close_all():
    for s in list(sessions):
        s.close(CLOSE_BY_PC)
