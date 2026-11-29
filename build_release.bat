@echo off
setlocal
cd /d "%~dp0"

rem ============================================================
rem  Apiapia release packer (ASCII-only, JP Windows safe)
rem  Usage: double-click or run: build_release.bat
rem  Output: release\apiapia.zip + release\deploy.sh
rem  Includes real .env from project root.
rem ============================================================

set "OUT_DIR=%CD%\release"
set "ZIP_NAME=apiapia.zip"
set "STAGE_DIR=%TEMP%\apiapia_deploy_stage"

echo ==================================================
echo   Building Apiapia release for server deployment
echo ==================================================

echo [1/5] Checking version consistency and required files...
call :read_version
if errorlevel 1 goto err_version

call :chk README.md
call :chk frontend\package.json
call :chk frontend\public\version.json
if defined DRIFT goto err_drift
echo        core release sources agree on %APPVER%

if not exist docker-compose.yml (
  echo [ERROR] docker-compose.yml not found. Run in project root.
  goto err_exit
)
if not exist backend\Dockerfile (
  echo [ERROR] backend\Dockerfile not found.
  goto err_exit
)
if not exist frontend\Dockerfile (
  echo [ERROR] frontend\Dockerfile not found.
  goto err_exit
)
if not exist deploy.sh (
  echo [ERROR] deploy.sh not found.
  goto err_exit
)

if exist "%OUT_DIR%" rd /s /q "%OUT_DIR%"
if exist "%STAGE_DIR%" rd /s /q "%STAGE_DIR%"
mkdir "%OUT_DIR%"

echo [2/5] Collecting files (skip node_modules, venv, dist, cache, local data)...
robocopy "%CD%" "%STAGE_DIR%" /E /NFL /NDL /NJH /NJS /NP ^
  /XD node_modules .venv venv env ENV .git .idea .vscode .claude .codex __pycache__ .pytest_cache .ruff_cache "%OUT_DIR%" "%CD%\dist" "%CD%\frontend\.next" "%CD%\frontend\out" "%CD%\frontend\build" "%CD%\frontend\dist" "%CD%\data" "%CD%\backend\data" ^
  /XF apiapia.zip apiapia-release.zip admin.zip release.zip *.pyc *.pyo *.pyd *.log *.sqlite *.sqlite3 *.db *.db-shm *.db-wal build_release.bat deploy.sh
if errorlevel 8 (
  echo [ERROR] Failed to collect files.
  goto err_cleanup
)

del /f /q "%STAGE_DIR%\backend\.env" 2>nul
del /f /q "%STAGE_DIR%\frontend\.env" 2>nul
del /f /q "%STAGE_DIR%\frontend\.env.local" 2>nul
del /f /q "%STAGE_DIR%\frontend\.env.development.local" 2>nul
del /f /q "%STAGE_DIR%\frontend\.env.production.local" 2>nul

if not exist "%STAGE_DIR%\.env" (
  echo [WARN] .env not found in project root; archive will rely on .env.example or server .env.
)

echo [3/5] Creating release\%ZIP_NAME% ...
python -c "import os, sys, zipfile; stage, out = sys.argv[1], sys.argv[2]; zf = zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED); [zf.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), stage).replace(os.sep, '/')) for r, _, files in os.walk(stage) for f in files]; zf.close(); zf_check = zipfile.ZipFile(out, 'r'); bad = zf_check.testzip(); zf_check.close(); sys.exit(1 if bad else 0)" "%STAGE_DIR%" "%OUT_DIR%\%ZIP_NAME%"
if errorlevel 1 (
  echo [ERROR] Failed to create zip.
  goto err_cleanup
)

echo [4/5] Copying deploy.sh ...
copy /y "%CD%\deploy.sh" "%OUT_DIR%\deploy.sh" >nul
if errorlevel 1 (
  echo [ERROR] Failed to copy deploy.sh.
  goto err_cleanup
)

echo [5/5] Cleaning up...
rd /s /q "%STAGE_DIR%"

echo.
echo [SUCCESS] Release created in: %OUT_DIR%
echo   - %ZIP_NAME%
echo   - deploy.sh
echo.
echo On the server: upload both files to the deployment folder, then run: bash deploy.sh
goto end

:read_version
set "APPVER="
if not exist VERSION (
  echo [ERROR] VERSION file not found at the repo root.
  exit /b 1
)
set /p APPVER=<VERSION
if not defined APPVER (
  echo [ERROR] VERSION file is empty.
  exit /b 1
)
if /i "%APPVER:~0,1%"=="v" set "APPVER=%APPVER:~1%"
if not defined APPVER (
  echo [ERROR] VERSION file holds no version number.
  exit /b 1
)
echo        VERSION says : v%APPVER%
exit /b 0

:chk
findstr /c:"%APPVER%" "%~1" >nul 2>&1
if errorlevel 1 set "DRIFT=%DRIFT% %~1"
exit /b 0

:err_version
echo.
pause
exit /b 1

:err_drift
echo.
echo [ERROR] Version drift. VERSION says v%APPVER%, but these files do not
echo         mention it:
for %%F in (%DRIFT%) do echo             %%F
echo.
echo   README.md                     badge + changelog heading
echo   frontend\package.json         version
echo   frontend\public\version.json  version + buildTime + changelog
echo.
echo Bump VERSION first, then update the release files listed above.
echo Packaging aborted so a mismatched build cannot ship.
pause
exit /b 1

:err_cleanup
if exist "%STAGE_DIR%" rd /s /q "%STAGE_DIR%"
:err_exit
pause
exit /b 1

:end
echo.
endlocal
