@echo off
setlocal
pushd "%~dp0"
python run.py
set "result=%errorlevel%"
popd
if not "%result%"=="0" echo Testy nie powiodly sie. Sprawdz komunikaty powyzej i README.md.
pause
exit /b %result%

