"""NeoShell: núcleo sem interface (configuração, ações do sistema e servidor HTTP).

Nada aqui importa PyQt. A janela fica em NeoShell.py e só conversa com este módulo.
As partes próprias do Linux ficam em neoshell_linux.py. As rotas HTTP são o contrato com o app Android (apk/www/app.js): mudou aqui, mude lá.
"""
import asyncio
import collections
import ctypes
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import string
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil

from neoshell_ws import Closed, WebSocket

VERSION = '2.12.1'
GITHUB_REPO = 'borges-tecnologias/NeoShell'
GITHUB_API = f'https://api.github.com/repos/{GITHUB_REPO}/releases/latest'
GITHUB_RELEASES = f'https://github.com/{GITHUB_REPO}/releases/latest'

IS_WINDOWS = sys.platform == 'win32'
FROZEN = getattr(sys, 'frozen', False)
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

if not IS_WINDOWS:
    import neoshell_linux as linux

# BASE_DIR: onde ficam os dados do usuário (ao lado do .exe; no Linux, na pasta pessoal).
# RESOURCE_DIR: onde ficam os arquivos embutidos (pasta temporária do PyInstaller).
SOURCE_DIR = Path(__file__).resolve().parent
if IS_WINDOWS:
    BASE_DIR = Path(sys.executable).resolve().parent if FROZEN else SOURCE_DIR
else:
    BASE_DIR = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / 'neoshell'
RESOURCE_DIR = Path(getattr(sys, '_MEIPASS', SOURCE_DIR))
STATIC_DIR = RESOURCE_DIR / 'static'
# O painel do navegador é a mesma interface do app Android.
WEB_DIR = RESOURCE_DIR / 'web' if FROZEN else SOURCE_DIR / 'apk' / 'www'

CONFIG_FILE = BASE_DIR / '.neoshell' / 'config.json'
APP_EXTENSIONS = ('.lnk', '.url', '.exe', '.bat') if IS_WINDOWS else ('.desktop', '.sh', '.appimage')


# ============================================================
# CONFIGURAÇÃO
# ============================================================

def generate_key(length=8):
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(length))


def _load_config():
    data = {}
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding='utf-8'))
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        # Arquivo corrompido: guarda uma cópia e recomeça com o padrão.
        try:
            CONFIG_FILE.replace(CONFIG_FILE.with_suffix('.corrompido.json'))
        except OSError:
            pass
    defaults = {
        'secret_key': '',
        'port': 8000,
        'apps_path': str(BASE_DIR / 'NeoShellApps'),
        'auto_start': False,
        'auto_start_server': True,
        'screen_enabled': True,     # permite ver e controlar a tela pelo celular
        'firewall_port': 0,         # Linux: última porta em que já perguntamos sobre o firewall
        'audio_enabled': True,      # permite ouvir o som deste PC no celular
        'theme': 'system',          # 'light' | 'dark' | 'system'
    }
    cfg = {**defaults, **(data if isinstance(data, dict) else {})}
    if not cfg['secret_key']:
        cfg['secret_key'] = generate_key()
    if cfg != data:
        save_config(cfg)
    return cfg


def save_config(cfg=None):
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(cfg or config, indent=2, ensure_ascii=False), encoding='utf-8')
    tmp.chmod(0o600)      # contém a chave; no Windows não tem efeito
    tmp.replace(CONFIG_FILE)


config = _load_config()


def apps_dir():
    path = Path(config['apps_path'])
    path.mkdir(parents=True, exist_ok=True)
    return path


def open_path(path):
    os.startfile(str(path)) if IS_WINDOWS else linux.open_path(path)


def list_apps():
    apps = [{'name': f.stem, 'file': f.name} for f in apps_dir().iterdir()
            if f.suffix.lower() in APP_EXTENSIONS]
    return sorted(apps, key=lambda a: a['name'].lower())


# ============================================================
# ATUALIZAÇÕES
# ============================================================

def published_version():
    """(versão em Releases, 1 se ela é mais nova que esta, 0 se é igual ou -1 se é mais antiga, instalador).

    O instalador é None se este PC não puder se atualizar sozinho. Sem nenhuma versão publicada, devolve
    (None, -1, None). Lança exceção sem internet."""
    req = urllib.request.Request(GITHUB_API, headers={'User-Agent': 'NeoShell'})
    try:
        with urllib.request.urlopen(req, timeout=6) as response:
            data = json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        if e.code == 404:               # o repositório ainda não publicou nenhuma versão
            return None, -1, None
        raise

    def parts(v):
        nums = [int(x) for x in re.findall(r'\d+', v)[:3]]
        return nums + [0] * (3 - len(nums))
    tag = data.get('tag_name') or ''
    there, here = parts(tag), parts(VERSION)
    return tag.lstrip('v') or None, (there > here) - (there < here), _installer(data.get('assets') or [])


def _installer(assets):
    """O instalador deste sistema, com o SHA-256 que o GitHub calculou. Sem ele, só resta baixar pelo site."""
    if IS_WINDOWS:
        possible = FROZEN
    else:
        possible = SOURCE_DIR == Path('/usr/share/neoshell') and shutil.which('pkexec')
    for a in assets if possible else ():
        kind, _, digest = (a.get('digest') or '').partition(':')
        if (a['name'].endswith('.exe' if IS_WINDOWS else '.deb') and kind == 'sha256'
                and a['browser_download_url'].startswith(f'https://github.com/{GITHUB_REPO}/releases/download/')):
            return {'url': a['browser_download_url'], 'size': a['size'], 'sha256': digest}
    return None


def download_update(asset, target, progress):
    """Baixa o instalador. Se o conteúdo não for exatamente o publicado, apaga e lança exceção."""
    digest, done = hashlib.sha256(), 0
    req = urllib.request.Request(asset['url'], headers={'User-Agent': 'NeoShell'})
    try:
        with urllib.request.urlopen(req, timeout=30) as response, open(target, 'wb') as f:
            while done <= asset['size'] and (chunk := response.read(1 << 18)):
                f.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                progress(min(100, done * 100 // asset['size']))
        if done != asset['size'] or digest.hexdigest() != asset['sha256']:
            raise ValueError('O arquivo baixado não confere com o publicado.')
    except BaseException:
        Path(target).unlink(missing_ok=True)
        raise


def install_update(asset, progress):
    """Baixa, instala e abre a versão nova, que espera este processo fechar. Se falhar, lança exceção e nada muda."""
    if not IS_WINDOWS:
        with tempfile.TemporaryDirectory(prefix='neoshell-') as folder:
            package = Path(folder) / 'neoshell.deb'
            download_update(asset, package, progress)
            progress(None)
            linux.install_package(package)
        subprocess.Popen(['/usr/bin/neoshell', '--updated', str(os.getpid())], start_new_session=True)
        return
    exe = Path(sys.executable).resolve()
    new, old = exe.with_name(exe.name + '.novo'), exe.with_name(exe.name + '.antigo')
    download_update(asset, new, progress)
    progress(None)
    os.replace(exe, old)        # o Windows não deixa apagar um .exe aberto, mas deixa mudar o nome
    try:
        os.replace(new, exe)
        # Sem esta variável, o PyInstaller usaria a pasta temporária deste processo, que vai sumir.
        subprocess.Popen([str(exe), '--updated', str(os.getpid())], cwd=str(exe.parent),
                         env={**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'})
    except OSError:
        os.replace(old, exe)
        raise


def wait_previous_version():
    """Aberto por install_update: espera a versão anterior fechar, para não ser confundido com uma segunda janela."""
    if '--updated' in sys.argv[:-1]:
        pid, limit = int(sys.argv[sys.argv.index('--updated') + 1]), time.time() + 20
        while psutil.pid_exists(pid) and time.time() < limit:
            time.sleep(.2)


def remove_previous_version():
    """Apaga o .exe anterior, que ainda pode levar alguns segundos para fechar."""
    if not (IS_WINDOWS and FROZEN):
        return
    exe = Path(sys.executable).resolve()
    for _ in range(20):
        try:
            return exe.with_name(exe.name + '.antigo').unlink(missing_ok=True)
        except OSError:
            time.sleep(1)


# ============================================================
# COMANDOS DO SISTEMA
# ============================================================

def run_cmd(cmd, timeout=10):
    """Executa no cmd.exe ou, no Linux, no sh. Se o programa continuar aberto depois do tempo, conta como sucesso."""
    try:
        p = subprocess.Popen(cmd, shell=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
    except OSError as e:
        return {'success': False, 'output': str(e)}
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        # Continua lendo: com a saída fechada, o programa aberto cairia ao escrever nela.
        threading.Thread(target=p.communicate, daemon=True).start()
        return {'success': True, 'output': 'Em execução'}
    text = out.decode('oem' if IS_WINDOWS else 'utf-8', errors='replace').strip()
    return {'success': p.returncode == 0, 'output': text}


def _firewall_rule():
    return f'NeoShell ({config["port"]})'


def _firewall_add_args():
    return (f'advfirewall firewall add rule name="{_firewall_rule()}" dir=in action=allow '
            f'protocol=TCP localport={config["port"]}')


def firewall_is_open():
    return run_cmd(f'netsh advfirewall firewall show rule name="{_firewall_rule()}"', 5)['success']


def ensure_firewall():
    """Cria a regra se possível. Sem administrador falha calado: o Windows pergunta ao usuário."""
    if IS_WINDOWS and not firewall_is_open():
        run_cmd('netsh ' + _firewall_add_args(), 5)


def should_ask_firewall():
    """No Linux ninguém pergunta ao usuário, como o Windows faz. Pergunta uma vez por porta."""
    return (not IS_WINDOWS and server.running and config['firewall_port'] != config['port']
            and linux.firewall_active())


def request_firewall_as_admin():
    """Pede elevação (UAC ou senha) para criar a regra. True se o usuário aceitou."""
    if not IS_WINDOWS:
        return linux.request_firewall(config['port'])
    return ctypes.windll.shell32.ShellExecuteW(None, 'runas', 'netsh', _firewall_add_args(), None, 0) > 32


def local_ips():
    """IPs IPv4 deste PC; o da rota padrão vem primeiro."""
    main = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('8.8.8.8', 80))
            main = s.getsockname()[0]
    except OSError:
        pass
    ips = []
    try:
        stats = psutil.net_if_stats()
        for name, addrs in psutil.net_if_addrs().items():
            if name in stats and not stats[name].isup:
                continue
            for a in addrs:
                if a.family == socket.AF_INET and not a.address.startswith(('127.', '169.254.')):
                    ips.append(a.address)
    except OSError:
        pass
    if main and not main.startswith('127.'):
        ips = [main] + [i for i in ips if i != main]
    return ips or ['127.0.0.1']


def set_startup(enabled):
    if not IS_WINDOWS:
        return linux.set_startup(enabled, SOURCE_DIR / 'NeoShell.py')
    import winreg
    path = r'Software\Microsoft\Windows\CurrentVersion\Run'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
        if enabled:
            cmd = f'"{sys.executable}"' if FROZEN else f'"{sys.executable}" "{SOURCE_DIR / "NeoShell.py"}"'
            winreg.SetValueEx(key, 'NeoShell', 0, winreg.REG_SZ, cmd + ' --hidden')
        else:
            try:
                winreg.DeleteValue(key, 'NeoShell')
            except FileNotFoundError:
                pass


# ============================================================
# SOM E MÍDIA
#
# As APIs COM/WinRT exigem inicialização por thread, e o servidor abre uma thread por
# requisição. Por isso cada API vive em um executor próprio, de uma thread só e permanente.
# Os imports acontecem dentro dessas threads: NÃO mover para o topo do arquivo.
# ============================================================

_audio = ThreadPoolExecutor(1, 'audio')
_media = ThreadPoolExecutor(1, 'midia')


def _endpoint():
    import comtypes
    from pycaw.pycaw import AudioUtilities
    comtypes.CoInitialize()             # o import só faz isso na primeira thread, que pode ter sido a da captura
    return AudioUtilities.GetSpeakers().EndpointVolume


def _in_thread(executor, fn, fallback):
    try:
        return executor.submit(fn).result(timeout=4)
    except Exception as e:
        return {'success': False, 'error': str(e) or type(e).__name__, **fallback}


def get_volume():
    if not IS_WINDOWS:
        return _in_thread(_audio, linux.get_volume, {'level': 0, 'muted': False})

    def work():
        v = _endpoint()
        return {'success': True, 'level': round(v.GetMasterVolumeLevelScalar() * 100), 'muted': bool(v.GetMute())}
    return _in_thread(_audio, work, {'level': 0, 'muted': False})


def set_volume(level):
    level = max(0, min(100, int(level)))
    if not IS_WINDOWS:
        return _in_thread(_audio, lambda: linux.set_volume(level, unmute=not audio_session()), {})

    def work():
        v = _endpoint()
        v.SetMasterVolumeLevelScalar(level / 100.0, None)
        if v.GetMute() and not audio_session():     # com o som no celular, o PC continua mudo
            v.SetMute(0, None)
        return {'success': True, 'level': level}
    return _in_thread(_audio, work, {})


def toggle_mute():
    if audio_session():
        return {'success': False, 'error': 'O som deste PC está no celular'}
    if not IS_WINDOWS:
        return _in_thread(_audio, linux.toggle_mute, {})

    def work():
        v = _endpoint()
        muted = not v.GetMute()
        v.SetMute(muted, None)
        return {'success': True, 'muted': muted}
    return _in_thread(_audio, work, {})


def _media_call(use_session):
    def work():
        import winrt.windows.media.control as wmc

        async def main():
            manager = await wmc.GlobalSystemMediaTransportControlsSessionManager.request_async()
            session = manager.get_current_session()
            if not session:
                return {'success': False, 'error': 'Nenhuma mídia em reprodução'}
            return await use_session(session)
        return asyncio.run(main())
    return _in_thread(_media, work, {})


def media_command(action):
    if not IS_WINDOWS:
        return _in_thread(_media, lambda: linux.media_command(action), {})

    async def use(session):
        method = {'playpause': 'try_toggle_play_pause_async', 'next': 'try_skip_next_async',
                  'prev': 'try_skip_previous_async', 'stop': 'try_stop_async'}[action]
        return {'success': bool(await getattr(session, method)())}
    return _media_call(use)


def current_track():
    if not IS_WINDOWS:
        return _in_thread(_media, linux.current_track, {})

    async def use(session):
        info = await session.try_get_media_properties_async()
        playback = session.get_playback_info()
        return {'success': True, 'title': info.title or '', 'artist': info.artist or '',
                'album': info.album_title or '',
                'is_playing': bool(playback and playback.playback_status.value == 4)}
    return _media_call(use)


# ============================================================
# MONITOR (CPU, memória, disco, temperatura)
# ============================================================

class _Nvidia:
    """Lê a placa NVIDIA pela NVML, que vem no driver do Windows e no do Linux."""

    class Memory(ctypes.Structure):         # nvmlMemory_v2_t: não conta a parte reservada pelo driver
        _fields_ = [('version', ctypes.c_uint)] + [(n, ctypes.c_ulonglong) for n in ('total', 'reserved', 'free', 'used')]

    def __init__(self):
        self.lib = ctypes.CDLL('nvml.dll' if IS_WINDOWS else 'libnvidia-ml.so.1')
        self._call('nvmlInit_v2')

    def _call(self, name, *args):
        code = getattr(self.lib, name)(*args)
        if code:
            raise OSError(f'{name}: erro {code}')

    def read(self):
        """Lista de (uso em %, VRAM usada, VRAM total, temperatura em °C ou None), com a VRAM em bytes."""
        count, found = ctypes.c_uint(), []
        self._call('nvmlDeviceGetCount_v2', ctypes.byref(count))
        for i in range(count.value):
            device, usage = ctypes.c_void_p(), (ctypes.c_uint * 2)()        # usage: GPU e memória
            memory = self.Memory(version=ctypes.sizeof(self.Memory) | 2 << 24)
            self._call('nvmlDeviceGetHandleByIndex_v2', i, ctypes.byref(device))
            self._call('nvmlDeviceGetUtilizationRates', device, usage)
            self._call('nvmlDeviceGetMemoryInfo_v2', device, ctypes.byref(memory))
            temp = ctypes.c_uint()              # nem toda placa informa; sem ela, o resto continua valendo
            failed = self.lib.nvmlDeviceGetTemperature(device, 0, ctypes.byref(temp))
            found.append((usage[0], memory.used, memory.total, None if failed else temp.value))
        return found


def com_method(obj, index, *types):
    """Método COM pela posição na tabela do objeto."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    call = ctypes.WINFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, *types)(table[index])
    return lambda *args: call(obj, *args)


def com_items(obj, index):
    """Percorre um método Enum* do DXGI, liberando cada item depois do uso."""
    for i in range(32):
        item = ctypes.c_void_p()
        if com_method(obj, index, ctypes.c_uint32, ctypes.c_void_p)(i, ctypes.byref(item)):
            return
        try:
            yield item
        finally:
            com_method(item, 2)()               # Release


def dxgi_adapters():
    """Placas de vídeo do Windows, na ordem do DXGI. Cada uma só vale até a próxima volta do laço."""
    iid = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID('770aae78-f26f-4dba-a829-253c83d1b387').bytes_le)
    factory = ctypes.c_void_p()
    if ctypes.WinDLL('dxgi').CreateDXGIFactory1(iid, ctypes.byref(factory)):
        raise OSError('DXGI indisponível')
    try:
        yield from com_items(factory, 12)       # EnumAdapters1
    finally:
        com_method(factory, 2)()


class _WindowsGpu:
    """Lê qualquer placa (AMD, Intel ou NVIDIA) no Windows 10 e 11, pelas mesmas fontes do Gerenciador de Tarefas.

    O uso e a VRAM ocupada vêm dos contadores de desempenho (PDH); a VRAM total, do DXGI. O LUID liga os dois.
    """
    ENGINES, DEDICATED, SHARED = (r'\GPU Engine(*)\Utilization Percentage', r'\GPU Adapter Memory(*)\Dedicated Usage',
                                  r'\GPU Adapter Memory(*)\Shared Usage')
    MORE_DATA, DOUBLE_NO_CAP = 0x800007D2, 0x200 | 0x8000

    class Item(ctypes.Structure):           # PDH_FMT_COUNTERVALUE_ITEM_W
        _fields_ = [('name', ctypes.c_wchar_p), ('status', ctypes.c_uint32), ('value', ctypes.c_double)]

    class Adapter(ctypes.Structure):        # DXGI_ADAPTER_DESC1
        _fields_ = [('name', ctypes.c_wchar * 128), ('ids', ctypes.c_uint32 * 4), ('dedicated', ctypes.c_size_t),
                    ('system', ctypes.c_size_t), ('shared', ctypes.c_size_t),
                    ('luid_low', ctypes.c_uint32), ('luid_high', ctypes.c_uint32), ('flags', ctypes.c_uint32)]

    def __init__(self):
        self.adapters = self._adapters()
        if not self.adapters:
            raise OSError('nenhuma placa de vídeo')
        self.pdh = ctypes.WinDLL('pdh')
        self.query, self.counters = ctypes.c_void_p(), {}
        self._call('PdhOpenQueryW', None, None, ctypes.byref(self.query))
        try:
            for path in (self.ENGINES, self.DEDICATED, self.SHARED):
                counter = ctypes.c_void_p()
                # "English": os nomes dos contadores são traduzidos no Windows em português.
                self._call('PdhAddEnglishCounterW', self.query, path, None, ctypes.byref(counter))
                self.counters[path] = counter
            self._call('PdhCollectQueryData', self.query)       # o uso é a diferença entre duas coletas
        except OSError:
            self.close()
            raise

    def close(self):
        self.pdh.PdhCloseQuery(self.query)

    def _call(self, name, *args):
        code = getattr(self.pdh, name)(*args) & 0xFFFFFFFF
        if code:
            raise OSError(f'{name}: erro {code:#x}')

    @classmethod
    def _adapters(cls):
        """{luid: (memória dedicada, memória compartilhada)}, em bytes, sem as placas simuladas por software."""
        found = {}
        for adapter in dxgi_adapters():
            desc = cls.Adapter()
            failed = com_method(adapter, 10, ctypes.c_void_p)(ctypes.byref(desc))       # GetDesc1
            if not failed and not desc.flags & 2:               # 2: DXGI_ADAPTER_FLAG_SOFTWARE
                found[f'luid_0x{desc.luid_high:08x}_0x{desc.luid_low:08x}'] = (desc.dedicated, desc.shared)
        return found

    def _values(self, path):
        """Lista de (nome da instância, valor) de um contador."""
        size, count, buffer = ctypes.c_uint32(), ctypes.c_uint32(), None
        for _ in range(4):                  # a lista pode crescer entre uma chamada e outra
            code = self.pdh.PdhGetFormattedCounterArrayW(self.counters[path], self.DOUBLE_NO_CAP, ctypes.byref(size),
                                                         ctypes.byref(count), buffer) & 0xFFFFFFFF
            if code != self.MORE_DATA:
                break
            buffer = ctypes.create_string_buffer(size.value)
        if code or not buffer:
            raise OSError(f'{path}: erro {code:#x}')
        items = ctypes.cast(buffer, ctypes.POINTER(self.Item))
        return [(items[i].name.lower(), items[i].value) for i in range(count.value) if items[i].status in (0, 1)]

    def read(self):
        """Lista de (uso em %, VRAM usada, VRAM total, temperatura em °C ou None), com a VRAM em bytes."""
        self._call('PdhCollectQueryData', self.query)
        return self.combine(self.adapters, *map(self._values, (self.ENGINES, self.DEDICATED, self.SHARED)))

    @staticmethod
    def combine(adapters, engines, dedicated, shared):
        """Junta as leituras por placa. Exemplo de instância: pid_4_luid_0x00000000_0x0000c2a1_phys_0_eng_0_engtype_3d."""
        def total(values, luid):
            return int(sum(v for name, v in values if luid in name))

        load = collections.Counter()        # soma os processos de cada motor; vale o motor mais ocupado
        for name, value in engines:
            load[name[name.find('luid_'):]] += value
        cards, integrated = [], []
        for luid, (own, borrowed) in adapters.items():
            if not any(luid in name for name, _ in dedicated):
                continue                    # placa sem contador, ou o LUID mudou porque o driver reiniciou
            usage = round(min(100, max((v for name, v in load.items() if luid in name), default=0)))
            if own >= 1 << 30:
                cards.append((usage, total(dedicated, luid), own, None))      # o Windows não informa a temperatura
            else:                           # vídeo integrado: usa a memória RAM, como "Memória da GPU" no Gerenciador
                integrated.append((usage, total(dedicated, luid) + total(shared, luid), own + borrowed, None))
        if not cards and not integrated:
            raise OSError('nenhuma placa com contador')
        return cards or integrated          # a parte da RAM não pode ganhar da VRAM de uma placa de verdade


def monitor_sensors(node):
    """(caminho, nome, valor) das temperaturas no data.json do LibreHardwareMonitor. O valor vem como '41,5 °C'."""
    found = []
    if node.get('Type') == 'Temperature':
        number = re.match(r'\d+', node.get('RawValue') or node.get('Value') or '')
        found.append((node.get('SensorId', ''), node.get('Text', ''), number and float(number[0])))
    for child in node.get('Children', ()):
        found += monitor_sensors(child)
    return found


def cpu_temperature(sensors):
    """A maior temperatura do processador, ou None. "Distance to TjMax" é folga, e "(Tctl)" vem somada de um ajuste."""
    return max((int(value) for path, name, value in sensors
                if 'cpu/' in path and value and 'Distance' not in name and '(Tctl)' not in name), default=None)


class Monitor(threading.Thread):
    """Mede em segundo plano; a janela e a API só leem o último valor."""
    INTERVAL = 1.5

    def __init__(self):
        super().__init__(daemon=True, name='monitor')
        self.history = {k: collections.deque(maxlen=60) for k in ('cpu', 'ram', 'gpu')}
        self.last = {'success': True, 'cpu': 0, 'ram': 0, 'disk': 0, 'temp': None, 'ram_used': 0, 'ram_total': 0,
                     'gpu': None, 'vram_used': None, 'vram_total': None, 'gpu_temp': None}
        self.details = {}
        self._temp_retry_at = 0
        self._nvidia = None         # False: este PC não tem a NVML
        self._windows_gpu = None
        self._gpu_retry_at = 0

    def _temperature(self):
        """No Windows, só existe com o LibreHardwareMonitor ou o OpenHardwareMonitor aberto."""
        if not IS_WINDOWS:
            return linux.temperature()
        if time.monotonic() < self._temp_retry_at:
            return None
        for read in (self._sensors_from_web, self._sensors_from_wmi):
            try:
                temp = cpu_temperature(read())
            except Exception:                   # programa fechado, servidor desligado, outra coisa na porta...
                continue
            if temp:
                return temp
        self._temp_retry_at = time.monotonic() + 60
        return None

    @staticmethod
    def _sensors_from_web():
        """LibreHardwareMonitor 0.9.5 ou mais novo, que não tem mais o WMI: Options > Remote Web Server > Run."""
        connection = http.client.HTTPConnection('127.0.0.1', 8085, timeout=1)
        try:
            connection.request('GET', '/data.json')
            return monitor_sensors(json.loads(connection.getresponse().read(8 << 20)))
        finally:
            connection.close()

    @staticmethod
    def _sensors_from_wmi():
        import pythoncom
        pythoncom.CoInitialize()
        import wmi
        found = []
        for namespace in ('LibreHardwareMonitor', 'OpenHardwareMonitor'):
            try:
                found += [(s.Identifier, s.Name, s.Value)
                          for s in wmi.WMI(namespace='root\\' + namespace).Sensor(SensorType='Temperature')]
            except Exception:
                continue
        return found

    def _gpu(self):
        """(uso em %, VRAM usada, VRAM total, temperatura) da placa com mais memória, ou quatro None."""
        found = []
        if self._nvidia is None:
            try:
                self._nvidia = _Nvidia()
            except (OSError, AttributeError):
                self._nvidia = False
        if self._nvidia:
            try:
                found = self._nvidia.read()
            except OSError:                     # acontece ao voltar da suspensão: conecta de novo na próxima leitura
                self._nvidia = None
            except AttributeError:              # driver antigo demais
                self._nvidia = False
        if not found:
            found = self._gpu_from_windows() if IS_WINDOWS else linux.amd_gpus()
        return max(found, key=lambda g: g[2], default=(None,) * 4)

    def _gpu_from_windows(self):
        """Placas sem NVML. Se a leitura falhar, conecta de novo; se nem conectar, só tenta depois de 60 s."""
        if self._windows_gpu is None:
            if time.monotonic() < self._gpu_retry_at:
                return []
            try:
                self._windows_gpu = _WindowsGpu()
            except (OSError, AttributeError):
                self._gpu_retry_at = time.monotonic() + 60
            return []                           # a primeira leitura só existe na próxima medição
        try:
            return self._windows_gpu.read()
        except OSError:                         # driver reiniciado ou volta da suspensão
            self._windows_gpu.close()
            self._windows_gpu = None
            self._gpu_retry_at = time.monotonic() + 5
            return []

    def run(self):
        drive = os.environ.get('SystemDrive', 'C:') + '\\' if IS_WINDOWS else '/'
        psutil.cpu_percent()
        while True:
            time.sleep(self.INTERVAL)
            try:
                mem, disk = psutil.virtual_memory(), psutil.disk_usage(drive)
                cpu = psutil.cpu_percent()
                gpu, vram_used, vram_total, gpu_temp = self._gpu()
                self.last = {'success': True, 'cpu': round(cpu, 1), 'ram': round(mem.percent, 1),
                             'disk': round(disk.percent, 1), 'temp': self._temperature(),
                             'ram_used': mem.total - mem.available, 'ram_total': mem.total,
                             'gpu': gpu, 'vram_used': vram_used, 'vram_total': vram_total, 'gpu_temp': gpu_temp}
                self.details = {'disk_free': disk.free, 'disk_total': disk.total, 'drive': drive[:2]}
                self.history['cpu'].append(cpu)
                self.history['ram'].append(mem.percent)
                self.history['gpu'].append(gpu or 0)
            except Exception as e:
                self.last = {**self.last, 'success': False, 'error': str(e)}


monitor = Monitor()


# ============================================================
# SERVIDOR HTTP
# ============================================================

MIME = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
        '.js': 'application/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8',
        '.png': 'image/png', '.ico': 'image/x-icon', '.woff2': 'font/woff2'}

# Ações sem parâmetro: rota -> comando.
SIMPLE_COMMANDS = {
    'lock': 'rundll32.exe user32.dll,LockWorkStation',
    'sleep': 'rundll32.exe powrprof.dll,SetSuspendState 0,1,0',
    'shutdown': 'shutdown /s /t 10',
    'reboot': 'shutdown /r /t 10',
    'minimize_all': 'powershell -NoProfile -c "(New-Object -ComObject Shell.Application).MinimizeAll()"',
    'task_manager': 'start taskmgr',
    'close_app': 'powershell -NoProfile -c "(New-Object -ComObject WScript.Shell).SendKeys(\'%{F4}\')"',
    'explorer': 'start explorer',
} if IS_WINDOWS else linux.COMMANDS


def screen_info():
    off = {'success': True, 'enabled': False, 'monitors': []}
    if not config['screen_enabled']:
        return off
    import neoshell_screen as screen
    import neoshell_video as video
    try:
        found = screen.monitors()
    except OSError:             # Linux sem GNOME
        return off
    return {'success': True, 'enabled': True, 'monitors': [{'width': m[2], 'height': m[3]} for m in found],
            'video': video.formats()}


def screen_sessions():
    """Celulares vendo a tela agora: lista de (ip, segundos)."""
    screen = sys.modules.get('neoshell_screen')
    return [(s.ip, time.time() - s.started) for s in list(screen.sessions)] if screen else []


def close_screen_sessions():
    if 'neoshell_screen' in sys.modules:
        sys.modules['neoshell_screen'].close_all()


def audio_session():
    """Celular que está com o som deste PC: (ip, segundos), ou None."""
    audio = sys.modules.get('neoshell_audio')
    return audio.current() if audio else None


def close_audio_session(wait=False):
    if 'neoshell_audio' in sys.modules:
        sys.modules['neoshell_audio'].close(wait)


def recover_audio():
    """Devolve o som do PC se o NeoShell fechou de repente enquanto ele estava no celular."""
    import neoshell_audio as audio
    audio.recover(CONFIG_FILE.parent)


# Último celular que se conectou com a chave certa: (ip, horário).
last_client = None


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def end_headers(self):
        # O app Android roda em outra origem (http://localhost), por isso o CORS aberto.
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Device-Key, Authorization')
        self.send_header('Access-Control-Max-Age', '86400')
        super().end_headers()

    def log_message(self, *args):
        pass

    def _send(self, status, body=b'', mime='application/json; charset=utf-8'):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status=200):
        self._send(status, json.dumps(data).encode('utf-8'))

    def _parse(self):
        url = urllib.parse.urlsplit(self.path)
        self.route = url.path
        self.query = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}

    def _authorized(self):
        global last_client
        ok = hmac.compare_digest(self.query.get('key', '').encode(), config['secret_key'].encode())
        if ok:
            last_client = (self.client_address[0], time.time())
        else:
            self._json({'success': False, 'error': 'Chave inválida'}, 401)
        return ok

    def _body(self):
        size = min(int(self.headers.get('Content-Length') or 0), 1_000_000)
        return json.loads(self.rfile.read(size).decode('utf-8') or '{}')

    def do_OPTIONS(self):
        self._send(200)

    def do_GET(self):
        self._parse()
        if not self.route.startswith('/api/'):
            return self._static()
        if not self._authorized():
            return
        if self.route == '/api/screen/ws':
            return self._screen()
        if self.route == '/api/screen/video':
            return self._screen_video()
        if self.route == '/api/audio/ws':
            return self._audio()
        handlers = {
            '/api/status': lambda: {'status': 'online', 'time': datetime.now().isoformat()},
            '/api/ping': lambda: {'online': True, 'ip': local_ips()[0], 'name': socket.gethostname(),
                                  'system': 'windows' if IS_WINDOWS else 'linux'},
            '/api/media/now': current_track,
            '/api/volume/get': get_volume,
            '/api/monitor': lambda: monitor.last,
            '/api/screen/info': screen_info,
            '/api/audio/info': lambda: {'success': True, 'enabled': config['audio_enabled']},
            '/api/apps': lambda: {'apps': list_apps(), 'path': str(apps_dir())},
        }
        fn = handlers.get(self.route)
        if not fn:
            return self._json({'success': False, 'error': 'Rota não encontrada'}, 404)
        self._json(fn())

    def _websocket(self, timeout):
        """Troca o HTTP por WebSocket. Devolve None, já respondido, se o pedido não for um."""
        key = self.headers.get('Sec-WebSocket-Key')
        if not key or self.headers.get('Upgrade', '').lower() != 'websocket':
            return self._json({'success': False, 'error': 'Esperado um WebSocket'}, 400)
        self.close_connection = True
        self.connection.settimeout(timeout)
        self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.wfile.write(WebSocket.handshake(key))
        return WebSocket(self.connection, self.rfile)

    def _screen(self):
        if not config['screen_enabled']:
            return self._json({'success': False, 'error': 'O controle de tela está desativado neste PC'}, 403)
        import neoshell_screen as screen
        monitor = self.query.get('monitor', '0')
        try:
            ws = self._websocket(screen.SOCKET_TIMEOUT)
            if ws:
                screen.serve(ws, self.client_address[0], socket.gethostname(),
                             int(monitor) if monitor.isdigit() else 0, self.query.get('mode', 'balanced'),
                             self.query.get('view') == '1', STATIC_DIR / 'fonts' / 'NeoShellSans.ttf',
                             self.query.get('id', ''))
        except (Closed, OSError):
            pass

    def _screen_video(self):
        if not config['screen_enabled']:
            return self._json({'success': False, 'error': 'O controle de tela está desativado neste PC'}, 403)
        import neoshell_screen as screen
        try:
            ws = self._websocket(screen.SOCKET_TIMEOUT)
            if ws:
                screen.serve_video(ws, self.query.get('id', ''), self.query.get('format', ''))
        except (Closed, OSError):
            pass

    def _audio(self):
        if not config['audio_enabled']:
            return self._json({'success': False, 'error': 'O envio do som está desativado neste PC'}, 403)
        import neoshell_audio as audio
        try:
            ws = self._websocket(audio.GRACE)
            if ws:
                audio.serve(ws, self.client_address[0], CONFIG_FILE.parent)
        except (Closed, OSError):
            pass

    def _static(self):
        name = urllib.parse.unquote(self.route).lstrip('/') or 'index.html'
        root = WEB_DIR.resolve()
        path = (root / name).resolve()
        # Sem esta checagem, "/../.neoshell/config.json" entregaria a chave de acesso sem senha.
        if not path.is_relative_to(root) or not path.is_file():
            return self._send(404, 'Não encontrado'.encode(), 'text/plain; charset=utf-8')
        self._send(200, path.read_bytes(), MIME.get(path.suffix.lower(), 'application/octet-stream'))

    def do_POST(self):
        self._parse()
        if not self._authorized():
            return
        try:
            result = self._action()
        except Exception as e:
            result = {'success': False, 'error': str(e)}
        if result is None:
            return self._json({'success': False, 'error': 'Rota não encontrada'}, 404)
        self._json(result)

    def _action(self):
        action = self.route[len('/api/'):] if self.route.startswith('/api/') else ''

        if action in SIMPLE_COMMANDS:
            result = run_cmd(SIMPLE_COMMANDS[action])
            # Os demais comandos devolvem códigos de saída que não indicam falha.
            failed = action in ('shutdown', 'reboot') and not result['success']
            return {'success': not failed, 'error': result['output'] if failed else ''}

        if not IS_WINDOWS and action in linux.SHORTCUTS:
            linux.press_shortcut(*linux.SHORTCUTS[action])
            return {'success': True}

        if action.startswith('media/') and action[6:] in ('playpause', 'next', 'prev', 'stop'):
            return media_command(action[6:])
        if action == 'volume/set':
            return set_volume(self.query.get('level', 50))
        if action == 'volume/mute':
            return toggle_mute()

        if action == 'open_browser':
            text = self.query.get('query', '').strip()
            if not text:
                return {'success': False, 'error': 'Nada para abrir'}
            if not text.startswith(('http://', 'https://')):
                text = 'https://www.google.com/search?q=' + urllib.parse.quote_plus(text)
            return {'success': webbrowser.open(text)}

        if action == 'command':
            cmd = str(self._body().get('cmd', '')).strip()
            return run_cmd(cmd) if cmd else {'success': False, 'error': 'Nenhum comando'}
        if action == 'command/batch':
            commands = [str(c) for c in self._body().get('commands', []) if str(c).strip()]
            return {'success': True, 'results': [{'cmd': c, 'success': run_cmd(c)['success']} for c in commands]}

        if action.startswith('run/'):
            name = urllib.parse.unquote(action[4:])
            # Só abre o que está na lista da pasta de aplicativos.
            if not any(a['file'] == name for a in list_apps()):
                return {'success': False, 'error': 'Aplicativo não encontrado'}
            open_path(apps_dir() / name)
            return {'success': True}
        if action == 'open_apps_folder':
            open_path(apps_dir())
            return {'success': True}
        return None


class _HTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # No Windows, SO_REUSEADDR deixaria dois programas dividirem a mesma porta sem erro.
    allow_reuse_address = not IS_WINDOWS

    def server_bind(self):
        if IS_WINDOWS:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # Pula o getfqdn() do HTTPServer, que trava vários segundos em redes sem DNS reverso.
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class Server:
    """Liga e desliga o servidor. Estados: running e error."""

    def __init__(self):
        self._http = None
        self.error = None

    @property
    def running(self):
        return self._http is not None

    def start(self):
        if self.running:
            return True
        self.error = None
        try:
            http = _HTTPServer(('0.0.0.0', int(config['port'])), Handler)
        except OSError:
            self.error = (f'A porta {config["port"]} já está em uso por outro programa. '
                          'Escolha outra em Configurações.')
            return False
        self._http = http
        threading.Thread(target=http.serve_forever, kwargs={'poll_interval': .2}, daemon=True).start()
        threading.Thread(target=ensure_firewall, daemon=True).start()
        return True

    def stop(self):
        http, self._http = self._http, None
        self.error = None
        close_screen_sessions()
        close_audio_session(wait=True)      # o som volta ao PC antes de o programa sair
        if http:
            http.shutdown()
            http.server_close()


server = Server()


def pairing_uri(ip):
    """Texto do QR Code. O app lê com a expressão NEOSHELL://IP:PORTA?key=CHAVE."""
    return f'NEOSHELL://{ip}:{config["port"]}?key={config["secret_key"]}'
