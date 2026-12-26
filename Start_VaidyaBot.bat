@echo off
rem VaidyaBot: dubbelklik om te starten.
rem Sluit het app-venster om te stoppen; de server stopt dan vanzelf mee.
setlocal
cd /d "%~dp0"
set PORT=8765
set URL=http://localhost:%PORT%

rem release gebruikt ingebedde python\, ontwikkelmap gebruikt .venv
set PY=%~dp0python\python.exe
if not exist "%PY%" set PY=%~dp0.venv\Scripts\python.exe

rem geinstalleerde versie: eigen gegevens staan los van het programma, zodat een update ze nooit overschrijft
if exist "%~dp0python\python.exe" if not defined VAIDYABOT_USER_DATA set "VAIDYABOT_USER_DATA=%USERPROFILE%\VaidyaBot data"

rem draait de server al? dan alleen het venster openen
curl -s -o NUL --max-time 1 %URL% >NUL 2>&1 && goto :open

echo VaidyaBot is starting, one moment please...
start "Brhattrayi-server" /min "%PY%" -m chainlit run app\chainlit_app.py --port %PORT% -h

rem startscherm met laadbalk; lukt dat niet, dan gewoon hier wachten
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0assets\splash.ps1" -Url %URL%
if %ERRORLEVEL%==0 goto :open
if %ERRORLEVEL%==2 goto :end

:wait
timeout /t 1 /nobreak >NUL
curl -s -o NUL --max-time 1 %URL% >NUL 2>&1 || goto :wait

:open
set EDGE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe
if not exist "%EDGE%" set EDGE=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe
if exist "%EDGE%" (
  rem eigen user-data-dir dwingt een apart Edge-proces af, zodat /wait echt wacht
  start "" /wait "%EDGE%" --app=%URL% --user-data-dir="%LOCALAPPDATA%\BrhattrayiApp"
  rem app-venster gesloten: stop de server (alleen het proces op onze poort)
  powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort %PORT% -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }" >NUL 2>&1
) else (
  start "" %URL%
  echo Close this window to stop VaidyaBot.
  pause >NUL
)

:end
endlocal
