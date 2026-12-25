"""NeoShell: partes próprias do Linux (Ubuntu com GNOME e Wayland).

neoshell_core.py e neoshell_screen.py usam este módulo quando não estão no Windows. Não importa PyQt.
No Wayland nenhum programa lê a tela nem simula teclas por conta própria: quem faz isso é o Mutter,
pelas interfaces RemoteDesktop e ScreenCast do D-Bus. A imagem chega pelo PipeWire.
"""
import ctypes
import ctypes.util
import functools
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path

import gi
from gi.repository import Gio, GLib

from neoshell_video import Frame

DISPLAY = 'org.gnome.Mutter.DisplayConfig'
REMOTE = 'org.gnome.Mutter.RemoteDesktop'
CAST = 'org.gnome.Mutter.ScreenCast'
PROPERTIES = 'org.freedesktop.DBus.Properties'
MPRIS = 'org.mpris.MediaPlayer2'

SUPER, ALT, F4 = 0xffeb, 0xffe9, 0xffc1     # keysyms do X11, os mesmos do VNC

# Ações sem parâmetro (ver SIMPLE_COMMANDS em neoshell_core.py).
# A saída vai para /dev/null porque o programa aberto a manteria presa, e o comando pareceria não terminar.
COMMANDS = {
    'lock': 'gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver '
            '--method org.gnome.ScreenSaver.Lock',
    'sleep': 'systemctl suspend',
    'shutdown': 'systemd-run --user --quiet --on-active=10 --timer-property=AccuracySec=1s systemctl poweroff',
    'reboot': 'systemd-run --user --quiet --on-active=10 --timer-property=AccuracySec=1s systemctl reboot',
    'task_manager': 'gtk-launch net.nokyan.Resources >/dev/null 2>&1 || '
                    'gtk-launch org.gnome.SystemMonitor >/dev/null 2>&1',
    'explorer': 'gio open "$HOME" >/dev/null 2>&1',
}
SHORTCUTS = {'minimize_all': (SUPER, ord('d')), 'close_app': (ALT, F4)}


def _call(dest, path, method, signature=None, *args, timeout=3000):
    """Chama um método do D-Bus da sessão. O método vem com a interface: 'org.exemplo.Interface.Metodo'."""
    interface, name = method.rsplit('.', 1)
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        return bus.call_sync(dest, path, interface, name, GLib.Variant(signature, args) if signature else None,
                             None, Gio.DBusCallFlags.NONE, timeout, None).unpack()
    except GLib.Error as e:
        raise OSError(e.message) from None


# ============================================================
# TELA: monitores, captura, mouse e teclado
# ============================================================

def _monitors():
    """Lista de (conector, (x, y, largura, altura)), com o tamanho em pixels reais e o principal primeiro."""
    _, physical, logical, _ = _call(DISPLAY, '/org/gnome/Mutter/DisplayConfig', DISPLAY + '.GetCurrentState')
    sizes = {spec[0]: (mode[1], mode[2]) for spec, modes, _ in physical for mode in modes
             if mode[6].get('is-current')}
    found = []
    for x, y, _scale, transform, primary, specs, _ in logical:
        w, h = sizes[specs[0][0]]
        found.append((not primary, x, y, *((h, w) if transform % 2 else (w, h)), specs[0][0]))
    return [(m[5], m[1:5]) for m in sorted(found)]


def monitors():
    return [rect for _, rect in _monitors()]


def _locked():
    try:
        return _call('org.gnome.ScreenSaver', '/org/gnome/ScreenSaver', 'org.gnome.ScreenSaver.GetActive')[0]
    except OSError:
        return False


class Capture:
    """Recebe a imagem de um monitor e guarda a sessão do Mutter que também aceita mouse e teclado.

    Com a tela bloqueada o GNOME congela a imagem, sem avisar: grab() devolve None e reabre a sessão no desbloqueio.
    A imagem já vem no tamanho pedido, e é o mesmo objeto enquanto nada muda.
    Quando a pessoa clica em parar, na barra do GNOME, "ended" fica True e nada é reaberto.
    """

    def __init__(self, rect, size):
        self.rect, self.size = rect, size
        self.context = GLib.MainContext.new()       # os sinais do D-Bus chegam por aqui, só dentro de grab()
        self.session = self.stream = self.pipeline = self.image = None
        self.subscriptions = []
        self.checked_at = 0
        self.locked = False
        self.closed_at = None
        self.ended = False

    def _open(self):
        gi.require_version('Gst', '1.0')
        gi.require_version('GstApp', '1.0')
        from gi.repository import Gst, GstApp  # noqa: F401  (GstApp dá o try_pull_sample ao appsink)
        Gst.init(None)
        connector = next((name for name, rect in _monitors() if rect == self.rect), None)
        if connector is None:
            raise OSError('O monitor foi desligado')
        # Guardada em self: sem referência, a conexão fecha e o Mutter encerra a captura.
        bus = self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        node = []
        self.context.push_thread_default()
        try:
            session, = _call(REMOTE, '/org/gnome/Mutter/RemoteDesktop', REMOTE + '.CreateSession')
            self.session = session
            self.subscriptions.append(bus.signal_subscribe(
                REMOTE, REMOTE + '.Session', 'Closed', session, None, 0, lambda *_: self._on_closed()))
            session_id, = _call(REMOTE, session, PROPERTIES + '.Get', '(ss)', REMOTE + '.Session', 'SessionId')
            cast, = _call(CAST, '/org/gnome/Mutter/ScreenCast', CAST + '.CreateSession', '(a{sv})',
                          {'remote-desktop-session-id': GLib.Variant('s', session_id)})
            stream, = _call(CAST, cast, CAST + '.Session.RecordMonitor', '(sa{sv})', connector,
                            {'cursor-mode': GLib.Variant('u', 1)})      # 1: ponteiro desenhado na imagem
            self.subscriptions.append(bus.signal_subscribe(
                CAST, CAST + '.Stream', 'PipeWireStreamAdded', stream, None, 0,
                lambda *a: node.append(a[5].unpack()[0])))
            _call(REMOTE, session, REMOTE + '.Session.Start')
            self._wait(lambda: node or not self.session)
        finally:
            self.context.pop_thread_default()
        if not node:
            raise OSError('O GNOME não iniciou a captura da tela')
        self.pipeline = Gst.parse_launch(
            f'pipewiresrc path={node[0]} do-timestamp=true ! video/x-raw,format=BGRx,max-framerate=60/1 ! '
            # Reduzir aqui, fora do Python, é várias vezes mais rápido que no Pillow. O bilinear comum apaga traços das letras.
            f'videoconvertscale method=bilinear2 n-threads=4 ! video/x-raw,format=BGRx,width={self.size[0]},'
            f'height={self.size[1]},pixel-aspect-ratio=1/1 ! '
            'appsink name=sink max-buffers=1 drop=true sync=false')
        self.sink = self.pipeline.get_by_name('sink')
        self.pipeline.set_state(Gst.State.PLAYING)
        self._pull(3 * Gst.SECOND)
        self.stream = stream            # a partir daqui o mouse e o teclado também funcionam

    def _on_closed(self):
        self.closed_at = time.monotonic()
        self._drop()

    def _wait(self, ready, seconds=3):
        limit = time.monotonic() + seconds
        while not ready() and time.monotonic() < limit:
            if not self.context.iteration(False):
                time.sleep(.005)

    def _pull(self, timeout=0):
        """O PipeWire só manda quadro quando a tela muda; sem novidade, vale a última imagem."""
        from gi.repository import Gst
        sample = self.sink.try_pull_sample(timeout)
        if not sample:
            return
        size = sample.get_caps().get_structure(0)
        w, h = size.get_value('width'), size.get_value('height')
        buffer = sample.get_buffer()
        ok, data = buffer.map(Gst.MapFlags.READ)
        if ok:
            try:
                self.image = Frame((w, h), bytes(data.data), data.size // h)
            finally:
                buffer.unmap(data)

    def grab(self):
        """Frame do monitor, ou None com a tela bloqueada."""
        while self.context.iteration(False):
            pass
        now = time.monotonic()
        due = now - self.checked_at > 1
        if due:
            self.checked_at = now
            self.locked = _locked()
        if self.locked:
            self.closed_at = None
            if self.session:
                self._drop()
            return None
        if self.closed_at:
            self.ended = now - self.closed_at > 2           # o bloqueio leva um instante para constar
            return None
        if not self.stream:
            if not due:
                return None
            try:
                self._open()
            except (OSError, GLib.Error):
                self._drop()
                return None
        self._pull()
        return self.image

    def notify(self, method, signature, *args):
        """Manda mouse ou teclado sem esperar resposta; o D-Bus mantém a ordem."""
        if self.session and self.stream:
            Gio.bus_get_sync(Gio.BusType.SESSION, None).call(
                REMOTE, self.session, REMOTE + '.Session', method, GLib.Variant(signature, args), None,
                Gio.DBusCallFlags.NONE, -1, None, None)

    def _drop(self):
        session, pipeline = self.session, self.pipeline
        self.session = self.stream = self.pipeline = self.image = None
        for item in self.subscriptions:
            Gio.bus_get_sync(Gio.BusType.SESSION, None).signal_unsubscribe(item)
        self.subscriptions = []
        if pipeline:
            from gi.repository import Gst
            pipeline.set_state(Gst.State.NULL)
        if session:
            try:
                _call(REMOTE, session, REMOTE + '.Session.Stop')
            except OSError:
                pass            # o GNOME já tinha encerrado

    close = _drop


CTRL, SHIFT, SPACE = 0xffe3, 0xffe1, 0x20
KEY_GAP = .025      # o IBus é assíncrono: sem pausa, o acento passa na frente da letra anterior
COMMAND_KEYS = {0xffe3, 0xffe4, 0xffe7, 0xffe8, 0xffe9, 0xffea, 0xffeb, 0xffec}      # Ctrl, Meta, Alt e Super
# Acento combinante do Unicode -> tecla morta do teclado.
DEAD_KEYS = {'\u0300': 0xfe50, '\u0301': 0xfe51, '\u0302': 0xfe52, '\u0303': 0xfe53, '\u0308': 0xfe57,
             '\u0327': 0xfe5b}


@functools.lru_cache(maxsize=8)
def layout_keysyms(layout, variant):
    """Todos os símbolos que um layout de teclado produz, segundo o libxkbcommon."""
    lib = ctypes.CDLL(ctypes.util.find_library('xkbcommon') or 'libxkbcommon.so.0')
    P, U, I = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int

    class Names(ctypes.Structure):
        _fields_ = [(n, ctypes.c_char_p) for n in ('rules', 'model', 'layout', 'variant', 'options')]
    for name, res, args in (
            ('xkb_context_new', P, [I]), ('xkb_context_unref', None, [P]), ('xkb_keymap_unref', None, [P]),
            ('xkb_keymap_new_from_names', P, [P, ctypes.POINTER(Names), I]),
            ('xkb_keymap_min_keycode', U, [P]), ('xkb_keymap_max_keycode', U, [P]),
            ('xkb_keymap_num_levels_for_key', U, [P, U, U]),
            ('xkb_keymap_key_get_syms_by_level', I, [P, U, U, U, ctypes.POINTER(ctypes.POINTER(U))])):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, args
    context = lib.xkb_context_new(0)
    keymap = lib.xkb_keymap_new_from_names(
        context, Names(b'evdev', b'pc105', layout.encode(), variant.encode(), b''), 0)
    found, out = set(), ctypes.POINTER(U)()
    if keymap:
        for code in range(lib.xkb_keymap_min_keycode(keymap), lib.xkb_keymap_max_keycode(keymap) + 1):
            for level in range(lib.xkb_keymap_num_levels_for_key(keymap, code, 0)):
                count = lib.xkb_keymap_key_get_syms_by_level(keymap, code, 0, level, ctypes.byref(out))
                found.update(out[:count])
        lib.xkb_keymap_unref(keymap)
    lib.xkb_context_unref(context)
    return frozenset(found)


def current_keysyms():
    settings = Gio.Settings.new('org.gnome.desktop.input-sources')
    sources = settings.get_value('mru-sources').unpack() or settings.get_value('sources').unpack()
    name = next((value for kind, value in sources if kind == 'xkb'), 'us')
    layout, _, variant = name.partition('+')
    return layout_keysyms(layout, variant)


def typing_sequence(keysym, available):
    """Teclas para escrever um caractere que não tem tecla própria: [(teclas juntas), ...].

    O Mutter descarta os símbolos que o layout não produz, e no teclado brasileiro isso inclui "ã" e "é".
    Vazio quando o símbolo pode ir direto.
    """
    code = keysym & 0xffffff if keysym >= 0x01000000 else keysym
    if keysym in available or not (0x20 <= code <= 0xff or keysym >= 0x01000000) or code > 0x10ffff:
        return []
    if 0xd800 <= code < 0xe000:
        return []
    parts = unicodedata.normalize('NFD', chr(code))
    if len(parts) == 2 and DEAD_KEYS.get(parts[1]) in available and ord(parts[0]) in available:
        return [(DEAD_KEYS[parts[1]],), (ord(parts[0]),)]
    # Ctrl+Shift+U, o código e espaço: a entrada Unicode do IBus, que o GNOME usa em todos os layouts.
    return [(CTRL, SHIFT, ord('u')), *((ord(d),) for d in f'{code:x}'), (SPACE,)]


class Input:
    """Transforma eventos do VNC em mouse e teclado do GNOME, pela sessão aberta em Capture."""
    BUTTONS = ((1, 0x110), (2, 0x112), (4, 0x111))                      # esquerdo, meio, direito
    WHEEL = ((8, 0, -1), (16, 0, 1), (32, 1, -1), (64, 1, 1))           # bit, eixo, passo

    def __init__(self, session):
        self.session = session
        self.mask = 0
        self.down = set()

    def _notify(self, *args):
        capture = self.session.capture
        if capture:
            capture.notify(*args)

    def pointer(self, mask, x, y):
        """x e y no mesmo espaço de monitors()."""
        capture = self.session.capture
        if not capture or not capture.stream:
            return
        left, top = capture.rect[:2]
        self._notify('NotifyPointerMotionAbsolute', '(sdd)', capture.stream, x - left, y - top)
        for bit, button in self.BUTTONS:
            if (mask ^ self.mask) & bit:
                self._notify('NotifyPointerButton', '(ib)', button, bool(mask & bit))
        for bit, axis, step in self.WHEEL:
            if mask & bit and not self.mask & bit:
                self._notify('NotifyPointerAxisDiscrete', '(ui)', axis, step)
        self.mask = mask

    def key(self, keysym, down):
        if down == (keysym in self.down):       # o próprio GNOME repete a tecla segurada
            return
        if down and not self.down & COMMAND_KEYS:
            sequence = typing_sequence(keysym, current_keysyms())
            for keys in sequence:
                for pressed, group in ((True, keys), (False, keys[::-1])):
                    for k in group:
                        self._notify('NotifyKeyboardKeysym', '(ub)', k, pressed)
                time.sleep(KEY_GAP)
            if sequence:
                return
        (self.down.add if down else self.down.discard)(keysym)
        self._notify('NotifyKeyboardKeysym', '(ub)', keysym, down)
        if down:
            time.sleep(KEY_GAP)

    def release_all(self):
        for keysym in list(self.down):
            self.key(keysym, False)
        for bit, button in self.BUTTONS:
            if self.mask & bit:
                self._notify('NotifyPointerButton', '(ib)', button, False)
        self.mask = 0


def press_shortcut(*keysyms):
    """Aperta e solta um atalho do GNOME, como Super+D."""
    session, = _call(REMOTE, '/org/gnome/Mutter/RemoteDesktop', REMOTE + '.CreateSession')
    try:
        _call(REMOTE, session, REMOTE + '.Session.Start')
        for down, keys in ((True, keysyms), (False, reversed(keysyms))):
            for keysym in keys:
                _call(REMOTE, session, REMOTE + '.Session.NotifyKeyboardKeysym', '(ub)', keysym, down)
                time.sleep(.03)
    finally:
        _call(REMOTE, session, REMOTE + '.Session.Stop')


# ============================================================
# SOM E MÍDIA
# ============================================================

def _wpctl(*args):
    p = subprocess.run(['wpctl', *args], capture_output=True, text=True, timeout=4)
    if p.returncode:
        raise OSError(p.stderr.strip() or 'O controle de som não respondeu')
    return p.stdout


def parse_volume(text):
    """'Volume: 0.46 [MUTED]' -> (46, True)"""
    return round(float(re.search(r'[\d.]+', text).group()) * 100), 'MUTED' in text


def get_volume():
    level, muted = parse_volume(_wpctl('get-volume', '@DEFAULT_AUDIO_SINK@'))
    return {'success': True, 'level': min(100, level), 'muted': muted}


def set_volume(level, unmute=True):
    _wpctl('set-volume', '@DEFAULT_AUDIO_SINK@', f'{level / 100:.2f}')
    if unmute:
        _wpctl('set-mute', '@DEFAULT_AUDIO_SINK@', '0')
    return {'success': True, 'level': level}


def toggle_mute():
    _wpctl('set-mute', '@DEFAULT_AUDIO_SINK@', 'toggle')
    return {'success': True, 'muted': get_volume()['muted']}


def parse_outputs(text):
    """Saídas de som em 'wpctl status -n': {nome: (número, é a padrão, está muda)}."""
    sinks = text.partition('Sinks:')[2].partition('Sources:')[0]
    return {name: (number, bool(star), 'MUTED' in rest) for star, number, name, rest in
            re.findall(r'(\*?)\s+(\d+)\. (\S+)\s+(\[vol.*)', sinks)}


def _outputs():
    return parse_outputs(_wpctl('status', '-n'))


def default_output():
    """Nome da saída de som padrão. O número muda a cada conexão; o nome, não."""
    name = next((n for n, (_, default, _) in _outputs().items() if default), None)
    if not name:
        raise OSError('nenhuma saída de som encontrada')
    return name


def _output(name):
    found = _outputs().get(name)
    if not found:
        raise OSError('a saída de som foi desconectada')
    return found


def is_muted(name):
    return _output(name)[2]


def set_muted(name, muted):
    _wpctl('set-mute', _output(name)[0], str(int(muted)))


class Loopback:
    """O que uma saída está tocando, em PCM de 16 bits, 48 kHz, estéreo. O PipeWire lê antes do volume e do mudo."""

    def __init__(self, output):
        gi.require_version('Gst', '1.0')
        gi.require_version('GstApp', '1.0')
        from gi.repository import Gst, GstApp  # noqa: F401  (GstApp dá o try_pull_sample ao appsink)
        Gst.init(None)
        self.output, self.gst = output, Gst
        self.pipeline = Gst.parse_launch(
            'pipewiresrc name=source stream-properties="props,stream.capture.sink=true,node.name=neoshell-som" ! '
            'audioconvert ! audioresample ! audio/x-raw,format=S16LE,rate=48000,channels=2,layout=interleaved ! '
            'appsink name=sink max-buffers=50 drop=true sync=false')
        self.pipeline.get_by_name('source').set_property('target-object', output)
        self.sink = self.pipeline.get_by_name('sink')
        self.pipeline.set_state(Gst.State.PLAYING)

    def read(self):
        """Tudo o que chegou desde a última leitura."""
        out = bytearray()
        while sample := self.sink.try_pull_sample(0):
            buffer = sample.get_buffer()
            out += buffer.extract_dup(0, buffer.get_size())
        error = self.pipeline.get_bus().pop_filtered(self.gst.MessageType.ERROR)
        if error:
            raise OSError(error.parse_error()[0].message)
        return out

    def close(self):
        self.pipeline.set_state(self.gst.State.NULL)


def _player():
    """(nome no D-Bus, propriedades) do tocador; o que estiver tocando tem preferência."""
    names, = _call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus.ListNames')
    best = None
    for name in sorted(n for n in names if n.startswith(MPRIS + '.')):
        try:
            props, = _call(name, '/org/mpris/MediaPlayer2', PROPERTIES + '.GetAll', '(s)', MPRIS + '.Player',
                           timeout=800)
        except OSError:
            continue
        if props.get('PlaybackStatus') == 'Playing':
            return name, props
        best = best or (name, props)
    if not best:
        raise OSError('Nenhuma mídia em reprodução')
    return best


def media_command(action):
    method = {'playpause': 'PlayPause', 'next': 'Next', 'prev': 'Previous', 'stop': 'Stop'}[action]
    _call(_player()[0], '/org/mpris/MediaPlayer2', f'{MPRIS}.Player.{method}')
    return {'success': True}


def current_track():
    _, props = _player()
    info = props.get('Metadata', {})
    return {'success': True, 'title': info.get('xesam:title', ''), 'artist': ', '.join(info.get('xesam:artist', [])),
            'album': info.get('xesam:album', ''), 'is_playing': props.get('PlaybackStatus') == 'Playing'}


# ============================================================
# SISTEMA: temperatura, firewall, inicialização e aplicativos
# ============================================================

def temperature():
    import psutil
    sensors = psutil.sensors_temperatures()
    for name in ('coretemp', 'k10temp', 'zenpower', 'cpu_thermal'):     # Intel, AMD, AMD e ARM
        if sensors.get(name):
            return int(sensors[name][0].current)
    return None


def amd_gpus(root='/sys/class/drm'):
    """Placas AMD: lista de (uso em %, VRAM usada, VRAM total, temperatura em °C ou None). A Intel não informa esses dados sem administrador."""
    found = []
    for busy in Path(root).glob('card*/device/gpu_busy_percent'):
        try:
            card = (int(busy.read_text()), *(int((busy.parent / f'mem_info_vram_{n}').read_text())
                                             for n in ('used', 'total')))
        except (OSError, ValueError):       # placa desligada para economizar energia
            continue
        try:
            temp = int(next(busy.parent.glob('hwmon/hwmon*/temp1_input')).read_text()) // 1000
        except (OSError, ValueError, StopIteration):
            temp = None
        found.append((*card, temp))
    return found


def firewall_active():
    # As regras só o administrador lê; dá para saber apenas se o ufw está ligado.
    try:
        return 'ENABLED=yes' in Path('/etc/ufw/ufw.conf').read_text()
    except OSError:
        return False


def request_firewall(port):
    """Pede a senha de administrador e libera a porta no ufw, o firewall do Ubuntu."""
    try:
        return subprocess.run(['pkexec', 'ufw', 'allow', f'{int(port)}/tcp', 'comment', 'NeoShell'],
                              capture_output=True).returncode == 0
    except OSError:
        return False


def install_package(path):
    """Pede a senha de administrador e instala o .deb com o apt, que também baixa dependências novas."""
    r = subprocess.run(['pkexec', 'apt-get', '-y', '-o', 'DPkg::Lock::Timeout=60', 'install', str(path)],
                       capture_output=True, text=True)
    if r.returncode in (126, 127):          # a pessoa cancelou ou errou a senha
        raise PermissionError('A instalação foi cancelada.')
    if r.returncode:
        raise OSError('O Ubuntu não conseguiu instalar o pacote. ' + (r.stderr.strip().splitlines() or [''])[-1])


def _desktop_entry(name, command, icon=''):
    # No Exec, a barra e as aspas precisam de escape, e % tem significado próprio.
    quoted = ' '.join('"' + re.sub(r'([\\"`$])', r'\\\1', str(c)).replace('\\', '\\\\').replace('%', '%%') + '"'
                      for c in command)
    return f'[Desktop Entry]\nType=Application\nName={name}\nExec={quoted}\nIcon={icon}\nTerminal=false\n'


def set_startup(enabled, script):
    path = Path(GLib.get_user_config_dir()) / 'autostart' / 'neoshell.desktop'
    if not enabled:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_desktop_entry('NeoShell', [sys.executable, '-s', script, '--hidden'], 'neoshell'), encoding='utf-8')


def app_icon(path):
    """Nome ou caminho do ícone de um .desktop; vazio se não houver."""
    try:
        icon = Gio.DesktopAppInfo.new_from_filename(str(path)).get_icon()
    except (TypeError, AttributeError):
        return ''
    return icon.to_string() if icon else ''


def add_app(source, folder):
    """Copia o .desktop com o nome que a pessoa conhece; de outros programas, cria um .desktop."""
    if source.suffix.lower() == '.desktop':
        try:
            name = Gio.DesktopAppInfo.new_from_filename(str(source)).get_display_name()
        except (TypeError, AttributeError):
            raise OSError('O programa deste atalho não está instalado.') from None
        shutil.copyfile(source, folder / (name.replace('/', '-') + '.desktop'))
        return
    if not os.access(source, os.X_OK):
        raise OSError('O arquivo não tem permissão para ser executado como programa.')
    (folder / (source.stem + '.desktop')).write_text(_desktop_entry(source.stem, [source]), encoding='utf-8')


def open_path(path):
    """Abre um atalho, um programa ou uma pasta, sem prender o NeoShell a ele."""
    path = Path(path)
    command = ['gio', 'launch', str(path)] if path.suffix.lower() == '.desktop' else \
        ['gio', 'open', str(path)] if path.is_dir() else [str(path)]
    p = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    threading.Thread(target=p.wait, daemon=True).start()        # recolhe o processo quando ele terminar
