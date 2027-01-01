import re
import shutil
import subprocess
from pathlib import Path

BASE = Path(r"e:\MX2\work_flyme3\webview_bridge")
STUBS = BASE / "stubs" / "android" / "webview"
CLASSES = BASE / "classes"
OUT_SMALI = BASE / "smali_out"
FW_WV = Path(r"e:\MX2\work_flyme3\flyme_x86_smali_fw\framework\android\webview")
ANDROID_JAR = r"D:\Repository\Android\Sdk\platforms\android-20\android.jar"
ECJ_JAR = r"e:\MX2\work_flyme3\tools_dex\ecj.jar"
DX_JAR = r"D:\Repository\Android\Sdk\build-tools\30.0.3\lib\dx.jar"
BAKSMALI_JAR = r"e:\MX2\work_flyme3\tools_dex\baksmali-2.0.6.jar"

STUB_FILES = {
    "WebView.java": """package android.webview;
import android.content.Context;
import android.widget.AbsoluteLayout;
public class WebView extends AbsoluteLayout {
    public WebView(Context c) { super(c); }
    public static class HitTestResult {
        public HitTestResult() {}
        public void setType(int t) {}
        public void setExtra(String e) {}
        public int getType() { return 0; }
        public String getExtra() { return null; }
    }
}
""",
    "WebViewClassic.java": """package android.webview;
public class WebViewClassic {}
""",
    "WebSettings.java": """package android.webview;
public abstract class WebSettings {
    public enum LayoutAlgorithm { NORMAL, SINGLE_COLUMN, NARROW_COLUMNS }
    public enum PluginState { ON, ON_DEMAND, OFF }
}
""",
    "WebSettingsClassic.java": """package android.webview;
import android.content.Context;
public class WebSettingsClassic extends WebSettings {
    public WebSettingsClassic(Context c, WebViewClassic w) {}
}
""",
    "WebViewClient.java": """package android.webview;
import android.graphics.Bitmap;
import android.net.http.SslError;
import android.os.Message;
import android.view.KeyEvent;
public class WebViewClient {
    public boolean shouldOverrideUrlLoading(WebView v, String url) { return false; }
    public void onPageStarted(WebView v, String url, Bitmap f) {}
    public void onPageFinished(WebView v, String url) {}
    public void onLoadResource(WebView v, String url) {}
    public void onReceivedError(WebView v, int c, String d, String u) {}
    public void doUpdateVisitedHistory(WebView v, String u, boolean r) {}
    public void onFormResubmission(WebView v, Message d, Message r) {}
    public WebResourceResponse shouldInterceptRequest(WebView v, String u) { return null; }
    public void onReceivedSslError(WebView v, SslErrorHandler h, SslError e) {}
    public void onReceivedHttpAuthRequest(WebView v, HttpAuthHandler h, String host, String realm) {}
    public void onReceivedLoginRequest(WebView v, String r, String a, String args) {}
    public boolean shouldOverrideKeyEvent(WebView v, KeyEvent e) { return false; }
    public void onUnhandledKeyEvent(WebView v, KeyEvent e) {}
    public void onScaleChanged(WebView v, float o, float n) {}
}
""",
    "WebChromeClient.java": """package android.webview;
import android.graphics.Bitmap;
import android.os.Message;
import android.view.View;
public class WebChromeClient {
    public interface CustomViewCallback { void onCustomViewHidden(); }
    public void onProgressChanged(WebView v, int p) {}
    public void onReceivedTitle(WebView v, String t) {}
    public void onReceivedIcon(WebView v, Bitmap i) {}
    public void onReceivedTouchIconUrl(WebView v, String u, boolean p) {}
    public void onShowCustomView(View view, CustomViewCallback cb) {}
    public void onHideCustomView() {}
    public boolean onCreateWindow(WebView v, boolean d, boolean ug, Message m) { return false; }
    public void onRequestFocus(WebView v) {}
    public void onCloseWindow(WebView v) {}
    public Bitmap getDefaultVideoPoster() { return null; }
    public View getVideoLoadingProgressView() { return null; }
    public void getVisitedHistory(ValueCallback<String[]> cb) {}
    public boolean onConsoleMessage(ConsoleMessage m) { return false; }
    public void onGeolocationPermissionsShowPrompt(String o, GeolocationPermissions.Callback cb) {}
    public void onGeolocationPermissionsHidePrompt() {}
    public void onExceededDatabaseQuota(String u, String id, long q, long e, long t, WebStorage.QuotaUpdater uq) {}
    public void onReachedMaxAppCacheSize(long s, long t, WebStorage.QuotaUpdater uq) {}
}
""",
    "WebResourceResponse.java": """package android.webview;
import java.io.InputStream;
public class WebResourceResponse {
    public String getMimeType() { return null; }
    public String getEncoding() { return null; }
    public InputStream getData() { return null; }
}
""",
    "SslErrorHandler.java": """package android.webview;
import android.os.Handler;
public class SslErrorHandler extends Handler {
    public SslErrorHandler() {}
    public void proceed() {}
    public void cancel() {}
}
""",
    "HttpAuthHandler.java": """package android.webview;
import android.os.Handler;
public class HttpAuthHandler extends Handler {
    public HttpAuthHandler() {}
    public void proceed(String u, String p) {}
    public void cancel() {}
    public boolean useHttpAuthUsernamePassword() { return false; }
}
""",
    "WebBackForwardList.java": """package android.webview;
public class WebBackForwardList {
    public WebBackForwardList() {}
    public WebHistoryItem getCurrentItem() { return null; }
    public int getCurrentIndex() { return -1; }
    public WebHistoryItem getItemAtIndex(int i) { return null; }
    public int getSize() { return 0; }
    protected WebBackForwardList clone() { return null; }
}
""",
    "WebHistoryItem.java": """package android.webview;
import android.graphics.Bitmap;
public class WebHistoryItem {
    public WebHistoryItem() {}
    public String getUrl() { return null; }
    public String getOriginalUrl() { return null; }
    public String getTitle() { return null; }
    public Bitmap getFavicon() { return null; }
    protected WebHistoryItem clone() { return null; }
}
""",
    "DownloadListener.java": """package android.webview;
public interface DownloadListener {
    void onDownloadStart(String url, String ua, String cd, String mime, long len);
}
""",
    "BrowserDownloadListener.java": """package android.webview;
public abstract class BrowserDownloadListener implements DownloadListener {
    public abstract void onDownloadStart(String url, String ua, String cd, String mime, String referer, long len);
    public void onDownloadStart(String url, String ua, String cd, String mime, long len) {}
}
""",
    "ConsoleMessage.java": """package android.webview;
public class ConsoleMessage {
    public enum MessageLevel { TIP, LOG, WARNING, ERROR, DEBUG }
    public ConsoleMessage(String msg, String src, int line, MessageLevel lvl) {}
}
""",
    "GeolocationPermissions.java": """package android.webview;
public class GeolocationPermissions {
    public interface Callback { void invoke(String origin, boolean allow, boolean retain); }
}
""",
    "WebStorage.java": """package android.webview;
public class WebStorage {
    public interface QuotaUpdater { void updateQuota(long newQuota); }
    public static class Origin {
        public Origin(String origin, long quota, long usage) {}
    }
}
""",
    "ValueCallback.java": """package android.webview;
public interface ValueCallback<T> { void onReceiveValue(T value); }
""",
}


def compile_bridge() -> None:
    if STUBS.exists():
        shutil.rmtree(STUBS.parent.parent)
    STUBS.mkdir(parents=True, exist_ok=True)
    for fn, src in STUB_FILES.items():
        (STUBS / fn).write_text(src, encoding="utf-8")

    if CLASSES.exists():
        shutil.rmtree(CLASSES)
    CLASSES.mkdir(parents=True, exist_ok=True)

    srcs = [str(BASE / "src" / "android" / "webview" / "ChromiumBridge.java")] + [
        str(STUBS / fn) for fn in STUB_FILES
    ]
    r = subprocess.run(
        ["java", "-jar", ECJ_JAR, "-1.7", "-nowarn", "-encoding", "UTF-8", "-cp", ANDROID_JAR, "-d", str(CLASSES)] + srcs,
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"ecj failed:\n{r.stderr}\n{r.stdout}")
    print("ecj OK!")

    # Keep ONLY ChromiumBridge*.class for dx
    only_dir = BASE / "bridge_classes" / "android" / "webview"
    if only_dir.parent.parent.exists():
        shutil.rmtree(only_dir.parent.parent)
    only_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for cf in sorted((CLASSES / "android" / "webview").glob("ChromiumBridge*.class")):
        shutil.copy2(cf, only_dir / cf.name)
        copied.append(cf.name)
    print(f"Copied {len(copied)} bridge class files")

    dex_out = BASE / "bridge.dex"
    if dex_out.exists():
        dex_out.unlink()
    subprocess.run(
        ["java", "-jar", DX_JAR, "--dex", "--min-sdk-version=19", f"--output={dex_out}", str(BASE / "bridge_classes")],
        check=True,
    )
    if OUT_SMALI.exists():
        shutil.rmtree(OUT_SMALI)
    subprocess.run(
        ["java", "-jar", BAKSMALI_JAR, "-a", "19", str(dex_out), "-o", str(OUT_SMALI)],
        check=True,
    )
    # Remove any old ChromiumBridge*.smali and copy fresh ones
    for old in FW_WV.glob("ChromiumBridge*.smali"):
        old.unlink()
    n = 0
    for sf in sorted((OUT_SMALI / "android" / "webview").glob("ChromiumBridge*.smali")):
        shutil.copy2(sf, FW_WV / sf.name)
        n += 1
    print(f"Installed {n} ChromiumBridge*.smali into {FW_WV}")


def replace_method(txt: str, sig: str, replacement: str) -> str:
    pat = re.compile(
        r"(\.method\s+(?:[^\n]*?\s+)?" + re.escape(sig) + r"\s*\n)(.*?)(\.end method)",
        re.S,
    )
    m = pat.search(txt)
    if not m:
        raise RuntimeError(f"Method not found: {sig}")
    return txt[: m.start()] + replacement + txt[m.end() :]


def patch_smali() -> None:
    # 1. CookieSyncManager
    p = FW_WV / "CookieSyncManager.smali"
    t = p.read_text("utf-8")
    for sig, rep in [
        ("createInstance(Landroid/content/Context;)Landroid/webview/CookieSyncManager;",
         ".method public static declared-synchronized createInstance(Landroid/content/Context;)Landroid/webview/CookieSyncManager;\n"
         "    .registers 2\n"
         "    invoke-static {p0}, Landroid/webview/ChromiumBridge;->createCookieSync(Landroid/content/Context;)V\n"
         "    sget-object v0, Landroid/webview/CookieSyncManager;->sRef:Landroid/webview/CookieSyncManager;\n"
         "    if-nez v0, :cond_ret\n"
         "    new-instance v0, Landroid/webview/CookieSyncManager;\n"
         "    invoke-direct {v0, p0}, Landroid/webview/CookieSyncManager;-><init>(Landroid/content/Context;)V\n"
         "    sput-object v0, Landroid/webview/CookieSyncManager;->sRef:Landroid/webview/CookieSyncManager;\n"
         "    :cond_ret\n"
         "    return-object v0\n"
         ".end method"),
        ("getInstance()Landroid/webview/CookieSyncManager;",
         ".method public static declared-synchronized getInstance()Landroid/webview/CookieSyncManager;\n"
         "    .registers 1\n"
         "    sget-object v0, Landroid/webview/CookieSyncManager;->sRef:Landroid/webview/CookieSyncManager;\n"
         "    return-object v0\n"
         ".end method"),
        ("syncFromRamToFlash()V",
         ".method protected syncFromRamToFlash()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->cookieSync()V\n    return-void\n.end method"),
        ("sync()V",
         ".method public sync()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->cookieSync()V\n    return-void\n.end method"),
        ("startSync()V",
         ".method public startSync()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->cookieStartSync()V\n    return-void\n.end method"),
        ("stopSync()V",
         ".method public stopSync()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->cookieStopSync()V\n    return-void\n.end method"),
        ("resetSync()V",
         ".method public resetSync()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->cookieResetSync()V\n    return-void\n.end method"),
    ]:
        t = replace_method(t, sig, rep)
    # Also ensure CookieSyncManager.<init>(Context) doesn't call WebSyncManager.<init> starting WebViewDatabase
    t = replace_method(
        t, "<init>(Landroid/content/Context;)V",
        ".method private constructor <init>(Landroid/content/Context;)V\n"
        "    .registers 3\n"
        "    const-string v0, \"CookieSyncManager\"\n"
        "    invoke-direct {p0, p1, v0}, Landroid/webview/WebSyncManager;-><init>(Landroid/content/Context;Ljava/lang/String;)V\n"
        "    return-void\n"
        ".end method",
    )
    p.write_text(t, "utf-8")

    # Also stop WebSyncManager.<init> from calling WebViewDatabase.getInstance()
    p_wsm = FW_WV / "WebSyncManager.smali"
    tw = p_wsm.read_text("utf-8")
    tw = replace_method(
        tw, "<init>(Landroid/content/Context;Ljava/lang/String;)V",
        ".method protected constructor <init>(Landroid/content/Context;Ljava/lang/String;)V\n"
        "    .registers 3\n"
        "    invoke-direct {p0}, Ljava/lang/Object;-><init>()V\n"
        "    iput-object p2, p0, Landroid/webview/WebSyncManager;->mThreadName:Ljava/lang/String;\n"
        "    return-void\n"
        ".end method",
    )
    tw = replace_method(tw, "run()V", ".method public run()V\n    .registers 1\n    return-void\n.end method")
    p_wsm.write_text(tw, "utf-8")
    print("Patched CookieSyncManager + WebSyncManager")

    # 2. CookieManagerClassic
    p = FW_WV / "CookieManagerClassic.smali"
    t = p.read_text("utf-8")
    for sig, rep in [
        ("acceptCookie()Z",
         ".method public acceptCookie()Z\n    .registers 2\n    invoke-static {}, Landroid/webview/ChromiumBridge;->acceptCookie()Z\n    move-result v0\n    return v0\n.end method"),
        ("setAcceptCookie(Z)V",
         ".method public setAcceptCookie(Z)V\n    .registers 2\n    invoke-static {p1}, Landroid/webview/ChromiumBridge;->setAcceptCookie(Z)V\n    return-void\n.end method"),
        ("getCookie(Ljava/lang/String;)Ljava/lang/String;",
         ".method public getCookie(Ljava/lang/String;)Ljava/lang/String;\n    .registers 3\n    invoke-static {p1}, Landroid/webview/ChromiumBridge;->getCookie(Ljava/lang/String;)Ljava/lang/String;\n    move-result-object v0\n    return-object v0\n.end method"),
        ("getCookie(Ljava/lang/String;Z)Ljava/lang/String;",
         ".method public getCookie(Ljava/lang/String;Z)Ljava/lang/String;\n    .registers 4\n    invoke-static {p1}, Landroid/webview/ChromiumBridge;->getCookie(Ljava/lang/String;)Ljava/lang/String;\n    move-result-object v0\n    return-object v0\n.end method"),
        ("setCookie(Ljava/lang/String;Ljava/lang/String;)V",
         ".method public setCookie(Ljava/lang/String;Ljava/lang/String;)V\n    .registers 3\n    invoke-static {p1, p2}, Landroid/webview/ChromiumBridge;->setCookie(Ljava/lang/String;Ljava/lang/String;)V\n    return-void\n.end method"),
        ("setCookie(Ljava/lang/String;Ljava/lang/String;Z)V",
         ".method setCookie(Ljava/lang/String;Ljava/lang/String;Z)V\n    .registers 4\n    invoke-static {p1, p2}, Landroid/webview/ChromiumBridge;->setCookie(Ljava/lang/String;Ljava/lang/String;)V\n    return-void\n.end method"),
        ("hasCookies()Z",
         ".method public hasCookies()Z\n    .registers 2\n    invoke-static {}, Landroid/webview/ChromiumBridge;->hasCookies()Z\n    move-result v0\n    return v0\n.end method"),
        ("hasCookies(Z)Z",
         ".method public hasCookies(Z)Z\n    .registers 3\n    invoke-static {}, Landroid/webview/ChromiumBridge;->hasCookies()Z\n    move-result v0\n    return v0\n.end method"),
        ("removeAllCookie()V",
         ".method public removeAllCookie()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->removeAllCookie()V\n    return-void\n.end method"),
        ("removeSessionCookie()V",
         ".method public removeSessionCookie()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->removeSessionCookie()V\n    return-void\n.end method"),
        ("removeExpiredCookie()V",
         ".method public removeExpiredCookie()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->removeExpiredCookie()V\n    return-void\n.end method"),
        ("flushCookieStore()V",
         ".method protected flushCookieStore()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->cookieSync()V\n    return-void\n.end method"),
    ]:
        t = replace_method(t, sig, rep)
    p.write_text(t, "utf-8")
    print("Patched CookieManagerClassic")

    # 3. WebStorageClassic
    p = FW_WV / "WebStorageClassic.smali"
    t = p.read_text("utf-8")
    for sig, rep in [
        ("deleteAllData()V",
         ".method public deleteAllData()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->storageDeleteAll()V\n    return-void\n.end method"),
        ("deleteOrigin(Ljava/lang/String;)V",
         ".method public deleteOrigin(Ljava/lang/String;)V\n    .registers 2\n    invoke-static {p1}, Landroid/webview/ChromiumBridge;->storageDeleteOrigin(Ljava/lang/String;)V\n    return-void\n.end method"),
        ("getOrigins(Landroid/webview/ValueCallback;)V",
         ".method public getOrigins(Landroid/webview/ValueCallback;)V\n    .registers 2\n    invoke-static {p1}, Landroid/webview/ChromiumBridge;->storageGetOrigins(Landroid/webview/ValueCallback;)V\n    return-void\n.end method"),
        ("getUsageForOrigin(Ljava/lang/String;Landroid/webview/ValueCallback;)V",
         ".method public getUsageForOrigin(Ljava/lang/String;Landroid/webview/ValueCallback;)V\n    .registers 3\n    invoke-static {p1, p2}, Landroid/webview/ChromiumBridge;->storageGetUsage(Ljava/lang/String;Landroid/webview/ValueCallback;)V\n    return-void\n.end method"),
    ]:
        t = replace_method(t, sig, rep)
    p.write_text(t, "utf-8")
    print("Patched WebStorageClassic")

    # 4. GeolocationPermissionsClassic
    p = FW_WV / "GeolocationPermissionsClassic.smali"
    t = p.read_text("utf-8")
    for sig, rep in [
        ("allow(Ljava/lang/String;)V",
         ".method public allow(Ljava/lang/String;)V\n    .registers 2\n    invoke-static {p1}, Landroid/webview/ChromiumBridge;->geoAllow(Ljava/lang/String;)V\n    return-void\n.end method"),
        ("clear(Ljava/lang/String;)V",
         ".method public clear(Ljava/lang/String;)V\n    .registers 2\n    invoke-static {p1}, Landroid/webview/ChromiumBridge;->geoClear(Ljava/lang/String;)V\n    return-void\n.end method"),
        ("clearAll()V",
         ".method public clearAll()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->geoClearAll()V\n    return-void\n.end method"),
        ("getAllowed(Ljava/lang/String;Landroid/webview/ValueCallback;)V",
         ".method public getAllowed(Ljava/lang/String;Landroid/webview/ValueCallback;)V\n    .registers 3\n    invoke-static {p1, p2}, Landroid/webview/ChromiumBridge;->geoGetAllowed(Ljava/lang/String;Landroid/webview/ValueCallback;)V\n    return-void\n.end method"),
        ("getOrigins(Landroid/webview/ValueCallback;)V",
         ".method public getOrigins(Landroid/webview/ValueCallback;)V\n    .registers 2\n    invoke-static {p1}, Landroid/webview/ChromiumBridge;->geoGetOrigins(Landroid/webview/ValueCallback;)V\n    return-void\n.end method"),
    ]:
        t = replace_method(t, sig, rep)
    p.write_text(t, "utf-8")
    print("Patched GeolocationPermissionsClassic")

    # 5. WebIconDatabaseClassic
    p = FW_WV / "WebIconDatabaseClassic.smali"
    t = p.read_text("utf-8")
    for sig, rep in [
        ("open(Ljava/lang/String;)V",
         ".method public open(Ljava/lang/String;)V\n    .registers 2\n    invoke-static {p1}, Landroid/webview/ChromiumBridge;->iconOpen(Ljava/lang/String;)V\n    return-void\n.end method"),
        ("close()V",
         ".method public close()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->iconClose()V\n    return-void\n.end method"),
        ("removeAllIcons()V",
         ".method public removeAllIcons()V\n    .registers 1\n    invoke-static {}, Landroid/webview/ChromiumBridge;->iconRemoveAll()V\n    return-void\n.end method"),
        ("releaseIconForPageUrl(Ljava/lang/String;)V",
         ".method public releaseIconForPageUrl(Ljava/lang/String;)V\n    .registers 2\n    invoke-static {p1}, Landroid/webview/ChromiumBridge;->iconRelease(Ljava/lang/String;)V\n    return-void\n.end method"),
    ]:
        t = replace_method(t, sig, rep)
    p.write_text(t, "utf-8")
    print("Patched WebIconDatabaseClassic")

    # 6. WebViewDatabaseClassic (avoid opening legacy SQLite DB / JWebCoreJavaBridge)
    p = FW_WV / "WebViewDatabaseClassic.smali"
    t = p.read_text("utf-8")
    for sig, rep in [
        ("getInstance(Landroid/content/Context;)Landroid/webview/WebViewDatabaseClassic;",
         ".method public static declared-synchronized getInstance(Landroid/content/Context;)Landroid/webview/WebViewDatabaseClassic;\n"
         "    .registers 2\n"
         "    sget-object v0, Landroid/webview/WebViewDatabaseClassic;->sInstance:Landroid/webview/WebViewDatabaseClassic;\n"
         "    if-nez v0, :cond_ret\n"
         "    new-instance v0, Landroid/webview/WebViewDatabaseClassic;\n"
         "    invoke-direct {v0, p0}, Landroid/webview/WebViewDatabaseClassic;-><init>(Landroid/content/Context;)V\n"
         "    sput-object v0, Landroid/webview/WebViewDatabaseClassic;->sInstance:Landroid/webview/WebViewDatabaseClassic;\n"
         "    :cond_ret\n"
         "    return-object v0\n"
         ".end method"),
        ("<init>(Landroid/content/Context;)V",
         ".method private constructor <init>(Landroid/content/Context;)V\n    .registers 2\n    invoke-direct {p0}, Landroid/webview/WebViewDatabase;-><init>()V\n    return-void\n.end method"),
        ("clearFormData()V",
         ".method public clearFormData()V\n    .registers 1\n    return-void\n.end method"),
        ("clearHttpAuthUsernamePassword()V",
         ".method public clearHttpAuthUsernamePassword()V\n    .registers 1\n    return-void\n.end method"),
        ("clearUsernamePassword()V",
         ".method public clearUsernamePassword()V\n    .registers 1\n    return-void\n.end method"),
        ("getDatabaseInstanceSync()Landroid/database/sqlite/SQLiteDatabase;",
         ".method public getDatabaseInstanceSync()Landroid/database/sqlite/SQLiteDatabase;\n    .registers 2\n    const/4 v0, 0x0\n    return-object v0\n.end method"),
        ("hasFormData()Z",
         ".method public hasFormData()Z\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("hasHttpAuthUsernamePassword()Z",
         ".method public hasHttpAuthUsernamePassword()Z\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("hasUsernamePassword()Z",
         ".method public hasUsernamePassword()Z\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
    ]:
        t = replace_method(t, sig, rep)
    p.write_text(t, "utf-8")
    print("Patched WebViewDatabaseClassic")

    # 7. WebSettingsClassic (forward all setters/getters to ChromiumBridge)
    p = FW_WV / "WebSettingsClassic.smali"
    t = p.read_text("utf-8")
    ws_forwards = [
        ("setJavaScriptEnabled(Z)V", "public", "setJs(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setJavaScriptCanOpenWindowsAutomatically(Z)V", "public", "setJsAuto(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setDomStorageEnabled(Z)V", "public", "setDom(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setDatabaseEnabled(Z)V", "public", "setDb(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setDatabasePath(Ljava/lang/String;)V", "public", "setDbPath(Landroid/webview/WebSettingsClassic;Ljava/lang/String;)V", False),
        ("setAppCacheEnabled(Z)V", "public", "setAppCache(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setAppCachePath(Ljava/lang/String;)V", "public", "setAppCachePath(Landroid/webview/WebSettingsClassic;Ljava/lang/String;)V", False),
        ("setAppCacheMaxSize(J)V", "public", "setAppCacheMax(Landroid/webview/WebSettingsClassic;J)V", True),
        ("setUseWideViewPort(Z)V", "public", "setWideViewport(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setLoadWithOverviewMode(Z)V", "public", "setOverview(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setBuiltInZoomControls(Z)V", "public", "setBuiltInZoom(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setDisplayZoomControls(Z)V", "public", "setDisplayZoom(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setLoadsImagesAutomatically(Z)V", "public", "setLoadsImages(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setTextZoom(I)V", "public", "setTextZoom(Landroid/webview/WebSettingsClassic;I)V", False),
        ("setMinimumFontSize(I)V", "public", "setMinFont(Landroid/webview/WebSettingsClassic;I)V", False),
        ("setMinimumLogicalFontSize(I)V", "public", "setMinLogFont(Landroid/webview/WebSettingsClassic;I)V", False),
        ("setDefaultFontSize(I)V", "public", "setDefFont(Landroid/webview/WebSettingsClassic;I)V", False),
        ("setDefaultFixedFontSize(I)V", "public", "setDefFixedFont(Landroid/webview/WebSettingsClassic;I)V", False),
        ("setDefaultTextEncodingName(Ljava/lang/String;)V", "public", "setDefEncoding(Landroid/webview/WebSettingsClassic;Ljava/lang/String;)V", False),
        ("setGeolocationEnabled(Z)V", "public", "setGeo(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setGeolocationDatabasePath(Ljava/lang/String;)V", "public", "setGeoPath(Landroid/webview/WebSettingsClassic;Ljava/lang/String;)V", False),
        ("setSupportMultipleWindows(Z)V", "public", "setMultiWin(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setAllowFileAccessFromFileURLs(Z)V", "public", "setAllowFileFromFile(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setAllowUniversalAccessFromFileURLs(Z)V", "public", "setAllowUnivFromFile(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setAllowContentAccess(Z)V", "public", "setAllowContent(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setAllowFileAccess(Z)V", "public", "setAllowFile(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setUserAgentString(Ljava/lang/String;)V", "public", "setUA(Landroid/webview/WebSettingsClassic;Ljava/lang/String;)V", False),
        ("setLayoutAlgorithm(Landroid/webview/WebSettings$LayoutAlgorithm;)V", "public", "setLayoutAlgo(Landroid/webview/WebSettingsClassic;Landroid/webview/WebSettings$LayoutAlgorithm;)V", False),
        ("setPluginState(Landroid/webview/WebSettings$PluginState;)V", "public", "setPluginState(Landroid/webview/WebSettingsClassic;Landroid/webview/WebSettings$PluginState;)V", False),
        ("setSaveFormData(Z)V", "public", "setSaveForm(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setSavePassword(Z)V", "public", "setSavePwd(Landroid/webview/WebSettingsClassic;Z)V", False),
        ("setNeedInitialFocus(Z)V", "public", "setNeedInitFocus(Landroid/webview/WebSettingsClassic;Z)V", False),
    ]
    for sig, vis, target, is_wide in ws_forwards:
        if is_wide:
            rep = f".method {vis} {sig}\n    .registers 4\n    invoke-static {{p0, p1, p2}}, Landroid/webview/ChromiumBridge;->{target}\n    return-void\n.end method"
        else:
            rep = f".method {vis} {sig}\n    .registers 3\n    invoke-static {{p0, p1}}, Landroid/webview/ChromiumBridge;->{target}\n    return-void\n.end method"
        t = replace_method(t, sig, rep)
    t = replace_method(
        t, "getUserAgentString()Ljava/lang/String;",
        ".method public getUserAgentString()Ljava/lang/String;\n    .registers 2\n    invoke-static {p0}, Landroid/webview/ChromiumBridge;->getUA(Landroid/webview/WebSettingsClassic;)Ljava/lang/String;\n    move-result-object v0\n    return-object v0\n.end method",
    )
    # Safe no-op for syncSetting / postSync / getDoubleTapToastCount etc. that touch WebViewCore
    for noop in ["postSync()V", "syncSettingsAndCreateHandler(Landroid/webview/BrowserFrame;)V", "onSyncInit()V", "setProperty(Ljava/lang/String;Ljava/lang/String;)V"]:
        pat = re.compile(r"(\.method\s+(?:[^\n]*?\s+)?" + re.escape(noop) + r"\s*\n)(.*?)(\.end method)", re.S)
        if pat.search(t):
            hdr = re.sub(r"\b(?:synchronized|declared-synchronized)\s+", "", pat.search(t).group(1))
            t = pat.sub(hdr + "    .locals 0\n    return-void\n.end method", t, count=1)
    p.write_text(t, "utf-8")
    print(f"Patched WebSettingsClassic ({len(ws_forwards) + 1} methods)")

    # 8. WebView.smali: let AbsoluteLayout handle measure/layout/draw/touch directly for child android.webkit.WebView!
    p = FW_WV / "WebView.smali"
    t = p.read_text("utf-8")
    t = replace_method(
        t, "onDraw(Landroid/graphics/Canvas;)V",
        ".method protected onDraw(Landroid/graphics/Canvas;)V\n"
        "    .registers 2\n"
        "    invoke-super {p0, p1}, Landroid/widget/AbsoluteLayout;->onDraw(Landroid/graphics/Canvas;)V\n"
        "    return-void\n"
        ".end method",
    )
    t = replace_method(
        t, "onTouchEvent(Landroid/view/MotionEvent;)Z",
        ".method public onTouchEvent(Landroid/view/MotionEvent;)Z\n"
        "    .registers 3\n"
        "    invoke-super {p0, p1}, Landroid/widget/AbsoluteLayout;->onTouchEvent(Landroid/view/MotionEvent;)Z\n"
        "    move-result v0\n"
        "    return v0\n"
        ".end method",
    )
    t = replace_method(
        t, "onMeasure(II)V",
        ".method protected onMeasure(II)V\n"
        "    .registers 3\n"
        "    invoke-super {p0, p1, p2}, Landroid/widget/AbsoluteLayout;->onMeasure(II)V\n"
        "    return-void\n"
        ".end method",
    )
    p.write_text(t, "utf-8")
    print("Patched WebView.smali (delegates draw/measure/touch to child Chromium WebView)")

    # 9. WebViewClassic.smali: route init() & WebViewProvider/Browser methods to ChromiumBridge
    p = FW_WV / "WebViewClassic.smali"
    t = p.read_text("utf-8")

    # Hook init(Ljava/util/Map;Z)V right before starting WebViewCore
    t = replace_method(
        t, "init(Ljava/util/Map;Z)V",
        ".method public init(Ljava/util/Map;Z)V\n"
        "    .registers 4\n"
        "    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n"
        "    invoke-static {p0, v0, p1, p2}, Landroid/webview/ChromiumBridge;->init(Landroid/webview/WebViewClassic;Landroid/webview/WebView;Ljava/util/Map;Z)V\n"
        "    return-void\n"
        ".end method",
    )

    def bridge_void0(sig: str, fn: str, vis: str = "public") -> tuple[str, str]:
        return (sig, f".method {vis} {sig}\n    .registers 2\n    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n    invoke-static {{v0}}, Landroid/webview/ChromiumBridge;->{fn}(Landroid/webview/WebView;)V\n    return-void\n.end method")

    def bridge_void1(sig: str, fn: str, arg_desc: str, vis: str = "public") -> tuple[str, str]:
        return (sig, f".method {vis} {sig}\n    .registers 3\n    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n    invoke-static {{v0, p1}}, Landroid/webview/ChromiumBridge;->{fn}(Landroid/webview/WebView;{arg_desc})V\n    return-void\n.end method")

    def bridge_void2(sig: str, fn: str, a1: str, a2: str, vis: str = "public") -> tuple[str, str]:
        return (sig, f".method {vis} {sig}\n    .registers 4\n    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n    invoke-static {{v0, p1, p2}}, Landroid/webview/ChromiumBridge;->{fn}(Landroid/webview/WebView;{a1}{a2})V\n    return-void\n.end method")

    def bridge_ret0(sig: str, fn: str, ret_desc: str, mv: str = "move-result-object", ret_op: str = "return-object", vis: str = "public") -> tuple[str, str]:
        return (sig, f".method {vis} {sig}\n    .registers 2\n    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n    invoke-static {{v0}}, Landroid/webview/ChromiumBridge;->{fn}(Landroid/webview/WebView;){ret_desc}\n    {mv} v0\n    {ret_op} v0\n.end method")

    def bridge_ret1(sig: str, fn: str, a1: str, ret_desc: str, mv: str = "move-result-object", ret_op: str = "return-object", vis: str = "public") -> tuple[str, str]:
        return (sig, f".method {vis} {sig}\n    .registers 3\n    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n    invoke-static {{v0, p1}}, Landroid/webview/ChromiumBridge;->{fn}(Landroid/webview/WebView;{a1}){ret_desc}\n    {mv} v0\n    {ret_op} v0\n.end method")

    wvc_patches = [
        bridge_ret0("getSettings()Landroid/webview/WebSettingsClassic;", "getSettings", "Landroid/webview/WebSettingsClassic;"),
        bridge_ret0("getWebViewClient()Landroid/webview/WebViewClient;", "getWebViewClient", "Landroid/webview/WebViewClient;"),
        bridge_ret0("getWebChromeClient()Landroid/webview/WebChromeClient;", "getWebChromeClient", "Landroid/webview/WebChromeClient;"),
        bridge_void1("setWebViewClient(Landroid/webview/WebViewClient;)V", "setWebViewClient", "Landroid/webview/WebViewClient;"),
        bridge_void1("setWebChromeClient(Landroid/webview/WebChromeClient;)V", "setWebChromeClient", "Landroid/webview/WebChromeClient;"),
        bridge_void1("setDownloadListener(Landroid/webview/DownloadListener;)V", "setDownloadListener", "Landroid/webview/DownloadListener;"),
        bridge_void1("loadUrl(Ljava/lang/String;)V", "loadUrl", "Ljava/lang/String;"),
        bridge_void2("loadUrl(Ljava/lang/String;Ljava/util/Map;)V", "loadUrl", "Ljava/lang/String;", "Ljava/util/Map;"),
        bridge_void2("postUrl(Ljava/lang/String;[B)V", "postUrl", "Ljava/lang/String;", "[B"),
        ("loadData(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V",
         ".method public loadData(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V\n    .registers 5\n    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n    invoke-static {v0, p1, p2, p3}, Landroid/webview/ChromiumBridge;->loadData(Landroid/webview/WebView;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V\n    return-void\n.end method"),
        ("loadDataWithBaseURL(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V",
         ".method public loadDataWithBaseURL(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V\n    .registers 12\n    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n    move-object v1, p1\n    move-object v2, p2\n    move-object v3, p3\n    move-object v4, p4\n    move-object v5, p5\n    invoke-static/range {v0 .. v5}, Landroid/webview/ChromiumBridge;->loadDataWithBaseURL(Landroid/webview/WebView;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V\n    return-void\n.end method"),
        bridge_void0("reload()V", "reload"),
        bridge_void0("stopLoading()V", "stopLoading"),
        bridge_ret0("canGoBack()Z", "canGoBack", "Z", "move-result", "return"),
        bridge_ret0("canGoForward()Z", "canGoForward", "Z", "move-result", "return"),
        bridge_ret1("canGoBackOrForward(I)Z", "canGoBackOrForward", "I", "Z", "move-result", "return"),
        bridge_void0("goBack()V", "goBack"),
        bridge_void0("goForward()V", "goForward"),
        bridge_void1("goBackOrForward(I)V", "goBackOrForward", "I"),
        bridge_void0("destroy()V", "destroy"),
        bridge_void0("onPause()V", "onPause"),
        bridge_void0("onResume()V", "onResume"),
        bridge_void0("pauseTimers()V", "pauseTimers"),
        bridge_void0("resumeTimers()V", "resumeTimers"),
        bridge_void0("freeMemory()V", "freeMemory"),
        bridge_void1("clearCache(Z)V", "clearCache", "Z"),
        bridge_void0("clearHistory()V", "clearHistory"),
        bridge_void0("clearFormData()V", "clearFormData"),
        bridge_void0("clearSslPreferences()V", "clearSslPreferences"),
        bridge_void0("clearMatches()V", "clearMatches"),
        bridge_void0("clearView()V", "clearMatches"),
        bridge_ret1("findAll(Ljava/lang/String;)I", "findAll", "Ljava/lang/String;", "I", "move-result", "return"),
        bridge_void1("findAllAsync(Ljava/lang/String;)V", "findAllAsync", "Ljava/lang/String;"),
        bridge_void1("findNext(Z)V", "findNext", "Z"),
        bridge_void2("addJavascriptInterface(Ljava/lang/Object;Ljava/lang/String;)V", "addJavascriptInterface", "Ljava/lang/Object;", "Ljava/lang/String;"),
        bridge_void1("removeJavascriptInterface(Ljava/lang/String;)V", "removeJavascriptInterface", "Ljava/lang/String;"),
        bridge_void1("setNetworkAvailable(Z)V", "setNetworkAvailable", "Z"),
        bridge_void1("setInitialScale(I)V", "setInitialScale", "I"),
        bridge_ret1("pageUp(Z)Z", "pageUp", "Z", "Z", "move-result", "return"),
        bridge_ret1("pageDown(Z)Z", "pageDown", "Z", "Z", "move-result", "return"),
        bridge_ret0("zoomIn()Z", "zoomIn", "Z", "move-result", "return"),
        bridge_ret0("zoomOut()Z", "zoomOut", "Z", "move-result", "return"),
        bridge_ret0("getUrl()Ljava/lang/String;", "getUrl", "Ljava/lang/String;"),
        bridge_ret0("getOriginalUrl()Ljava/lang/String;", "getOriginalUrl", "Ljava/lang/String;"),
        bridge_ret0("getTitle()Ljava/lang/String;", "getTitle", "Ljava/lang/String;"),
        bridge_ret0("getProgress()I", "getProgress", "I", "move-result", "return"),
        bridge_ret0("getScale()F", "getScale", "F", "move-result", "return"),
        bridge_ret0("getFavicon()Landroid/graphics/Bitmap;", "getFavicon", "Landroid/graphics/Bitmap;"),
        bridge_ret0("getCertificate()Landroid/net/http/SslCertificate;", "getCertificate", "Landroid/net/http/SslCertificate;"),
        bridge_ret0("getContentHeight()I", "getContentHeight", "I", "move-result", "return"),
        bridge_ret0("getContentWidth()I", "getContentWidth", "I", "move-result", "return"),
        bridge_ret0("capturePicture()Landroid/graphics/Picture;", "capturePicture", "Landroid/graphics/Picture;"),
        bridge_ret0("getHitTestResult()Landroid/webview/WebView$HitTestResult;", "getHitTestResult", "Landroid/webview/WebView$HitTestResult;"),
        bridge_ret0("copyBackForwardList()Landroid/webview/WebBackForwardList;", "copyBackForwardList", "Landroid/webview/WebBackForwardList;"),
        bridge_ret1("saveState(Landroid/os/Bundle;)Landroid/webview/WebBackForwardList;", "saveState", "Landroid/os/Bundle;", "Landroid/webview/WebBackForwardList;"),
        bridge_ret1("restoreState(Landroid/os/Bundle;)Landroid/webview/WebBackForwardList;", "restoreState", "Landroid/os/Bundle;", "Landroid/webview/WebBackForwardList;"),
        bridge_void1("requestFocusNodeHref(Landroid/os/Message;)V", "requestFocusNodeHref", "Landroid/os/Message;"),
        bridge_void1("requestImageRef(Landroid/os/Message;)V", "requestImageRef", "Landroid/os/Message;"),
        ("setHttpAuthUsernamePassword(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V",
         ".method public setHttpAuthUsernamePassword(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V\n    .registers 11\n    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n    move-object v1, p1\n    move-object v2, p2\n    move-object v3, p3\n    move-object v4, p4\n    invoke-static {v0, v1, v2, v3, v4}, Landroid/webview/ChromiumBridge;->setHttpAuthUsernamePassword(Landroid/webview/WebView;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V\n    return-void\n.end method"),
        ("getHttpAuthUsernamePassword(Ljava/lang/String;Ljava/lang/String;)[Ljava/lang/String;",
         ".method public getHttpAuthUsernamePassword(Ljava/lang/String;Ljava/lang/String;)[Ljava/lang/String;\n    .registers 4\n    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n    invoke-static {v0, p1, p2}, Landroid/webview/ChromiumBridge;->getHttpAuthUsernamePassword(Landroid/webview/WebView;Ljava/lang/String;Ljava/lang/String;)[Ljava/lang/String;\n    move-result-object v0\n    return-object v0\n.end method"),
        # Safe no-ops for WebViewClassic methods that touch stubbed WebViewCore
        ("stopFlashTimer()V", ".method public stopFlashTimer()V\n    .registers 1\n    return-void\n.end method"),
        ("setShouldMonitorWebCoreThread()V", ".method public static setShouldMonitorWebCoreThread()V\n    .registers 0\n    return-void\n.end method"),
        ("setWebBackForwardListClient(Landroid/webview/WebBackForwardListClient;)V", ".method public setWebBackForwardListClient(Landroid/webview/WebBackForwardListClient;)V\n    .registers 2\n    return-void\n.end method"),
        ("pauseWebCoreDraw(Z)V", ".method public pauseWebCoreDraw(Z)V\n    .registers 2\n    return-void\n.end method"),
        ("putInBackground()V", ".method public putInBackground()V\n    .registers 1\n    return-void\n.end method"),
        ("clearViewState()V", ".method public clearViewState()V\n    .registers 1\n    return-void\n.end method"),
        ("debugDump()V", ".method public debugDump()V\n    .registers 1\n    return-void\n.end method"),
        ("setJsFlags(Ljava/lang/String;)V", ".method public setJsFlags(Ljava/lang/String;)V\n    .registers 2\n    return-void\n.end method"),
        ("setNetworkType(Ljava/lang/String;Ljava/lang/String;)V", ".method public setNetworkType(Ljava/lang/String;Ljava/lang/String;)V\n    .registers 3\n    return-void\n.end method"),
        ("getBaseLayer()I", ".method public getBaseLayer()I\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("getVisibleTitleHeight()I", ".method public getVisibleTitleHeight()I\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("getTitleHeight()I", ".method public getTitleHeight()I\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("getScreenShot()Landroid/graphics/Picture;", ".method public getScreenShot()Landroid/graphics/Picture;\n    .registers 2\n    const/4 v0, 0x0\n    return-object v0\n.end method"),
        ("getUAInLoading()Ljava/lang/String;", ".method public getUAInLoading()Ljava/lang/String;\n    .registers 2\n    const/4 v0, 0x0\n    return-object v0\n.end method"),
        ("isPrivateBrowsingEnabled()Z", ".method public isPrivateBrowsingEnabled()Z\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("onDraw(Landroid/graphics/Canvas;)V", ".method public onDraw(Landroid/graphics/Canvas;)V\n    .registers 2\n    return-void\n.end method"),
        ("onAttachedToWindow()V", ".method public onAttachedToWindow()V\n    .registers 1\n    return-void\n.end method"),
        ("onDetachedFromWindow()V", ".method public onDetachedFromWindow()V\n    .registers 1\n    return-void\n.end method"),
        ("onMeasure(II)V", ".method public onMeasure(II)V\n    .registers 3\n    return-void\n.end method"),
        ("onSizeChanged(IIII)V",
         ".method public onSizeChanged(IIII)V\n    .registers 6\n    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n    invoke-static {v0, p1, p2}, Landroid/webview/ChromiumBridge;->ensureSize(Landroid/webview/WebView;II)V\n    return-void\n.end method"),
        ("onFocusChanged(ZILandroid/graphics/Rect;)V", ".method public onFocusChanged(ZILandroid/graphics/Rect;)V\n    .registers 4\n    return-void\n.end method"),
        ("onWindowFocusChanged(Z)V", ".method public onWindowFocusChanged(Z)V\n    .registers 2\n    return-void\n.end method"),
        ("onVisibilityChanged(Landroid/view/View;I)V", ".method public onVisibilityChanged(Landroid/view/View;I)V\n    .registers 3\n    return-void\n.end method"),
        ("onScrollChanged(IIII)V", ".method public onScrollChanged(IIII)V\n    .registers 5\n    return-void\n.end method"),
        ("computeScroll()V", ".method public computeScroll()V\n    .registers 1\n    return-void\n.end method"),
        ("onKeyEvent(Landroid/view/KeyEvent;)Z", ".method public onKeyEvent(Landroid/view/KeyEvent;)Z\n    .registers 3\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("onKeyDown(ILandroid/view/KeyEvent;)Z", ".method public onKeyDown(ILandroid/view/KeyEvent;)Z\n    .registers 4\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("onKeyUp(ILandroid/view/KeyEvent;)Z", ".method public onKeyUp(ILandroid/view/KeyEvent;)Z\n    .registers 4\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("dispatchKeyEvent(Landroid/view/KeyEvent;)Z", ".method public dispatchKeyEvent(Landroid/view/KeyEvent;)Z\n    .registers 3\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("onTouchEvent(Landroid/view/MotionEvent;)Z", ".method public onTouchEvent(Landroid/view/MotionEvent;)Z\n    .registers 3\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("onHoverEvent(Landroid/view/MotionEvent;)Z", ".method public onHoverEvent(Landroid/view/MotionEvent;)Z\n    .registers 3\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("onGenericMotionEvent(Landroid/view/MotionEvent;)Z", ".method public onGenericMotionEvent(Landroid/view/MotionEvent;)Z\n    .registers 3\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("onOverScrolled(IIZZ)V", ".method public onOverScrolled(IIZZ)V\n    .registers 5\n    return-void\n.end method"),
        ("onConfigurationChanged(Landroid/content/res/Configuration;)V", ".method public onConfigurationChanged(Landroid/content/res/Configuration;)V\n    .registers 2\n    return-void\n.end method"),
        ("onTrackballEvent(Landroid/view/MotionEvent;)Z", ".method public onTrackballEvent(Landroid/view/MotionEvent;)Z\n    .registers 3\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("requestFocus(ILandroid/graphics/Rect;)Z", ".method public requestFocus(ILandroid/graphics/Rect;)Z\n    .registers 4\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("computeHorizontalScrollOffset()I", ".method public computeHorizontalScrollOffset()I\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("computeHorizontalScrollRange()I", ".method public computeHorizontalScrollRange()I\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("computeVerticalScrollExtent()I", ".method public computeVerticalScrollExtent()I\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("computeVerticalScrollOffset()I", ".method public computeVerticalScrollOffset()I\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("computeVerticalScrollRange()I", ".method public computeVerticalScrollRange()I\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("performLongClick()Z", ".method public performLongClick()Z\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("showFindDialog(Ljava/lang/String;Z)Z", ".method public showFindDialog(Ljava/lang/String;Z)Z\n    .registers 4\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("showFindDialog(Landroid/webview/FindOnPageInterface;Ljava/lang/String;Z)Z", ".method public showFindDialog(Landroid/webview/FindOnPageInterface;Ljava/lang/String;Z)Z\n    .registers 5\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("notifyFindDialogDismissed()V", ".method public notifyFindDialogDismissed()V\n    .registers 1\n    return-void\n.end method"),
        ("setFrame(IIII)Z",
         ".method public setFrame(IIII)Z\n"
         "    .registers 7\n"
         "    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebViewPrivate:Landroid/webview/WebView$PrivateAccess;\n"
         "    invoke-virtual {v0, p1, p2, p3, p4}, Landroid/webview/WebView$PrivateAccess;->super_setFrame(IIII)Z\n"
         "    move-result v0\n"
         "    sub-int v1, p3, p1\n"
         "    sub-int p1, p4, p2\n"
         "    iget-object p2, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n"
         "    invoke-static {p2, v1, p1}, Landroid/webview/ChromiumBridge;->ensureSize(Landroid/webview/WebView;II)V\n"
         "    return v0\n"
         ".end method"),
        ("updateRectsForGL()V", ".method updateRectsForGL()V\n    .registers 1\n    return-void\n.end method"),
        ("setBackgroundColor(I)V",
         ".method public setBackgroundColor(I)V\n"
         "    .registers 3\n"
         "    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n"
         "    invoke-static {v0, p1}, Landroid/webview/ChromiumBridge;->setBackgroundColor(Landroid/webview/WebView;I)V\n"
         "    return-void\n"
         ".end method"),
        ("setCustomBackground(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V",
         ".method public setCustomBackground(Landroid/graphics/drawable/Drawable;Landroid/graphics/drawable/Drawable;)V\n    .registers 3\n    return-void\n.end method"),
        ("setCustomBackgroundColor(I)V",
         ".method public setCustomBackgroundColor(I)V\n"
         "    .registers 3\n"
         "    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebView:Landroid/webview/WebView;\n"
         "    invoke-static {v0, p1}, Landroid/webview/ChromiumBridge;->setBackgroundColor(Landroid/webview/WebView;I)V\n"
         "    return-void\n"
         ".end method"),
        ("setLayoutParams(Landroid/view/ViewGroup$LayoutParams;)V",
         ".method public setLayoutParams(Landroid/view/ViewGroup$LayoutParams;)V\n"
         "    .registers 3\n"
         "    iget-object v0, p0, Landroid/webview/WebViewClassic;->mWebViewPrivate:Landroid/webview/WebView$PrivateAccess;\n"
         "    invoke-virtual {v0, p1}, Landroid/webview/WebView$PrivateAccess;->super_setLayoutParams(Landroid/view/ViewGroup$LayoutParams;)V\n"
         "    return-void\n"
         ".end method"),
        ("setOverScrollMode(I)V", ".method public setOverScrollMode(I)V\n    .registers 2\n    return-void\n.end method"),
        ("setScrollBarStyle(I)V", ".method public setScrollBarStyle(I)V\n    .registers 2\n    return-void\n.end method"),
        ("requestChildRectangleOnScreen(Landroid/view/View;Landroid/graphics/Rect;Z)Z",
         ".method public requestChildRectangleOnScreen(Landroid/view/View;Landroid/graphics/Rect;Z)Z\n    .registers 5\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("onDrawVerticalScrollBar(Landroid/graphics/Canvas;Landroid/graphics/drawable/Drawable;IIII)V",
         ".method public onDrawVerticalScrollBar(Landroid/graphics/Canvas;Landroid/graphics/drawable/Drawable;IIII)V\n    .registers 7\n    return-void\n.end method"),
        ("onInitializeAccessibilityEvent(Landroid/view/accessibility/AccessibilityEvent;)V",
         ".method public onInitializeAccessibilityEvent(Landroid/view/accessibility/AccessibilityEvent;)V\n    .registers 2\n    return-void\n.end method"),
        ("onInitializeAccessibilityNodeInfo(Landroid/view/accessibility/AccessibilityNodeInfo;)V",
         ".method public onInitializeAccessibilityNodeInfo(Landroid/view/accessibility/AccessibilityNodeInfo;)V\n    .registers 2\n    return-void\n.end method"),
        ("performAccessibilityAction(ILandroid/os/Bundle;)Z",
         ".method public performAccessibilityAction(ILandroid/os/Bundle;)Z\n    .registers 4\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("onCreateInputConnection(Landroid/view/inputmethod/EditorInfo;)Landroid/view/inputmethod/InputConnection;",
         ".method public onCreateInputConnection(Landroid/view/inputmethod/EditorInfo;)Landroid/view/inputmethod/InputConnection;\n    .registers 3\n    const/4 v0, 0x0\n    return-object v0\n.end method"),
        ("onKeyMultiple(IILandroid/view/KeyEvent;)Z",
         ".method public onKeyMultiple(IILandroid/view/KeyEvent;)Z\n    .registers 5\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("canZoomIn()Z", ".method public canZoomIn()Z\n    .registers 2\n    const/4 v0, 0x1\n    return v0\n.end method"),
        ("canZoomOut()Z", ".method public canZoomOut()Z\n    .registers 2\n    const/4 v0, 0x1\n    return v0\n.end method"),
        ("documentHasImages(Landroid/os/Message;)V", ".method public documentHasImages(Landroid/os/Message;)V\n    .registers 2\n    return-void\n.end method"),
        ("flingScroll(II)V", ".method public flingScroll(II)V\n    .registers 3\n    return-void\n.end method"),
        ("getMinZoomScale()F", ".method public getMinZoomScale()F\n    .registers 2\n    const/high16 v0, 0x3f800000    # 1.0f\n    return v0\n.end method"),
        ("getTouchIconUrl()Ljava/lang/String;", ".method public getTouchIconUrl()Ljava/lang/String;\n    .registers 2\n    const/4 v0, 0x0\n    return-object v0\n.end method"),
        ("getZoomControls()Landroid/view/View;", ".method public getZoomControls()Landroid/view/View;\n    .registers 2\n    const/4 v0, 0x0\n    return-object v0\n.end method"),
        ("invokeZoomPicker()V", ".method public invokeZoomPicker()V\n    .registers 1\n    return-void\n.end method"),
        ("savePicture(Landroid/os/Bundle;Ljava/io/File;)Z", ".method public savePicture(Landroid/os/Bundle;Ljava/io/File;)Z\n    .registers 4\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("restorePicture(Landroid/os/Bundle;Ljava/io/File;)Z", ".method public restorePicture(Landroid/os/Bundle;Ljava/io/File;)Z\n    .registers 4\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("savePassword(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V", ".method public savePassword(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V\n    .registers 4\n    return-void\n.end method"),
        ("saveWebArchive(Ljava/lang/String;)V", ".method public saveWebArchive(Ljava/lang/String;)V\n    .registers 2\n    return-void\n.end method"),
        ("saveWebArchive(Ljava/lang/String;ZLandroid/webview/ValueCallback;)V", ".method public saveWebArchive(Ljava/lang/String;ZLandroid/webview/ValueCallback;)V\n    .registers 4\n    return-void\n.end method"),
        ("findHierarchyView(Ljava/lang/String;I)Landroid/view/View;", ".method public findHierarchyView(Ljava/lang/String;I)Landroid/view/View;\n    .registers 4\n    const/4 v0, 0x0\n    return-object v0\n.end method"),
        ("dumpViewHierarchyWithProperties(Ljava/io/BufferedWriter;I)V", ".method public dumpViewHierarchyWithProperties(Ljava/io/BufferedWriter;I)V\n    .registers 3\n    return-void\n.end method"),
        ("copySelection()Z", ".method public copySelection()Z\n    .registers 2\n    const/4 v0, 0x0\n    return v0\n.end method"),
        ("selectAll()V", ".method public selectAll()V\n    .registers 1\n    return-void\n.end method"),
        ("selectLink()V", ".method public selectLink()V\n    .registers 1\n    return-void\n.end method"),
        ("dumpDomTree(Z)V", ".method public dumpDomTree(Z)V\n    .registers 2\n    return-void\n.end method"),
        ("dumpRenderTree(Z)V", ".method public dumpRenderTree(Z)V\n    .registers 2\n    return-void\n.end method"),
        ("dumpDisplayTree()V", ".method public dumpDisplayTree()V\n    .registers 1\n    return-void\n.end method"),
        ("loadViewState(Ljava/io/InputStream;)V", ".method public loadViewState(Ljava/io/InputStream;)V\n    .registers 2\n    return-void\n.end method"),
        ("onVideoScaleBegin()V", ".method public onVideoScaleBegin()V\n    .registers 1\n    return-void\n.end method"),
        ("setHTML5VideoViewProxy(Landroid/webview/HTML5VideoViewProxy;Landroid/webview/ScaleGestureDetector$VideoScaleListener;)V",
         ".method public setHTML5VideoViewProxy(Landroid/webview/HTML5VideoViewProxy;Landroid/webview/ScaleGestureDetector$VideoScaleListener;)V\n    .registers 3\n    return-void\n.end method"),
        ("stopScroll()V", ".method public stopScroll()V\n    .registers 1\n    return-void\n.end method"),
    ]
    applied = 0
    for sig, rep in wvc_patches:
        pat = re.compile(r"(\.method\s+(?:[^\n]*?\s+)?" + re.escape(sig) + r"\s*\n)(.*?)(\.end method)", re.S)
        if pat.search(t):
            t = pat.sub(rep, t, count=1)
            applied += 1
        else:
            print("  SKIP (missing):", sig)
    p.write_text(t, "utf-8")
    print(f"Patched WebViewClassic ({applied}/{len(wvc_patches)} methods)")


if __name__ == "__main__":
    compile_bridge()
    patch_smali()
