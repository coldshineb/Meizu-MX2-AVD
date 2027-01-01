package android.webview;
public class ConsoleMessage {
    public enum MessageLevel { TIP, LOG, WARNING, ERROR, DEBUG }
    public ConsoleMessage(String msg, String src, int line, MessageLevel lvl) {}
}
