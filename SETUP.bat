@echo off
cd /d "%~dp0"
echo ========================================
echo  MP3 Audio Rename - first time setup
echo ========================================
echo.
echo This setup runs only once.
echo It creates a local Python environment and
echo downloads the speech model - small -.
echo Internet connection is required.
echo.

where python >nul 2>nul
if not errorlevel 1 goto have_python
where py >nul 2>nul
if not errorlevel 1 goto have_pylauncher
echo [ERROR] Python was not found on this PC.
echo Please install Python 3 from https://www.python.org/
echo - check "Add python.exe to PATH" during install -
echo and then run this SETUP.bat again.
goto failed

:have_python
set PYCMD=python
goto make_venv

:have_pylauncher
set PYCMD=py -3
goto make_venv

:make_venv
if exist "venv\Scripts\python.exe" goto venv_ok
echo Creating Python environment...
%PYCMD% -m venv venv
if errorlevel 1 goto failed
:venv_ok

echo Installing faster-whisper...
"venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed
"venv\Scripts\python.exe" -m pip install faster-whisper==1.2.1 av==13.1.0 ctranslate2==4.9.2
if errorlevel 1 goto failed

echo Downloading the speech model - small -...
set HF_HOME=%~dp0models
"venv\Scripts\python.exe" -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"
if errorlevel 1 goto failed

echo.
echo ========================================
echo  Setup complete.
echo  Start the application (EXE file in this
echo  folder) to use the tool.
echo ========================================
goto done

:failed
echo.
echo Setup failed. Check the messages above and
echo your internet connection, then try again.

:done
echo.
pause
