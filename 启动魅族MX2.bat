@echo off
setlocal
set "BASE_DIR=%~dp0"
if "%BASE_DIR:~-1%"=="\" set "BASE_DIR=%BASE_DIR:~0,-1%"

set "ANDROID_HOME=%BASE_DIR%\sdk_mini"
set "ANDROID_SDK_ROOT=%BASE_DIR%\sdk_mini"
set "ANDROID_AVD_HOME=%BASE_DIR%\avd_home"
set "QT_AUTO_SCREEN_SCALE_FACTOR=0"

set "AVD_NAME=Meizu_MX2_Flyme2_x86"
set "AVD_DIR=%ANDROID_AVD_HOME%\%AVD_NAME%.avd"

if not exist "%AVD_DIR%\config.ini" (
    if exist "%BASE_DIR%\configs\config.ini.template" (
        if not exist "%AVD_DIR%" mkdir "%AVD_DIR%"
        copy /y "%BASE_DIR%\configs\config.ini.template" "%AVD_DIR%\config.ini" >nul
    )
)

> "%ANDROID_AVD_HOME%\%AVD_NAME%.ini" (
    echo avd.ini.encoding=UTF-8
    echo path=%AVD_DIR%
    echo target=android-16
)

if exist "%AVD_DIR%\*.lock" (
    for /d %%D in ("%AVD_DIR%\*.lock") do rmdir /s /q "%%D" 2>nul
    del /f /q "%AVD_DIR%\*.lock" 2>nul
)

echo Starting Meizu MX2 Flyme OS 2.5.2 (A12328) x86 (4-core GVM/AEHD)...
echo ADB device serial: emulator-5556
start "" "%BASE_DIR%\emulator_v30\emulator\emulator.exe" -avd %AVD_NAME% -cores 4 -memory 1536 -gpu angle_indirect -no-snapshot -scale 0.65 -port 5556 %*
endlocal
