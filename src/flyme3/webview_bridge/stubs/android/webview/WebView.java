package android.webview;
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
