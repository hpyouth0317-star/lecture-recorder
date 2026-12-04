@echo off
cd /d "%~dp0"
echo [1/3] Finding Python...
call :find
if not defined PY (
  echo Python not found. Installing Python 3.12 with winget...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  call :find
)
if not defined PY (
  echo.
  echo ERROR: Python could not be found or installed.
  echo Install Python 3.12 from https://www.python.org/downloads/ and run setup.bat again.
  pause
  exit /b 1
)
echo Using: %PY%
> python_path.txt echo %PY%
echo [2/3] Installing packages...
"%PY%" -m pip install --upgrade pip
"%PY%" -m pip install --upgrade pyaudiowpatch faster-whisper imageio-ffmpeg av
if errorlevel 1 (
  echo.
  echo ERROR: package install failed. Check the internet connection and run setup.bat again.
  pause
  exit /b 1
)
where nvidia-smi >nul 2>nul
if not errorlevel 1 (
  echo [3/3] NVIDIA GPU found. Installing GPU libraries...
  "%PY%" -m pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
) else (
  echo [3/3] No NVIDIA GPU. Transcription will use CPU.
)
echo.
echo Done. Double-click LMS recorder .bat file to start.
pause
exit /b 0

:find
set "PY="
for /f "delims=" %%i in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
if not defined PY for /f "delims=" %%i in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
for %%v in (313 312 311 310) do if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe"
exit /b 0
