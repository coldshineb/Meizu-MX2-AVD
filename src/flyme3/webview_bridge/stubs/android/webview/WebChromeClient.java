package android.webview;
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
