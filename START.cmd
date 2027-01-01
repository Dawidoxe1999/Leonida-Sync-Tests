@echo off
setlocal
pushd "%~dp0"
python run.py
set "result=%errorlevel%"
popd
if not "%result%"=="0" echo Tests failed. Check the output above and see README.md.
echo Press any key to close this window.
pause >nul
exit /b %result%

