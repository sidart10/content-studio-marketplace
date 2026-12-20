:; [ "$#" -gt 0 ] || exit 0
:; case "$0" in */*|*\\*) SCRIPT_DIR="${0%[/\\]*}" ;; *) SCRIPT_DIR=. ;; esac
:; shell=${BASH:-}; if [ -z "$shell" ]; then for candidate in bash zsh sh /bin/sh; do if command -v "$candidate" >/dev/null 2>&1; then shell=$candidate; break; fi; done; fi
:; [ -n "$shell" ] || exit 0; hook="$SCRIPT_DIR/$1"; shift; exec "$shell" "$hook" "$@"
@echo off
setlocal DisableDelayedExpansion
if "%~1"=="" exit /b 0
set "HOOK_BASH="
for %%G in ("C:\Program Files\Git\bin\bash.exe" "C:\Program Files (x86)\Git\bin\bash.exe") do if not defined HOOK_BASH if exist "%%~G" set "HOOK_BASH=%%~G"
if not defined HOOK_BASH if defined LOCALAPPDATA if exist "%LOCALAPPDATA%\Programs\Git\bin\bash.exe" set "HOOK_BASH=%LOCALAPPDATA%\Programs\Git\bin\bash.exe"

rem Search PATH only. Ignore the WSL launchers and non-executable matches.
if not defined HOOK_BASH if defined SystemRoot (
    for /f "delims=" %%F in ('"%SystemRoot%\System32\where.exe" $PATH:bash 2^>nul') do (
        if not defined HOOK_BASH if /i "%%~nxF"=="bash.exe" if /i not "%%~dpF"=="%SystemRoot%\System32\" if /i not "%%~dpF"=="%SystemRoot%\Sysnative\" if /i not "%%~dpF"=="%LOCALAPPDATA%\Microsoft\WindowsApps\" set "HOOK_BASH=%%F"
    )
)
if not defined HOOK_BASH exit /b 0
"%HOOK_BASH%" "%~dp0%~1" %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%
