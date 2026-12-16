@echo off
setlocal
pushd "%~dp0"
wsl.exe --exec python3 ./anvil %*
set "ANVIL_RESULT=%ERRORLEVEL%"
popd
exit /b %ANVIL_RESULT%
