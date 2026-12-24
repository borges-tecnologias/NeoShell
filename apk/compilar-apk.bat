@echo off
chcp 65001 >nul
rem Gera NeoShell-debug.apk. Precisa do Node.js 22 ou mais novo e do Android Studio (para o SDK).
rem O Java 21 é obrigatório: o Gradle deste projeto não aceita o Java 25 do Android Studio.
cd /d "%~dp0"
set "LOG=%~dp0compilar-apk.log"
echo Compilando o APK. A primeira vez pode levar uns 15 minutos.
echo O andamento fica em compilar-apk.log. Deixe esta janela aberta.
call :compilar > "%LOG%" 2>&1
if errorlevel 1 goto erro
echo FIM: OK>> "%LOG%"
echo.
echo Pronto: apk\NeoShell-debug.apk
pause
exit /b 0

:erro
echo FIM: ERRO>> "%LOG%"
type "%LOG%"
echo.
echo A compilação falhou. Veja a mensagem acima.
pause
exit /b 1

:compilar
if not defined ANDROID_HOME set "ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk"
if exist "%ProgramFiles%\nodejs\node.exe" set "PATH=%ProgramFiles%\nodejs;%PATH%"
echo ANDROID_HOME=%ANDROID_HOME%
if not exist "%ANDROID_HOME%\licenses" goto semsdk
call :java21
if not exist "%JAVA_HOME%\bin\java.exe" goto semjava
echo JAVA_HOME=%JAVA_HOME%
type "%JAVA_HOME%\release"
call node --version
if errorlevel 1 exit /b 1
call npm install --no-audit --no-fund
if errorlevel 1 exit /b 1
call npm run preparar
if errorlevel 1 exit /b 1
cd /d "%~dp0android"
call gradlew.bat assembleDebug --console=plain
if errorlevel 1 exit /b 1
cd /d "%~dp0"
copy /y "android\app\build\outputs\apk\debug\app-debug.apk" "NeoShell-debug.apk"
if errorlevel 1 exit /b 1
exit /b 0

:semsdk
echo ERRO: SDK do Android incompleto. Abra o Android Studio uma vez e conclua a instalacao.
exit /b 1

:semjava
echo ERRO: nao foi possivel obter o Java 21. Confira a internet e rode de novo.
exit /b 1

:java21
rem Usa um Java 21 já instalado; se não houver, baixa o Eclipse Temurin para apk\.jdk21 (não altera o Windows).
set "JAVA_HOME="
call :procurar
if defined JAVA_HOME exit /b 0
echo Baixando o Java 21...
if not exist "%~dp0.jdk21" mkdir "%~dp0.jdk21"
"%SystemRoot%\System32\curl.exe" -fsSL --retry 3 -o "%~dp0.jdk21\jdk.zip" "https://api.adoptium.net/v3/binary/latest/21/ga/windows/x64/jdk/hotspot/normal/eclipse"
if errorlevel 1 exit /b 1
"%SystemRoot%\System32\tar.exe" -xf "%~dp0.jdk21\jdk.zip" -C "%~dp0.jdk21"
if errorlevel 1 exit /b 1
call :procurar
exit /b 0

:procurar
for %%B in ("%ProgramFiles%\Eclipse Adoptium" "%ProgramFiles%\Microsoft" "%ProgramFiles%\Java" "%~dp0.jdk21") do for /f "delims=" %%D in ('dir /b /ad "%%~B\jdk-21*" 2^>nul') do if exist "%%~B\%%D\bin\java.exe" set "JAVA_HOME=%%~B\%%D"
exit /b 0
