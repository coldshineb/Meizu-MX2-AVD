package android.webview;
public class WebStorage {
    public interface QuotaUpdater { void updateQuota(long newQuota); }
    public static class Origin {
        public Origin(String origin, long quota, long usage) {}
    }
}
