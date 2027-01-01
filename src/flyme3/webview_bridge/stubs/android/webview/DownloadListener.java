package android.webview;
public interface DownloadListener {
    void onDownloadStart(String url, String ua, String cd, String mime, long len);
}
