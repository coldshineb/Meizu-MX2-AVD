import argparse
import gzip
import os
import re
import shutil
import struct
import subprocess
import time
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
WORK_DIR = BASE_DIR / "work"
FLYME_SYS = WORK_DIR / "flyme_ext" / "system"
FLYME_DEODEX = WORK_DIR / "flyme_deodex"
X86_IMG_DIR = WORK_DIR / "sysimg16_x86_r07" / "x86"
X86_FS = WORK_DIR / "sysimg16_x86_r07_fs"
STAGE_SYS = WORK_DIR / "staged_system_x86"
PATCHED_SMALI = WORK_DIR / "flyme_x86_smali_fw"
PATCHED_FW = WORK_DIR / "flyme_x86_fw"

SDK_ROOT = BASE_DIR / "sdk_mini"
SYSIMG_OUT = SDK_ROOT / "system-images" / "android-16" / "default" / "x86"
AVD_HOME = BASE_DIR / "avd_home"
AVD_NAME = "Meizu_MX2_Flyme2_x86"
AVD_DIR = AVD_HOME / f"{AVD_NAME}.avd"

SMALI_JAR = WORK_DIR / "tools_dex" / "smali.jar"


def _find_sdk_tool(rel_candidates: list[str], exe_name: str) -> Path:
    sdk_roots = [
        os.environ.get("ANDROID_SDK_ROOT"),
        os.environ.get("ANDROID_HOME"),
        str(Path.home() / "AppData" / "Local" / "Android" / "Sdk"),
    ]
    for root in sdk_roots:
        if not root:
            continue
        rpath = Path(root)
        for rel in rel_candidates:
            hits = sorted(rpath.glob(rel), reverse=True)
            if hits:
                return hits[0]
    found = shutil.which(exe_name)
    return Path(found) if found else Path(exe_name)


MKE2FS = _find_sdk_tool(["platform-tools/mke2fs.exe", "platform-tools/mke2fs"], "mke2fs")
MKSDCARD = _find_sdk_tool(["emulator/mksdcard.exe", "emulator/mksdcard"], "mksdcard")

# Exact 137 Flyme-only native methods from Flyme 2.5.2 vs x86-16_r07 audit.
# The 6 methods with changed signatures are wrapped manually below.
WRAPPED_METHODS = {
    ("Landroid/media/MediaPlayer;", "_setDataSource(Ljava/lang/String;[Ljava/lang/String;[Ljava/lang/String;Z)V"),
    ("Landroid/webkit/BrowserFrame;", "nativeAddJavascriptInterface(ILjava/lang/Object;Ljava/lang/String;)V"),
    ("Landroid/webkit/WebViewCore;", "nativeClearTextSelection(II)V"),
    ("Landroid/webkit/WebViewCore;", "nativeScrollFocusedTextInput(IFI)V"),
    ("Landroid/webkit/WebViewCore;", "nativeSelectText(IIIIZ)Z"),
    ("Landroid/webkit/WebViewCore;", "nativeSelectWordAt(IIIZ)Z"),
}

STUB_METHODS = [
    ("Landroid/graphics/Bitmap;", "checkDeviceLegality([I[I)[J"),
    ("Landroid/graphics/Bitmap;", "nativeCreateShare(IIIII)Landroid/graphics/Bitmap;"),
    ("Landroid/graphics/Bitmap;", "nativeMmap(Ljava/io/FileDescriptor;II)I"),
    ("Landroid/graphics/Bitmap;", "nativeMunmap(II)V"),
    ("Landroid/hardware/Camera;", "_setEighthImageFD(Ljava/io/FileDescriptor;)V"),
    ("Landroid/hardware/Camera;", "_setFifthImageFD(Ljava/io/FileDescriptor;)V"),
    ("Landroid/hardware/Camera;", "_setFirstImageFD(Ljava/io/FileDescriptor;)V"),
    ("Landroid/hardware/Camera;", "_setFourthImageFD(Ljava/io/FileDescriptor;)V"),
    ("Landroid/hardware/Camera;", "_setOutputFile(Ljava/io/FileDescriptor;)V"),
    ("Landroid/hardware/Camera;", "_setSecondImageFD(Ljava/io/FileDescriptor;)V"),
    ("Landroid/hardware/Camera;", "_setSeventhImageFD(Ljava/io/FileDescriptor;)V"),
    ("Landroid/hardware/Camera;", "_setSixthImageFD(Ljava/io/FileDescriptor;)V"),
    ("Landroid/hardware/Camera;", "_setThirdImageFD(Ljava/io/FileDescriptor;)V"),
    ("Landroid/hardware/Camera;", "closeSmileDetection()V"),
    ("Landroid/hardware/Camera;", "getCameraEV()I"),
    ("Landroid/hardware/Camera;", "getFaceArea(I)I"),
    ("Landroid/hardware/Camera;", "getFaceNumber()I"),
    ("Landroid/hardware/Camera;", "getFacePos(I)I"),
    ("Landroid/hardware/Camera;", "getFaceSmileLevel()I"),
    ("Landroid/hardware/Camera;", "getIspVersion()I"),
    ("Landroid/hardware/Camera;", "getPanoramaMode()I"),
    ("Landroid/hardware/Camera;", "getPanoramaPictureNumber()I"),
    ("Landroid/hardware/Camera;", "isOpenFlashCapture()I"),
    ("Landroid/hardware/Camera;", "native_getCameraUpdateIspStatus()I"),
    ("Landroid/hardware/Camera;", "openSmileDetection()V"),
    ("Landroid/hardware/Camera;", "playSound(I)V"),
    ("Landroid/hardware/Camera;", "refreshIsp()I"),
    ("Landroid/hardware/Camera;", "setAutoFocusPos(I)V"),
    ("Landroid/hardware/Camera;", "setCameraMode(I)V"),
    ("Landroid/hardware/Camera;", "setCameraStatusCallBack(I)V"),
    ("Landroid/hardware/Camera;", "setCaptureMode(I)V"),
    ("Landroid/hardware/Camera;", "setExposurePos(II)V"),
    ("Landroid/hardware/Camera;", "setFaceDetectionAngle(I)V"),
    ("Landroid/hardware/Camera;", "setFocusMode(I)V"),
    ("Landroid/hardware/Camera;", "stopPanoramaCapture()V"),
    ("Landroid/media/AudioSystem;", "closeEqualizer()I"),
    ("Landroid/media/AudioSystem;", "openEqualizer()I"),
    ("Landroid/media/AudioSystem;", "setEqualizerBand([I)V"),
    ("Landroid/media/AudioSystem;", "setEqualizerMode(I)V"),
    ("Landroid/media/MediaPlayer;", "switchSpdifStatus(Z)V"),
    ("Landroid/media/MediaPlayer;", "terminatePlay()V"),
    ("Landroid/media/MediaPlayer;", "ulpBypass(Z)V"),
    ("Landroid/media/MediaRecorder;", "getDuration()I"),
    ("Landroid/media/MediaRecorder;", "native_cameraIsUpdateFirmware()I"),
    ("Landroid/media/MediaRecorder;", "native_getCameraUpdateIspStatus()I"),
    ("Landroid/media/MediaRecorder;", "native_write_camera_firmware_app()I"),
    ("Landroid/media/MediaRecorder;", "native_write_camera_firmware_demo()I"),
    ("Landroid/media/MediaRecorder;", "pause()V"),
    ("Landroid/media/MediaRecorder;", "resume()V"),
    ("Landroid/media/MediaScanner;", "extractAlbumArtMZ(Ljava/lang/String;)[B"),
    ("Landroid/media/MediaScanner;", "extractLyric(Ljava/lang/String;)[B"),
    ("Landroid/media/MediaScanner;", "setId3Info(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V"),
    ("Landroid/media/audiofx/Visualizer;", "native_getFEnergy([S)I"),
    ("Landroid/media/dlna/DlnaClient;", "native_init()V"),
    ("Landroid/media/dlna/DlnaClient;", "upnpCallAction(Ljava/lang/String;Ljava/lang/String;[Ljava/lang/String;I)I"),
    ("Landroid/media/dlna/DlnaClient;", "upnpInit(Ljava/lang/Object;)V"),
    ("Landroid/media/dlna/DlnaClient;", "upnpSetService(Ljava/lang/String;Ljava/lang/String;)V"),
    ("Landroid/media/dlna/DlnaClient;", "upnpUninit()V"),
    ("Landroid/net/pppoe/PppoeNative;", "startPppoe()Z"),
    ("Landroid/net/pppoe/PppoeNative;", "stopPppoe()Z"),
    ("Landroid/net/pppoe/PppoeNative;", "waitForPpoeEvent()I"),
    ("Landroid/net/wifi/WifiNative;", "copyConfigFileCommand()Z"),
    ("Landroid/net/wifi/WifiNative;", "restoreConfigFileCommand()Z"),
    ("Landroid/os/IrCalibration;", "native_read_calib_value()I"),
    ("Landroid/os/IrCalibration;", "native_read_threshold()I"),
    ("Landroid/os/IrCalibration;", "native_start_calibration()I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_adjust_gravity_sensor([I)I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_calibrate_gp2ap()I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_calibrate_gravity_sensor()I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_enable_touch_adjust()I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_read_auto_cabc()I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_read_cfgparam(I[I)I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_read_cpu_value()I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_read_gp2ap()I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_read_gravity_value([I)I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_reset_calibration()I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_save_cpu_value(I)I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_set_auto_cabc(I)I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_set_key_wakeup_type(I)I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_switch_usb_fast_charger(I)I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_write_cfgparam(I[I)I"),
    ("Landroid/os/MeizuDeviceContorl;", "native_write_gp2ap(I)I"),
    ("Landroid/server/BluetoothService;", "enterTestModeNative()Z"),
    ("Landroid/server/BluetoothService;", "enterWifiTestModeNative()Z"),
    ("Landroid/server/BluetoothService;", "exitWifiTestModeNative()Z"),
    ("Landroid/view/Surface;", "setTargetSurface(I)V"),
    ("Landroid/webkit/HTML5Audio;", "nativeOnPaused(I)V"),
    ("Landroid/webkit/HTML5VideoViewProxy;", "nativeGetLayerRect(ILandroid/graphics/Rect;Landroid/graphics/Rect;)V"),
    ("Landroid/webkit/HTML5VideoViewProxy;", "nativeIsLayerValid(II)Z"),
    ("Landroid/webkit/HTML5VideoViewProxy;", "nativeOnEnterFullscreen(I)V"),
    ("Landroid/webkit/HTML5VideoViewProxy;", "nativeOnPlayed(I)V"),
    ("Landroid/webkit/HTML5VideoViewProxy;", "nativeSetIsMz(Z)V"),
    ("Landroid/webkit/HTML5VideoViewProxy;", "nativeSetLayerIsFullScreen(IIZ)Z"),
    ("Landroid/webkit/WebViewClassic;", "nativeIsHandleLeft(II)Z"),
    ("Landroid/webkit/WebViewClassic;", "nativeIsPointVisible(IIII)Z"),
    ("Landroid/webkit/WebViewClassic;", "nativeSetFrame(I)V"),
    ("Landroid/webkit/WebViewCore;", "nativeBlockBounds(III)Ljava/util/ArrayList;"),
    ("Landroid/webkit/WebViewCore;", "nativeCaretSelectText(III)V"),
    ("Landroid/webkit/WebViewCore;", "nativeContentOffsetXLarge(I)Z"),
    ("Landroid/webkit/WebViewCore;", "nativeDeleteCurrentSelection(II)V"),
    ("Landroid/webkit/WebViewCore;", "nativeGetCurrentSelectionText(I)Ljava/lang/String;"),
    ("Landroid/webkit/WebViewCore;", "nativeGetMagnifyHrefsScale(I)F"),
    ("Landroid/webkit/WebViewCore;", "nativeGetTextAllText(I)Ljava/lang/String;"),
    ("Landroid/webkit/WebViewCore;", "nativeImageBounds(III)Landroid/graphics/Rect;"),
    ("Landroid/webkit/WebViewCore;", "nativeInstallPlugin(III)V"),
    ("Landroid/webkit/WebViewCore;", "nativeMouseClickForMagnifyHrefs(III)Z"),
    ("Landroid/webkit/WebViewCore;", "nativeSetComposingOffset(III)V"),
    ("Landroid/webkit/WebViewCore;", "nativeTargetNodeNeedMagnify(ILandroid/graphics/Picture;F)Landroid/graphics/Rect;"),
    ("Landroid/webkit/WebViewCore;", "nativeTextBounds(III)Ljava/util/ArrayList;"),
    ("Landroid/webkit/WebViewCore;", "nativeTouchVideoToPlay(III)V"),
    ("Lcom/android/server/AlarmManagerService;", "setRTCInternal(IJ)V"),
    ("Lcom/android/server/LedLightsService;", "finalize_native(I)V"),
    ("Lcom/android/server/LedLightsService;", "init_native()I"),
    ("Lcom/android/server/LedLightsService;", "setBrightness_native(II)V"),
    ("Lcom/android/server/LedLightsService;", "setLightSlope_native(II)V"),
    ("Lcom/android/server/LedLightsService;", "setLight_native(III)V"),
    ("Lcom/android/server/LightsService;", "getAdjustBrightness()I"),
    ("Lcom/android/server/LightsService;", "setLightButtonScrollType_native(II)V"),
    ("Lcom/android/server/LightsService;", "setLightButtonSlope_native(II)V"),
    ("Lcom/android/server/LightsService;", "setLightButtonState_native(II)V"),
    ("Lcom/android/server/LightsService;", "setLightButton_native(III)V"),
    ("Lcom/android/server/PowerManagerService;", "checkLockStateNative()I"),
    ("Lcom/android/server/PowerManagerService;", "nativeDoCheckState(I)I"),
    ("Lcom/android/server/PowerManagerService;", "nativeDoCommand(I[B)I"),
    ("Lcom/android/server/PowerManagerService;", "nativeDoGetInitNo(I[B)I"),
    ("Lcom/android/server/PowerManagerService;", "nativeIsBootCompleted(Z)V"),
    ("Lcom/android/server/PowerManagerService;", "nativeIsDimState(Z)V"),
    ("Lcom/android/server/PowerManagerService;", "setLockStateNative(I)I"),
    ("Lcom/android/server/SystemServer;", "setAdbName()I"),
    ("Lorg/apache/harmony/xnet/provider/jsse/NativeCrypto;", "SSL_SESSION_compress_meth(II)Ljava/lang/String;"),
]


def stub_body(cls_desc: str, method_sig: str) -> str:
    ret = method_sig.rsplit(")", 1)[1]
    if cls_desc == "Landroid/graphics/Bitmap;" and method_sig.startswith("checkDeviceLegality("):
        return "    .locals 1\n    const/4 v0, 0x4\n    new-array v0, v0, [J\n    return-object v0\n"
    if ret == "V":
        return "    .locals 0\n    return-void\n"
    if ret in ("J", "D"):
        return "    .locals 2\n    const-wide/16 v0, 0x0\n    return-wide v0\n"
    if ret.startswith("L") or ret.startswith("["):
        return "    .locals 1\n    const/4 v0, 0x0\n    return-object v0\n"
    return "    .locals 1\n    const/4 v0, 0x0\n    return v0\n"


def replace_method(txt: str, sig: str, replacement: str) -> tuple[str, bool]:
    pat = re.compile(
        r"(\.method\s+[^\n]*?\s+" + re.escape(sig) + r"\s*\n)(.*?)(\.end method)",
        re.S,
    )
    m = pat.search(txt)
    if not m:
        return txt, False
    header = m.group(1)
    if replacement is None:
        return txt, True
    return txt[: m.start()] + replacement + txt[m.end() :], True


def make_stub_text(header: str, cls_desc: str, sig: str) -> str:
    new_hdr = re.sub(r"\bnative\s+", "", header)
    return new_hdr + stub_body(cls_desc, sig) + ".end method"


def patch_framework_smali() -> set[str]:
    """Copy smali dirs for core/framework/framework2/services, patch native deltas, rebuild jars."""
    by_cls: dict[str, list[str]] = {}
    for c, m in STUB_METHODS:
        by_cls.setdefault(c, []).append(m)
    for c, m in WRAPPED_METHODS:
        by_cls.setdefault(c, []).append(m)

    # Locate which framework jar owns each class
    src_root = FLYME_DEODEX / "smali_fw"
    cls_to_jar: dict[str, tuple[str, Path]] = {}
    for c in by_cls:
        rel = c[1:-1] + ".smali"
        found = None
        for jar_dir in sorted(src_root.iterdir()):
            if not jar_dir.is_dir():
                continue
            cand = jar_dir / rel
            if cand.exists():
                found = (jar_dir.name, cand)
                break
        if not found:
            raise RuntimeError(f"Could not find smali for class {c}")
        cls_to_jar[c] = found

    jars_to_rebuild = sorted({j for j, _ in cls_to_jar.values()} | {"android.policy"})
    print("Jars needing smali patching:", jars_to_rebuild)

    if PATCHED_SMALI.exists():
        shutil.rmtree(PATCHED_SMALI)
    PATCHED_SMALI.mkdir(parents=True, exist_ok=True)
    PATCHED_FW.mkdir(parents=True, exist_ok=True)

    for jar_name in jars_to_rebuild:
        shutil.copytree(src_root / jar_name, PATCHED_SMALI / jar_name)

    patched_count = 0
    for c, methods in sorted(by_cls.items()):
        jar_name, _ = cls_to_jar[c]
        fp = PATCHED_SMALI / jar_name / (c[1:-1] + ".smali")
        txt = fp.read_text(encoding="utf-8")

        for sig in methods:
            if (c, sig) in WRAPPED_METHODS:
                if c == "Landroid/media/MediaPlayer;" and sig.startswith("_setDataSource("):
                    rep = (
                        ".method private native _setDataSource(Ljava/lang/String;[Ljava/lang/String;[Ljava/lang/String;)V\n"
                        ".end method\n\n"
                        ".method private _setDataSource(Ljava/lang/String;[Ljava/lang/String;[Ljava/lang/String;Z)V\n"
                        "    .locals 0\n"
                        "    invoke-direct {p0, p1, p2, p3}, Landroid/media/MediaPlayer;->_setDataSource(Ljava/lang/String;[Ljava/lang/String;[Ljava/lang/String;)V\n"
                        "    return-void\n"
                        ".end method"
                    )
                elif c == "Landroid/webkit/BrowserFrame;" and sig.startswith("nativeAddJavascriptInterface("):
                    rep = (
                        ".method private native nativeAddJavascriptInterface(ILjava/lang/Object;Ljava/lang/String;Z)V\n"
                        ".end method\n\n"
                        ".method private nativeAddJavascriptInterface(ILjava/lang/Object;Ljava/lang/String;)V\n"
                        "    .locals 1\n"
                        "    const/4 v0, 0x0\n"
                        "    invoke-direct {p0, p1, p2, p3, v0}, Landroid/webkit/BrowserFrame;->nativeAddJavascriptInterface(ILjava/lang/Object;Ljava/lang/String;Z)V\n"
                        "    return-void\n"
                        ".end method"
                    )
                elif c == "Landroid/webkit/WebViewCore;" and sig.startswith("nativeClearTextSelection("):
                    rep = (
                        ".method private native nativeClearTextSelection(I)V\n"
                        ".end method\n\n"
                        ".method private nativeClearTextSelection(II)V\n"
                        "    .locals 0\n"
                        "    invoke-direct {p0, p1}, Landroid/webkit/WebViewCore;->nativeClearTextSelection(I)V\n"
                        "    return-void\n"
                        ".end method"
                    )
                elif c == "Landroid/webkit/WebViewCore;" and sig.startswith("nativeScrollFocusedTextInput("):
                    rep = (
                        ".method private native nativeScrollFocusedTextInput(IFILandroid/graphics/Rect;)V\n"
                        ".end method\n\n"
                        ".method private nativeScrollFocusedTextInput(IFI)V\n"
                        "    .locals 1\n"
                        "    const/4 v0, 0x0\n"
                        "    invoke-direct {p0, p1, p2, p3, v0}, Landroid/webkit/WebViewCore;->nativeScrollFocusedTextInput(IFILandroid/graphics/Rect;)V\n"
                        "    return-void\n"
                        ".end method"
                    )
                elif c == "Landroid/webkit/WebViewCore;" and sig.startswith("nativeSelectText("):
                    rep = (
                        ".method private native nativeSelectText(IIIII)V\n"
                        ".end method\n\n"
                        ".method private nativeSelectText(IIIIZ)Z\n"
                        "    .locals 6\n"
                        "    const/4 v5, 0x0\n"
                        "    move-object v0, p0\n"
                        "    move v1, p1\n"
                        "    move v2, p2\n"
                        "    move v3, p3\n"
                        "    move v4, p4\n"
                        "    invoke-direct/range {v0 .. v5}, Landroid/webkit/WebViewCore;->nativeSelectText(IIIII)V\n"
                        "    const/4 v0, 0x1\n"
                        "    return v0\n"
                        ".end method"
                    )
                elif c == "Landroid/webkit/WebViewCore;" and sig.startswith("nativeSelectWordAt("):
                    rep = (
                        ".method private native nativeSelectWordAt(III)Z\n"
                        ".end method\n\n"
                        ".method private nativeSelectWordAt(IIIZ)Z\n"
                        "    .locals 1\n"
                        "    invoke-direct {p0, p1, p2, p3}, Landroid/webkit/WebViewCore;->nativeSelectWordAt(III)Z\n"
                        "    move-result v0\n"
                        "    return v0\n"
                        ".end method"
                    )
                else:
                    raise RuntimeError(f"Unhandled wrapped method {c}->{sig}")
                txt, ok = replace_method(txt, sig, rep)
            else:
                pat = re.compile(
                    r"(\.method\s+[^\n]*?\s+" + re.escape(sig) + r"\s*\n)(.*?)(\.end method)",
                    re.S,
                )
                m = pat.search(txt)
                if not m:
                    raise RuntimeError(f"Method not found: {c}->{sig} in {fp}")
                rep = make_stub_text(m.group(1), c, sig)
                txt = txt[: m.start()] + rep + txt[m.end() :]
                ok = True
            if not ok:
                raise RuntimeError(f"Failed replacing {c}->{sig}")
            patched_count += 1

        fp.write_text(txt, encoding="utf-8")

    # Patch Context.smali anti-tamper check so hashNative == hashJava -> "@meizu.com"
    ctx_fp = PATCHED_SMALI / "framework" / "android" / "content" / "Context.smali"
    ctx_txt = ctx_fp.read_text(encoding="utf-8")
    old_block = (
        "    invoke-static {v9, v4}, Landroid/graphics/Bitmap;->checkDeviceLegality([I[I)[J\n"
        "\n"
        "    move-result-object v2"
    )
    assert old_block in ctx_txt, "Context checkDeviceLegality call not found"
    ctx_txt = ctx_txt.replace(old_block, "    move-object v2, v1", 1)
    ctx_fp.write_text(ctx_txt, encoding="utf-8")

    # Backport @android.webkit.JavascriptInterface annotation required by x86-16_r07 libwebcore.so
    js_iface_dst = PATCHED_SMALI / "framework" / "android" / "webkit" / "JavascriptInterface.smali"
    js_iface_dst.write_text(
        ".class public interface abstract annotation Landroid/webkit/JavascriptInterface;\n"
        ".super Ljava/lang/Object;\n"
        ".source \"JavascriptInterface.java\"\n\n"
        "# interfaces\n"
        ".implements Ljava/lang/annotation/Annotation;\n\n"
        "# annotations\n"
        ".annotation runtime Ljava/lang/annotation/Retention;\n"
        "    value = .enum Ljava/lang/annotation/RetentionPolicy;->RUNTIME:Ljava/lang/annotation/RetentionPolicy;\n"
        ".end annotation\n\n"
        ".annotation runtime Ljava/lang/annotation/Target;\n"
        "    value = {\n"
        "        .enum Ljava/lang/annotation/ElementType;->METHOD:Ljava/lang/annotation/ElementType;\n"
        "    }\n"
        ".end annotation\n",
        encoding="utf-8",
        newline="\n",
    )

    # Backport 4.1.2 WebViewCore callback bridges expected by x86-16_r07 libwebcore.so
    wvc_fp = PATCHED_SMALI / "framework" / "android" / "webkit" / "WebViewCore.smali"
    wvc_txt = wvc_fp.read_text(encoding="utf-8")
    if ".method private updateTextfield(IZLjava/lang/String;I)V" not in wvc_txt:
        wvc_bridge = (
            "\n\n"
            ".method private updateTextfield(IZLjava/lang/String;I)V\n"
            "    .locals 0\n"
            "    invoke-direct {p0, p1, p3, p4}, Landroid/webkit/WebViewCore;->updateTextfield(ILjava/lang/String;I)V\n"
            "    return-void\n"
            ".end method\n\n"
            ".method private createTextSelection(III)Landroid/webkit/WebViewCore$TextSelectionData;\n"
            "    .locals 6\n"
            "    const/4 v4, 0x0\n"
            "    const/4 v5, 0x0\n"
            "    move-object v0, p0\n"
            "    move v1, p1\n"
            "    move v2, p2\n"
            "    move v3, p3\n"
            "    invoke-direct/range {v0 .. v5}, Landroid/webkit/WebViewCore;->createTextSelection(IIIII)Landroid/webkit/WebViewCore$TextSelectionData;\n"
            "    move-result-object v0\n"
            "    return-object v0\n"
            ".end method\n\n"
            ".method private updateTextSelection(IIIII)V\n"
            "    .locals 8\n"
            "    const/4 v6, 0x0\n"
            "    const/4 v7, 0x0\n"
            "    move-object v0, p0\n"
            "    move v1, p1\n"
            "    move v2, p2\n"
            "    move v3, p3\n"
            "    move v4, p4\n"
            "    move v5, p5\n"
            "    invoke-direct/range {v0 .. v7}, Landroid/webkit/WebViewCore;->updateTextSelection(IIIIIII)V\n"
            "    return-void\n"
            ".end method\n\n"
            ".method private initEditField(IIILandroid/webkit/WebViewCore$TextFieldInitData;)V\n"
            "    .locals 6\n"
            "    const/4 v4, 0x0\n"
            "    move-object v0, p0\n"
            "    move v1, p1\n"
            "    move v2, p2\n"
            "    move v3, p3\n"
            "    move-object v5, p4\n"
            "    invoke-direct/range {v0 .. v5}, Landroid/webkit/WebViewCore;->initEditField(IIIILandroid/webkit/WebViewCore$TextFieldInitData;)V\n"
            "    return-void\n"
            ".end method\n"
        )
        wvc_txt += wvc_bridge
        wvc_fp.write_text(wvc_txt, encoding="utf-8")

    tfid_fp = PATCHED_SMALI / "framework" / "android" / "webkit" / "WebViewCore$TextFieldInitData.smali"
    tfid_txt = tfid_fp.read_text(encoding="utf-8")
    if "mContentRect:Landroid/graphics/Rect;" not in tfid_txt:
        tfid_txt = tfid_txt.replace(
            ".field public mContentBounds:Landroid/graphics/Rect;",
            ".field public mContentBounds:Landroid/graphics/Rect;\n\n.field public mContentRect:Landroid/graphics/Rect;",
            1,
        )
        tfid_fp.write_text(tfid_txt, encoding="utf-8")

    # Fix Flyme lock-screen NPE: KeyguardViewMediator reads "NotificationStarting" before ServerThread registers it.
    kvm_fp = PATCHED_SMALI / "android.policy" / "com" / "android" / "internal" / "policy" / "impl" / "KeyguardViewMediator.smali"
    kvm_txt = kvm_fp.read_text(encoding="utf-8")
    old_kvm = (
        "    iget-object v1, p0, Lcom/android/internal/policy/impl/KeyguardViewMediator;->mUndertableStartingManager:Landroid/app/IUndertableStartingManager;\n"
        "\n"
        "    invoke-interface {v1, p1, p2}, Landroid/app/IUndertableStartingManager;->initCheckAndStartActivityList(Ljava/util/List;Ljava/util/List;)V"
    )
    new_kvm = (
        "    iget-object v1, p0, Lcom/android/internal/policy/impl/KeyguardViewMediator;->mUndertableStartingManager:Landroid/app/IUndertableStartingManager;\n"
        "\n"
        "    if-nez v1, :cond_has_usm\n"
        "\n"
        "    const-string v1, \"NotificationStarting\"\n"
        "\n"
        "    invoke-static {v1}, Landroid/os/ServiceManager;->getService(Ljava/lang/String;)Landroid/os/IBinder;\n"
        "\n"
        "    move-result-object v1\n"
        "\n"
        "    invoke-static {v1}, Landroid/app/IUndertableStartingManager$Stub;->asInterface(Landroid/os/IBinder;)Landroid/app/IUndertableStartingManager;\n"
        "\n"
        "    move-result-object v1\n"
        "\n"
        "    iput-object v1, p0, Lcom/android/internal/policy/impl/KeyguardViewMediator;->mUndertableStartingManager:Landroid/app/IUndertableStartingManager;\n"
        "\n"
        "    if-eqz v1, :cond_no_usm\n"
        "\n"
        "    :cond_has_usm\n"
        "    invoke-interface {v1, p1, p2}, Landroid/app/IUndertableStartingManager;->initCheckAndStartActivityList(Ljava/util/List;Ljava/util/List;)V\n"
        "\n"
        "    :cond_no_usm"
    )
    assert old_kvm in kvm_txt, "KeyguardViewMediator.initCheckAndStartActivityList target not found"
    kvm_fp.write_text(kvm_txt.replace(old_kvm, new_kvm, 1), encoding="utf-8")

    kvm4_fp = PATCHED_SMALI / "android.policy" / "com" / "android" / "internal" / "policy" / "impl" / "KeyguardViewMediator$4.smali"
    kvm4_txt = kvm4_fp.read_text(encoding="utf-8")
    old_kvm4 = (
        "    invoke-static {v1}, Lcom/android/internal/policy/impl/KeyguardViewMediator;->access$3200(Lcom/android/internal/policy/impl/KeyguardViewMediator;)Landroid/app/IUndertableStartingManager;\n"
        "\n"
        "    move-result-object v1\n"
        "\n"
        "    invoke-interface {v1}, Landroid/app/IUndertableStartingManager;->enableAutoStarting()V"
    )
    new_kvm4 = (
        "    invoke-static {v1}, Lcom/android/internal/policy/impl/KeyguardViewMediator;->access$3200(Lcom/android/internal/policy/impl/KeyguardViewMediator;)Landroid/app/IUndertableStartingManager;\n"
        "\n"
        "    move-result-object v1\n"
        "\n"
        "    if-nez v1, :cond_has_usm4\n"
        "\n"
        "    const-string v1, \"NotificationStarting\"\n"
        "\n"
        "    invoke-static {v1}, Landroid/os/ServiceManager;->getService(Ljava/lang/String;)Landroid/os/IBinder;\n"
        "\n"
        "    move-result-object v1\n"
        "\n"
        "    invoke-static {v1}, Landroid/app/IUndertableStartingManager$Stub;->asInterface(Landroid/os/IBinder;)Landroid/app/IUndertableStartingManager;\n"
        "\n"
        "    move-result-object v1\n"
        "\n"
        "    if-eqz v1, :cond_no_usm4\n"
        "\n"
        "    :cond_has_usm4\n"
        "    invoke-interface {v1}, Landroid/app/IUndertableStartingManager;->enableAutoStarting()V\n"
        "\n"
        "    :cond_no_usm4"
    )
    assert old_kvm4 in kvm4_txt, "KeyguardViewMediator$4.enableAutoStarting target not found"
    kvm4_fp.write_text(kvm4_txt.replace(old_kvm4, new_kvm4, 1), encoding="utf-8")

    # Fix Flyme lock-screen NPE: ScreenshotHelper relies on ARM-only Bitmap.createShareBitmap()
    # (stubbed to return null), causing onSystemReady() and makeSureFdValid() to crash system_server.
    sh_fp = PATCHED_SMALI / "android.policy" / "com" / "meizu" / "internal" / "policy" / "impl" / "ScreenshotHelper.smali"
    sh_txt = sh_fp.read_text(encoding="utf-8")
    sh_stubs = [
        ("private makeSureFdValid(I)V", ".method private makeSureFdValid(I)V\n    .locals 0\n    return-void\n.end method"),
        ("private reloadRecentApp(IZZ)V", ".method private reloadRecentApp(IZZ)V\n    .locals 0\n    return-void\n.end method"),
        ("public onSystemReady()V", ".method public onSystemReady()V\n    .locals 0\n    return-void\n.end method"),
        ("public requestUpdateScreenshot(I)Landroid/graphics/Bitmap;", ".method public requestUpdateScreenshot(I)Landroid/graphics/Bitmap;\n    .locals 1\n    const/4 v0, 0x0\n    return-object v0\n.end method"),
    ]
    for label, rep in sh_stubs:
        sig = label.split(" ", 1)[1]
        sh_txt, ok = replace_method(sh_txt, sig, rep)
        assert ok, f"ScreenshotHelper method not found: {sig}"
    sh_fp.write_text(sh_txt, encoding="utf-8")

    # Fix Flyme Storage settings ("容量: 0.00 B", "系统数据: -1045635072.00 B"):
    # Implement MmcStatFs.native_read_mmc_size() dynamically in 512-byte sectors from real partitions.
    mmc_fp = PATCHED_SMALI / "framework" / "android" / "os" / "MmcStatFs.smali"
    mmc_txt = mmc_fp.read_text(encoding="utf-8")
    mmc_rep = (
        ".method private static statBytes(Ljava/lang/String;)J\n"
        "    .locals 4\n"
        "    :try_start_0\n"
        "    new-instance v0, Landroid/os/StatFs;\n"
        "    invoke-direct {v0, p0}, Landroid/os/StatFs;-><init>(Ljava/lang/String;)V\n"
        "    invoke-virtual {v0}, Landroid/os/StatFs;->getBlockCount()I\n"
        "    move-result v1\n"
        "    int-to-long v2, v1\n"
        "    invoke-virtual {v0}, Landroid/os/StatFs;->getBlockSize()I\n"
        "    move-result v1\n"
        "    int-to-long v0, v1\n"
        "    mul-long/2addr v0, v2\n"
        "    :try_end_0\n"
        "    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_0\n"
        "    return-wide v0\n"
        "    :catch_0\n"
        "    move-exception v0\n"
        "    const-wide/16 v0, 0x0\n"
        "    return-wide v0\n"
        ".end method\n\n"
        ".method private static native_read_mmc_size()I\n"
        "    .locals 5\n"
        "    const-string v0, \"/system\"\n"
        "    invoke-static {v0}, Landroid/os/MmcStatFs;->statBytes(Ljava/lang/String;)J\n"
        "    move-result-wide v1\n"
        "    const-string v0, \"/cache\"\n"
        "    invoke-static {v0}, Landroid/os/MmcStatFs;->statBytes(Ljava/lang/String;)J\n"
        "    move-result-wide v3\n"
        "    add-long/2addr v1, v3\n"
        "    const-string v0, \"/data\"\n"
        "    invoke-static {v0}, Landroid/os/MmcStatFs;->statBytes(Ljava/lang/String;)J\n"
        "    move-result-wide v3\n"
        "    add-long/2addr v1, v3\n"
        "    const-string v0, \"/mnt/sdcard\"\n"
        "    invoke-static {v0}, Landroid/os/MmcStatFs;->statBytes(Ljava/lang/String;)J\n"
        "    move-result-wide v3\n"
        "    add-long/2addr v1, v3\n"
        "    const-wide/16 v3, 0x200\n"
        "    div-long/2addr v1, v3\n"
        "    long-to-int v0, v1\n"
        "    return v0\n"
        ".end method"
    )
    mmc_txt, ok = replace_method(mmc_txt, "native_read_mmc_size()I", mmc_rep)
    assert ok, "MmcStatFs.native_read_mmc_size()I not found"
    mmc_fp.write_text(mmc_txt, encoding="utf-8")

    # Fix WLAN stuck on "正在打开WLAN.." on android-16 kernel-ranchu (no cfg80211/wpa_supplicant):
    # Provide a clean virtual "AndroidWifi" AP in WifiStateMachine backed by emulator eth0 (10.0.2.15).
    wsm_fp = PATCHED_SMALI / "framework" / "android" / "net" / "wifi" / "WifiStateMachine.smali"
    wsm_txt = wsm_fp.read_text(encoding="utf-8")
    if ".method emulateVirtualWifi(Z)V" not in wsm_txt:
        wsm_helpers = (
            "\n\n"
            ".method emulateVirtualWifi(Z)V\n"
            "    .locals 8\n"
            "    .param p1, \"enable\"    # Z\n\n"
            "    if-eqz p1, :cond_disable\n\n"
            "    const/4 v0, 0x2\n"
            "    invoke-direct {p0, v0}, Landroid/net/wifi/WifiStateMachine;->setWifiState(I)V\n\n"
            "    new-instance v0, Landroid/net/DhcpInfoInternal;\n"
            "    invoke-direct {v0}, Landroid/net/DhcpInfoInternal;-><init>()V\n\n"
            "    const-string v1, \"10.0.2.15\"\n"
            "    iput-object v1, v0, Landroid/net/DhcpInfoInternal;->ipAddress:Ljava/lang/String;\n\n"
            "    const/16 v2, 0x18\n"
            "    iput v2, v0, Landroid/net/DhcpInfoInternal;->prefixLength:I\n\n"
            "    const-string v2, \"10.0.2.3\"\n"
            "    iput-object v2, v0, Landroid/net/DhcpInfoInternal;->dns1:Ljava/lang/String;\n\n"
            "    const-string v2, \"10.0.2.4\"\n"
            "    iput-object v2, v0, Landroid/net/DhcpInfoInternal;->dns2:Ljava/lang/String;\n\n"
            "    const-string v2, \"10.0.2.2\"\n"
            "    iput-object v2, v0, Landroid/net/DhcpInfoInternal;->serverAddress:Ljava/lang/String;\n\n"
            "    const v3, 0x15180\n"
            "    iput v3, v0, Landroid/net/DhcpInfoInternal;->leaseDuration:I\n\n"
            "    invoke-static {v2}, Landroid/net/NetworkUtils;->numericToInetAddress(Ljava/lang/String;)Ljava/net/InetAddress;\n"
            "    move-result-object v3\n\n"
            "    new-instance v4, Landroid/net/RouteInfo;\n"
            "    const/4 v5, 0x0\n"
            "    invoke-direct {v4, v5, v3}, Landroid/net/RouteInfo;-><init>(Landroid/net/LinkAddress;Ljava/net/InetAddress;)V\n"
            "    invoke-virtual {v0, v4}, Landroid/net/DhcpInfoInternal;->addRoute(Landroid/net/RouteInfo;)V\n\n"
            "    iput-object v0, p0, Landroid/net/wifi/WifiStateMachine;->mDhcpInfoInternal:Landroid/net/DhcpInfoInternal;\n\n"
            "    invoke-virtual {v0}, Landroid/net/DhcpInfoInternal;->makeLinkProperties()Landroid/net/LinkProperties;\n"
            "    move-result-object v2\n"
            "    const-string v3, \"eth0\"\n"
            "    invoke-virtual {v2, v3}, Landroid/net/LinkProperties;->setInterfaceName(Ljava/lang/String;)V\n"
            "    iput-object v2, p0, Landroid/net/wifi/WifiStateMachine;->mLinkProperties:Landroid/net/LinkProperties;\n\n"
            "    const-string v2, \"AndroidWifi\"\n"
            "    const-string v3, \"02:15:b2:00:00:00\"\n\n"
            "    new-instance v4, Landroid/net/wifi/WifiInfo;\n"
            "    invoke-direct {v4}, Landroid/net/wifi/WifiInfo;-><init>()V\n"
            "    invoke-virtual {v4, v2}, Landroid/net/wifi/WifiInfo;->setSSID(Ljava/lang/String;)V\n"
            "    invoke-virtual {v4, v3}, Landroid/net/wifi/WifiInfo;->setBSSID(Ljava/lang/String;)V\n"
            "    const-string v5, \"52:54:00:12:34:56\"\n"
            "    invoke-virtual {v4, v5}, Landroid/net/wifi/WifiInfo;->setMacAddress(Ljava/lang/String;)V\n"
            "    invoke-static {v1}, Landroid/net/NetworkUtils;->numericToInetAddress(Ljava/lang/String;)Ljava/net/InetAddress;\n"
            "    move-result-object v5\n"
            "    invoke-virtual {v4, v5}, Landroid/net/wifi/WifiInfo;->setInetAddress(Ljava/net/InetAddress;)V\n"
            "    const/16 v5, -0x2d\n"
            "    invoke-virtual {v4, v5}, Landroid/net/wifi/WifiInfo;->setRssi(I)V\n"
            "    const/16 v6, 0x36\n"
            "    invoke-virtual {v4, v6}, Landroid/net/wifi/WifiInfo;->setLinkSpeed(I)V\n"
            "    const/4 v6, 0x0\n"
            "    invoke-virtual {v4, v6}, Landroid/net/wifi/WifiInfo;->setNetworkId(I)V\n"
            "    sget-object v6, Landroid/net/wifi/SupplicantState;->COMPLETED:Landroid/net/wifi/SupplicantState;\n"
            "    invoke-virtual {v4, v6}, Landroid/net/wifi/WifiInfo;->setSupplicantState(Landroid/net/wifi/SupplicantState;)V\n"
            "    iput-object v4, p0, Landroid/net/wifi/WifiStateMachine;->mWifiInfo:Landroid/net/wifi/WifiInfo;\n\n"
            "    new-instance v6, Ljava/util/ArrayList;\n"
            "    invoke-direct {v6}, Ljava/util/ArrayList;-><init>()V\n"
            "    new-instance v0, Landroid/net/wifi/ScanResult;\n"
            "    const-string v4, \"[ESS]\"\n"
            "    const/16 v7, 0x96c\n"
            "    move-object v1, v2\n"
            "    move-object v2, v3\n"
            "    move-object v3, v4\n"
            "    move v4, v5\n"
            "    move v5, v7\n"
            "    invoke-direct/range {v0 .. v5}, Landroid/net/wifi/ScanResult;-><init>(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;II)V\n"
            "    invoke-interface {v6, v0}, Ljava/util/List;->add(Ljava/lang/Object;)Z\n"
            "    iput-object v6, p0, Landroid/net/wifi/WifiStateMachine;->mScanResults:Ljava/util/List;\n\n"
            "    iget-object v0, p0, Landroid/net/wifi/WifiStateMachine;->mNetworkInfo:Landroid/net/NetworkInfo;\n"
            "    const/4 v1, 0x1\n"
            "    invoke-virtual {v0, v1}, Landroid/net/NetworkInfo;->setIsAvailable(Z)V\n"
            "    sget-object v0, Landroid/net/NetworkInfo$DetailedState;->CONNECTED:Landroid/net/NetworkInfo$DetailedState;\n"
            "    invoke-direct {p0, v0}, Landroid/net/wifi/WifiStateMachine;->setNetworkDetailedState(Landroid/net/NetworkInfo$DetailedState;)V\n\n"
            "    const/4 v0, 0x3\n"
            "    invoke-direct {p0, v0}, Landroid/net/wifi/WifiStateMachine;->setWifiState(I)V\n"
            "    invoke-direct {p0, v1}, Landroid/net/wifi/WifiStateMachine;->sendSupplicantConnectionChangedBroadcast(Z)V\n"
            "    invoke-direct {p0, v2}, Landroid/net/wifi/WifiStateMachine;->sendNetworkStateChangeBroadcast(Ljava/lang/String;)V\n"
            "    const/16 v0, -0x2d\n"
            "    invoke-direct {p0, v0}, Landroid/net/wifi/WifiStateMachine;->sendRssiChangeBroadcast(I)V\n"
            "    invoke-direct {p0}, Landroid/net/wifi/WifiStateMachine;->sendScanResultsAvailableBroadcast()V\n"
            "    return-void\n\n"
            "    :cond_disable\n"
            "    iget-object v0, p0, Landroid/net/wifi/WifiStateMachine;->mWifiState:Ljava/util/concurrent/atomic/AtomicInteger;\n"
            "    invoke-virtual {v0}, Ljava/util/concurrent/atomic/AtomicInteger;->get()I\n"
            "    move-result v0\n"
            "    const/4 v1, 0x1\n"
            "    if-ne v0, v1, :cond_do_disable\n"
            "    return-void\n\n"
            "    :cond_do_disable\n"
            "    const/4 v0, 0x0\n"
            "    invoke-direct {p0, v0}, Landroid/net/wifi/WifiStateMachine;->setWifiState(I)V\n\n"
            "    new-instance v2, Landroid/net/LinkProperties;\n"
            "    invoke-direct {v2}, Landroid/net/LinkProperties;-><init>()V\n"
            "    iput-object v2, p0, Landroid/net/wifi/WifiStateMachine;->mLinkProperties:Landroid/net/LinkProperties;\n\n"
            "    new-instance v2, Landroid/net/DhcpInfoInternal;\n"
            "    invoke-direct {v2}, Landroid/net/DhcpInfoInternal;-><init>()V\n"
            "    iput-object v2, p0, Landroid/net/wifi/WifiStateMachine;->mDhcpInfoInternal:Landroid/net/DhcpInfoInternal;\n\n"
            "    new-instance v2, Landroid/net/wifi/WifiInfo;\n"
            "    invoke-direct {v2}, Landroid/net/wifi/WifiInfo;-><init>()V\n"
            "    iput-object v2, p0, Landroid/net/wifi/WifiStateMachine;->mWifiInfo:Landroid/net/wifi/WifiInfo;\n\n"
            "    new-instance v2, Ljava/util/ArrayList;\n"
            "    invoke-direct {v2}, Ljava/util/ArrayList;-><init>()V\n"
            "    iput-object v2, p0, Landroid/net/wifi/WifiStateMachine;->mScanResults:Ljava/util/List;\n\n"
            "    iget-object v2, p0, Landroid/net/wifi/WifiStateMachine;->mNetworkInfo:Landroid/net/NetworkInfo;\n"
            "    invoke-virtual {v2, v0}, Landroid/net/NetworkInfo;->setIsAvailable(Z)V\n"
            "    sget-object v2, Landroid/net/NetworkInfo$DetailedState;->DISCONNECTED:Landroid/net/NetworkInfo$DetailedState;\n"
            "    invoke-direct {p0, v2}, Landroid/net/wifi/WifiStateMachine;->setNetworkDetailedState(Landroid/net/NetworkInfo$DetailedState;)V\n\n"
            "    const/4 v2, 0x0\n"
            "    invoke-direct {p0, v2}, Landroid/net/wifi/WifiStateMachine;->sendNetworkStateChangeBroadcast(Ljava/lang/String;)V\n"
            "    invoke-direct {p0, v0}, Landroid/net/wifi/WifiStateMachine;->sendSupplicantConnectionChangedBroadcast(Z)V\n"
            "    invoke-direct {p0, v1}, Landroid/net/wifi/WifiStateMachine;->setWifiState(I)V\n"
            "    return-void\n"
            ".end method\n\n"
            ".method handleVirtualScan()V\n"
            "    .locals 2\n"
            "    iget-object v0, p0, Landroid/net/wifi/WifiStateMachine;->mWifiState:Ljava/util/concurrent/atomic/AtomicInteger;\n"
            "    invoke-virtual {v0}, Ljava/util/concurrent/atomic/AtomicInteger;->get()I\n"
            "    move-result v0\n"
            "    const/4 v1, 0x3\n"
            "    if-ne v0, v1, :cond_done\n"
            "    invoke-direct {p0}, Landroid/net/wifi/WifiStateMachine;->sendScanResultsAvailableBroadcast()V\n"
            "    :cond_done\n"
            "    return-void\n"
            ".end method\n\n"
            ".method replyVirtualConfiguredNetworks(Landroid/os/Message;)V\n"
            "    .locals 4\n"
            "    .param p1, \"msg\"    # Landroid/os/Message;\n\n"
            "    new-instance v0, Ljava/util/ArrayList;\n"
            "    invoke-direct {v0}, Ljava/util/ArrayList;-><init>()V\n\n"
            "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine;->mWifiState:Ljava/util/concurrent/atomic/AtomicInteger;\n"
            "    invoke-virtual {v1}, Ljava/util/concurrent/atomic/AtomicInteger;->get()I\n"
            "    move-result v1\n"
            "    const/4 v2, 0x3\n"
            "    if-ne v1, v2, :cond_reply\n\n"
            "    new-instance v1, Landroid/net/wifi/WifiConfiguration;\n"
            "    invoke-direct {v1}, Landroid/net/wifi/WifiConfiguration;-><init>()V\n"
            "    const/4 v2, 0x0\n"
            "    iput v2, v1, Landroid/net/wifi/WifiConfiguration;->networkId:I\n"
            "    iput v2, v1, Landroid/net/wifi/WifiConfiguration;->status:I\n"
            "    const-string v3, \"\\\"AndroidWifi\\\"\"\n"
            "    iput-object v3, v1, Landroid/net/wifi/WifiConfiguration;->SSID:Ljava/lang/String;\n"
            "    const-string v3, \"02:15:b2:00:00:00\"\n"
            "    iput-object v3, v1, Landroid/net/wifi/WifiConfiguration;->BSSID:Ljava/lang/String;\n"
            "    iget-object v3, v1, Landroid/net/wifi/WifiConfiguration;->allowedKeyManagement:Ljava/util/BitSet;\n"
            "    invoke-virtual {v3, v2}, Ljava/util/BitSet;->set(I)V\n"
            "    invoke-interface {v0, v1}, Ljava/util/List;->add(Ljava/lang/Object;)Z\n\n"
            "    :cond_reply\n"
            "    iget v1, p1, Landroid/os/Message;->what:I\n"
            "    invoke-direct {p0, p1, v1, v0}, Landroid/net/wifi/WifiStateMachine;->replyToMessage(Landroid/os/Message;ILjava/lang/Object;)V\n"
            "    return-void\n"
            ".end method\n\n"
            ".method replyVirtualPing(Landroid/os/Message;)V\n"
            "    .locals 3\n"
            "    .param p1, \"msg\"    # Landroid/os/Message;\n\n"
            "    iget-object v0, p0, Landroid/net/wifi/WifiStateMachine;->mWifiState:Ljava/util/concurrent/atomic/AtomicInteger;\n"
            "    invoke-virtual {v0}, Ljava/util/concurrent/atomic/AtomicInteger;->get()I\n"
            "    move-result v0\n"
            "    const/4 v1, 0x3\n"
            "    if-ne v0, v1, :cond_fail\n"
            "    const/4 v2, 0x1\n"
            "    goto :cond_send\n"
            "    :cond_fail\n"
            "    const/4 v2, -0x1\n"
            "    :cond_send\n"
            "    iget v1, p1, Landroid/os/Message;->what:I\n"
            "    invoke-direct {p0, p1, v1, v2}, Landroid/net/wifi/WifiStateMachine;->replyToMessage(Landroid/os/Message;II)V\n"
            "    return-void\n"
            ".end method\n\n"
            ".method replyVirtualConnect(Landroid/os/Message;)V\n"
            "    .locals 1\n"
            "    .param p1, \"msg\"    # Landroid/os/Message;\n\n"
            "    const/4 v0, 0x1\n"
            "    invoke-virtual {p0, v0}, Landroid/net/wifi/WifiStateMachine;->emulateVirtualWifi(Z)V\n"
            "    const v0, 0x25003\n"
            "    invoke-direct {p0, p1, v0}, Landroid/net/wifi/WifiStateMachine;->replyToMessage(Landroid/os/Message;I)V\n"
            "    return-void\n"
            ".end method\n"
        )
        wsm_txt += wsm_helpers
        wsm_fp.write_text(wsm_txt, encoding="utf-8")

    wdu_fp = PATCHED_SMALI / "framework" / "android" / "net" / "wifi" / "WifiStateMachine$DriverUnloadedState.smali"
    wdu_txt = wdu_fp.read_text(encoding="utf-8")
    wdu_rep = (
        ".method public processMessage(Landroid/os/Message;)Z\n"
        "    .registers 5\n"
        "    .param p1, \"message\"    # Landroid/os/Message;\n\n"
        "    const/4 v0, 0x1\n"
        "    iget v1, p1, Landroid/os/Message;->what:I\n"
        "    sparse-switch v1, :sswitch_data_4c\n"
        "    const/4 v0, 0x0\n"
        "    :goto_8\n"
        "    return v0\n\n"
        "    :sswitch_9\n"
        "    iget v1, p1, Landroid/os/Message;->arg1:I\n"
        "    const/4 v2, 0x2\n"
        "    if-ne v1, v2, :goto_8\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$DriverUnloadedState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    invoke-virtual {v1, v0}, Landroid/net/wifi/WifiStateMachine;->emulateVirtualWifi(Z)V\n"
        "    goto :goto_8\n\n"
        "    :sswitch_19\n"
        "    iget v1, p1, Landroid/os/Message;->arg1:I\n"
        "    if-ne v1, v0, :goto_8\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$DriverUnloadedState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    const/4 v2, 0x0\n"
        "    invoke-virtual {v1, v2}, Landroid/net/wifi/WifiStateMachine;->emulateVirtualWifi(Z)V\n"
        "    goto :goto_8\n\n"
        "    :sswitch_27\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$DriverUnloadedState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    invoke-virtual {v1}, Landroid/net/wifi/WifiStateMachine;->handleVirtualScan()V\n"
        "    goto :goto_8\n\n"
        "    :sswitch_2f\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$DriverUnloadedState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    invoke-virtual {v1, p1}, Landroid/net/wifi/WifiStateMachine;->replyVirtualConfiguredNetworks(Landroid/os/Message;)V\n"
        "    goto :goto_8\n\n"
        "    :sswitch_37\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$DriverUnloadedState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    invoke-virtual {v1, p1}, Landroid/net/wifi/WifiStateMachine;->replyVirtualPing(Landroid/os/Message;)V\n"
        "    goto :goto_8\n\n"
        "    :sswitch_3f\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$DriverUnloadedState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    invoke-virtual {v1, p1}, Landroid/net/wifi/WifiStateMachine;->replyVirtualConnect(Landroid/os/Message;)V\n"
        "    goto :goto_8\n\n"
        "    nop\n"
        "    :sswitch_data_4c\n"
        "    .sparse-switch\n"
        "        0x20001 -> :sswitch_9\n"
        "        0x20002 -> :sswitch_19\n"
        "        0x20033 -> :sswitch_37\n"
        "        0x2003b -> :sswitch_2f\n"
        "        0x20047 -> :sswitch_27\n"
        "        0x25001 -> :sswitch_3f\n"
        "    .end sparse-switch\n"
        ".end method"
    )
    wdu_txt, ok = replace_method(wdu_txt, "processMessage(Landroid/os/Message;)Z", wdu_rep)
    assert ok, "WifiStateMachine$DriverUnloadedState.processMessage not found"
    wdu_fp.write_text(wdu_txt, encoding="utf-8")

    print(f"Patched {patched_count} native methods + Context legality + JavascriptInterface + WebViewCore 4.1.2 bridges + KeyguardViewMediator + ScreenshotHelper + MmcStatFs + Virtual AndroidWifi.")

    for jar_name in jars_to_rebuild:
        dex_out = PATCHED_FW / f"{jar_name}.dex"
        jar_in = FLYME_DEODEX / "framework" / f"{jar_name}.jar"
        jar_out = PATCHED_FW / f"{jar_name}.jar"
        r = subprocess.run(
            ["java", "-Xmx768m", "-jar", str(SMALI_JAR), "a", "-a", "16", str(PATCHED_SMALI / jar_name), "-o", str(dex_out)],
            capture_output=True, text=True,
        )
        if r.returncode != 0:
            raise RuntimeError(f"smali failed for {jar_name}: {r.stderr}")
        with zipfile.ZipFile(jar_in, "r") as zin, zipfile.ZipFile(jar_out, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == "classes.dex":
                    continue
                zout.writestr(item, zin.read(item.filename))
            zout.write(dex_out, "classes.dex")
        print(f"  rebuilt {jar_out.name} ({jar_out.stat().st_size} bytes)")
    return set(jars_to_rebuild)


def patch_build_prop(bp_path: Path, with_houdini: bool = False) -> None:
    lines = []
    # Preserve Flyme identity & display/framework properties; replace hardware/ABI/tuning props.
    skip_prefixes = (
        "ro.product.cpu.abi",
        "ro.kernel.android.checkjni",
        "ro.debuggable",
        "persist.sys.usb.config",
        "dalvik.vm.heap",
        "ro.hwui.",
        "debug.hwui.",
        "debug.sf.",
        "hwui.disable_vsync",
        "persist.sys.scrollingcache",
        "ro.config.low_ram",
        "rild.lib",
    )
    for raw in bp_path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if any(s.startswith(p) for p in skip_prefixes):
            continue
        lines.append(raw)

    lines += [
        "",
        "# --- Flyme 2.5.2 x86 QEMU2/GVM2 overrides ---",
        "ro.product.cpu.abi=x86",
        f"ro.product.cpu.abi2={'armeabi-v7a' if with_houdini else ''}",
        "ro.product.device=generic_x86",
        "ro.product.board=",
        "ro.board.platform=",
        "ro.kernel.android.checkjni=0",
        "dalvik.vm.checkjni=false",
        "ro.debuggable=1",
        "persist.sys.usb.config=adb",
        "rild.libpath=/system/lib/libreference-ril.so",
        "rild.libargs=-d /dev/ttyS0",
        "ro.config.low_ram=false",
        "dalvik.vm.heapstartsize=16m",
        "dalvik.vm.heapgrowthlimit=128m",
        "dalvik.vm.heapsize=256m",
        "dalvik.vm.heaptargetutilization=0.75",
        "dalvik.vm.heapminfree=2m",
        "dalvik.vm.heapmaxfree=8m",
        "debug.sf.hw=1",
        "debug.hwui.render_dirty_regions=false",
        "hwui.disable_vsync=true",
        "persist.sys.scrollingcache=3",
        "ro.hwui.texture_cache_size=72",
        "ro.hwui.layer_cache_size=48",
        "ro.hwui.text_large_cache_width=2048",
        "ro.hwui.text_large_cache_height=1024",
        "ro.hwui.text_small_cache_width=1024",
        "ro.hwui.text_small_cache_height=1024",
        "ro.hwui.drop_shadow_cache_size=6",
        "ro.hwui.path_cache_size=32",
        "ro.hwui.gradient_cache_size=1",
        "persist.sys.timezone=Asia/Shanghai",
        "persist.sys.language=zh",
        "persist.sys.country=CN",
        "ro.config.nocheckin=yes",
        "ro.setupwizard.mode=DISABLED",
    ]
    bp_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def read_cpio(raw: bytes) -> list[tuple[dict, bytes, bytes]]:
    entries = []
    i = 0
    while i < len(raw) - 6 and raw[i : i + 6] == b"070701":
        fields = [int(raw[i + 6 + k * 8 : i + 14 + k * 8], 16) for k in range(13)]
        ino, mode, uid, gid, nlink, mtime, fsz, devmaj, devmin, rdevmaj, rdevmin, namesz, check = fields
        name_b = raw[i + 110 : i + 110 + namesz]
        name = name_b.rstrip(b"\x00").decode("utf-8", "replace")
        if name == "TRAILER!!!":
            break
        ds = (i + 110 + namesz + 3) & ~3
        data = raw[ds : ds + fsz]
        entries.append((
            {
                "ino": ino, "mode": mode, "uid": uid, "gid": gid,
                "nlink": nlink, "mtime": mtime, "devmaj": devmaj,
                "devmin": devmin, "rdevmaj": rdevmaj, "rdevmin": rdevmin,
                "name": name,
            },
            name_b,
            data,
        ))
        i = (ds + fsz + 3) & ~3
    return entries


def write_cpio(entries: list[tuple[dict, bytes, bytes]]) -> bytes:
    out = bytearray()
    for meta, name_b, data in entries:
        hdr = (
            f"070701{meta['ino']:08x}{meta['mode']:08x}{meta['uid']:08x}{meta['gid']:08x}"
            f"{meta['nlink']:08x}{meta['mtime']:08x}{len(data):08x}{meta['devmaj']:08x}"
            f"{meta['devmin']:08x}{meta['rdevmaj']:08x}{meta['rdevmin']:08x}{len(name_b):08x}"
            f"{0:08x}"
        ).encode("ascii")
        out.extend(hdr)
        out.extend(name_b)
        pad1 = (-len(out)) & 3
        if pad1:
            out.extend(b"\x00" * pad1)
        out.extend(data)
        pad2 = (-len(out)) & 3
        if pad2:
            out.extend(b"\x00" * pad2)
    trailer = b"TRAILER!!!\x00"
    out.extend(
        f"070701{0:08x}{0:08x}{0:08x}{0:08x}{1:08x}{0:08x}{0:08x}{0:08x}{0:08x}{0:08x}{0:08x}{len(trailer):08x}{0:08x}".encode("ascii")
    )
    out.extend(trailer)
    pad = (-len(out)) & 3
    if pad:
        out.extend(b"\x00" * pad)
    # Pad to 512 bytes
    pad512 = (-len(out)) & 511
    if pad512:
        out.extend(b"\x00" * pad512)
    return bytes(out)


def build_ramdisk(out_path: Path, with_houdini: bool = False) -> None:
    raw = gzip.decompress((X86_IMG_DIR / "ramdisk.img").read_bytes())
    entries = read_cpio(raw)
    new_entries = []
    for meta, name_b, data in entries:
        if meta["name"] == "init.rc":
            txt = data.decode("utf-8", "replace")
            old_bcp = "    export BOOTCLASSPATH /system/framework/core.jar:/system/framework/core-junit.jar:/system/framework/bouncycastle.jar:/system/framework/ext.jar:/system/framework/framework.jar:/system/framework/android.policy.jar:/system/framework/services.jar:/system/framework/apache-xml.jar"
            new_bcp = "    export BOOTCLASSPATH /system/framework/core.jar:/system/framework/core-junit.jar:/system/framework/bouncycastle.jar:/system/framework/ext.jar:/system/framework/framework.jar:/system/framework/framework2.jar:/system/framework/android.policy.jar:/system/framework/services.jar:/system/framework/apache-xml.jar"
            assert old_bcp in txt, "BOOTCLASSPATH line not found in x86 init.rc"
            txt = txt.replace(old_bcp, new_bcp, 1)
            extra = (
                "\n    # Flyme 2.5.2 theme & samba dirs (numeric UID/GID 2003 = theme)\n"
                "    mkdir /data/mtheme 0771 2003 2003\n"
                "    chown 2003 2003 /data/mtheme\n"
                "    chmod 0771 /data/mtheme\n"
                "    mkdir /data/system/samba 0775 system system\n"
                "    mkdir /data/misc/samba 0775 system system\n"
                "    mkdir /data/misc/samba/lib 0775 system system\n"
                "    mkdir /data/misc/samba/private 0775 system system\n"
                "    mkdir /data/misc/samba/tmp 0775 system system\n"
                "    mkdir /data/misc/samba/var 0775 system system\n"
            )
            marker = "    mkdir /data/misc 01771 system misc"
            assert marker in txt, "marker not found in init.rc"
            txt = txt.replace(marker, marker + extra, 1)
            data = txt.encode("utf-8")
        new_entries.append((meta, name_b, data))
    packed = write_cpio(new_entries)
    out_path.write_bytes(gzip.compress(packed, compresslevel=6))
    print(f"Built ramdisk {out_path} ({out_path.stat().st_size} bytes)")


def perms_for_x86(rel_posix: str, is_dir: bool) -> tuple[int, int, int]:
    if is_dir:
        if rel_posix in ("bin", "xbin") or rel_posix.startswith(("bin/", "xbin/")):
            return 0o040755, 0, 2000
        return 0o040755, 0, 0
    exact = {
        "bin/netcfg": (0o102750, 0, 3003),
        "xbin/su": (0o104755, 0, 0),
        "bin/ping": (0o102755, 0, 3004),
        "bin/run-as": (0o104750, 0, 2000),
        "etc/dbus.conf": (0o100440, 1002, 1002),
        "etc/dhcpcd/dhcpcd-run-hooks": (0o100550, 1014, 2000),
        "etc/init.goldfish.sh": (0o100550, 0, 2000),
        "lib/arm/linker": (0o100755, 0, 2000),
    }
    if rel_posix in exact:
        return exact[rel_posix]
    if rel_posix.startswith(("bin/", "xbin/")):
        return 0o100755, 0, 2000
    if rel_posix.startswith("etc/ppp/"):
        return 0o100555, 0, 0
    return 0o100644, 0, 0


def build_ext2_with_symlinks(src_dir: Path, symlinks: dict[str, str], out_img: Path, total_mb: int = 520, label: str = "system") -> None:
    """Pure-Python ext2 builder supporting regular files, dirs, and POSIX symlinks."""
    BLOCK_SIZE = 4096
    INODE_SIZE = 256
    BLOCKS_PER_GROUP = 32768
    total_blocks = (total_mb * 1024 * 1024) // BLOCK_SIZE
    num_groups = (total_blocks + BLOCKS_PER_GROUP - 1) // BLOCKS_PER_GROUP
    INODES_PER_GROUP = 8192
    total_inodes = num_groups * INODES_PER_GROUP
    now = int(time.time())
    fs_uuid = os.urandom(16)

    def has_super(g: int) -> bool:
        if g in (0, 1):
            return True
        for base in (3, 5, 7):
            x = base
            while x < g:
                x *= base
            if x == g:
                return True
        return False

    sparse_groups = [g for g in range(num_groups) if has_super(g)]
    gdt_blocks = (num_groups * 32 + BLOCK_SIZE - 1) // BLOCK_SIZE
    itable_blocks = (INODES_PER_GROUP * INODE_SIZE + BLOCK_SIZE - 1) // BLOCK_SIZE

    block_bitmaps = [bytearray(BLOCK_SIZE) for _ in range(num_groups)]
    inode_bitmaps = [bytearray(BLOCK_SIZE) for _ in range(num_groups)]
    group_free_blocks = []
    group_free_inodes = [INODES_PER_GROUP] * num_groups
    group_used_dirs = [0] * num_groups
    group_meta = []

    def mark_bit(bm: bytearray, idx: int) -> None:
        bm[idx >> 3] |= 1 << (idx & 7)

    for g in range(num_groups):
        g_start = g * BLOCKS_PER_GROUP
        g_blocks = min(BLOCKS_PER_GROUP, total_blocks - g_start)
        off = 1 + gdt_blocks if has_super(g) else 0
        bb_blk = g_start + off
        ib_blk = bb_blk + 1
        it_blk = ib_blk + 1
        used = off + 2 + itable_blocks
        for i in range(used):
            mark_bit(block_bitmaps[g], i)
        for i in range(g_blocks, BLOCKS_PER_GROUP):
            mark_bit(block_bitmaps[g], i)
        group_free_blocks.append(g_blocks - used)
        group_meta.append((g_start, g_blocks, used, bb_blk, ib_blk, it_blk))

    # Reserve inodes 1..11 (2=root, 11=lost+found)
    for i in range(11):
        mark_bit(inode_bitmaps[0], i)
    group_free_inodes[0] -= 11

    inodes: dict[int, bytearray] = {}
    alloc_g_blk = 0
    alloc_g_ino = 0

    def alloc_block() -> int:
        nonlocal alloc_g_blk
        for _ in range(num_groups):
            g = alloc_g_blk
            if group_free_blocks[g] > 0:
                bm = block_bitmaps[g]
                g_start, g_blocks, *_ = group_meta[g]
                for i in range(g_blocks):
                    if not (bm[i >> 3] & (1 << (i & 7))):
                        mark_bit(bm, i)
                        group_free_blocks[g] -= 1
                        return g_start + i
            alloc_g_blk = (alloc_g_blk + 1) % num_groups
        raise RuntimeError("Out of blocks in ext2 image")

    def alloc_inode() -> int:
        nonlocal alloc_g_ino
        for _ in range(num_groups):
            g = alloc_g_ino
            if group_free_inodes[g] > 0:
                bm = inode_bitmaps[g]
                for i in range(INODES_PER_GROUP):
                    if not (bm[i >> 3] & (1 << (i & 7))):
                        mark_bit(bm, i)
                        group_free_inodes[g] -= 1
                        return g * INODES_PER_GROUP + i + 1
            alloc_g_ino = (alloc_g_ino + 1) % num_groups
        raise RuntimeError("Out of inodes in ext2 image")

    def write_blk(f, blk: int, data: bytes) -> None:
        f.seek(blk * BLOCK_SIZE)
        if len(data) < BLOCK_SIZE:
            data = data + b"\x00" * (BLOCK_SIZE - len(data))
        f.write(data[:BLOCK_SIZE])

    def write_data_and_map(f, data: bytes) -> tuple[list[int], int]:
        iblocks = [0] * 15
        if not data:
            return iblocks, 0
        n_data_blks = (len(data) + BLOCK_SIZE - 1) // BLOCK_SIZE
        ptrs = []
        for idx in range(n_data_blks):
            b = alloc_block()
            write_blk(f, b, data[idx * BLOCK_SIZE : (idx + 1) * BLOCK_SIZE])
            ptrs.append(b)
        meta_blks = 0
        for i in range(min(12, n_data_blks)):
            iblocks[i] = ptrs[i]
        idx = min(12, n_data_blks)
        ptrs_per_blk = BLOCK_SIZE // 4
        if idx < n_data_blks:
            ind = alloc_block(); meta_blks += 1
            arr = [0] * ptrs_per_blk
            take = min(ptrs_per_blk, n_data_blks - idx)
            arr[:take] = ptrs[idx : idx + take]
            write_blk(f, ind, struct.pack(f"<{ptrs_per_blk}I", *arr))
            iblocks[12] = ind
            idx += take
        if idx < n_data_blks:
            dind = alloc_block(); meta_blks += 1
            darr = [0] * ptrs_per_blk
            di = 0
            while idx < n_data_blks and di < ptrs_per_blk:
                sub = alloc_block(); meta_blks += 1
                sarr = [0] * ptrs_per_blk
                take = min(ptrs_per_blk, n_data_blks - idx)
                sarr[:take] = ptrs[idx : idx + take]
                write_blk(f, sub, struct.pack(f"<{ptrs_per_blk}I", *sarr))
                darr[di] = sub
                di += 1
                idx += take
            write_blk(f, dind, struct.pack(f"<{ptrs_per_blk}I", *darr))
            iblocks[13] = dind
        assert idx == n_data_blks
        return iblocks, (n_data_blks + meta_blks) * (BLOCK_SIZE // 512)

    def make_inode(ino: int, mode: int, uid: int, gid: int, size: int, links: int, iblocks: list[int], i_blocks_512: int) -> None:
        buf = bytearray(INODE_SIZE)
        struct.pack_into("<HHIIIIIHHIII", buf, 0, mode & 0xFFFF, uid & 0xFFFF, size & 0xFFFFFFFF, now, now, now, 0, gid & 0xFFFF, links, i_blocks_512, 0, 0)
        struct.pack_into("<15I", buf, 40, *iblocks)
        struct.pack_into("<I", buf, 108, (size >> 32) & 0xFFFFFFFF)
        struct.pack_into("<HH", buf, 120, (uid >> 16) & 0xFFFF, (gid >> 16) & 0xFFFF)
        struct.pack_into("<H", buf, 128, INODE_SIZE - 128)
        inodes[ino] = buf
        if (mode & 0xF000) == 0x4000:
            group_used_dirs[(ino - 1) // INODES_PER_GROUP] += 1

    def encode_dir(entries: list[tuple[int, str, int]]) -> bytes:
        out = bytearray()
        cur = bytearray()
        last_off = 0
        for c_ino, c_name, ftype in entries:
            nb = c_name.encode("utf-8")
            rec_len = (8 + len(nb) + 3) & ~3
            if len(cur) + rec_len > BLOCK_SIZE:
                rem = BLOCK_SIZE - len(cur)
                old_rl = struct.unpack_from("<H", cur, last_off + 4)[0]
                struct.pack_into("<H", cur, last_off + 4, old_rl + rem)
                cur.extend(b"\x00" * rem)
                out.extend(cur)
                cur = bytearray()
            last_off = len(cur)
            cur.extend(struct.pack("<IHBB", c_ino, rec_len, len(nb), ftype))
            cur.extend(nb)
            cur.extend(b"\x00" * (rec_len - 8 - len(nb)))
        if cur:
            rem = BLOCK_SIZE - len(cur)
            old_rl = struct.unpack_from("<H", cur, last_off + 4)[0]
            struct.pack_into("<H", cur, last_off + 4, old_rl + rem)
            cur.extend(b"\x00" * rem)
            out.extend(cur)
        return bytes(out)

    # Group symlinks by parent directory posix path
    symlinks_by_dir: dict[str, list[tuple[str, str]]] = {}
    for srel, target in symlinks.items():
        if "/" in srel:
            parent, name = srel.rsplit("/", 1)
        else:
            parent, name = "", srel
        symlinks_by_dir.setdefault(parent, []).append((name, target))

    out_img.parent.mkdir(parents=True, exist_ok=True)
    n_files = n_dirs = n_links = n_bytes = 0

    with out_img.open("w+b") as f:
        f.truncate(total_blocks * BLOCK_SIZE)

        def build_dir(fs_path: Path, rel_posix: str, ino: int, parent_ino: int, extra_children=None) -> None:
            nonlocal n_files, n_dirs, n_links, n_bytes
            ents = [(ino, ".", 2), (parent_ino, "..", 2)]
            sub_dirs = 0
            if extra_children:
                for c_ino, c_name, c_type in extra_children:
                    ents.append((c_ino, c_name, c_type))
                    if c_type == 2:
                        sub_dirs += 1

            sym_names = {nm for nm, _ in symlinks_by_dir.get(rel_posix, [])}
            for item in sorted(fs_path.iterdir(), key=lambda p: p.name):
                if item.name in sym_names:
                    continue
                c_rel = item.name if not rel_posix else f"{rel_posix}/{item.name}"
                if item.is_dir():
                    c_ino = alloc_inode()
                    ents.append((c_ino, item.name, 2))
                    sub_dirs += 1
                    build_dir(item, c_rel, c_ino, ino)
                else:
                    c_ino = alloc_inode()
                    data = item.read_bytes()
                    ib, ib512 = write_data_and_map(f, data)
                    cm, cu, cg = perms_for_x86(c_rel, False)
                    make_inode(c_ino, cm, cu, cg, len(data), 1, ib, ib512)
                    ents.append((c_ino, item.name, 1))
                    n_files += 1
                    n_bytes += len(data)

            for nm, target in sorted(symlinks_by_dir.get(rel_posix, [])):
                c_ino = alloc_inode()
                tb = target.encode("utf-8")
                if len(tb) <= 60:
                    ib = [0] * 15
                    raw_i = bytearray(60)
                    raw_i[: len(tb)] = tb
                    ib = list(struct.unpack("<15I", raw_i))
                    ib512 = 0
                else:
                    ib, ib512 = write_data_and_map(f, tb)
                make_inode(c_ino, 0o120777, 0, 0, len(tb), 1, ib, ib512)
                ents.append((c_ino, nm, 7))
                n_links += 1

            dp = encode_dir(ents)
            dib, dib512 = write_data_and_map(f, dp)
            dm, du, dg = perms_for_x86(rel_posix, True)
            make_inode(ino, dm, du, dg, len(dp), 2 + sub_dirs, dib, dib512)
            n_dirs += 1

        lf_p = encode_dir([(11, ".", 2), (2, "..", 2)])
        lf_ib, lf_ib512 = write_data_and_map(f, lf_p)
        make_inode(11, 0o040700, 0, 0, len(lf_p), 2, lf_ib, lf_ib512)
        build_dir(src_dir, "", 2, 2, extra_children=[(11, "lost+found", 2)])

        for ino, raw in inodes.items():
            g = (ino - 1) // INODES_PER_GROUP
            idx = (ino - 1) % INODES_PER_GROUP
            f.seek(group_meta[g][5] * BLOCK_SIZE + idx * INODE_SIZE)
            f.write(raw)
        for g in range(num_groups):
            _, _, _, bb_blk, ib_blk, _ = group_meta[g]
            write_blk(f, bb_blk, bytes(block_bitmaps[g]))
            write_blk(f, ib_blk, bytes(inode_bitmaps[g]))

        gdt = bytearray()
        for g in range(num_groups):
            _, _, _, bb_blk, ib_blk, it_blk = group_meta[g]
            gdt.extend(struct.pack("<IIIHHHHIII", bb_blk, ib_blk, it_blk, group_free_blocks[g], group_free_inodes[g], group_used_dirs[g], 0, 0, 0, 0))

        free_b = sum(group_free_blocks)
        free_i = sum(group_free_inodes)
        sb = bytearray(1024)
        struct.pack_into(
            "<IIIIIIIIIIIIIHHHHHHIIII", sb, 0,
            total_inodes, total_blocks, 0, free_b, free_i, 0, 2, 2,
            BLOCKS_PER_GROUP, BLOCKS_PER_GROUP, INODES_PER_GROUP, now, now, 0, 0xFFFF,
            0xEF53, 1, 1, 0, now, 0, 0, 1,
        )
        struct.pack_into("<HHIHHIII", sb, 80, 0, 0, 11, INODE_SIZE, 0, 0, 0x0002, 0x0003)
        sb[104:120] = fs_uuid
        sb[120:136] = label.encode("utf-8")[:16].ljust(16, b"\x00")
        struct.pack_into("<I", sb, 236, 1)

        for g in sparse_groups:
            gs = group_meta[g][0]
            sbc = bytearray(sb)
            struct.pack_into("<H", sbc, 90, g)
            if g == 0:
                f.seek(1024); f.write(sbc)
            else:
                write_blk(f, gs, bytes(sbc))
            write_blk(f, gs + 1, bytes(gdt))

    print(f"Built ext2 {out_img}: {n_dirs} dirs, {n_files} files, {n_links} symlinks, {n_bytes/(1024*1024):.1f} MiB data, {free_b*BLOCK_SIZE/(1024*1024):.1f} MiB free")


def detect_x86_symlinks(stage_dir: Path) -> dict[str, str]:
    """Read NTFS symlink targets directly from stage_dir (created by 7z when extracting ext4)."""
    symlinks: dict[str, str] = {}
    for r, dirs, files in os.walk(stage_dir):
        for fn in files + dirs:
            p = Path(r) / fn
            if p.is_symlink():
                rel = p.relative_to(stage_dir).as_posix()
                symlinks[rel] = os.readlink(p)
    return symlinks


def _stub_all_natives_in_smali(txt: str) -> tuple[str, int]:
    cnt = 0
    def repl(m):
        nonlocal cnt
        hdr = re.sub(r"\bnative\s+", "", m.group(1))
        sig = m.group(2)
        cnt += 1
        return hdr + stub_body("", sig) + ".end method"
    pat = re.compile(r"(\.method\s+[^\n]*\bnative\b[^\n]*?\s+(\S+\([^)]*\)\S+)\s*\n)(?:.*?\.end method)", re.S)
    return pat.sub(repl, txt), cnt


def _remove_load_library(txt: str, libname: str) -> str:
    pat = re.compile(
        r"const-string\s+[vp]\d+,\s*\"" + re.escape(libname) + r"\"\s*\n(?:\s*\.line\s+\d+\s*\n)?\s*invoke-static\s*\{[^}]+\},\s*Ljava/lang/System;->loadLibrary\(Ljava/lang/String;\)V",
    )
    return pat.sub("nop", txt)


def _rebuild_apk_from_smali(name: str, src_apk: Path, smali_dir: Path, out_apk: Path) -> None:
    dex_p = WORK_DIR / f"patch_{name}.dex"
    tmp_p = WORK_DIR / f"patch_{name}.unaligned.apk"
    r = subprocess.run(["java", "-Xmx512m", "-jar", str(SMALI_JAR), "a", "-a", "16", str(smali_dir), "-o", str(dex_p)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"smali failed for {name}: {r.stderr}")
    with zipfile.ZipFile(src_apk, "r") as zin, zipfile.ZipFile(tmp_p, "w") as zout:
        for item in zin.infolist():
            if item.filename == "classes.dex":
                continue
            zout.writestr(item, zin.read(item.filename), compress_type=item.compress_type)
        zout.write(dex_p, "classes.dex", compress_type=zipfile.ZIP_DEFLATED)
    zipalign = _find_sdk_tool(["build-tools/*/zipalign.exe", "build-tools/*/zipalign"], "zipalign")
    if out_apk.exists():
        out_apk.unlink()
    subprocess.run([str(zipalign), "-f", "4", str(tmp_p), str(out_apk)], check=True)
    tmp_p.unlink()
    dex_p.unlink()


def patch_apps_for_x86(stage_app_dir: Path) -> None:
    cache_dir = WORK_DIR / "flyme_x86_app"
    cache_dir.mkdir(parents=True, exist_ok=True)
    smali_work = WORK_DIR / "flyme_x86_smali_apps"
    smali_work.mkdir(parents=True, exist_ok=True)

    # 1. Mms.apk (disable Tencent TMS anti-spam crash loop)
    mms_out = WORK_DIR / "Mms_x86.apk"
    if not mms_out.exists():
        sd = smali_work / "Mms"
        if sd.exists(): shutil.rmtree(sd)
        shutil.copytree(FLYME_DEODEX / "smali_app" / "Mms", sd)
        fp = sd / "com" / "android" / "mms" / "util" / "TmsUtils.smali"
        t = fp.read_text(encoding="utf-8")
        for sig, body in [
            ("initTMS(Landroid/content/Context;)V", "    .locals 0\n    return-void\n"),
            ("isSpamMessage(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)Z", "    .locals 1\n    const/4 v0, 0x0\n    return v0\n"),
            ("checkAndUpdateTmsIntelligent()V", "    .locals 0\n    return-void\n"),
        ]:
            m = re.search(r"(\.method[^\n]*" + re.escape(sig) + r"\s*\n)(.*?)(\.end method)", t, re.S)
            assert m, f"TmsUtils method missing: {sig}"
            t = t[: m.start()] + m.group(1) + body + m.group(3) + t[m.end() :]
        fp.write_text(t, encoding="utf-8")
        _rebuild_apk_from_smali("Mms", FLYME_DEODEX / "app" / "Mms.apk", sd, mms_out)
    shutil.copy2(mms_out, stage_app_dir / "Mms.apk")

    # 2. SoundRecorder.apk (fix NPEs when launched with null Intent action)
    sr_out = cache_dir / "SoundRecorder.apk"
    if not sr_out.exists():
        sd = smali_work / "SoundRecorder"
        if sd.exists(): shutil.rmtree(sd)
        shutil.copytree(FLYME_DEODEX / "smali_app" / "SoundRecorder", sd)
        fp = sd / "com" / "android" / "soundrecorder" / "SoundRecorder.smali"
        t = fp.read_text(encoding="utf-8")
        pat_sr = re.compile(
            r'(    const-string v7, "[^"]+"\n\n    invoke-virtual )\{v0, v7\}(, Ljava/lang/String;->equals\(Ljava/lang/Object;\)Z)'
        )
        t_new, n_rep = pat_sr.subn(r'\1{v7, v0}\2', t)
        assert n_rep >= 8, f"Expected >=8 null-safe action swaps in SoundRecorder, got {n_rep}"
        fp.write_text(t_new, encoding="utf-8")
        fp2 = sd / "com" / "android" / "soundrecorder" / "SoundRecorder$2.smali"
        t2 = fp2.read_text(encoding="utf-8")
        pat_sr2 = re.compile(
            r'(    const-string v3, "[^"]+"\n\n    invoke-virtual )\{v2, v3\}(, Ljava/lang/String;->equals\(Ljava/lang/Object;\)Z)'
        )
        t2_new, n_rep2 = pat_sr2.subn(r'\1{v3, v2}\2', t2)
        assert n_rep2 >= 3, f"Expected >=3 null-safe action swaps in SoundRecorder$2, got {n_rep2}"
        fp2.write_text(t2_new, encoding="utf-8")
        _rebuild_apk_from_smali("SoundRecorder", FLYME_DEODEX / "app" / "SoundRecorder.apk", sd, sr_out)
    shutil.copy2(sr_out, stage_app_dir / "SoundRecorder.apk")

    # 3. Gallery2.apk (stub DlnaService, guard FilterStack/CropImage ARM libs)
    g_out = cache_dir / "Gallery2.apk"
    if not g_out.exists():
        sd = smali_work / "Gallery2"
        if sd.exists(): shutil.rmtree(sd)
        shutil.copytree(FLYME_DEODEX / "smali_app" / "Gallery2", sd)
        for rel, libs in [
            ("com/meizu/media/common/service/DlnaService.smali", ["dlna_jni"]),
            ("com/android/gallery3d/photoeditor/FilterStack.smali", ["jni_eglfence"]),
            ("com/android/gallery3d/app/CropImage.smali", ["frome-gallery", "jni_gallery_utils"]),
        ]:
            fp = sd / rel
            t = fp.read_text(encoding="utf-8")
            for lb in libs:
                t = _remove_load_library(t, lb)
            t, _ = _stub_all_natives_in_smali(t)
            fp.write_text(t, encoding="utf-8")
        _rebuild_apk_from_smali("Gallery2", FLYME_DEODEX / "app" / "Gallery2.apk", sd, g_out)
    shutil.copy2(g_out, stage_app_dir / "Gallery2.apk")

    # 4. Music.apk (stub DlnaService + audioinfo_jni)
    m_out = cache_dir / "Music.apk"
    if not m_out.exists():
        sd = smali_work / "Music"
        if sd.exists(): shutil.rmtree(sd)
        shutil.copytree(FLYME_DEODEX / "smali_app" / "Music", sd)
        for rel, libs in [
            ("com/meizu/media/common/service/DlnaService.smali", ["dlna_jni"]),
            ("com/meizu/media/music/util/MusicUtils.smali", ["audioinfo_jni"]),
        ]:
            fp = sd / rel
            t = fp.read_text(encoding="utf-8")
            for lb in libs:
                t = _remove_load_library(t, lb)
            t, _ = _stub_all_natives_in_smali(t)
            fp.write_text(t, encoding="utf-8")
        _rebuild_apk_from_smali("Music", FLYME_SYS / "app" / "Music.apk", sd, m_out)
    shutil.copy2(m_out, stage_app_dir / "Music.apk")

    # 5. Video.apk (stub DlnaService)
    v_out = cache_dir / "Video.apk"
    if not v_out.exists():
        sd = smali_work / "Video"
        if sd.exists(): shutil.rmtree(sd)
        shutil.copytree(FLYME_DEODEX / "smali_app" / "Video", sd)
        fp = sd / "com" / "meizu" / "media" / "common" / "service" / "DlnaService.smali"
        t = _remove_load_library(fp.read_text(encoding="utf-8"), "dlna_jni")
        t, _ = _stub_all_natives_in_smali(t)
        fp.write_text(t, encoding="utf-8")
        _rebuild_apk_from_smali("Video", FLYME_SYS / "app" / "Video.apk", sd, v_out)
    shutil.copy2(v_out, stage_app_dir / "Video.apk")
    print("  patched 5 APKs (Mms, SoundRecorder, Gallery2, Music, Video) cleanly for x86")


def stage_system(rebuilt_jars: set[str], include_latinime: bool = True, with_houdini: bool = False) -> dict[str, str]:
    print("Staging Flyme 2.5.2 x86 system...")
    if STAGE_SYS.exists():
        for r, dirs, files in os.walk(STAGE_SYS):
            for fn in files:
                p = Path(r) / fn
                if not p.is_symlink():
                    try:
                        os.chmod(p, 0o666)
                    except OSError:
                        pass
        shutil.rmtree(STAGE_SYS)
    shutil.copytree(X86_FS, STAGE_SYS, symlinks=True)

    # Clear stock x86 apps & framework (we overlay Flyme's complete bytecode & assets)
    shutil.rmtree(STAGE_SYS / "app")
    (STAGE_SYS / "app").mkdir()
    shutil.rmtree(STAGE_SYS / "framework")
    (STAGE_SYS / "framework").mkdir()

    # Copy Flyme framework jars (patched where needed, else deodexed) + framework-res.apk + maps jar
    for jar in sorted((FLYME_DEODEX / "framework").glob("*.jar")):
        src = (PATCHED_FW / jar.name) if jar.stem in rebuilt_jars else jar
        shutil.copy2(src, STAGE_SYS / "framework" / jar.name)
    shutil.copy2(FLYME_SYS / "framework" / "framework-res.apk", STAGE_SYS / "framework" / "framework-res.apk")
    maps_jar = FLYME_SYS / "framework" / "com.google.android.maps.jar"
    if maps_jar.exists():
        shutil.copy2(maps_jar, STAGE_SYS / "framework" / maps_jar.name)

    # Copy Flyme system/app APKs (deodexed if odexed, else raw APK)
    deodex_apps = FLYME_DEODEX / "app"
    n_app = 0
    for apk in sorted((FLYME_SYS / "app").glob("*.apk")):
        cand = deodex_apps / apk.name
        if cand.exists() and cand.stat().st_size > 0:
            shutil.copy2(cand, STAGE_SYS / "app" / apk.name)
        elif not (FLYME_SYS / "app" / (apk.stem + ".odex")).exists():
            shutil.copy2(apk, STAGE_SYS / "app" / apk.name)
        else:
            raise RuntimeError(f"Missing deodexed APK for {apk.name}!")
        n_app += 1

    # Add deodexed x86 LatinIME fallback so user always has a native x86 keyboard
    latin = WORK_DIR / "LatinIME_x86.apk"
    if include_latinime and latin.exists():
        shutil.copy2(latin, STAGE_SYS / "app" / "LatinIME.apk")
        n_app += 1
    print(f"  staged {n_app} APKs into /system/app")

    # Overlay Flyme architecture-independent directories: fonts, media, usr, tts
    for sub in ("fonts", "media", "tts"):
        fsub = FLYME_SYS / sub
        if fsub.exists():
            dst = STAGE_SYS / sub
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(fsub, dst)
    # Install authentic Flyme 2.5.2 bootanimation.zip (replaces stock AOSP Android text)
    ba_zip = ensure_flyme_bootanimation()
    (STAGE_SYS / "media").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ba_zip, STAGE_SYS / "media" / "bootanimation.zip")
    print(f"  installed /system/media/bootanimation.zip ({ba_zip.stat().st_size:,} bytes)")
    # Overlay Flyme permissions & theme/preferred-apps without overwriting x86 goldfish/ranchu hardware configs
    for sub in ("etc/permissions", "etc/preferred-apps", "etc/theme"):
        fsub = FLYME_SYS / sub
        if fsub.exists():
            dst = STAGE_SYS / sub
            dst.mkdir(parents=True, exist_ok=True)
            for p in fsub.rglob("*"):
                if p.is_file():
                    rel = p.relative_to(fsub)
                    tp = dst / rel
                    tp.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(p, tp)

    # Remove nonexistent Bluetooth hardware feature so Settings doesn't NPE
    hw_xml = STAGE_SYS / "etc" / "permissions" / "handheld_core_hardware.xml"
    if hw_xml.exists():
        xml_txt = hw_xml.read_text(encoding="utf-8")
        xml_txt = xml_txt.replace('    <feature name="android.hardware.bluetooth" />\n', "")
        hw_xml.write_text(xml_txt, encoding="utf-8")

    # Copy Flyme build.prop and patch for x86 QEMU2/GVM2
    shutil.copy2(FLYME_SYS / "build.prop", STAGE_SYS / "build.prop")
    patch_build_prop(STAGE_SYS / "build.prop", with_houdini=with_houdini)

    # Bind-mount synthetic /proc/version with '-' so DeviceInfoSettings doesn't crash on "3.10.0+"
    (STAGE_SYS / "etc" / "ranchu_proc_version").write_text(
        "Linux version 3.10.0-ranchu (android-build@flyme-x86) "
        "(gcc version 4.9.x-google) #1 SMP PREEMPT\n",
        encoding="ascii", newline="\n",
    )
    goldfish_sh = STAGE_SYS / "etc" / "init.goldfish.sh"
    if goldfish_sh.exists():
        os.chmod(goldfish_sh, 0o666)
    sh_txt = goldfish_sh.read_text(encoding="utf-8")
    bind_line = "mount -o bind /system/etc/ranchu_proc_version /proc/version\n"
    sd_line = (
        "if [ -b /dev/block/vdd ]; then\n"
        "    mount -t vfat -o rw,uid=1000,gid=1015,fmask=0002,dmask=0002 /dev/block/vdd /mnt/sdcard 2>/dev/null\n"
        "fi\n"
        "setprop EXTERNAL_STORAGE_STATE mounted\n"
    )
    if bind_line not in sh_txt:
        sh_txt = sh_txt.replace("#!/system/bin/sh\n", "#!/system/bin/sh\n\n" + bind_line + sd_line, 1)
        goldfish_sh.write_text(sh_txt, encoding="utf-8", newline="\n")

    # Ensure egl.cfg uses hardware emulation
    egl_cfg = STAGE_SYS / "lib" / "egl" / "egl.cfg"
    if egl_cfg.exists():
        os.chmod(egl_cfg, 0o666)
    egl_cfg.write_text("0 0 emulation\n", encoding="ascii", newline="\n")

    # Fix UTF-8 OGG/audio Chinese metadata turning into '???' under zh_CN:
    # 1) Make android::MediaScannerClient::setLocale(const char*) (0x74390) return immediately so
    #    mLocaleEncoding stays kEncodingNone (0) and valid UTF-8 Vorbis/FLAC/ID3v2 titles pass untouched.
    libmedia_p = STAGE_SYS / "lib" / "libmedia.so"
    os.chmod(libmedia_p, 0o666)
    lm_bytes = bytearray(libmedia_p.read_bytes())
    assert bytes(lm_bytes[0x74390:0x74398]) == bytes.fromhex("5589e58d6424d889"), (
        f"Unexpected prologue at libmedia.so+0x74390: {lm_bytes[0x74390:0x74398].hex()}"
    )
    lm_bytes[0x74390] = 0xC3  # retl (cdecl void)
    libmedia_p.write_bytes(lm_bytes)
    print("  patched libmedia.so MediaScannerClient::setLocale -> ret (preserves UTF-8 audio titles)")

    # 2) Fix x86-16_r07 libutils.so utf8_length() (0x1c7d0, 256 bytes) which fails on 3/4-byte UTF-8
    #    (missing ecx mask update at 0x1c8c8), causing libmedia_jni.so to replace every byte >=0x80 with '?'.
    utf8_bin = WORK_DIR / "x86_native" / "utf8_length_fixed.bin"
    assert utf8_bin.exists(), f"Missing {utf8_bin}"
    utf8_code = utf8_bin.read_bytes()
    assert len(utf8_code) <= 256, f"utf8_length patch too large: {len(utf8_code)}"
    libutils_p = STAGE_SYS / "lib" / "libutils.so"
    os.chmod(libutils_p, 0o666)
    lu_bytes = bytearray(libutils_p.read_bytes())
    assert bytes(lu_bytes[0x1C7D0:0x1C7D8]) == bytes.fromhex("5531c089e557568d"), (
        f"Unexpected prologue at libutils.so+0x1c7d0: {lu_bytes[0x1c7d0:0x1c7d8].hex()}"
    )
    lu_bytes[0x1C7D0:0x1C7D0 + 256] = utf8_code.ljust(256, b"\x90")
    libutils_p.write_bytes(lu_bytes)
    print(f"  patched libutils.so utf8_length ({len(utf8_code)} bytes, RFC-3629)")

    # 3) Disable kernel autosuspend (libsuspend.so autosuspend_enable at 0x0a80 -> return 0) so locking
    #    the screen turns off display / shows Keyguard without suspending kernel-ranchu via /sys/power/state=mem.
    libsuspend_p = STAGE_SYS / "lib" / "libsuspend.so"
    os.chmod(libsuspend_p, 0o666)
    ls_bytes = bytearray(libsuspend_p.read_bytes())
    assert bytes(ls_bytes[0x0A80:0x0A88]) == bytes.fromhex("5589e553e838ffff"), (
        f"Unexpected prologue at libsuspend.so+0x0a80: {ls_bytes[0x0a80:0x0a88].hex()}"
    )
    ls_bytes[0x0A80:0x0A83] = bytes.fromhex("31c0c3")  # xor eax, eax; ret
    libsuspend_p.write_bytes(ls_bytes)
    print("  patched libsuspend.so autosuspend_enable -> return 0 (prevents VM freeze on lock)")

    # Always install native x86 replacements for FileManager JNI libs
    for fn in ("libstatFileInfo.so", "libgetSubFileList_22.so"):
        src_x = WORK_DIR / "x86_native" / fn
        if src_x.exists() and not with_houdini:
            shutil.copy2(src_x, STAGE_SYS / "lib" / fn)
    if not with_houdini:
        print("  installed native x86 libstatFileInfo.so + libgetSubFileList_22.so for FileManager")

    # Patch system APKs (Mms, SoundRecorder, Gallery2, Music, Video) cleanly
    patch_apps_for_x86(STAGE_SYS / "app")

    # Optional Intel Houdini ARM-to-x86 translation layer + Flyme ARM-only app libs
    if with_houdini:
        houdini_lib = WORK_DIR / "houdini_43" / "system" / "lib"
        houdini_344_lib = WORK_DIR / "houdini_344" / "system" / "lib"
        use_344 = (houdini_344_lib / "libhoudini.so").exists() and (houdini_344_lib / "arm").exists()
        shim = WORK_DIR / "libhoudini_shim.so"
        assert (houdini_lib / "libdvm_houdini.so").exists(), "Missing houdini_43"
        assert shim.exists(), "Missing libhoudini_shim.so"
        os.chmod(STAGE_SYS / "lib" / "libdvm.so", 0o666)
        shutil.copy2(STAGE_SYS / "lib" / "libdvm.so", STAGE_SYS / "lib" / "libdvm_orig.so")
        shutil.copy2(houdini_lib / "libdvm_houdini.so", STAGE_SYS / "lib" / "libdvm.so")
        # Redirect libdvm_houdini DT_NEEDED libnativehelper.so -> libhoudini_shim.so (both 18 bytes),
        # and libhoudini_shim.so pulls in libnativehelper.so cleanly with zero LD_PRELOAD.
        dvm_path = STAGE_SYS / "lib" / "libdvm.so"
        dvm_bytes = bytearray(dvm_path.read_bytes())
        assert dvm_bytes.count(b"libnativehelper.so\x00") == 1, "Unexpected libnativehelper.so count in libdvm_houdini.so"
        dvm_bytes = dvm_bytes.replace(b"libnativehelper.so\x00", b"libhoudini_shim.so\x00", 1)
        dvm_path.write_bytes(dvm_bytes)
        src_houdini = houdini_344_lib if use_344 else houdini_lib
        shutil.copy2(src_houdini / "libhoudini.so", STAGE_SYS / "lib" / "libhoudini.so")
        shutil.copy2(shim, STAGE_SYS / "lib" / "libhoudini_shim.so")
        # 4.3 libdvm_houdini dropped -XX:mainThreadStackSize=24K passed by 4.1 libandroid_runtime.so
        ar_path = STAGE_SYS / "lib" / "libandroid_runtime.so"
        os.chmod(ar_path, 0o666)
        ar_bytes = bytearray(ar_path.read_bytes())
        old_opt = b"-XX:mainThreadStackSize=24K\x00"
        new_opt = b"-Xgc:precise\x00".ljust(len(old_opt), b"\x00")
        assert old_opt in ar_bytes, "-XX:mainThreadStackSize=24K not found in libandroid_runtime.so"
        ar_bytes = ar_bytes.replace(old_opt, new_opt, 1)
        ar_path.write_bytes(ar_bytes)
        arm_dst = STAGE_SYS / "lib" / "arm"
        if arm_dst.exists():
            shutil.rmtree(arm_dst)
        shutil.copytree(src_houdini / "arm", arm_dst)
        # Copy ARM libchromium_net.so ONLY inside /system/lib/arm (keep x86 one in /system/lib)
        shutil.copy2(FLYME_SYS / "lib" / "libchromium_net.so", arm_dst / "libchromium_net.so")
        arm_only_libs = [
            "libsmschecker-1.0.1.so",
            "libcryptor-1.0.0.so",
            "libjni_mzinput2.so",
            "libjni_plumcore2.so",
            "libgetSubFileList_22.so",
            "libstatFileInfo.so",
            "libaudioinfo_jni.so",
            "libdlna_jni.so",
            "libjni_eglfence.so",
            "libjni_gallery_utils.so",
            "libjni_mosaic.so",
            "libBMapApiEngine.so",
            "libunrar.so",
            "liblocSDK3.so",
            "libtaglib.so",
            "libtiff.so",
            "libgoogle_recognizer_jni.so",
        ]
        for libname in arm_only_libs:
            src_l = FLYME_SYS / "lib" / libname
            if src_l.exists():
                shutil.copy2(src_l, STAGE_SYS / "lib" / libname)
                if libname in ("libtaglib.so", "libtiff.so", "liblocSDK3.so"):
                    shutil.copy2(src_l, arm_dst / libname)
        print(f"  integrated libhoudini {'3.4.4.44334' if use_344 else '2.0.5'} + shim + {len(arm_only_libs)} Flyme ARM app libs")

    symlinks = detect_x86_symlinks(STAGE_SYS)
    print(f"  detected {len(symlinks)} symlinks in staged system")
    return symlinks


def ensure_flyme_bootanimation() -> Path:
    """Build authentic Meizu MX2 Flyme 2.5.2 bootanimation.zip (800x1280 @ 30fps)
    from framework-res.apk assets using exact disassembled timing/geometry."""
    out_zip = WORK_DIR / "bootanimation_mx2.zip"
    if out_zip.exists() and out_zip.stat().st_size > 1_000_000:
        return out_zip
    import io
    import zipfile
    import numpy as np
    from PIL import Image

    fw_apk = FLYME_SYS / "framework" / "framework-res.apk"
    with zipfile.ZipFile(fw_apk) as zf:
        img_m = Image.open(io.BytesIO(zf.read("assets/images/bootanim_m.png"))).convert("RGBA")
        img_bg = Image.open(io.BytesIO(zf.read("assets/images/bootanim_circle_bg.png"))).convert("RGBA")
        img_hl = Image.open(io.BytesIO(zf.read("assets/images/bootanim_circle_hl.png"))).convert("RGBA")

    w_scr, h_scr = 800, 1280
    cx = w_scr // 2
    cy = h_scr - int(h_scr * 0.618)

    def blend_on_black(canvas: np.ndarray, layer: Image.Image, alpha_mul: float, modulate: bool) -> None:
        arr = np.asarray(layer, dtype=np.float32) / 255.0
        lh, lw, _ = arr.shape
        x0 = cx - lw // 2
        y0 = cy - lh // 2
        src_rgb = arr[:, :, :3]
        src_a = arr[:, :, 3:4]
        if modulate:
            src_rgb = src_rgb * alpha_mul
            src_a = src_a * alpha_mul
        dst = canvas[y0:y0 + lh, x0:x0 + lw]
        canvas[y0:y0 + lh, x0:x0 + lw] = src_rgb * src_a + dst * (1.0 - src_a)

    def render_frame(frame_idx: int, angle_deg: float) -> bytes:
        canvas = np.zeros((h_scr, w_scr, 3), dtype=np.float32)
        if frame_idx <= 20:
            blend_on_black(canvas, img_m, frame_idx * 0.05, True)
        else:
            blend_on_black(canvas, img_m, 1.0, False)
        if frame_idx >= 2:
            if frame_idx <= 26:
                t = frame_idx - 10
                a = max(0.7, t * 0.0625)
                scale = (1.0 + t * 0.0125) if frame_idx <= 18 else (1.10 - (frame_idx - 18) * 0.0125)
                sw = max(1, int(round(img_bg.width * scale)))
                sh = max(1, int(round(img_bg.height * scale)))
                bg_s = img_bg.resize((sw, sh), Image.Resampling.BICUBIC)
                blend_on_black(canvas, bg_s, a, a < 1.0)
            else:
                blend_on_black(canvas, img_bg, 1.0, False)
        if frame_idx >= 16:
            a = (frame_idx - 16) * 0.05 if frame_idx <= 36 else 1.0
            hl_r = img_hl.rotate(-angle_deg, resample=Image.Resampling.BICUBIC, expand=False)
            blend_on_black(canvas, hl_r, a, frame_idx <= 36)
        im = Image.fromarray(np.clip(canvas * 255.0 + 0.5, 0, 255).astype(np.uint8), mode="RGB")
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
        return buf.getvalue()

    angle = -100.0
    desc = "800 1280 30\np 1 0 part0\np 0 0 part1\n"
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("desc.txt", desc.encode("ascii"))
        for f in range(37):
            zf.writestr(f"part0/{f:05d}.png", render_frame(f, angle))
            if f >= 16:
                angle = float(int(angle + 3.0) % 360)
        for i in range(120):
            zf.writestr(f"part1/{i:05d}.png", render_frame(37 + i, angle))
            angle = float(int(angle + 3.0) % 360)
    print(f"  generated {out_zip.name} ({out_zip.stat().st_size:,} bytes)")
    return out_zip


def write_avd_files(preserve_data: bool = False) -> None:
    SYSIMG_OUT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(X86_IMG_DIR / "kernel-ranchu", SYSIMG_OUT / "kernel-ranchu")
    shutil.copy2(X86_IMG_DIR / "advancedFeatures.ini", SYSIMG_OUT / "advancedFeatures.ini")
    shutil.copy2(STAGE_SYS / "build.prop", SYSIMG_OUT / "build.prop")
    (SYSIMG_OUT / "source.properties").write_text(
        "Pkg.UserSrc=false\nPkg.Revision=7\nAndroidVersion.ApiLevel=16\n"
        "SystemImage.Abi=x86\nSystemImage.TagId=default\nSystemImage.TagDisplay=Default\n",
        encoding="ascii", newline="\n",
    )

    AVD_DIR.mkdir(parents=True, exist_ok=True)
    (AVD_HOME / f"{AVD_NAME}.ini").write_text(
        f"avd.ini.encoding=UTF-8\npath={AVD_DIR}\ntarget=android-16\n",
        encoding="ascii", newline="\n",
    )
    shutil.copy2(X86_IMG_DIR / "advancedFeatures.ini", AVD_DIR / "advancedFeatures.ini")

    if not preserve_data or not (AVD_DIR / "userdata.img").exists():
        ud = AVD_DIR / "userdata.img"
        if ud.exists():
            ud.unlink()
        subprocess.run([str(MKE2FS), "-t", "ext4", "-b", "4096", "-L", "userdata", str(ud), "131072"], check=True)
        for qd in AVD_DIR.glob("userdata-qemu*"):
            if qd.is_dir():
                shutil.rmtree(qd)
            else:
                qd.unlink()

    sd = AVD_DIR / "sdcard.img"
    if not sd.exists() and MKSDCARD.exists():
        subprocess.run([str(MKSDCARD), "-l", "SDCARD", "512M", str(sd)], check=True)

    (AVD_DIR / "config.ini").write_text(
        "abi.type=x86\n"
        "avd.ini.encoding=UTF-8\n"
        "disk.dataPartition.size=1024M\n"
        "hw.accelerometer=yes\n"
        "hw.audioInput=yes\n"
        "hw.battery=yes\n"
        "hw.camera.back=none\n"
        "hw.camera.front=none\n"
        "hw.cpu.arch=x86\n"
        "hw.cpu.ncore=4\n"
        "hw.dPad=no\n"
        "hw.device.name=mx2\n"
        "hw.gps=yes\n"
        "hw.gpu.enabled=yes\n"
        "hw.gpu.mode=angle_indirect\n"
        "hw.keyboard=yes\n"
        "hw.lcd.density=320\n"
        "hw.lcd.height=1280\n"
        "hw.lcd.width=800\n"
        "hw.mainKeys=no\n"
        "hw.ramSize=2048\n"
        "hw.sdCard=yes\n"
        "hw.sensors.orientation=yes\n"
        "hw.sensors.proximity=yes\n"
        "hw.trackBall=no\n"
        f"image.sysdir.1=system-images/android-16/default/x86/\n"
        "runtime.network.latency=none\n"
        "runtime.network.speed=full\n"
        "sdcard.size=512M\n"
        "showDeviceFrame=no\n"
        "skin.dynamic=yes\n"
        "skin.name=800x1280\n"
        "tag.display=Default\n"
        "tag.id=default\n"
        "vm.heapSize=128\n",
        encoding="ascii", newline="\n",
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preserve-data", action="store_true")
    ap.add_argument("--skip-smali", action="store_true")
    ap.add_argument("--no-latinime", action="store_true")
    ap.add_argument("--with-houdini", action="store_true")
    args = ap.parse_args()

    if args.skip_smali and PATCHED_FW.exists():
        rebuilt = {p.stem for p in PATCHED_FW.glob("*.jar")}
    else:
        rebuilt = patch_framework_smali()

    symlinks = stage_system(rebuilt, include_latinime=not args.no_latinime, with_houdini=args.with_houdini)
    write_avd_files(preserve_data=args.preserve_data)
    build_ext2_with_symlinks(STAGE_SYS, symlinks, SYSIMG_OUT / "system.img", total_mb=520, label="system")
    build_ramdisk(SYSIMG_OUT / "ramdisk.img", with_houdini=args.with_houdini)
    print("DONE building Meizu_MX2_Flyme2_x86!")


if __name__ == "__main__":
    main()
