package android.webview;
import android.os.Handler;
public class HttpAuthHandler extends Handler {
    public HttpAuthHandler() {}
    public void proceed(String u, String p) {}
    public void cancel() {}
    public boolean useHttpAuthUsernamePassword() { return false; }
}
