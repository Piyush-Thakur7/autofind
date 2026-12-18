@echo off
setlocal
set "AF_ENTRY=%~dp0autofind.py"
where py.exe >nul 2>nul
if errorlevel 1 goto python
set "AF_PY=py -3"
goto demo
:python
set "AF_PY=python"
:demo
%AF_PY% -I -B "%AF_ENTRY%" demo
if errorlevel 1 goto error
echo.
echo Preview of per-user changes
%AF_PY% -I -B "%AF_ENTRY%" install --dry-run
if errorlevel 1 goto error
echo.
choice /C YN /N /M "Install these files and refresh your local skill index and hardware profile? [Y/N] "
if errorlevel 2 goto end
if not errorlevel 1 goto end
%AF_PY% -I -B "%AF_ENTRY%" install
if errorlevel 1 goto error
%AF_PY% -I -B "%AF_ENTRY%" doctor
if errorlevel 1 goto error
echo Reopen your agent to discover the installed skill.
goto end
:error
echo Check the error above. Python 3.10 or newer is required.
pause
exit /b 1
:end
pause
endlocal
