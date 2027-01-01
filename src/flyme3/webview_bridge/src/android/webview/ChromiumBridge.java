package android.webview;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Picture;
import android.net.http.SslCertificate;
import android.net.http.SslError;
import android.os.Bundle;
import android.os.Message;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AbsoluteLayout;

import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import java.util.WeakHashMap;

/**
 * Bridges Flyme 3 legacy android.webview.* API onto x86-19 native Chromium android.webkit.*
 * so authentic Flyme 3 priv-app/Browser.apk (plus Email/Exchange) run unmodified on x86.
 */
public final class ChromiumBridge {
    private static final WeakHashMap<WebView, android.webkit.WebView> sViews =
            new WeakHashMap<WebView, android.webkit.WebView>();
    private static final WeakHashMap<WebView, WebViewClient> sViewClients =
            new WeakHashMap<WebView, WebViewClient>();
    private static final WeakHashMap<WebView, WebChromeClient> sChromeClients =
            new WeakHashMap<WebView, WebChromeClient>();
    private static final WeakHashMap<WebView, WebSettingsClassic> sSettings =
            new WeakHashMap<WebView, WebSettingsClassic>();
    private static final WeakHashMap<WebSettingsClassic, android.webkit.WebSettings> sCrSettings =
            new WeakHashMap<WebSettingsClassic, android.webkit.WebSettings>();

    private ChromiumBridge() {}

    public static void init(WebViewClassic classic, WebView mzView,
                            Map<String, Object> jsInterfaces, boolean privateBrowsing) {
        if (mzView == null) return;
        android.webkit.WebView cr;
        synchronized (sViews) {
            cr = sViews.get(mzView);
            if (cr != null) return;
        }
        Context ctx = mzView.getContext();
        cr = new android.webkit.WebView(ctx);
        cr.setFocusable(true);
        cr.setFocusableInTouchMode(true);
        @SuppressWarnings("deprecation")
        AbsoluteLayout.LayoutParams lp = new AbsoluteLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 0);
        try {
            mzView.removeAllViews();
            mzView.addView(cr, lp);
        } catch (Throwable ignored) {}

        android.webkit.WebSettings crSet = cr.getSettings();
        crSet.setJavaScriptEnabled(true);
        crSet.setDomStorageEnabled(true);
        crSet.setDatabaseEnabled(true);
        crSet.setUseWideViewPort(true);
        crSet.setLoadWithOverviewMode(true);
        crSet.setBuiltInZoomControls(true);
        crSet.setDisplayZoomControls(false);

        WebSettingsClassic mzSet = new WebSettingsClassic(ctx, classic);
        synchronized (sViews) {
            sViews.put(mzView, cr);
            sSettings.put(mzView, mzSet);
            sCrSettings.put(mzSet, crSet);
        }
        if (jsInterfaces != null) {
            for (Map.Entry<String, Object> e : jsInterfaces.entrySet()) {
                if (e.getKey() != null && e.getValue() != null) {
                    cr.addJavascriptInterface(e.getValue(), e.getKey());
                }
            }
        }
    }

    public static android.webkit.WebView get(WebView mzView) {
        if (mzView == null) return null;
        synchronized (sViews) {
            return sViews.get(mzView);
        }
    }

    public static WebSettingsClassic getSettings(WebView mzView) {
        if (mzView == null) return null;
        synchronized (sViews) {
            return sSettings.get(mzView);
        }
    }

    public static android.webkit.WebSettings getCrSettings(WebSettingsClassic mzSet) {
        if (mzSet == null) return null;
        synchronized (sViews) {
            return sCrSettings.get(mzSet);
        }
    }

    public static void ensureSize(WebView mzView, int w, int h) {
        android.webkit.WebView cr = get(mzView);
        if (cr != null && w > 0 && h > 0) {
            int msW = View.MeasureSpec.makeMeasureSpec(w, View.MeasureSpec.EXACTLY);
            int msH = View.MeasureSpec.makeMeasureSpec(h, View.MeasureSpec.EXACTLY);
            cr.measure(msW, msH);
            cr.layout(0, 0, w, h);
        }
    }

    // --- Navigation / Loading ---
    public static void loadUrl(WebView w, String url) {
        android.webkit.WebView c = get(w);
        if (c != null && url != null) c.loadUrl(url);
    }

    public static void loadUrl(WebView w, String url, Map<String, String> headers) {
        android.webkit.WebView c = get(w);
        if (c != null && url != null) {
            if (headers != null) c.loadUrl(url, headers);
            else c.loadUrl(url);
        }
    }

    public static void postUrl(WebView w, String url, byte[] data) {
        android.webkit.WebView c = get(w);
        if (c != null && url != null) c.postUrl(url, data);
    }

    public static void loadData(WebView w, String data, String mime, String enc) {
        android.webkit.WebView c = get(w);
        if (c != null) c.loadData(data, mime, enc);
    }

    public static void loadDataWithBaseURL(WebView w, String base, String data, String mime, String enc, String hist) {
        android.webkit.WebView c = get(w);
        if (c != null) c.loadDataWithBaseURL(base, data, mime, enc, hist);
    }

    public static void reload(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.reload();
    }

    public static void stopLoading(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.stopLoading();
    }

    public static boolean canGoBack(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null && c.canGoBack();
    }

    public static boolean canGoForward(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null && c.canGoForward();
    }

    public static boolean canGoBackOrForward(WebView w, int steps) {
        android.webkit.WebView c = get(w);
        return c != null && c.canGoBackOrForward(steps);
    }

    public static void goBack(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.goBack();
    }

    public static void goForward(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.goForward();
    }

    public static void goBackOrForward(WebView w, int steps) {
        android.webkit.WebView c = get(w);
        if (c != null) c.goBackOrForward(steps);
    }

    public static void destroy(WebView w) {
        android.webkit.WebView c;
        synchronized (sViews) {
            c = sViews.remove(w);
            sViewClients.remove(w);
            sChromeClients.remove(w);
            WebSettingsClassic s = sSettings.remove(w);
            if (s != null) sCrSettings.remove(s);
        }
        if (c != null) {
            try {
                if (c.getParent() instanceof ViewGroup) {
                    ((ViewGroup) c.getParent()).removeView(c);
                }
                c.destroy();
            } catch (Throwable ignored) {}
        }
    }

    public static void onPause(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.onPause();
    }

    public static void onResume(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.onResume();
    }

    public static void pauseTimers(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.pauseTimers();
    }

    public static void resumeTimers(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.resumeTimers();
    }

    public static void freeMemory(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.freeMemory();
    }

    public static void clearCache(WebView w, boolean includeDisk) {
        android.webkit.WebView c = get(w);
        if (c != null) c.clearCache(includeDisk);
    }

    public static void clearHistory(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.clearHistory();
    }

    public static void clearFormData(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.clearFormData();
    }

    public static void clearSslPreferences(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.clearSslPreferences();
    }

    public static void clearMatches(WebView w) {
        android.webkit.WebView c = get(w);
        if (c != null) c.clearMatches();
    }

    public static int findAll(WebView w, String find) {
        android.webkit.WebView c = get(w);
        if (c != null && find != null) return c.findAll(find);
        return 0;
    }

    public static void findAllAsync(WebView w, String find) {
        android.webkit.WebView c = get(w);
        if (c != null && find != null) c.findAllAsync(find);
    }

    public static void findNext(WebView w, boolean forward) {
        android.webkit.WebView c = get(w);
        if (c != null) c.findNext(forward);
    }

    public static void addJavascriptInterface(WebView w, Object obj, String name) {
        android.webkit.WebView c = get(w);
        if (c != null && obj != null && name != null) c.addJavascriptInterface(obj, name);
    }

    public static void removeJavascriptInterface(WebView w, String name) {
        android.webkit.WebView c = get(w);
        if (c != null && name != null) c.removeJavascriptInterface(name);
    }

    public static void setNetworkAvailable(WebView w, boolean up) {
        android.webkit.WebView c = get(w);
        if (c != null) c.setNetworkAvailable(up);
    }

    public static void setInitialScale(WebView w, int scale) {
        android.webkit.WebView c = get(w);
        if (c != null) c.setInitialScale(scale);
    }

    public static void setBackgroundColor(WebView w, int color) {
        android.webkit.WebView c = get(w);
        if (c != null) c.setBackgroundColor(color);
    }

    public static boolean pageUp(WebView w, boolean top) {
        android.webkit.WebView c = get(w);
        return c != null && c.pageUp(top);
    }

    public static boolean pageDown(WebView w, boolean bottom) {
        android.webkit.WebView c = get(w);
        return c != null && c.pageDown(bottom);
    }

    public static boolean zoomIn(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null && c.zoomIn();
    }

    public static boolean zoomOut(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null && c.zoomOut();
    }

    public static String getUrl(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null ? c.getUrl() : null;
    }

    public static String getOriginalUrl(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null ? c.getOriginalUrl() : null;
    }

    public static String getTitle(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null ? c.getTitle() : null;
    }

    public static int getProgress(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null ? c.getProgress() : 0;
    }

    public static float getScale(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null ? c.getScale() : 1.0f;
    }

    public static Bitmap getFavicon(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null ? c.getFavicon() : null;
    }

    public static SslCertificate getCertificate(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null ? c.getCertificate() : null;
    }

    public static int getContentHeight(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null ? c.getContentHeight() : 0;
    }

    public static int getContentWidth(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null ? c.getWidth() : 0;
    }

    public static Picture capturePicture(WebView w) {
        android.webkit.WebView c = get(w);
        return c != null ? c.capturePicture() : null;
    }

    public static WebView.HitTestResult getHitTestResult(WebView w) {
        WebView.HitTestResult out = new WebView.HitTestResult();
        android.webkit.WebView c = get(w);
        if (c != null) {
            android.webkit.WebView.HitTestResult r = c.getHitTestResult();
            if (r != null) {
                out.setType(r.getType());
                out.setExtra(r.getExtra());
            }
        }
        return out;
    }

    public static WebBackForwardList copyBackForwardList(WebView w) {
        android.webkit.WebView c = get(w);
        if (c == null) return new BridgeBackForwardList(null);
        return new BridgeBackForwardList(c.copyBackForwardList());
    }

    public static WebBackForwardList saveState(WebView w, Bundle out) {
        android.webkit.WebView c = get(w);
        if (c == null || out == null) return null;
        return new BridgeBackForwardList(c.saveState(out));
    }

    public static WebBackForwardList restoreState(WebView w, Bundle in) {
        android.webkit.WebView c = get(w);
        if (c == null || in == null) return null;
        return new BridgeBackForwardList(c.restoreState(in));
    }

    public static void requestFocusNodeHref(WebView w, Message msg) {
        android.webkit.WebView c = get(w);
        if (c != null && msg != null) c.requestFocusNodeHref(msg);
    }

    public static void requestImageRef(WebView w, Message msg) {
        android.webkit.WebView c = get(w);
        if (c != null && msg != null) c.requestImageRef(msg);
    }

    public static void setHttpAuthUsernamePassword(WebView w, String h, String r, String u, String p) {
        android.webkit.WebView c = get(w);
        if (c != null) c.setHttpAuthUsernamePassword(h, r, u, p);
    }

    public static String[] getHttpAuthUsernamePassword(WebView w, String h, String r) {
        android.webkit.WebView c = get(w);
        return c != null ? c.getHttpAuthUsernamePassword(h, r) : null;
    }

    // --- Clients ---
    public static WebViewClient getWebViewClient(WebView w) {
        synchronized (sViews) { return sViewClients.get(w); }
    }

    public static WebChromeClient getWebChromeClient(WebView w) {
        synchronized (sViews) { return sChromeClients.get(w); }
    }

    public static void setWebViewClient(final WebView mz, final WebViewClient client) {
        synchronized (sViews) { sViewClients.put(mz, client); }
        android.webkit.WebView cr = get(mz);
        if (cr == null) return;
        if (client == null) {
            cr.setWebViewClient(new android.webkit.WebViewClient());
            return;
        }
        cr.setWebViewClient(new android.webkit.WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(android.webkit.WebView v, String url) {
                return client.shouldOverrideUrlLoading(mz, url);
            }

            @Override
            public void onPageStarted(android.webkit.WebView v, String url, Bitmap fav) {
                client.onPageStarted(mz, url, fav);
            }

            @Override
            public void onPageFinished(android.webkit.WebView v, String url) {
                client.onPageFinished(mz, url);
            }

            @Override
            public void onLoadResource(android.webkit.WebView v, String url) {
                client.onLoadResource(mz, url);
            }

            @Override
            public void onReceivedError(android.webkit.WebView v, int code, String desc, String url) {
                client.onReceivedError(mz, code, desc, url);
            }

            @Override
            public void doUpdateVisitedHistory(android.webkit.WebView v, String url, boolean isReload) {
                client.doUpdateVisitedHistory(mz, url, isReload);
            }

            @Override
            public void onFormResubmission(android.webkit.WebView v, Message dontResend, Message resend) {
                client.onFormResubmission(mz, dontResend, resend);
            }

            @Override
            public android.webkit.WebResourceResponse shouldInterceptRequest(android.webkit.WebView v, String url) {
                WebResourceResponse r = client.shouldInterceptRequest(mz, url);
                if (r == null) return null;
                return new android.webkit.WebResourceResponse(r.getMimeType(), r.getEncoding(), r.getData());
            }

            @Override
            public void onReceivedSslError(android.webkit.WebView v, android.webkit.SslErrorHandler h, SslError err) {
                client.onReceivedSslError(mz, new BridgeSslErrorHandler(h), err);
            }

            @Override
            public void onReceivedHttpAuthRequest(android.webkit.WebView v, android.webkit.HttpAuthHandler h, String host, String realm) {
                client.onReceivedHttpAuthRequest(mz, new BridgeHttpAuthHandler(h), host, realm);
            }

            @Override
            public void onReceivedLoginRequest(android.webkit.WebView v, String realm, String account, String args) {
                client.onReceivedLoginRequest(mz, realm, account, args);
            }

            @Override
            public boolean shouldOverrideKeyEvent(android.webkit.WebView v, KeyEvent event) {
                return client.shouldOverrideKeyEvent(mz, event);
            }

            @Override
            public void onUnhandledKeyEvent(android.webkit.WebView v, KeyEvent event) {
                client.onUnhandledKeyEvent(mz, event);
            }

            @Override
            public void onScaleChanged(android.webkit.WebView v, float oldS, float newS) {
                client.onScaleChanged(mz, oldS, newS);
            }
        });
    }

    public static void setWebChromeClient(final WebView mz, final WebChromeClient client) {
        synchronized (sViews) { sChromeClients.put(mz, client); }
        android.webkit.WebView cr = get(mz);
        if (cr == null) return;
        if (client == null) {
            cr.setWebChromeClient(new android.webkit.WebChromeClient());
            return;
        }
        cr.setWebChromeClient(new android.webkit.WebChromeClient() {
            @Override
            public void onProgressChanged(android.webkit.WebView v, int p) {
                client.onProgressChanged(mz, p);
            }

            @Override
            public void onReceivedTitle(android.webkit.WebView v, String title) {
                client.onReceivedTitle(mz, title);
            }

            @Override
            public void onReceivedIcon(android.webkit.WebView v, Bitmap icon) {
                client.onReceivedIcon(mz, icon);
            }

            @Override
            public void onReceivedTouchIconUrl(android.webkit.WebView v, String url, boolean precomposed) {
                client.onReceivedTouchIconUrl(mz, url, precomposed);
            }

            @Override
            public void onShowCustomView(View view, final CustomViewCallback cb) {
                client.onShowCustomView(view, new WebChromeClient.CustomViewCallback() {
                    @Override public void onCustomViewHidden() {
                        if (cb != null) cb.onCustomViewHidden();
                    }
                });
            }

            @Override
            public void onHideCustomView() {
                client.onHideCustomView();
            }

            @Override
            public boolean onCreateWindow(android.webkit.WebView v, boolean dialog, boolean userGesture, Message resultMsg) {
                return client.onCreateWindow(mz, dialog, userGesture, resultMsg);
            }

            @Override
            public void onRequestFocus(android.webkit.WebView v) {
                client.onRequestFocus(mz);
            }

            @Override
            public void onCloseWindow(android.webkit.WebView v) {
                client.onCloseWindow(mz);
            }

            @Override
            public Bitmap getDefaultVideoPoster() {
                return client.getDefaultVideoPoster();
            }

            @Override
            public View getVideoLoadingProgressView() {
                return client.getVideoLoadingProgressView();
            }

            @Override
            public void getVisitedHistory(final android.webkit.ValueCallback<String[]> cb) {
                client.getVisitedHistory(new ValueCallback<String[]>() {
                    @Override public void onReceiveValue(String[] val) {
                        if (cb != null) cb.onReceiveValue(val);
                    }
                });
            }

            @Override
            public boolean onConsoleMessage(android.webkit.ConsoleMessage m) {
                ConsoleMessage.MessageLevel lvl = ConsoleMessage.MessageLevel.LOG;
                if (m.messageLevel() != null) {
                    try { lvl = ConsoleMessage.MessageLevel.valueOf(m.messageLevel().name()); }
                    catch (Throwable ignored) {}
                }
                return client.onConsoleMessage(new ConsoleMessage(m.message(), m.sourceId(), m.lineNumber(), lvl));
            }

            @Override
            public void onGeolocationPermissionsShowPrompt(String origin, final android.webkit.GeolocationPermissions.Callback cb) {
                client.onGeolocationPermissionsShowPrompt(origin, new GeolocationPermissions.Callback() {
                    @Override public void invoke(String o, boolean allow, boolean retain) {
                        if (cb != null) cb.invoke(o, allow, retain);
                    }
                });
            }

            @Override
            public void onGeolocationPermissionsHidePrompt() {
                client.onGeolocationPermissionsHidePrompt();
            }

            @Override
            public void onExceededDatabaseQuota(String url, String id, long quota, long est, long total,
                                                final android.webkit.WebStorage.QuotaUpdater u) {
                client.onExceededDatabaseQuota(url, id, quota, est, total, new WebStorage.QuotaUpdater() {
                    @Override public void updateQuota(long q) { if (u != null) u.updateQuota(q); }
                });
            }

            @Override
            public void onReachedMaxAppCacheSize(long space, long total,
                                                 final android.webkit.WebStorage.QuotaUpdater u) {
                client.onReachedMaxAppCacheSize(space, total, new WebStorage.QuotaUpdater() {
                    @Override public void updateQuota(long q) { if (u != null) u.updateQuota(q); }
                });
            }
        });
    }

    public static void setDownloadListener(WebView mz, final DownloadListener listener) {
        android.webkit.WebView cr = get(mz);
        if (cr == null) return;
        if (listener == null) {
            cr.setDownloadListener(null);
            return;
        }
        cr.setDownloadListener(new android.webkit.DownloadListener() {
            @Override
            public void onDownloadStart(String url, String ua, String cd, String mime, long len) {
                if (listener instanceof BrowserDownloadListener) {
                    ((BrowserDownloadListener) listener).onDownloadStart(url, ua, cd, mime, "", len);
                } else {
                    listener.onDownloadStart(url, ua, cd, mime, len);
                }
            }
        });
    }

    // --- Settings forwarding ---
    public static void setJs(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setJavaScriptEnabled(v);
    }
    public static void setJsAuto(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setJavaScriptCanOpenWindowsAutomatically(v);
    }
    public static void setDom(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setDomStorageEnabled(v);
    }
    public static void setDb(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setDatabaseEnabled(v);
    }
    public static void setDbPath(WebSettingsClassic s, String v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null && v != null) c.setDatabasePath(v);
    }
    public static void setAppCache(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setAppCacheEnabled(v);
    }
    public static void setAppCachePath(WebSettingsClassic s, String v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null && v != null) c.setAppCachePath(v);
    }
    public static void setAppCacheMax(WebSettingsClassic s, long v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setAppCacheMaxSize(v);
    }
    public static void setWideViewport(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setUseWideViewPort(v);
    }
    public static void setOverview(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setLoadWithOverviewMode(v);
    }
    public static void setBuiltInZoom(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setBuiltInZoomControls(v);
    }
    public static void setDisplayZoom(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setDisplayZoomControls(v);
    }
    public static void setLoadsImages(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setLoadsImagesAutomatically(v);
    }
    public static void setTextZoom(WebSettingsClassic s, int v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setTextZoom(v);
    }
    public static void setMinFont(WebSettingsClassic s, int v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setMinimumFontSize(v);
    }
    public static void setMinLogFont(WebSettingsClassic s, int v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setMinimumLogicalFontSize(v);
    }
    public static void setDefFont(WebSettingsClassic s, int v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setDefaultFontSize(v);
    }
    public static void setDefFixedFont(WebSettingsClassic s, int v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setDefaultFixedFontSize(v);
    }
    public static void setDefEncoding(WebSettingsClassic s, String v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null && v != null) c.setDefaultTextEncodingName(v);
    }
    public static void setGeo(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setGeolocationEnabled(v);
    }
    public static void setGeoPath(WebSettingsClassic s, String v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null && v != null) c.setGeolocationDatabasePath(v);
    }
    public static void setMultiWin(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setSupportMultipleWindows(v);
    }
    public static void setAllowFileFromFile(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setAllowFileAccessFromFileURLs(v);
    }
    public static void setAllowUnivFromFile(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setAllowUniversalAccessFromFileURLs(v);
    }
    public static void setAllowContent(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setAllowContentAccess(v);
    }
    public static void setAllowFile(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setAllowFileAccess(v);
    }
    public static void setUA(WebSettingsClassic s, String ua) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setUserAgentString(ua);
    }
    public static String getUA(WebSettingsClassic s) {
        android.webkit.WebSettings c = getCrSettings(s);
        return c != null ? c.getUserAgentString() : "";
    }
    public static void setLayoutAlgo(WebSettingsClassic s, WebSettings.LayoutAlgorithm alg) {
        android.webkit.WebSettings c = getCrSettings(s);
        if (c == null || alg == null) return;
        try { c.setLayoutAlgorithm(android.webkit.WebSettings.LayoutAlgorithm.valueOf(alg.name())); }
        catch (Throwable ignored) {}
    }
    public static void setPluginState(WebSettingsClassic s, WebSettings.PluginState ps) {
        android.webkit.WebSettings c = getCrSettings(s);
        if (c == null || ps == null) return;
        try { c.setPluginState(android.webkit.WebSettings.PluginState.valueOf(ps.name())); }
        catch (Throwable ignored) {}
    }
    public static void setSaveForm(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setSaveFormData(v);
    }
    public static void setSavePwd(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setSavePassword(v);
    }
    public static void setNeedInitFocus(WebSettingsClassic s, boolean v) {
        android.webkit.WebSettings c = getCrSettings(s); if (c != null) c.setNeedInitialFocus(v);
    }

    // --- Singletons ---
    public static void createCookieSync(Context ctx) {
        try { android.webkit.CookieSyncManager.createInstance(ctx); } catch (Throwable ignored) {}
    }
    public static void cookieSync() {
        try { android.webkit.CookieSyncManager.getInstance().sync(); } catch (Throwable ignored) {}
    }
    public static void cookieStartSync() {
        try { android.webkit.CookieSyncManager.getInstance().startSync(); } catch (Throwable ignored) {}
    }
    public static void cookieStopSync() {
        try { android.webkit.CookieSyncManager.getInstance().stopSync(); } catch (Throwable ignored) {}
    }
    public static void cookieResetSync() {
        try { android.webkit.CookieSyncManager.getInstance().resetSync(); } catch (Throwable ignored) {}
    }
    public static boolean acceptCookie() {
        return android.webkit.CookieManager.getInstance().acceptCookie();
    }
    public static void setAcceptCookie(boolean v) {
        android.webkit.CookieManager.getInstance().setAcceptCookie(v);
    }
    public static String getCookie(String url) {
        return url != null ? android.webkit.CookieManager.getInstance().getCookie(url) : null;
    }
    public static void setCookie(String url, String val) {
        if (url != null) android.webkit.CookieManager.getInstance().setCookie(url, val);
    }
    public static boolean hasCookies() {
        return android.webkit.CookieManager.getInstance().hasCookies();
    }
    public static void removeAllCookie() {
        android.webkit.CookieManager.getInstance().removeAllCookie();
    }
    public static void removeSessionCookie() {
        android.webkit.CookieManager.getInstance().removeSessionCookie();
    }
    public static void removeExpiredCookie() {
        android.webkit.CookieManager.getInstance().removeExpiredCookie();
    }
    public static void storageDeleteAll() {
        android.webkit.WebStorage.getInstance().deleteAllData();
    }
    public static void storageDeleteOrigin(String o) {
        if (o != null) android.webkit.WebStorage.getInstance().deleteOrigin(o);
    }
    public static void storageGetOrigins(final ValueCallback<Map> cb) {
        android.webkit.WebStorage.getInstance().getOrigins(new android.webkit.ValueCallback<Map>() {
            @Override
            public void onReceiveValue(Map value) {
                Map<String, WebStorage.Origin> out = new HashMap<String, WebStorage.Origin>();
                if (value != null) {
                    for (Object k : value.keySet()) {
                        Object v = value.get(k);
                        if (v instanceof android.webkit.WebStorage.Origin) {
                            android.webkit.WebStorage.Origin o = (android.webkit.WebStorage.Origin) v;
                            out.put(String.valueOf(k), new WebStorage.Origin(o.getOrigin(), o.getQuota(), o.getUsage()));
                        }
                    }
                }
                if (cb != null) cb.onReceiveValue(out);
            }
        });
    }
    public static void storageGetUsage(String o, final ValueCallback<Long> cb) {
        android.webkit.WebStorage.getInstance().getUsageForOrigin(o, new android.webkit.ValueCallback<Long>() {
            @Override public void onReceiveValue(Long v) { if (cb != null) cb.onReceiveValue(v); }
        });
    }
    public static void geoAllow(String o) { android.webkit.GeolocationPermissions.getInstance().allow(o); }
    public static void geoClear(String o) { android.webkit.GeolocationPermissions.getInstance().clear(o); }
    public static void geoClearAll() { android.webkit.GeolocationPermissions.getInstance().clearAll(); }
    public static void geoGetAllowed(String o, final ValueCallback<Boolean> cb) {
        android.webkit.GeolocationPermissions.getInstance().getAllowed(o, new android.webkit.ValueCallback<Boolean>() {
            @Override public void onReceiveValue(Boolean v) { if (cb != null) cb.onReceiveValue(v); }
        });
    }
    public static void geoGetOrigins(final ValueCallback<Set<String>> cb) {
        android.webkit.GeolocationPermissions.getInstance().getOrigins(new android.webkit.ValueCallback<Set<String>>() {
            @Override public void onReceiveValue(Set<String> v) { if (cb != null) cb.onReceiveValue(v); }
        });
    }
    public static void iconOpen(String path) { android.webkit.WebIconDatabase.getInstance().open(path); }
    public static void iconClose() { android.webkit.WebIconDatabase.getInstance().close(); }
    public static void iconRemoveAll() { android.webkit.WebIconDatabase.getInstance().removeAllIcons(); }
    public static void iconRelease(String url) { android.webkit.WebIconDatabase.getInstance().releaseIconForPageUrl(url); }
    public static void dbClearForm(Context ctx) { android.webkit.WebViewDatabase.getInstance(ctx).clearFormData(); }
    public static void dbClearHttpAuth(Context ctx) { android.webkit.WebViewDatabase.getInstance(ctx).clearHttpAuthUsernamePassword(); }
    public static void dbClearUserPwd(Context ctx) { android.webkit.WebViewDatabase.getInstance(ctx).clearUsernamePassword(); }

    // --- Wrapper Classes ---
    private static final class BridgeSslErrorHandler extends SslErrorHandler {
        private final android.webkit.SslErrorHandler mCr;
        BridgeSslErrorHandler(android.webkit.SslErrorHandler cr) { mCr = cr; }
        @Override public void proceed() { if (mCr != null) mCr.proceed(); }
        @Override public void cancel() { if (mCr != null) mCr.cancel(); }
    }

    private static final class BridgeHttpAuthHandler extends HttpAuthHandler {
        private final android.webkit.HttpAuthHandler mCr;
        BridgeHttpAuthHandler(android.webkit.HttpAuthHandler cr) { mCr = cr; }
        @Override public void proceed(String u, String p) { if (mCr != null) mCr.proceed(u, p); }
        @Override public void cancel() { if (mCr != null) mCr.cancel(); }
        @Override public boolean useHttpAuthUsernamePassword() { return mCr != null && mCr.useHttpAuthUsernamePassword(); }
    }

    private static final class BridgeHistoryItem extends WebHistoryItem {
        private final android.webkit.WebHistoryItem mCr;
        BridgeHistoryItem(android.webkit.WebHistoryItem cr) { mCr = cr; }
        @Override public String getUrl() { return mCr != null ? mCr.getUrl() : null; }
        @Override public String getOriginalUrl() { return mCr != null ? mCr.getOriginalUrl() : null; }
        @Override public String getTitle() { return mCr != null ? mCr.getTitle() : null; }
        @Override public Bitmap getFavicon() { return mCr != null ? mCr.getFavicon() : null; }
        @Override protected BridgeHistoryItem clone() { return new BridgeHistoryItem(mCr); }
    }

    private static final class BridgeBackForwardList extends WebBackForwardList {
        private final android.webkit.WebBackForwardList mCr;
        BridgeBackForwardList(android.webkit.WebBackForwardList cr) { mCr = cr; }
        @Override public WebHistoryItem getCurrentItem() {
            return (mCr != null && mCr.getCurrentItem() != null) ? new BridgeHistoryItem(mCr.getCurrentItem()) : null;
        }
        @Override public int getCurrentIndex() { return mCr != null ? mCr.getCurrentIndex() : -1; }
        @Override public WebHistoryItem getItemAtIndex(int idx) {
            return (mCr != null && mCr.getItemAtIndex(idx) != null) ? new BridgeHistoryItem(mCr.getItemAtIndex(idx)) : null;
        }
        @Override public int getSize() { return mCr != null ? mCr.getSize() : 0; }
        @Override protected BridgeBackForwardList clone() { return new BridgeBackForwardList(mCr); }
    }
}
