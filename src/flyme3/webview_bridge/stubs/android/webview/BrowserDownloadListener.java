package android.webview;
public abstract class BrowserDownloadListener implements DownloadListener {
    public abstract void onDownloadStart(String url, String ua, String cd, String mime, String referer, long len);
    public void onDownloadStart(String url, String ua, String cd, String mime, long len) {}
}
