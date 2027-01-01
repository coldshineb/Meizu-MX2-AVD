@echo off
setlocal
set "BASE_DIR=%~dp0"
if "%BASE_DIR:~-1%"=="\" set "BASE_DIR=%BASE_DIR:~0,-1%"

set "ANDROID_HOME=%BASE_DIR%\sdk_mini"
set "ANDROID_SDK_ROOT=%BASE_DIR%\sdk_mini"
set "ANDROID_AVD_HOME=%BASE_DIR%\avd_home"
set "QT_AUTO_SCREEN_SCALE_FACTOR=0"

set "AVD_NAME=Meizu_MX2_Flyme3_x86"
set "AVD_DIR=%ANDROID_AVD_HOME%\%AVD_NAME%.avd"

> "%ANDROID_AVD_HOME%\%AVD_NAME%.ini" (
    echo avd.ini.encoding=UTF-8
    echo path=%AVD_DIR%
    echo target=android-19
)

if exist "%AVD_DIR%\*.lock" (
    for /d %%D in ("%AVD_DIR%\*.lock") do rmdir /s /q "%%D" 2>nul
    del /f /q "%AVD_DIR%\*.lock" 2>nul
)

echo Starting Meizu MX2 Flyme OS 3.8.5A x86 (4-core GVM/AEHD)...
echo ADB device serial: emulator-5558
start "" "%BASE_DIR%\emulator_v30\emulator\emulator.exe" -avd %AVD_NAME% -cores 4 -memory 1536 -gpu angle_indirect -no-snapshot -scale 0.65 -port 5558 %*
endlocal
