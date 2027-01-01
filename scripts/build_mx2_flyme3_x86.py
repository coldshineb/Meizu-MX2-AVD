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
WORK_DIR = BASE_DIR / "work_flyme3"
FLYME_SYS = WORK_DIR / "flyme_ext" / "system"
FLYME_DEODEX = WORK_DIR / "flyme_deodex"
X86_IMG_DIR = WORK_DIR / "sysimg19_x86_r06" / "x86"
X86_FS = WORK_DIR / "sysimg19_x86_r06_fs"
X86_DEODEX = WORK_DIR / "x86_deodex"
X86_NATIVE = WORK_DIR / "x86_native"
X86_SMALI_FW = WORK_DIR / "x86_smali_fw"
STAGE_SYS = WORK_DIR / "staged_system_flyme3_x86"
PATCHED_SMALI = WORK_DIR / "flyme_x86_smali_fw"
PATCHED_FW = WORK_DIR / "flyme_x86_fw"
JNI_AUDIT = WORK_DIR / "jni_audit.txt"

SDK_ROOT = BASE_DIR / "sdk_mini"
SYSIMG_OUT = SDK_ROOT / "system-images" / "android-19" / "default" / "x86"
AVD_HOME = BASE_DIR / "avd_home"
AVD_NAME = "Meizu_MX2_Flyme3_x86"
AVD_DIR = AVD_HOME / f"{AVD_NAME}.avd"

# MUST use baksmali/smali 2.0.6 for API 19 (2.5.2 has a KitKat odex regression).
BAKSMALI_JAR = WORK_DIR / "tools_dex" / "baksmali-2.0.6.jar"
SMALI_JAR = WORK_DIR / "tools_dex" / "smali-2.0.6.jar"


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
ZIPALIGN = _find_sdk_tool(["build-tools/*/zipalign.exe", "build-tools/*/zipalign"], "zipalign")

# Methods handled with custom smali wrappers rather than zero/void stubs.
CUSTOM_METHODS = {
    ("Landroid/graphics/Bitmap;", "nativeSetAlphaAndPremultiplied(IZZ)V"),
    ("Landroid/net/LocalSocketImpl;", "close_native(Ljava/io/FileDescriptor;)V"),
    ("Landroid/os/MmcStatFs;", "native_read_mmc_size(I)I"),
}


def parse_jni_audit_stubs() -> list[tuple[str, str, str]]:
    """Return [(jar_name, class_desc, method_sig)] for non-webviewchromium Flyme-only natives."""
    txt = JNI_AUDIT.read_text(encoding="utf-8")
    in_section = False
    out: list[tuple[str, str, str]] = []
    pat = re.compile(r"^\s+\[([^\]]+)\]\s+(\S+)\s+->\s+(\S+)\s*$")
    for line in txt.splitlines():
        if line.startswith("=== ONLY IN FLYME 3"):
            in_section = True
            continue
        if line.startswith("=== ONLY IN X86-19"):
            break
        if not in_section:
            continue
        m = pat.match(line)
        if not m:
            continue
        jar_name, cls_desc, sig = m.group(1), m.group(2), m.group(3)
        if jar_name == "webviewchromium":
            # Replaced wholesale with x86-19's native webviewchromium.jar + libwebviewchromium.so
            continue
        if (cls_desc, sig) in CUSTOM_METHODS:
            continue
        out.append((jar_name, cls_desc, sig))
    return out


def stub_body(method_sig: str) -> str:
    ret = method_sig.rsplit(")", 1)[1]
    if ret == "V":
        return "    .locals 0\n    return-void\n"
    if ret in ("J", "D"):
        return "    .locals 2\n    const-wide/16 v0, 0x0\n    return-wide v0\n"
    if ret.startswith("L") or ret.startswith("["):
        return "    .locals 1\n    const/4 v0, 0x0\n    return-object v0\n"
    return "    .locals 1\n    const/4 v0, 0x0\n    return v0\n"


def replace_method(txt: str, sig: str, replacement: str) -> tuple[str, bool]:
    pat = re.compile(
        r"(\.method\s+(?:[^\n]*?\s+)?" + re.escape(sig) + r"\s*\n)(.*?)(\.end method)",
        re.S,
    )
    m = pat.search(txt)
    if not m:
        return txt, False
    return txt[: m.start()] + replacement + txt[m.end() :], True


def make_stub_text(header: str, sig: str) -> str:
    new_hdr = re.sub(r"\b(?:native|synchronized|declared-synchronized)\s+", "", header)
    return new_hdr + stub_body(sig) + ".end method"


def _stub_all_natives_in_smali(txt: str) -> tuple[str, int]:
    cnt = 0

    def repl(m: re.Match[str]) -> str:
        nonlocal cnt
        hdr = re.sub(r"\b(?:native|synchronized|declared-synchronized)\s+", "", m.group(1))
        sig = m.group(2)
        cnt += 1
        return hdr + stub_body(sig) + ".end method"

    pat = re.compile(
        r"(\.method\s+[^\n]*\bnative\b[^\n]*?\s+(\S+\([^)]*\)\S+)\s*\n)(?:.*?\.end method)",
        re.S,
    )
    return pat.sub(repl, txt), cnt


def _remove_load_library(txt: str, libname: str) -> str:
    pat = re.compile(
        r"const-string(?:/jumbo)?\s+[vp]\d+,\s*\""
        + re.escape(libname)
        + r"\"\s*\n(?:\s*\.line\s+\d+\s*\n)?\s*invoke-static\s*\{[^}]+\},\s*Ljava/lang/System;->loadLibrary\(Ljava/lang/String;\)V",
    )
    return pat.sub("nop", txt)


def patch_framework_smali() -> set[str]:
    stubs = parse_jni_audit_stubs()
    print(f"Loaded {len(stubs)} Flyme 3 non-webviewchromium JNI stubs from jni_audit.txt")

    by_jar_cls: dict[tuple[str, str], list[str]] = {}
    for jar_name, cls_desc, sig in stubs:
        by_jar_cls.setdefault((jar_name, cls_desc), []).append(sig)

    src_root = FLYME_DEODEX / "smali_fw"
    jars_to_rebuild = sorted({j for j, _ in by_jar_cls} | {"framework", "services"})
    print("Jars needing smali patching:", jars_to_rebuild)

    if PATCHED_SMALI.exists():
        shutil.rmtree(PATCHED_SMALI)
    PATCHED_SMALI.mkdir(parents=True, exist_ok=True)
    PATCHED_FW.mkdir(parents=True, exist_ok=True)

    for jar_name in jars_to_rebuild:
        shutil.copytree(src_root / jar_name, PATCHED_SMALI / jar_name)

    patched_count = 0
    for (jar_name, cls_desc), sigs in sorted(by_jar_cls.items()):
        fp = PATCHED_SMALI / jar_name / (cls_desc[1:-1] + ".smali")
        if not fp.exists():
            raise RuntimeError(f"Missing smali file {fp}")
        txt = fp.read_text(encoding="utf-8")
        for sig in sigs:
            pat = re.compile(
                r"(\.method\s+[^\n]*?\s+" + re.escape(sig) + r"\s*\n)(.*?)(\.end method)",
                re.S,
            )
            m = pat.search(txt)
            if not m:
                raise RuntimeError(f"Method not found: {jar_name} {cls_desc}->{sig}")
            rep = make_stub_text(m.group(1), sig)
            txt = txt[: m.start()] + rep + txt[m.end() :]
            patched_count += 1
        fp.write_text(txt, encoding="utf-8")

    # 1. Bitmap.nativeSetAlphaAndPremultiplied(IZZ)V -> Bitmap.nativeSetHasAlpha(IZ)V
    bmp_fp = PATCHED_SMALI / "framework" / "android" / "graphics" / "Bitmap.smali"
    bmp_txt = bmp_fp.read_text(encoding="utf-8")
    bmp_rep = (
        ".method private static native nativeSetHasAlpha(IZ)V\n"
        ".end method\n\n"
        ".method private static nativeSetAlphaAndPremultiplied(IZZ)V\n"
        "    .locals 0\n"
        "    invoke-static {p0, p1}, Landroid/graphics/Bitmap;->nativeSetHasAlpha(IZ)V\n"
        "    return-void\n"
        ".end method"
    )
    bmp_txt, ok = replace_method(bmp_txt, "nativeSetAlphaAndPremultiplied(IZZ)V", bmp_rep)
    assert ok, "Bitmap.nativeSetAlphaAndPremultiplied not found"
    bmp_fp.write_text(bmp_txt, encoding="utf-8")

    # 2. LocalSocketImpl.close_native(FileDescriptor) -> Libcore.os.close(FileDescriptor)
    ls_fp = PATCHED_SMALI / "framework" / "android" / "net" / "LocalSocketImpl.smali"
    ls_txt = ls_fp.read_text(encoding="utf-8")
    ls_rep = (
        ".method private close_native(Ljava/io/FileDescriptor;)V\n"
        "    .locals 1\n"
        "    .annotation system Ldalvik/annotation/Throws;\n"
        "        value = {\n"
        "            Ljava/io/IOException;\n"
        "        }\n"
        "    .end annotation\n"
        "    :try_start_0\n"
        "    sget-object v0, Llibcore/io/Libcore;->os:Llibcore/io/Os;\n"
        "    invoke-interface {v0, p1}, Llibcore/io/Os;->close(Ljava/io/FileDescriptor;)V\n"
        "    :try_end_0\n"
        "    .catch Llibcore/io/ErrnoException; {:try_start_0 .. :try_end_0} :catch_0\n"
        "    return-void\n"
        "    :catch_0\n"
        "    move-exception v0\n"
        "    invoke-virtual {v0}, Llibcore/io/ErrnoException;->rethrowAsIOException()Ljava/io/IOException;\n"
        "    move-result-object v0\n"
        "    throw v0\n"
        ".end method"
    )
    ls_txt, ok = replace_method(ls_txt, "close_native(Ljava/io/FileDescriptor;)V", ls_rep)
    assert ok, "LocalSocketImpl.close_native not found"
    ls_fp.write_text(ls_txt, encoding="utf-8")

    # 3. MmcStatFs.native_read_mmc_size(I)I -> type 0: total bytes / 512, type 1: /data bytes / 512
    mmc_fp = PATCHED_SMALI / "framework" / "android" / "os" / "MmcStatFs.smali"
    mmc_txt = mmc_fp.read_text(encoding="utf-8")
    mmc_rep = (
        ".method private static statBytes(Ljava/lang/String;)J\n"
        "    .locals 4\n"
        "    :try_start_0\n"
        "    new-instance v0, Landroid/os/StatFs;\n"
        "    invoke-direct {v0, p0}, Landroid/os/StatFs;-><init>(Ljava/lang/String;)V\n"
        "    invoke-virtual {v0}, Landroid/os/StatFs;->getBlockCountLong()J\n"
        "    move-result-wide v2\n"
        "    invoke-virtual {v0}, Landroid/os/StatFs;->getBlockSizeLong()J\n"
        "    move-result-wide v0\n"
        "    mul-long/2addr v0, v2\n"
        "    :try_end_0\n"
        "    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_0\n"
        "    return-wide v0\n"
        "    :catch_0\n"
        "    move-exception v0\n"
        "    const-wide/16 v0, 0x0\n"
        "    return-wide v0\n"
        ".end method\n\n"
        ".method private static native_read_mmc_size(I)I\n"
        "    .locals 6\n"
        "    const-string v0, \"/data\"\n"
        "    invoke-static {v0}, Landroid/os/MmcStatFs;->statBytes(Ljava/lang/String;)J\n"
        "    move-result-wide v0\n"
        "    const/4 v2, 0x1\n"
        "    if-ne p0, v2, :cond_total\n"
        "    const-wide/16 v2, 0x200\n"
        "    div-long/2addr v0, v2\n"
        "    long-to-int v0, v0\n"
        "    return v0\n"
        "    :cond_total\n"
        "    const-string v2, \"/system\"\n"
        "    invoke-static {v2}, Landroid/os/MmcStatFs;->statBytes(Ljava/lang/String;)J\n"
        "    move-result-wide v2\n"
        "    add-long/2addr v0, v2\n"
        "    const-string v2, \"/cache\"\n"
        "    invoke-static {v2}, Landroid/os/MmcStatFs;->statBytes(Ljava/lang/String;)J\n"
        "    move-result-wide v2\n"
        "    add-long/2addr v0, v2\n"
        "    const-string v2, \"/storage/sdcard\"\n"
        "    invoke-static {v2}, Landroid/os/MmcStatFs;->statBytes(Ljava/lang/String;)J\n"
        "    move-result-wide v2\n"
        "    const-wide/16 v4, 0x0\n"
        "    cmp-long v4, v2, v4\n"
        "    if-gtz v4, :cond_add_sd\n"
        "    const-string v2, \"/mnt/sdcard\"\n"
        "    invoke-static {v2}, Landroid/os/MmcStatFs;->statBytes(Ljava/lang/String;)J\n"
        "    move-result-wide v2\n"
        "    :cond_add_sd\n"
        "    add-long/2addr v0, v2\n"
        "    const-wide/16 v2, 0x200\n"
        "    div-long/2addr v0, v2\n"
        "    long-to-int v0, v0\n"
        "    return v0\n"
        ".end method"
    )
    mmc_txt, ok = replace_method(mmc_txt, "native_read_mmc_size(I)I", mmc_rep)
    assert ok, "MmcStatFs.native_read_mmc_size(I)I not found"
    mmc_fp.write_text(mmc_txt, encoding="utf-8")

    # 4. Virtual AndroidWifi backed by emulator eth0 (10.0.2.15/24) in KitKat WifiStateMachine.
    wsm_fp = PATCHED_SMALI / "framework" / "android" / "net" / "wifi" / "WifiStateMachine.smali"
    wsm_txt = wsm_fp.read_text(encoding="utf-8")
    if ".method emulateVirtualWifi(Z)V" not in wsm_txt:
        wsm_helpers = (
            "\n\n"
            ".method emulateVirtualWifi(Z)V\n"
            "    .locals 9\n"
            "    .param p1, \"enable\"    # Z\n\n"
            "    if-eqz p1, :cond_disable\n\n"
            "    const/4 v0, 0x2\n"
            "    invoke-direct {p0, v0}, Landroid/net/wifi/WifiStateMachine;->setWifiState(I)V\n\n"
            "    new-instance v0, Landroid/net/DhcpResults;\n"
            "    invoke-direct {v0}, Landroid/net/DhcpResults;-><init>()V\n\n"
            "    const-string v1, \"10.0.2.15\"\n"
            "    const/16 v2, 0x18\n"
            "    invoke-virtual {v0, v1, v2}, Landroid/net/DhcpResults;->addLinkAddress(Ljava/lang/String;I)Z\n\n"
            "    const-string v2, \"10.0.2.2\"\n"
            "    invoke-virtual {v0, v2}, Landroid/net/DhcpResults;->addGateway(Ljava/lang/String;)Z\n"
            "    invoke-virtual {v0, v2}, Landroid/net/DhcpResults;->setServerAddress(Ljava/lang/String;)Z\n\n"
            "    const-string v2, \"10.0.2.3\"\n"
            "    invoke-virtual {v0, v2}, Landroid/net/DhcpResults;->addDns(Ljava/lang/String;)Z\n"
            "    const-string v2, \"10.0.2.4\"\n"
            "    invoke-virtual {v0, v2}, Landroid/net/DhcpResults;->addDns(Ljava/lang/String;)Z\n\n"
            "    const-string v2, \"eth0\"\n"
            "    invoke-virtual {v0, v2}, Landroid/net/DhcpResults;->setInterfaceName(Ljava/lang/String;)V\n\n"
            "    const v2, 0x15180\n"
            "    invoke-virtual {v0, v2}, Landroid/net/DhcpResults;->setLeaseDuration(I)V\n\n"
            "    iput-object v0, p0, Landroid/net/wifi/WifiStateMachine;->mDhcpResults:Landroid/net/DhcpResults;\n"
            "    iget-object v2, v0, Landroid/net/DhcpResults;->linkProperties:Landroid/net/LinkProperties;\n"
            "    iput-object v2, p0, Landroid/net/wifi/WifiStateMachine;->mLinkProperties:Landroid/net/LinkProperties;\n\n"
            "    const-string v2, \"AndroidWifi\"\n"
            "    invoke-static {v2}, Landroid/net/wifi/WifiSsid;->createFromAsciiEncoded(Ljava/lang/String;)Landroid/net/wifi/WifiSsid;\n"
            "    move-result-object v2\n"
            "    const-string v8, \"02:15:b2:00:00:00\"\n\n"
            "    new-instance v4, Landroid/net/wifi/WifiInfo;\n"
            "    invoke-direct {v4}, Landroid/net/wifi/WifiInfo;-><init>()V\n"
            "    invoke-virtual {v4, v2}, Landroid/net/wifi/WifiInfo;->setSSID(Landroid/net/wifi/WifiSsid;)V\n"
            "    invoke-virtual {v4, v8}, Landroid/net/wifi/WifiInfo;->setBSSID(Ljava/lang/String;)V\n"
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
            "    new-instance v7, Ljava/util/ArrayList;\n"
            "    invoke-direct {v7}, Ljava/util/ArrayList;-><init>()V\n"
            "    new-instance v0, Landroid/net/wifi/ScanResult;\n"
            "    const-string v3, \"[ESS]\"\n"
            "    const/16 v4, -0x2d\n"
            "    const/16 v5, 0x96c\n"
            "    invoke-static {}, Landroid/os/SystemClock;->elapsedRealtime()J\n"
            "    move-result-wide v6\n"
            "    move-object v1, v2\n"
            "    move-object v2, v8\n"
            "    invoke-direct/range {v0 .. v7}, Landroid/net/wifi/ScanResult;-><init>(Landroid/net/wifi/WifiSsid;Ljava/lang/String;Ljava/lang/String;IIJ)V\n"
            "    new-instance v1, Ljava/util/ArrayList;\n"
            "    invoke-direct {v1}, Ljava/util/ArrayList;-><init>()V\n"
            "    invoke-interface {v1, v0}, Ljava/util/List;->add(Ljava/lang/Object;)Z\n"
            "    iput-object v1, p0, Landroid/net/wifi/WifiStateMachine;->mScanResults:Ljava/util/List;\n\n"
            "    iget-object v0, p0, Landroid/net/wifi/WifiStateMachine;->mNetworkInfo:Landroid/net/NetworkInfo;\n"
            "    const/4 v1, 0x1\n"
            "    invoke-virtual {v0, v1}, Landroid/net/NetworkInfo;->setIsAvailable(Z)V\n"
            "    sget-object v0, Landroid/net/NetworkInfo$DetailedState;->CONNECTED:Landroid/net/NetworkInfo$DetailedState;\n"
            "    invoke-direct {p0, v0}, Landroid/net/wifi/WifiStateMachine;->setNetworkDetailedState(Landroid/net/NetworkInfo$DetailedState;)V\n\n"
            "    const/4 v0, 0x3\n"
            "    invoke-direct {p0, v0}, Landroid/net/wifi/WifiStateMachine;->setWifiState(I)V\n"
            "    invoke-direct {p0, v1}, Landroid/net/wifi/WifiStateMachine;->sendSupplicantConnectionChangedBroadcast(Z)V\n"
            "    invoke-direct {p0, v8}, Landroid/net/wifi/WifiStateMachine;->sendNetworkStateChangeBroadcast(Ljava/lang/String;)V\n"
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
            "    new-instance v2, Landroid/net/DhcpResults;\n"
            "    invoke-direct {v2}, Landroid/net/DhcpResults;-><init>()V\n"
            "    iput-object v2, p0, Landroid/net/wifi/WifiStateMachine;->mDhcpResults:Landroid/net/DhcpResults;\n\n"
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

    wis_fp = PATCHED_SMALI / "framework" / "android" / "net" / "wifi" / "WifiStateMachine$InitialState.smali"
    wis_txt = wis_fp.read_text(encoding="utf-8")
    wis_rep = (
        ".method public processMessage(Landroid/os/Message;)Z\n"
        "    .registers 5\n"
        "    .param p1, \"message\"    # Landroid/os/Message;\n\n"
        "    const/4 v0, 0x1\n"
        "    iget v1, p1, Landroid/os/Message;->what:I\n"
        "    sparse-switch v1, :sswitch_data_v\n"
        "    const/4 v0, 0x0\n"
        "    :goto_ret\n"
        "    return v0\n\n"
        "    :sswitch_start\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$InitialState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    invoke-virtual {v1, v0}, Landroid/net/wifi/WifiStateMachine;->emulateVirtualWifi(Z)V\n"
        "    goto :goto_ret\n\n"
        "    :sswitch_stop\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$InitialState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    const/4 v2, 0x0\n"
        "    invoke-virtual {v1, v2}, Landroid/net/wifi/WifiStateMachine;->emulateVirtualWifi(Z)V\n"
        "    goto :goto_ret\n\n"
        "    :sswitch_scan\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$InitialState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    invoke-virtual {v1}, Landroid/net/wifi/WifiStateMachine;->handleVirtualScan()V\n"
        "    goto :goto_ret\n\n"
        "    :sswitch_cfg\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$InitialState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    invoke-virtual {v1, p1}, Landroid/net/wifi/WifiStateMachine;->replyVirtualConfiguredNetworks(Landroid/os/Message;)V\n"
        "    goto :goto_ret\n\n"
        "    :sswitch_ping\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$InitialState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    invoke-virtual {v1, p1}, Landroid/net/wifi/WifiStateMachine;->replyVirtualPing(Landroid/os/Message;)V\n"
        "    goto :goto_ret\n\n"
        "    :sswitch_conn\n"
        "    iget-object v1, p0, Landroid/net/wifi/WifiStateMachine$InitialState;->this$0:Landroid/net/wifi/WifiStateMachine;\n"
        "    invoke-virtual {v1, p1}, Landroid/net/wifi/WifiStateMachine;->replyVirtualConnect(Landroid/os/Message;)V\n"
        "    goto :goto_ret\n\n"
        "    nop\n"
        "    :sswitch_data_v\n"
        "    .sparse-switch\n"
        "        0x2000b -> :sswitch_start\n"
        "        0x2000c -> :sswitch_stop\n"
        "        0x20033 -> :sswitch_ping\n"
        "        0x2003b -> :sswitch_cfg\n"
        "        0x20047 -> :sswitch_scan\n"
        "        0x25001 -> :sswitch_conn\n"
        "    .end sparse-switch\n"
        ".end method"
    )
    wis_txt, ok = replace_method(wis_txt, "processMessage(Landroid/os/Message;)Z", wis_rep)
    assert ok, "WifiStateMachine$InitialState.processMessage not found"
    wis_fp.write_text(wis_txt, encoding="utf-8")

    # 5. Declare Vpn.jniProtect(ILjava/lang/String;)V expected by x86-19 libandroid_servers.so
    vpn_fp = PATCHED_SMALI / "services" / "com" / "android" / "server" / "connectivity" / "Vpn.smali"
    vpn_txt = vpn_fp.read_text(encoding="utf-8")
    if "jniProtect(ILjava/lang/String;)V" not in vpn_txt:
        vpn_txt += "\n.method private native jniProtect(ILjava/lang/String;)V\n.end method\n"
        vpn_fp.write_text(vpn_txt, encoding="utf-8")

    # 5b. Disable Flyme's ActionbarAnimator transition: ActionbarAnimator.prepareTarget() dereferences
    #     mSurface (uninitialized / tied to stubbed SurfaceControl.setTargetSurface/getIdentity),
    #     causing WindowManagerService.performLayoutAndPlaceSurfacesLocked() to throw NPE and freeze
    #     Launcher EXITING on screen whenever launching apps like Settings.
    at_fp = PATCHED_SMALI / "services" / "com" / "android" / "server" / "wm" / "AppTransition.smali"
    at_txt = at_fp.read_text(encoding="utf-8")
    at_sig = (
        "getActionBarAnimator(Landroid/view/SurfaceSession;Lcom/android/server/wm/AppWindowToken;"
        "Landroid/view/animation/Animation;IZZI)Lcom/android/server/wm/ActionbarAnimator;"
    )
    at_rep = (
        f".method {at_sig}\n"
        "    .registers 8\n"
        "    const/4 v0, 0x0\n"
        "    return-object v0\n"
        ".end method"
    )
    at_txt, ok = replace_method(at_txt, at_sig, at_rep)
    assert ok, "AppTransition.getActionBarAnimator not found"
    at_fp.write_text(at_txt, encoding="utf-8")

    # 6. Align Bitmap$Config enum nativeInt/sConfigs with x86-19 (Android 4.4.2 Skia has 7 slots, ARGB_8888=6)
    bc_src = X86_SMALI_FW / "framework" / "android" / "graphics" / "Bitmap$Config.smali"
    bc_dst = PATCHED_SMALI / "framework" / "android" / "graphics" / "Bitmap$Config.smali"
    shutil.copy2(bc_src, bc_dst)

    # 7. Strip libwebcore / libchromium_net loadLibrary calls in legacy android.webview.JniUtil.<clinit>
    #    so callers (Email, Exchange, BrowserProvider2) never crash with UnsatisfiedLinkError: webcore.
    ju_fp = PATCHED_SMALI / "framework" / "android" / "webview" / "JniUtil.smali"
    if ju_fp.exists():
        ju_txt = ju_fp.read_text(encoding="utf-8")
        ju_txt = re.sub(
            r'const-string(?:/jumbo)?\s+[vp]\d+,\s*"(?:webcore|chromium_net)"\s*\n'
            r'(?:\s*\.line\s+\d+\s*\n)?'
            r'\s*invoke-static\s*\{[^}]+\},\s*Ljava/lang/System;->loadLibrary\(Ljava/lang/String;\)V',
            "nop",
            ju_txt,
        )
        ju_fp.write_text(ju_txt, encoding="utf-8")

    print(
        f"Patched {patched_count} Flyme 3 native stubs + Bitmap.nativeSetAlphaAndPremultiplied "
        "+ Bitmap$Config(x86-19) + JniUtil + LocalSocketImpl.close_native + MmcStatFs(type) + Virtual AndroidWifi + Vpn.jniProtect."
    )

    for jar_name in jars_to_rebuild:
        dex_out = PATCHED_FW / f"{jar_name}.dex"
        jar_in = FLYME_DEODEX / "framework" / f"{jar_name}.jar"
        jar_out = PATCHED_FW / f"{jar_name}.jar"
        r = subprocess.run(
            ["java", "-Xmx768m", "-jar", str(SMALI_JAR), "-a", "19", str(PATCHED_SMALI / jar_name), "-o", str(dex_out)],
            capture_output=True,
            text=True,
        )
        if r.returncode != 0:
            raise RuntimeError(f"smali-2.0.6 failed for {jar_name}:\n{r.stderr}\n{r.stdout}")
        with zipfile.ZipFile(jar_in, "r") as zin, zipfile.ZipFile(jar_out, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == "classes.dex":
                    continue
                zout.writestr(item, zin.read(item.filename))
            zout.write(dex_out, "classes.dex")
        print(f"  rebuilt {jar_out.name} ({jar_out.stat().st_size:,} bytes)")
    return set(jars_to_rebuild)


def _rebuild_apk_from_smali(name: str, src_apk: Path, smali_dir: Path, out_apk: Path) -> None:
    dex_p = WORK_DIR / f"patch_{name}.dex"
    tmp_p = WORK_DIR / f"patch_{name}.unaligned.apk"
    r = subprocess.run(
        ["java", "-Xmx768m", "-jar", str(SMALI_JAR), "-a", "19", str(smali_dir), "-o", str(dex_p)],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"smali-2.0.6 failed for {name}:\n{r.stderr}\n{r.stdout}")
    with zipfile.ZipFile(src_apk, "r") as zin, zipfile.ZipFile(tmp_p, "w") as zout:
        for item in zin.infolist():
            if item.filename == "classes.dex":
                continue
            zout.writestr(item, zin.read(item.filename), compress_type=item.compress_type)
        zout.write(dex_p, "classes.dex", compress_type=zipfile.ZIP_DEFLATED)
    if out_apk.exists():
        out_apk.unlink()
    subprocess.run([str(ZIPALIGN), "-f", "4", str(tmp_p), str(out_apk)], check=True)
    tmp_p.unlink()
    dex_p.unlink()


def patch_apps_for_x86(stage_app_dir: Path) -> None:
    cache_dir = WORK_DIR / "flyme_x86_app"
    cache_dir.mkdir(parents=True, exist_ok=True)
    smali_work = WORK_DIR / "flyme_x86_smali_apps"
    smali_work.mkdir(parents=True, exist_ok=True)

    # 1. FileManager.apk (stub unrar only; statFileInfo & getSubFileList are native x86!)
    fm_out = cache_dir / "FileManager.apk"
    if not fm_out.exists():
        sd = smali_work / "FileManager"
        if sd.exists():
            shutil.rmtree(sd)
        shutil.copytree(FLYME_DEODEX / "smali_app" / "FileManager", sd)
        fp = sd / "com" / "meizu" / "filemanager" / "unzip" / "UnzipService.smali"
        t = _remove_load_library(fp.read_text(encoding="utf-8"), "unrar")
        t, n_st = _stub_all_natives_in_smali(t)
        fp.write_text(t, encoding="utf-8")
        print(f"  FileManager: stubbed {n_st} unrar natives")
        _rebuild_apk_from_smali("FileManager", FLYME_DEODEX / "app" / "FileManager.apk", sd, fm_out)
    shutil.copy2(fm_out, stage_app_dir / "FileManager.apk")

    # 2. Gallery2.apk (stub all ARM-only libs & natives)
    g_out = cache_dir / "Gallery2.apk"
    if not g_out.exists():
        sd = smali_work / "Gallery2"
        if sd.exists():
            shutil.rmtree(sd)
        shutil.copytree(FLYME_DEODEX / "smali_app" / "Gallery2", sd)
        g_libs = {"jni_gallery_utils", "RefocusModule", "jni_filtershow_filters", "dlna_jni", "panorama"}
        total_st = 0
        for sp in sd.rglob("*.smali"):
            t = sp.read_text(encoding="utf-8", errors="replace")
            changed = False
            for lb in g_libs:
                if f'"{lb}"' in t and "loadLibrary" in t:
                    t2 = _remove_load_library(t, lb)
                    if t2 != t:
                        t = t2
                        changed = True
            if " native " in t:
                t2, cnt = _stub_all_natives_in_smali(t)
                if cnt:
                    t = t2
                    total_st += cnt
                    changed = True
            if changed:
                sp.write_text(t, encoding="utf-8")
        print(f"  Gallery2: stubbed {total_st} ARM natives")
        _rebuild_apk_from_smali("Gallery2", FLYME_DEODEX / "app" / "Gallery2.apk", sd, g_out)
    shutil.copy2(g_out, stage_app_dir / "Gallery2.apk")

    # 3. Music.apk (raw non-odexed APK containing ARM dlna_jni/audioinfo_jni/Face + SpellMap)
    m_out = cache_dir / "Music.apk"
    if not m_out.exists():
        sd = smali_work / "Music"
        if sd.exists():
            shutil.rmtree(sd)
        subprocess.run(
            ["java", "-Xmx512m", "-jar", str(BAKSMALI_JAR), "-a", "19", str(FLYME_SYS / "app" / "Music.apk"), "-o", str(sd)],
            check=True,
        )
        m_libs = {"dlna_jni", "Face", "audioinfo_jni"}
        total_st = 0
        for rel in (
            "com/meizu/media/common/service/DlnaService.smali",
            "com/meizu/media/common/utils/SfbEngine.smali",
            "com/meizu/media/music/util/MusicUtils.smali",
            "com/tencent/mm/platformtools/SpellMap.smali",
        ):
            fp = sd / rel
            if not fp.exists():
                continue
            t = fp.read_text(encoding="utf-8")
            for lb in m_libs:
                t = _remove_load_library(t, lb)
            t, cnt = _stub_all_natives_in_smali(t)
            total_st += cnt
            fp.write_text(t, encoding="utf-8")
        print(f"  Music: stubbed {total_st} ARM natives")
        _rebuild_apk_from_smali("Music", FLYME_SYS / "app" / "Music.apk", sd, m_out)
    shutil.copy2(m_out, stage_app_dir / "Music.apk")

    # 4. Video.apk (raw non-odexed APK containing ARM dlna_jni/Face)
    v_out = cache_dir / "Video.apk"
    if not v_out.exists():
        sd = smali_work / "Video"
        if sd.exists():
            shutil.rmtree(sd)
        subprocess.run(
            ["java", "-Xmx512m", "-jar", str(BAKSMALI_JAR), "-a", "19", str(FLYME_SYS / "app" / "Video.apk"), "-o", str(sd)],
            check=True,
        )
        v_libs = {"dlna_jni", "Face"}
        total_st = 0
        for rel in (
            "com/meizu/media/common/service/DlnaService.smali",
            "com/meizu/media/common/utils/SfbEngine.smali",
        ):
            fp = sd / rel
            if not fp.exists():
                continue
            t = fp.read_text(encoding="utf-8")
            for lb in v_libs:
                t = _remove_load_library(t, lb)
            t, cnt = _stub_all_natives_in_smali(t)
            total_st += cnt
            fp.write_text(t, encoding="utf-8")
        print(f"  Video: stubbed {total_st} ARM natives")
        _rebuild_apk_from_smali("Video", FLYME_SYS / "app" / "Video.apk", sd, v_out)
    shutil.copy2(v_out, stage_app_dir / "Video.apk")

    # 5. MzCloudService.apk (silence ARMv7 pjsipjni "Can't load native library. CPU arch invalid for this build" Toast)
    c_out = cache_dir / "MzCloudService.apk"
    if not c_out.exists():
        sd = smali_work / "MzCloudService"
        if sd.exists():
            shutil.rmtree(sd)
        shutil.copytree(FLYME_DEODEX / "smali_app" / "MzCloudService", sd)
        pj_fp = sd / "com" / "csipsimple" / "pjsip" / "PjSipService.smali"
        if pj_fp.exists():
            t = pj_fp.read_text(encoding="utf-8")
            rep = (
                ".method public tryToLoadStack()Z\n"
                "    .registers 2\n"
                "    const/4 v0, 0x0\n"
                "    iput-boolean v0, p0, Lcom/csipsimple/pjsip/PjSipService;->hasSipStack:Z\n"
                "    const/4 v0, 0x1\n"
                "    iput-boolean v0, p0, Lcom/csipsimple/pjsip/PjSipService;->sipStackIsCorrupted:Z\n"
                "    const/4 v0, 0x0\n"
                "    return v0\n"
                ".end method"
            )
            t, ok = replace_method(t, "tryToLoadStack()Z", rep)
            assert ok, "PjSipService.tryToLoadStack()Z not found"
            pj_fp.write_text(t, encoding="utf-8")
            print("  MzCloudService: silenced ARM pjsipjni CPU-arch toast")
        _rebuild_apk_from_smali("MzCloudService", FLYME_DEODEX / "app" / "MzCloudService.apk", sd, c_out)
    shutil.copy2(c_out, stage_app_dir / "MzCloudService.apk")

    stage_priv_dir = stage_app_dir.parent / "priv-app"

    # 6. Settings.apk (fix BluetoothSettings NPE when emulator has no Bluetooth adapter)
    st_out = cache_dir / "Settings.apk"
    if not st_out.exists():
        sd = smali_work / "Settings"
        if sd.exists():
            shutil.rmtree(sd)
        shutil.copytree(FLYME_DEODEX / "smali_priv_app" / "Settings", sd)
        bt_fp = sd / "com" / "android" / "settings" / "bluetooth" / "BluetoothSettings.smali"
        bt_txt = bt_fp.read_text(encoding="utf-8")
        bs_onresume = (
            ".method public onResume()V\n"
            "    .registers 2\n"
            "    iget-object v0, p0, Lcom/android/settings/bluetooth/BluetoothSettings;->mBluetoothEnabler:Lcom/android/settings/bluetooth/BluetoothEnablerExt;\n"
            "    if-eqz v0, :cond_enabler_done\n"
            "    invoke-virtual {v0}, Lcom/android/settings/bluetooth/BluetoothEnablerExt;->resume()V\n"
            "    :cond_enabler_done\n"
            "    iget-object v0, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mLocalAdapter:Lcom/android/settings/bluetooth/LocalBluetoothAdapter;\n"
            "    if-eqz v0, :cond_no_bt\n"
            "    invoke-virtual {v0}, Lcom/android/settings/bluetooth/LocalBluetoothAdapter;->getBluetoothState()I\n"
            "    move-result v0\n"
            "    invoke-direct {p0, v0}, Lcom/android/settings/bluetooth/BluetoothSettings;->updateContent(I)V\n"
            "    :cond_no_bt\n"
            "    invoke-super {p0}, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->onResume()V\n"
            "    return-void\n"
            ".end method"
        )
        bt_txt, ok = replace_method(bt_txt, "onResume()V", bs_onresume)
        assert ok, "BluetoothSettings.onResume()V not found"
        uc_old = (
            ".method private updateContent(I)V\n"
            "    .registers 8\n"
            "    .param p1, \"bluetoothState\"    # I\n\n"
            "    .prologue"
        )
        uc_new = (
            ".method private updateContent(I)V\n"
            "    .registers 8\n"
            "    .param p1, \"bluetoothState\"    # I\n\n"
            "    .prologue\n"
            "    iget-object v0, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mLocalAdapter:Lcom/android/settings/bluetooth/LocalBluetoothAdapter;\n"
            "    if-eqz v0, :cond_bt_ok\n"
            "    return-void\n"
            "    :cond_bt_ok\n"
            "    iget-object v0, p0, Lcom/android/settings/bluetooth/BluetoothSettings;->localBT:Lcom/android/settings/bluetooth/LocalBluetoothAdapter;\n"
            "    if-eqz v0, :cond_bt_ok2\n"
            "    return-void\n"
            "    :cond_bt_ok2\n"
            "    iget-object v0, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mLocalManager:Lcom/android/settings/bluetooth/LocalBluetoothManager;\n"
            "    if-nez v0, :cond_bt_ok3\n"
            "    return-void\n"
            "    :cond_bt_ok3"
        )
        # Note: if-eqz jumps when NULL, so use if-nez to continue!
        uc_new = uc_new.replace("if-eqz v0, :cond_bt_ok\n", "if-nez v0, :cond_bt_ok\n").replace(
            "if-eqz v0, :cond_bt_ok2\n", "if-nez v0, :cond_bt_ok2\n"
        )
        assert uc_old in bt_txt, "BluetoothSettings.updateContent(I)V header not found"
        bt_txt = bt_txt.replace(uc_old, uc_new, 1)
        bt_fp.write_text(bt_txt, encoding="utf-8")

        dl_fp = sd / "com" / "android" / "settings" / "bluetooth" / "DeviceListPreferenceFragment.smali"
        dl_txt = dl_fp.read_text(encoding="utf-8")
        old_pause = (
            "    iget-object v0, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mLocalAdapter:Lcom/android/settings/bluetooth/LocalBluetoothAdapter;\n\n"
            "    invoke-virtual {v0}, Lcom/android/settings/bluetooth/LocalBluetoothAdapter;->isDiscovering()Z"
        )
        new_pause = (
            "    iget-object v0, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mLocalAdapter:Lcom/android/settings/bluetooth/LocalBluetoothAdapter;\n"
            "    if-nez v0, :cond_has_la_p\n"
            "    goto :goto_7\n"
            "    :cond_has_la_p\n"
            "    invoke-virtual {v0}, Lcom/android/settings/bluetooth/LocalBluetoothAdapter;->isDiscovering()Z"
        )
        assert old_pause in dl_txt, "DeviceListPreferenceFragment.onPause mLocalAdapter check not found"
        dl_txt = dl_txt.replace(old_pause, new_pause, 1)
        dl_txt, ok = replace_method(
            dl_txt,
            "startScanning()V",
            ".method startScanning()V\n"
            "    .registers 3\n"
            "    iget-object v1, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mLocalAdapter:Lcom/android/settings/bluetooth/LocalBluetoothAdapter;\n"
            "    if-eqz v1, :cond_end\n"
            "    const/16 v0, 0xc\n"
            "    invoke-virtual {v1}, Lcom/android/settings/bluetooth/LocalBluetoothAdapter;->getBluetoothState()I\n"
            "    move-result v1\n"
            "    if-ne v0, v1, :cond_end\n"
            "    iget-object v0, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mLocalAdapter:Lcom/android/settings/bluetooth/LocalBluetoothAdapter;\n"
            "    const/4 v1, 0x1\n"
            "    invoke-virtual {v0, v1}, Lcom/android/settings/bluetooth/LocalBluetoothAdapter;->startScanning(Z)V\n"
            "    :cond_end\n"
            "    return-void\n"
            ".end method",
        )
        assert ok, "DeviceListPreferenceFragment.startScanning()V not found"
        dl_txt, ok = replace_method(
            dl_txt,
            "stopScanning()V",
            ".method stopScanning()V\n"
            "    .registers 2\n"
            "    iget-object v0, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mLocalAdapter:Lcom/android/settings/bluetooth/LocalBluetoothAdapter;\n"
            "    if-eqz v0, :cond_end\n"
            "    invoke-virtual {v0}, Lcom/android/settings/bluetooth/LocalBluetoothAdapter;->stopScanning()V\n"
            "    :cond_end\n"
            "    return-void\n"
            ".end method",
        )
        assert ok, "DeviceListPreferenceFragment.stopScanning()V not found"
        dl_menu = (
            ".method public onCreateOptionsMenu(Landroid/view/Menu;Landroid/view/MenuInflater;)V\n"
            "    .registers 6\n"
            "    const v0, 0x7f100001\n"
            "    invoke-virtual {p2, v0, p1}, Landroid/view/MenuInflater;->inflate(ILandroid/view/Menu;)V\n"
            "    const v0, 0x7f08030b\n"
            "    invoke-interface {p1, v0}, Landroid/view/Menu;->findItem(I)Landroid/view/MenuItem;\n"
            "    move-result-object v0\n"
            "    iput-object v0, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mMenuSearchItem:Landroid/view/MenuItem;\n"
            "    iget-object v1, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mMenuSearchItem:Landroid/view/MenuItem;\n"
            "    if-nez v1, :cond_has_item\n"
            "    return-void\n"
            "    :cond_has_item\n"
            "    iget-object v0, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mLocalManager:Lcom/android/settings/bluetooth/LocalBluetoothManager;\n"
            "    if-eqz v0, :cond_dis\n"
            "    iget-object v2, p0, Lcom/android/settings/bluetooth/DeviceListPreferenceFragment;->mLocalAdapter:Lcom/android/settings/bluetooth/LocalBluetoothAdapter;\n"
            "    if-eqz v2, :cond_dis\n"
            "    invoke-virtual {v0}, Lcom/android/settings/bluetooth/LocalBluetoothManager;->getShouldHideBtStatus()Z\n"
            "    move-result v0\n"
            "    if-nez v0, :cond_dis\n"
            "    invoke-virtual {v2}, Lcom/android/settings/bluetooth/LocalBluetoothAdapter;->getState()I\n"
            "    move-result v0\n"
            "    const/16 v2, 0xc\n"
            "    if-ne v0, v2, :cond_dis\n"
            "    const/4 v0, 0x1\n"
            "    goto :goto_set\n"
            "    :cond_dis\n"
            "    const/4 v0, 0x0\n"
            "    :goto_set\n"
            "    invoke-interface {v1, v0}, Landroid/view/MenuItem;->setEnabled(Z)Landroid/view/MenuItem;\n"
            "    return-void\n"
            ".end method"
        )
        dl_txt, ok = replace_method(
            dl_txt, "onCreateOptionsMenu(Landroid/view/Menu;Landroid/view/MenuInflater;)V", dl_menu
        )
        assert ok, "DeviceListPreferenceFragment.onCreateOptionsMenu not found"
        dl_fp.write_text(dl_txt, encoding="utf-8")
        print("  Settings: fixed BluetoothSettings null-adapter crashes")
        _rebuild_apk_from_smali("Settings", FLYME_DEODEX / "priv-app" / "Settings.apk", sd, st_out)
    shutil.copy2(st_out, stage_priv_dir / "Settings.apk")

    # 7. ContactsProvider.apk (fix first-boot PhotoStore mkdirs() race causing android.process.acore crash)
    cp_out = cache_dir / "ContactsProvider.apk"
    if not cp_out.exists():
        sd = smali_work / "ContactsProvider"
        if sd.exists():
            shutil.rmtree(sd)
        shutil.copytree(FLYME_DEODEX / "smali_priv_app" / "ContactsProvider", sd)
        ps_fp = sd / "com" / "android" / "providers" / "contacts" / "PhotoStore.smali"
        ps_txt = ps_fp.read_text(encoding="utf-8")
        old_ps = (
            "    invoke-virtual {v0}, Ljava/io/File;->mkdirs()Z\n\n"
            "    move-result v0\n\n"
            "    if-nez v0, :cond_4b"
        )
        new_ps = (
            "    invoke-virtual {v0}, Ljava/io/File;->mkdirs()Z\n\n"
            "    move-result v0\n\n"
            "    if-nez v0, :cond_4b\n\n"
            "    iget-object v0, p0, Lcom/android/providers/contacts/PhotoStore;->mStorePath:Ljava/io/File;\n"
            "    invoke-virtual {v0}, Ljava/io/File;->exists()Z\n"
            "    move-result v0\n"
            "    if-nez v0, :cond_4b"
        )
        assert old_ps in ps_txt, "PhotoStore mkdirs race block not found"
        ps_txt = ps_txt.replace(old_ps, new_ps, 1)
        ps_fp.write_text(ps_txt, encoding="utf-8")
        print("  ContactsProvider: fixed PhotoStore mkdirs race")
        _rebuild_apk_from_smali(
            "ContactsProvider", FLYME_DEODEX / "priv-app" / "ContactsProvider.apk", sd, cp_out
        )
    shutil.copy2(cp_out, stage_priv_dir / "ContactsProvider.apk")

    # 8. Provide missing UI sound KeypressInvalid.ogg to eliminate SoundPool boot error
    ui_dir = stage_app_dir.parent / "media" / "audio" / "ui"
    kp_src = ui_dir / "KeypressStandard.ogg"
    kp_dst = ui_dir / "KeypressInvalid.ogg"
    if kp_src.exists() and not kp_dst.exists():
        shutil.copy2(kp_src, kp_dst)
        print("  media: added missing KeypressInvalid.ogg")


def patch_build_prop(bp_path: Path) -> None:
    skip_prefixes = (
        "ro.product.cpu.abi",
        "ro.product.device",
        "ro.product.board",
        "ro.board.platform",
        "ro.kernel.android.checkjni",
        "dalvik.vm.checkjni",
        "ro.debuggable",
        "persist.sys.usb.config",
        "rild.lib",
        "persist.sys.timezone",
        "persist.sys.language",
        "persist.sys.country",
        "ro.setupwizard.mode",
        "debug.sf.hw",
        "ro.hwui.",
        "debug.hwui.",
        "dalvik.vm.heap",
        "ro.config.low_ram",
        "persist.sys.scrollingcache",
    )
    lines = []
    for raw in bp_path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if any(s.startswith(p) for p in skip_prefixes):
            continue
        lines.append(raw)

    lines += [
        "",
        "# --- Flyme 3.8.5A x86 QEMU2/GVM overrides ---",
        "ro.product.cpu.abi=x86",
        "ro.product.cpu.abi2=armeabi-v7a",
        "ro.product.cpu.upgradeabi=armeabi",
        "ro.config.personality=compat_layout",
        "ro.product.device=generic_x86",
        "ro.product.board=",
        "ro.board.platform=",
        "dalvik.vm.checkjni=false",
        "ro.kernel.android.checkjni=0",
        "ro.debuggable=1",
        "persist.sys.usb.config=adb",
        "rild.libpath=/system/lib/libreference-ril.so",
        "rild.libargs=-d /dev/ttyS0",
        "ro.config.low_ram=false",
        "dalvik.vm.heapstartsize=16m",
        "dalvik.vm.heapgrowthlimit=192m",
        "dalvik.vm.heapsize=384m",
        "dalvik.vm.heaptargetutilization=0.75",
        "dalvik.vm.heapminfree=2m",
        "dalvik.vm.heapmaxfree=8m",
        "debug.sf.hw=1",
        "debug.hwui.render_dirty_regions=false",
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
        "qemu.hw.mainkeys=1",
    ]
    bp_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def read_cpio(raw: bytes) -> list[tuple[dict, bytes, bytes]]:
    entries = []
    i = 0
    while i < len(raw) - 6 and raw[i : i + 6] == b"070701":
        fields = [int(raw[i + 6 + k * 8 : i + 14 + k * 8], 16) for k in range(13)]
        ino, mode, uid, gid, nlink, mtime, fsz, devmaj, devmin, rdevmaj, rdevmin, namesz, _ = fields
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
    pad512 = (-len(out)) & 511
    if pad512:
        out.extend(b"\x00" * pad512)
    return bytes(out)


def build_ramdisk(out_path: Path) -> None:
    raw = gzip.decompress((X86_IMG_DIR / "ramdisk.img").read_bytes())
    entries = read_cpio(raw)
    new_entries = []
    saw_env = saw_init = saw_ranchu = False
    for meta, name_b, data in entries:
        if meta["name"] == "init.environ.rc":
            txt = data.decode("utf-8", "replace")
            if "meizu2_jcifs.jar" not in txt:
                assert "/system/framework/webviewchromium.jar" in txt, "BOOTCLASSPATH missing webviewchromium.jar"
                txt = txt.replace(
                    "/system/framework/webviewchromium.jar",
                    "/system/framework/webviewchromium.jar:/system/framework/meizu2_jcifs.jar",
                    1,
                )
            data = txt.encode("utf-8")
            saw_env = True
        elif meta["name"] == "init.rc":
            txt = data.decode("utf-8", "replace")
            extra = (
                "\n    # Flyme 3.8.5A theme, samba, and emulated storage dirs (numeric UID/GID 2003 = theme)\n"
                "    mkdir /data/mtheme 0771 2003 2003\n"
                "    chown 2003 2003 /data/mtheme\n"
                "    chmod 0771 /data/mtheme\n"
                "    mkdir /data/media 0770 media_rw media_rw\n"
                "    mkdir /data/system/samba 0775 system system\n"
                "    mkdir /data/misc/samba 0775 system system\n"
                "    mkdir /data/misc/samba/remote 0775 system system\n"
                "    mkdir /data/misc/samba/lib 0775 system system\n"
                "    mkdir /data/misc/samba/private 0775 system system\n"
                "    mkdir /data/misc/samba/tmp 0775 system system\n"
                "    mkdir /data/misc/samba/var 0775 system system\n"
            )
            marker = "    mkdir /data/misc 01771 system misc"
            assert marker in txt, "marker not found in init.rc"
            txt = txt.replace(marker, marker + extra, 1)
            data = txt.encode("utf-8")
            saw_init = True
        elif meta["name"] == "init.ranchu.rc":
            txt = data.decode("utf-8", "replace")
            old_st = (
                "    mkdir /mnt/media_rw/sdcard 0700 media_rw media_rw\n"
                "    mkdir /storage/sdcard 0555 root root\n"
                "\n"
                "    export EXTERNAL_STORAGE /storage/sdcard\n"
                "\n"
                "    # Support legacy paths\n"
                "    symlink /storage/sdcard /sdcard\n"
                "    symlink /storage/sdcard /mnt/sdcard\n"
            )
            new_st = (
                "    mkdir /mnt/shell/emulated 0700 shell shell\n"
                "    mkdir /storage/emulated 0555 root root\n"
                "    mkdir /mnt/media_rw/sdcard 0700 media_rw media_rw\n"
                "    mkdir /storage/sdcard 0555 root root\n"
                "\n"
                "    export EXTERNAL_STORAGE /storage/emulated/legacy\n"
                "    export EMULATED_STORAGE_SOURCE /mnt/shell/emulated\n"
                "    export EMULATED_STORAGE_TARGET /storage/emulated\n"
                "\n"
                "    # Support legacy paths\n"
                "    symlink /storage/emulated/legacy /sdcard\n"
                "    symlink /storage/emulated/legacy /mnt/sdcard\n"
                "    symlink /storage/emulated/legacy /storage/sdcard0\n"
                "\n"
                "    # Backwards-compat property override for Flyme 3\n"
            )
            assert old_st in txt, "storage block not found in init.ranchu.rc"
            txt = txt.replace(old_st, new_st, 1)
            # Add FUSE sdcard daemon backed by /data/media (matches Flyme 3 emulated storage_list.xml)
            txt += (
                "\n# Virtual internal storage at /storage/emulated backed by /data/media\n"
                "service sdcard /system/bin/sdcard -u 1023 -g 1023 -l /data/media /mnt/shell/emulated\n"
                "    class late_start\n"
            )
            data = txt.encode("utf-8")
            saw_ranchu = True
        new_entries.append((meta, name_b, data))
    assert saw_env and saw_init and saw_ranchu, f"ramdisk missing files: env={saw_env}, init={saw_init}, ranchu={saw_ranchu}"
    packed = write_cpio(new_entries)
    out_path.write_bytes(gzip.compress(packed, compresslevel=6))
    print(f"Built ramdisk {out_path} ({out_path.stat().st_size:,} bytes)")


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
    }
    if rel_posix in exact:
        return exact[rel_posix]
    if rel_posix.startswith(("bin/", "xbin/")):
        return 0o100755, 0, 2000
    if rel_posix.startswith("etc/ppp/"):
        return 0o100555, 0, 0
    return 0o100644, 0, 0


def build_ext2_with_symlinks(
    src_dir: Path, symlinks: dict[str, str], out_img: Path, total_mb: int = 800, label: str = "system"
) -> None:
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
            ind = alloc_block()
            meta_blks += 1
            arr = [0] * ptrs_per_blk
            take = min(ptrs_per_blk, n_data_blks - idx)
            arr[:take] = ptrs[idx : idx + take]
            write_blk(f, ind, struct.pack(f"<{ptrs_per_blk}I", *arr))
            iblocks[12] = ind
            idx += take
        if idx < n_data_blks:
            dind = alloc_block()
            meta_blks += 1
            darr = [0] * ptrs_per_blk
            di = 0
            while idx < n_data_blks and di < ptrs_per_blk:
                sub = alloc_block()
                meta_blks += 1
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
        struct.pack_into(
            "<HHIIIIIHHIII", buf, 0, mode & 0xFFFF, uid & 0xFFFF, size & 0xFFFFFFFF,
            now, now, now, 0, gid & 0xFFFF, links, i_blocks_512, 0, 0,
        )
        struct.pack_into("<15I", buf, 40, *iblocks)
        struct.pack_into("<I", buf, 108, (size >> 32) & 0xFFFFFFFF)
        struct.pack_into("<HH", buf, 120, (uid >> 16) & 0xFFFF, (gid >> 16) & 0xFFFF)
        # i_extra_isize MUST be 28 (0x1c), NOT 128 (INODE_SIZE - 128), or Linux 3.10 ext4_iget reads past the
        # 256-byte inode boundary and triggers a kernel page-fault panic (CR2 = vmalloc end).
        struct.pack_into("<H", buf, 128, 28)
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
            gdt.extend(
                struct.pack(
                    "<IIIHHHHIII", bb_blk, ib_blk, it_blk,
                    group_free_blocks[g], group_free_inodes[g], group_used_dirs[g],
                    0, 0, 0, 0,
                )
            )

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
                f.seek(1024)
                f.write(sbc)
            else:
                write_blk(f, gs, bytes(sbc))
            write_blk(f, gs + 1, bytes(gdt))

    print(
        f"Built ext2 {out_img}: {n_dirs} dirs, {n_files} files, {n_links} symlinks, "
        f"{n_bytes / (1024 * 1024):.1f} MiB data, {free_b * BLOCK_SIZE / (1024 * 1024):.1f} MiB free"
    )


def detect_x86_symlinks(stage_dir: Path) -> dict[str, str]:
    symlinks: dict[str, str] = {}
    for r, dirs, files in os.walk(stage_dir):
        for fn in files + dirs:
            p = Path(r) / fn
            if p.is_symlink():
                rel = p.relative_to(stage_dir).as_posix()
                symlinks[rel] = os.readlink(p)
    return symlinks


def _copy_apk_group(src_dir: Path, deodex_dir: Path, dst_dir: Path) -> int:
    dst_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for apk in sorted(src_dir.glob("*.apk")):
        cand = deodex_dir / apk.name
        if cand.exists() and cand.stat().st_size > 0:
            shutil.copy2(cand, dst_dir / apk.name)
        elif not (src_dir / (apk.stem + ".odex")).exists():
            shutil.copy2(apk, dst_dir / apk.name)
        else:
            raise RuntimeError(f"Missing deodexed APK for {src_dir.name}/{apk.name}")
        count += 1
    return count


def stage_system(rebuilt_jars: set[str]) -> dict[str, str]:
    print("Staging Flyme 3.8.5A x86 system...")
    if STAGE_SYS.exists():
        for r, _, files in os.walk(STAGE_SYS):
            for fn in files:
                p = Path(r) / fn
                if not p.is_symlink():
                    try:
                        os.chmod(p, 0o666)
                    except OSError:
                        pass
        shutil.rmtree(STAGE_SYS)
    shutil.copytree(X86_FS, STAGE_SYS, symlinks=True)

    # Clear stock x86 apps, priv-app, framework (preserve x86 framework/webview/ pak assets!)
    shutil.rmtree(STAGE_SYS / "app")
    (STAGE_SYS / "app").mkdir()
    if (STAGE_SYS / "priv-app").exists():
        shutil.rmtree(STAGE_SYS / "priv-app")
    (STAGE_SYS / "priv-app").mkdir()

    saved_webview_dir = WORK_DIR / "_tmp_x86_webview_paks"
    if saved_webview_dir.exists():
        shutil.rmtree(saved_webview_dir)
    shutil.copytree(X86_FS / "framework" / "webview", saved_webview_dir)

    shutil.rmtree(STAGE_SYS / "framework")
    (STAGE_SYS / "framework").mkdir()
    shutil.copytree(saved_webview_dir, STAGE_SYS / "framework" / "webview")
    shutil.rmtree(saved_webview_dir)

    # Copy Flyme 3 framework jars (patched where needed, else deodexed) + x86 webviewchromium.jar + framework-res.apk
    for jar in sorted((FLYME_DEODEX / "framework").glob("*.jar")):
        if jar.name == "webviewchromium.jar":
            continue
        src = (PATCHED_FW / jar.name) if jar.stem in rebuilt_jars else jar
        shutil.copy2(src, STAGE_SYS / "framework" / jar.name)
    wv_src = X86_DEODEX / "webviewchromium_flyme3.jar"
    if not wv_src.exists():
        wv_src = X86_DEODEX / "webviewchromium.jar"
    shutil.copy2(wv_src, STAGE_SYS / "framework" / "webviewchromium.jar")
    shutil.copy2(FLYME_SYS / "framework" / "framework-res.apk", STAGE_SYS / "framework" / "framework-res.apk")

    # Copy Flyme 3 priv-app and app APKs (including authentic Flyme 3 priv-app/Browser.apk,
    # backed by the android.webview -> android.webkit ChromiumBridge in framework.jar!)
    n_priv = _copy_apk_group(FLYME_SYS / "priv-app", FLYME_DEODEX / "priv-app", STAGE_SYS / "priv-app")
    n_app = _copy_apk_group(FLYME_SYS / "app", FLYME_DEODEX / "app", STAGE_SYS / "app")

    # Add native x86 KitKat keyboards (LatinIME + PinyinIME)
    for ime in ("LatinIME.apk", "PinyinIME.apk"):
        src_ime = X86_DEODEX / ime
        if src_ime.exists():
            shutil.copy2(src_ime, STAGE_SYS / "app" / ime)
            n_app += 1
    print(f"  staged {n_priv} priv-app + {n_app} app APKs (including x86 LatinIME & PinyinIME)")

    # Overlay Flyme 3 fonts, media (authentic bootanimation.zip + shutdownanimation.zip + audio!), tts
    for sub in ("fonts", "media", "tts"):
        fsub = FLYME_SYS / sub
        if fsub.exists():
            dst = STAGE_SYS / sub
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(fsub, dst)

    # Overlay Flyme permissions & theme/preferred-apps without overwriting x86 goldfish/ranchu configs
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

    # Remove nonexistent Bluetooth LE / Bluetooth hardware features so Settings won't crash
    ble_xml = STAGE_SYS / "etc" / "permissions" / "android.hardware.bluetooth_le.xml"
    if ble_xml.exists():
        ble_xml.unlink()
    hw_xml = STAGE_SYS / "etc" / "permissions" / "handheld_core_hardware.xml"
    if hw_xml.exists():
        xml_txt = hw_xml.read_text(encoding="utf-8")
        xml_txt = xml_txt.replace('    <feature name="android.hardware.bluetooth" />\n', "")
        xml_txt = xml_txt.replace('    <feature name="android.hardware.bluetooth_le" />\n', "")
        hw_xml.write_text(xml_txt, encoding="utf-8")

    # Copy Flyme 3 build.prop and apply x86 overrides
    shutil.copy2(FLYME_SYS / "build.prop", STAGE_SYS / "build.prop")
    patch_build_prop(STAGE_SYS / "build.prop")

    # Bind-mount synthetic /proc/version with '-' so About Phone doesn't fail parsing "3.10.0+"
    (STAGE_SYS / "etc" / "ranchu_proc_version").write_text(
        "Linux version 3.10.0-ranchu (android-build@flyme3-x86) "
        "(gcc version 4.9.x-google) #1 SMP PREEMPT\n",
        encoding="ascii",
        newline="\n",
    )
    goldfish_sh = STAGE_SYS / "etc" / "init.goldfish.sh"
    if goldfish_sh.exists():
        os.chmod(goldfish_sh, 0o666)
    sh_txt = goldfish_sh.read_text(encoding="utf-8")
    bind_line = "mount -o bind /system/etc/ranchu_proc_version /proc/version\n"
    if bind_line not in sh_txt:
        sh_txt = sh_txt.replace("#!/system/bin/sh\n", "#!/system/bin/sh\n\n" + bind_line, 1)
        goldfish_sh.write_text(sh_txt, encoding="utf-8", newline="\n")

    # Ensure egl.cfg uses hardware emulation
    egl_cfg = STAGE_SYS / "lib" / "egl" / "egl.cfg"
    if egl_cfg.exists():
        os.chmod(egl_cfg, 0o666)
    egl_cfg.write_text("0 0 emulation\n", encoding="ascii", newline="\n")

    # Patch libmedia.so MediaScannerClient::setLocale (0x9da70) -> retl to preserve UTF-8 Chinese OGG titles.
    # Note: x86-19 libutils.so utf8_length() is already fixed in Android 4.4.2; do NOT overwrite it.
    libmedia_p = STAGE_SYS / "lib" / "libmedia.so"
    os.chmod(libmedia_p, 0o666)
    lm_bytes = bytearray(libmedia_p.read_bytes())
    assert bytes(lm_bytes[0x9DA70:0x9DA78]) == bytes.fromhex("8d6424f48b442414"), (
        f"Unexpected prologue at libmedia.so+0x9da70: {lm_bytes[0x9DA70:0x9DA78].hex()}"
    )
    lm_bytes[0x9DA70] = 0xC3  # retl
    libmedia_p.write_bytes(lm_bytes)
    print("  patched libmedia.so MediaScannerClient::setLocale -> retl")

    # Patch libsuspend.so autosuspend_enable (0x0a20) -> xor eax, eax; ret to prevent kernel S3 freeze on lock.
    libsuspend_p = STAGE_SYS / "lib" / "libsuspend.so"
    os.chmod(libsuspend_p, 0o666)
    ls_bytes = bytearray(libsuspend_p.read_bytes())
    assert bytes(ls_bytes[0x0A20:0x0A28]) == bytes.fromhex("53e8f2ffffff81c3"), (
        f"Unexpected prologue at libsuspend.so+0x0a20: {ls_bytes[0x0A20:0x0A28].hex()}"
    )
    ls_bytes[0x0A20:0x0A23] = bytes.fromhex("31c0c3")
    libsuspend_p.write_bytes(ls_bytes)
    print("  patched libsuspend.so autosuspend_enable -> return 0")

    # Patch libGLESv2_enc.so sendVertexAttributes (0x26cb6) stale VBO bounds check that skips
    # attribute 2 (TEXCOORD_0) in apps like Minecraft PE 0.14.3, turning text into solid boxes.
    glenc_p = STAGE_SYS / "lib" / "libGLESv2_enc.so"
    os.chmod(glenc_p, 0o666)
    gl_bytes = bytearray(glenc_p.read_bytes())
    assert bytes(gl_bytes[0x26CB4:0x26CBC]) == bytes.fromhex("3b100f8764010000"), (
        f"Unexpected bytes at libGLESv2_enc.so+0x26cb4: {gl_bytes[0x26CB4:0x26CBC].hex()}"
    )
    gl_bytes[0x26CB6:0x26CBC] = b"\x90" * 6
    glenc_p.write_bytes(gl_bytes)
    print("  patched libGLESv2_enc.so sendVertexAttributes stale VBO bounds check -> nop")

    # Remove ARM-only IME & Bluetooth APK (x86 PinyinIME/LatinIME are provided; emulator has no BT hardware)
    for drop_apk in ("MzInput.apk", "Bluetooth.apk"):
        dp = STAGE_SYS / "app" / drop_apk
        if dp.exists():
            dp.unlink()
            print(f"  removed {drop_apk}")

    # Install native x86 FileManager JNI libs + Baidu NetworkLocation x86 libs (extracted from APK)
    for fn in ("libstatFileInfo.so", "libgetSubFileList.so"):
        src_x = X86_NATIVE / fn
        assert src_x.exists(), f"Missing {src_x}"
        shutil.copy2(src_x, STAGE_SYS / "lib" / fn)
    with zipfile.ZipFile(FLYME_SYS / "priv-app" / "NetworkLocation_baidu.apk") as zf:
        for n in zf.namelist():
            if n.startswith("lib/x86/") and n.endswith(".so"):
                out_so = STAGE_SYS / "lib" / Path(n).name
                out_so.write_bytes(zf.read(n))
                print(f"  installed {out_so.name} from NetworkLocation_baidu.apk")
    print("  installed native x86 libstatFileInfo.so + libgetSubFileList.so")

    # Patch FileManager + Gallery2 + Music + Video + MzCloudService + Settings + ContactsProvider
    patch_apps_for_x86(STAGE_SYS / "app")

    # Integrate Intel Houdini 4.1.1b.45721 (Android 4.4.4 Dalvik ARM-to-x86 translation layer)
    ax_dvm = WORK_DIR / "houdini_dl" / "ax86_ext" / "lib" / "libdvm.so"
    hd_hook = WORK_DIR / "houdini_hook_build" / "libdvm_houdini.so"
    hd_411 = WORK_DIR / "houdini_dl" / "houdini_411b"
    if (
        ax_dvm.exists()
        and hd_hook.exists()
        and (hd_411 / "system" / "lib" / "libhoudini.so").exists()
        and (hd_411 / "arm").exists()
    ):
        shutil.copy2(ax_dvm, STAGE_SYS / "lib" / "libdvm.so")
        shutil.copy2(hd_hook, STAGE_SYS / "lib" / "libdvm_houdini.so")
        shutil.copy2(hd_411 / "system" / "lib" / "libhoudini.so", STAGE_SYS / "lib" / "libhoudini.so")
        arm_dst = STAGE_SYS / "lib" / "arm"
        if arm_dst.exists():
            shutil.rmtree(arm_dst)
        arm_dst.mkdir(parents=True, exist_ok=True)
        for src_dir in (hd_411 / "arm", hd_411 / "system" / "lib" / "arm"):
            for fp in src_dir.iterdir():
                if fp.is_file() and fp.name not in ("stamp-prebuilt-done", ".assets_lib_list"):
                    shutil.copy2(fp, arm_dst / fp.name)
        n_arm = sum(1 for _ in arm_dst.iterdir())
        print(
            f"  integrated Intel Houdini 4.1.1b.45721 (ax86 4.4-r5 libdvm.so + libdvm_houdini.so "
            f"+ libhoudini.so + {n_arm} /system/lib/arm entries)"
        )
    else:
        print("  WARNING: Houdini 4.1.1b binaries not found under", WORK_DIR / "houdini_dl")

    symlinks = detect_x86_symlinks(STAGE_SYS)
    print(f"  detected {len(symlinks)} symlinks in staged system")
    return symlinks


def write_avd_files(preserve_data: bool = False) -> None:
    SYSIMG_OUT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(X86_IMG_DIR / "kernel-ranchu", SYSIMG_OUT / "kernel-ranchu")
    if (X86_IMG_DIR / "kernel-qemu").exists():
        shutil.copy2(X86_IMG_DIR / "kernel-qemu", SYSIMG_OUT / "kernel-qemu")
    shutil.copy2(X86_IMG_DIR / "advancedFeatures.ini", SYSIMG_OUT / "advancedFeatures.ini")
    shutil.copy2(STAGE_SYS / "build.prop", SYSIMG_OUT / "build.prop")
    src_props = (
        "Pkg.Desc=Android SDK Platform 4.4.2\nPkg.UserSrc=false\nPkg.Revision=6\n"
        "AndroidVersion.ApiLevel=19\nSystemImage.Abi=x86\nSystemImage.GpuSupport=true\n"
        "SystemImage.TagId=default\n"
    )
    (SYSIMG_OUT / "source.properties").write_text(src_props, encoding="ascii", newline="\n")
    plat_dir = SDK_ROOT / "platforms" / "android-19"
    plat_dir.mkdir(parents=True, exist_ok=True)
    (plat_dir / "source.properties").write_text(src_props, encoding="ascii", newline="\n")
    (SDK_ROOT / "platform-tools").mkdir(parents=True, exist_ok=True)

    AVD_DIR.mkdir(parents=True, exist_ok=True)
    (AVD_HOME / f"{AVD_NAME}.ini").write_text(
        f"avd.ini.encoding=UTF-8\npath={AVD_DIR}\ntarget=android-19\n",
        encoding="ascii",
        newline="\n",
    )
    shutil.copy2(X86_IMG_DIR / "advancedFeatures.ini", AVD_DIR / "advancedFeatures.ini")

    if not preserve_data or not (AVD_DIR / "userdata.img").exists():
        ud = AVD_DIR / "userdata.img"
        if ud.exists():
            ud.unlink()
        subprocess.run(
            [str(MKE2FS), "-t", "ext4", "-O", "^metadata_csum,^64bit", "-b", "4096", "-L", "userdata", str(ud), "131072"],
            check=True,
        )
        shutil.copy2(ud, SYSIMG_OUT / "userdata.img")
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
        "hw.mainKeys=yes\n"
        "hw.ramSize=2048\n"
        "hw.sdCard=yes\n"
        "hw.sensors.orientation=yes\n"
        "hw.sensors.proximity=yes\n"
        "hw.trackBall=no\n"
        "image.sysdir.1=system-images/android-19/default/x86/\n"
        "runtime.network.latency=none\n"
        "runtime.network.speed=full\n"
        "sdcard.size=512M\n"
        "showDeviceFrame=no\n"
        "skin.dynamic=yes\n"
        "skin.name=800x1280\n"
        "tag.display=Default\n"
        "tag.id=default\n"
        "vm.heapSize=128\n",
        encoding="ascii",
        newline="\n",
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preserve-data", action="store_true")
    ap.add_argument("--skip-smali", action="store_true")
    args = ap.parse_args()

    if args.skip_smali and PATCHED_FW.exists():
        rebuilt = {p.stem for p in PATCHED_FW.glob("*.jar")}
    else:
        rebuilt = patch_framework_smali()

    symlinks = stage_system(rebuilt)
    write_avd_files(preserve_data=args.preserve_data)
    build_ext2_with_symlinks(STAGE_SYS, symlinks, SYSIMG_OUT / "system.img", total_mb=800, label="system")
    build_ramdisk(SYSIMG_OUT / "ramdisk.img")
    print("DONE building Meizu_MX2_Flyme3_x86!")


if __name__ == "__main__":
    main()
