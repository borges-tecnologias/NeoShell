# Receita do PyInstaller:  pyinstaller --noconfirm NeoShell.spec
a = Analysis(
    ['NeoShell.py'],
    datas=[('static', 'static'), ('apk/www', 'web'), ('neoshell.ico', '.')],
    # Importados só dentro de funções, nas threads de som e mídia (ver neoshell_core.py).
    hiddenimports=['neoshell_screen', 'neoshell_video', 'av.video.reformatter', 'neoshell_audio', 'av', 'winrt.windows.media.control', 'winrt.windows.media', 'winrt.windows.foundation',
                   'winrt.windows.foundation.collections', 'winrt.windows.storage.streams',
                   'pycaw.pycaw', 'comtypes.stream', 'wmi', 'win32com.client', 'pythoncom'],
    excludes=['tkinter', 'numpy', 'pythonwin', 'win32ui', 'PyQt6.QtQml', 'PyQt6.QtQuick'],
)
# O Windows 10/11 já traz o Universal CRT; embutir outra cópia só causa conflito.
a.binaries = [b for b in a.binaries if not b[0].lower().startswith(('api-ms-win-', 'ucrtbase'))]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name='NeoShell', icon='neoshell.ico',
          console=False, upx=False, version='version_info.txt')
