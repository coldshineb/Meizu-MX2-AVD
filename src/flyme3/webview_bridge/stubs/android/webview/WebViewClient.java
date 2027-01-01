package android.webview;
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
