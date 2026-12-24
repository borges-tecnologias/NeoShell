@echo off
chcp 65001 >nul
rem Gera dist\NeoShell.exe. Precisa do Python 3.12 de 64 bits: https://www.python.org/downloads/
cd /d "%~dp0"
if not exist .venv py -3.12 -m venv .venv || goto erro
.venv\Scripts\python -m pip install -q -r requirements.txt || goto erro
.venv\Scripts\python -m PyInstaller --noconfirm --clean NeoShell.spec || goto erro
echo.
echo Pronto: dist\NeoShell.exe
pause
exit /b 0
:erro
echo.
echo A compilação falhou. Veja a mensagem acima.
pause
exit /b 1
