@echo off
setlocal
pushd "%~dp0"
python -B run.py watch %*
set "result=%errorlevel%"
popd
exit /b %result%
