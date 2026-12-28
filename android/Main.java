package app.shell;

import android.app.Activity;
import android.content.ContentValues;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Insets;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.TextView;
import android.widget.Toast;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.*;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.URL;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;

/** Runs the unchanged desktop web app inside a Linux userland (proot) and shows it in a WebView. */
public class Main extends Activity {
    static Process server;
    private WebView web;
    private JSONObject cfg;
    private String base;
    private ValueCallback<Uri[]> chooser;
    private Uri photo;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);  // the page has its own title
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);  // jobs take minutes
        if (Build.VERSION.SDK_INT >= 35) keepClearOfSystemBars();
        TextView status = new TextView(this);
        status.setPadding(48, 96, 48, 48);
        status.setTextSize(16);
        setContentView(status);
        status.setText("Wird gestartet …");
        new Thread(() -> {
            try {
                cfg = new JSONObject(new String(read(getAssets().open("app.json")), "UTF-8"));
                base = "http://127.0.0.1:" + cfg.getInt("port");
                if (server == null || !server.isAlive()) {
                    install(status);
                    start();
                }
                say(status, "Server startet …\nDas dauert beim ersten Mal etwas länger.");
                waitForServer();
                runOnUiThread(this::showWeb);
            } catch (Exception e) {
                say(status, "Start fehlgeschlagen:\n" + e.getMessage() + "\n\n" + logTail());
            }
        }).start();
    }

    /** Android 15 draws apps behind the status bar, navigation bar and keyboard. */
    private void keepClearOfSystemBars() {
        findViewById(android.R.id.content).setOnApplyWindowInsetsListener((v, insets) -> {
            Insets i = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout()
                    | WindowInsets.Type.ime());
            v.setPadding(i.left, i.top, i.right, i.bottom);
            return WindowInsets.CONSUMED;
        });
        boolean night = (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        int dark = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS  // dark icons on the light theme
                | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
        getWindow().getInsetsController().setSystemBarsAppearance(night ? 0 : dark, dark);
    }

    private void say(TextView v, String text) {
        runOnUiThread(() -> v.setText(text));
    }

    private static byte[] read(InputStream in) throws IOException {
        try (InputStream i = in) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[65536];
            for (int n; (n = i.read(buf)) > 0; ) out.write(buf, 0, n);
            return out.toByteArray();
        }
    }

    private File dir(String name) {
        File f = new File(getFilesDir(), name);
        f.mkdirs();
        return f;
    }

    /** Unpacks the Linux system after install or update. User data lives outside of it. */
    private void install(TextView status) throws Exception {
        File root = new File(getFilesDir(), "root");
        File done = new File(getFilesDir(), "installed");
        String version = String.valueOf(getPackageManager().getPackageInfo(getPackageName(), 0).lastUpdateTime);
        if (done.exists() && version.equals(new String(Files.readAllBytes(done.toPath())))) return;
        say(status, "Wird eingerichtet …\nDas passiert nur einmal und dauert einige Minuten.");
        done.delete();
        new ProcessBuilder("/system/bin/rm", "-rf", root.getPath()).start().waitFor();
        root.mkdirs();
        File log = new File(getFilesDir(), "server.log");
        Process tar = new ProcessBuilder("/system/bin/tar", "-xzf", "-", "-C", root.getPath())
                .redirectErrorStream(true).redirectOutput(log).start();
        try (InputStream in = getAssets().open("runtime.bin"); OutputStream out = tar.getOutputStream()) {
            byte[] buf = new byte[1 << 20];
            for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
        }
        if (tar.waitFor() != 0) throw new IOException("Entpacken fehlgeschlagen (genug Speicherplatz frei?)");
        Files.write(done.toPath(), version.getBytes());
    }

    private void start() throws Exception {
        File files = getFilesDir();
        File root = new File(files, "root");
        String libs = getApplicationInfo().nativeLibraryDir;
        File talloc = new File(dir("lib"), "libtalloc.so.2");  // APKs only carry names ending in .so
        talloc.delete();
        Files.copy(new File(libs, "libtalloc.so").toPath(), talloc.toPath());

        StringBuilder dns = new StringBuilder();
        ConnectivityManager cm = getSystemService(ConnectivityManager.class);
        LinkProperties lp = cm.getLinkProperties(cm.getActiveNetwork());
        if (lp != null) for (InetAddress a : lp.getDnsServers()) dns.append("nameserver ").append(a.getHostAddress()).append('\n');
        dns.append("nameserver 1.1.1.1\n");
        File resolv = new File(root, "etc/resolv.conf");
        resolv.delete();
        Files.write(resolv.toPath(), dns.toString().getBytes());

        List<String> c = new ArrayList<>();
        for (String s : new String[]{libs + "/libproot.so", "--kill-on-exit", "--link2symlink", "-0", "-r", root.getPath(),
                "-b", "/dev", "-b", "/proc", "-b", "/sys", "-b", dir("shm") + ":/dev/shm",
                "-b", dir("home") + ":/root", "-w", "/opt/app"}) c.add(s);
        JSONArray keep = cfg.optJSONArray("keep");  // folders of the app that survive updates
        for (int i = 0; keep != null && i < keep.length(); i++) {
            new File(root, "opt/app/" + keep.getString(i)).mkdirs();
            c.add("-b");
            c.add(dir("data/" + keep.getString(i)) + ":/opt/app/" + keep.getString(i));
        }
        String site = "/opt/python/lib/python3.12/site-packages";
        for (String s : new String[]{"/usr/bin/env", "-i", "HOME=/root", "PATH=/opt/python/bin:/usr/bin:/bin",
                "LANG=C.UTF-8", "TMPDIR=/tmp", "PYTHONUNBUFFERED=1", "PYTHONPATH=/opt/app",
                "SSL_CERT_FILE=" + site + "/certifi/cacert.pem", "CURL_CA_BUNDLE=" + site + "/certifi/cacert.pem",
                "NO_BROWSER=1", "PORT=" + cfg.getInt("port")}) c.add(s);
        JSONArray cmd = cfg.getJSONArray("cmd");
        c.add("/opt/python/bin/python3");
        for (int i = 0; i < cmd.length(); i++) c.add(cmd.getString(i));

        ProcessBuilder pb = new ProcessBuilder(c).redirectErrorStream(true)
                .redirectOutput(new File(files, "server.log"));
        pb.environment().put("LD_LIBRARY_PATH", dir("lib") + ":" + libs);
        pb.environment().put("PROOT_LOADER", libs + "/libproot-loader.so");
        pb.environment().put("PROOT_TMP_DIR", getCacheDir().getPath());
        server = pb.start();
    }

    private void waitForServer() throws Exception {
        for (int i = 0; i < 600; i++) {
            if (!server.isAlive()) throw new IOException("Der Server wurde beendet.");
            try {
                HttpURLConnection h = (HttpURLConnection) new URL(base + "/").openConnection();
                h.setReadTimeout(30000);
                if (h.getResponseCode() == 200) return;
            } catch (IOException ignored) {
            }
            Thread.sleep(500);
        }
        throw new IOException("Der Server antwortet nicht.");
    }

    private String logTail() {
        try {
            String s = new String(Files.readAllBytes(new File(getFilesDir(), "server.log").toPath()), "UTF-8");
            return s.substring(Math.max(0, s.length() - 2000));
        } catch (IOException e) {
            return "";
        }
    }

    private void showWeb() {
        web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (!"127.0.0.1".equals(u.getHost())) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (android.content.ActivityNotFoundException e) { } // no mail app
                    return true;
                }
                // both apps are a single page: every other local address is a result file
                if (u.getPath() == null || u.getPath().equals("/")) return false;
                download(u.toString(), fileName(u.toString(), null, null));
                return true;
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                String css = cfg.optString("css");
                if (!css.isEmpty()) v.evaluateJavascript("document.head.insertAdjacentHTML('beforeend',"
                        + JSONObject.quote("<style>" + css + "</style>") + ")", null);
            }
        });
        web.setDownloadListener((url, agent, disposition, mime, length) ->
                download(url, fileName(url, disposition, mime)));
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (chooser != null) chooser.onReceiveValue(null);
                chooser = cb;
                photo = null;
                Intent i;
                if (p.isCaptureEnabled()) {  // camera button
                    ContentValues values = new ContentValues();
                    values.put(MediaStore.MediaColumns.DISPLAY_NAME, "foto_" + System.currentTimeMillis() + ".jpg");
                    values.put(MediaStore.MediaColumns.MIME_TYPE, "image/jpeg");
                    photo = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values);
                    i = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, photo)
                            .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                } else {
                    i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                }
                try {
                    startActivityForResult(i, 1);
                } catch (Exception e) {
                    chooser.onReceiveValue(null);
                    chooser = null;
                }
                return true;
            }
        });
        setContentView(web);
        web.loadUrl(base + "/");
    }

    @Override
    protected void onActivityResult(int req, int result, Intent data) {
        if (chooser == null) return;
        Uri u = null;
        if (result == RESULT_OK) u = photo != null ? photo : data == null ? null : data.getData();
        else if (photo != null) getContentResolver().delete(photo, null, null);  // empty entry
        chooser.onReceiveValue(u == null ? null : new Uri[]{u});
        chooser = null;
    }

    /** The name in the address wins: Android's guess turns .stl into .bin. */
    private static String fileName(String url, String disposition, String mime) {
        String last = Uri.parse(url).getLastPathSegment();
        return last != null && last.contains(".") ? last : URLUtil.guessFileName(url, disposition, mime);
    }

    private void download(String url, String name) {
        new Thread(() -> {
            String msg = "Gespeichert in Downloads: " + name;
            try {
                ContentValues values = new ContentValues();
                values.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
                values.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
                Uri to = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                try (InputStream in = new URL(url).openStream(); OutputStream out = getContentResolver().openOutputStream(to)) {
                    byte[] buf = new byte[65536];
                    for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
                }
            } catch (Exception e) {
                msg = "Speichern fehlgeschlagen: " + e.getMessage();
            }
            String text = msg;
            runOnUiThread(() -> Toast.makeText(this, text, Toast.LENGTH_LONG).show());
        }).start();
    }

    @Override
    public void onBackPressed() {
        moveTaskToBack(true);  // keep the server and the open project
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (isFinishing() && server != null) {
            server.destroy();
            server = null;
        }
    }
}
