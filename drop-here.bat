@echo off
rem Drag && drop one or more music folders onto this file.
rem COPIES each folder to the Raspberry Pi dropzone share; the ingest
rem timer there (every 15 min) imports everything into the beets library
rem and empties the dropzone. Sources stay on this PC (delete by hand).
rem
rem Override the target share by setting the MUSIK_DROP environment
rem variable, e.g.:  setx MUSIK_DROP \\192.168.50.99\Musik
setlocal DisableDelayedExpansion
set "SHARE=%MUSIK_DROP%"
if "%SHARE%"=="" set "SHARE=\\192.168.50.43\Musik"
set "DROPZONE=%SHARE%\_incoming\windows"

if "%~1"=="" (
    echo Drag ^& drop one or more music folders onto this file.
    echo Target: "%DROPZONE%"
    pause
    exit /b 1
)

rem Probe the share once before copying anything.
if not exist "%DROPZONE%\" (
    echo Dropzone not reachable: "%DROPZONE%"
    echo Check that the Pi is up and that this user may write the share.
    pause
    exit /b 1
)

set /a TOTAL=0
set /a IDX=0
set /a FAILED=0
for %%X in (%*) do set /a TOTAL+=1

:loop
if "%~1"=="" goto done
set /a IDX+=1
echo.
echo ============================================================
echo  folder %IDX% of %TOTAL% : "%~nx1"
echo ============================================================
set "SRC=%~f1"
set "BASE=%~nx1"
call :copyone
if errorlevel 1 set /a FAILED+=1
shift
goto loop

:done
echo.
set /a OK=TOTAL-FAILED
echo Im Staging: %OK% von %TOTAL%. Fehler: %FAILED%.
echo Der Pi importiert vollstaendige Kopien beim naechsten Timer-Lauf.
echo Status im Blick behalten: Telegram-Bot /status oder Plexamp.
pause
if %FAILED% neq 0 exit /b 1
exit /b 0

:copyone
rem Dot directories are excluded by scan and cleanup. Never reuse a partial copy.
if "%BASE%"=="" set "BASE=musik-%RANDOM%"
if "%BASE:~0,1%"=="." set "BASE=musik-%BASE%"
rem Simultaneous cmd instances can start with the same random seed.
set /a TRIES=0
:reserve
set /a TRIES+=1
if %TRIES% gtr 20 goto failed
set "PART=%DROPZONE%\.drop-%RANDOM%-%RANDOM%"
mkdir "%PART%" 2>nul && goto copy
if exist "%PART%" goto reserve
goto failed
:copy
rem /E all subdirs, /R:2 /W:2 retries, /NFL /NDL /NJH /NJS compact;
rem robocopy exit level ^<8 means success.
robocopy "%SRC%" "%PART%" /E /R:2 /W:2 /NP /NFL /NDL /NJH /NJS
if errorlevel 8 goto failed
if not errorlevel 0 goto failed
rem REN takes a leaf name, cannot merge folders or cross volumes.
set "NAME=%BASE%"
set /a N=1
:uniqueloop
if not exist "%DROPZONE%\%NAME%" goto publish
set /a N+=1
set "NAME=%BASE%-%N%"
goto uniqueloop

:publish
ren "%PART%" "%NAME%" || goto failed
echo  OK - "%NAME%" liegt im Staging.
exit /b 0

:failed
echo  FEHLER - "%SRC%" nicht freigegeben. Quelle behalten und erneut versuchen.
exit /b 1
