/* ------------------------------------------------------------------------- *//**
 * \file MainActivity.java
 * \author Sebastien Beaugrand
 * \sa http://beaugrand.chez.com/
 * \copyright CeCILL 2.1 Free Software license
 * \brief WebView, capteurs, position et pont JavaScript
 */
package fr.sbeaugrand.declinaison;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.util.Base64;
import android.util.Log;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.opencv.android.OpenCVLoader;
import org.opencv.core.Core;
import org.opencv.core.Mat;
import org.opencv.core.MatOfByte;
import org.opencv.core.MatOfInt;
import org.opencv.core.Point;
import org.opencv.core.Scalar;
import org.opencv.core.Size;
import org.opencv.imgcodecs.Imgcodecs;
import org.opencv.imgproc.Imgproc;

public final class MainActivity extends Activity
    implements SensorEventListener, LocationListener, Cam.Ecouteur {

    private static final String TAG = "declinaison";

    /** Photo du soleil, en pixels du capteur */
    private static final class Photo {
        long t;
        double x;
        double y;
        int rot;
        int w;
        int h;
        boolean douteuse;
    }

    private WebView web;
    private SensorManager capteurs;
    private LocationManager gps;
    private SharedPreferences prefs;
    private volatile boolean actif;

    // Le reste n'est touche que par le thread "travail"
    private HandlerThread thread;
    private Handler travail;
    private Cam cam;
    private boolean opencv;
    private String mode = "";
    private int nx = 9;
    private int ny = 6;
    private final List<Point[]> vues = new ArrayList<>();
    private int vuesW;
    private int vuesH;
    private Vision.Calib calib;
    private final List<Photo> photos = new ArrayList<>();
    private double lat = Double.NaN;
    private double lon = Double.NaN;
    private boolean gpsDemande;

    // Pesanteur filtree
    private final double[] g = new double[3];
    private long tNiveau;

    // ------------------------------------------------------------- Activity
    @SuppressLint({ "SetJavaScriptEnabled", "AddJavascriptInterface" })
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        prefs = getSharedPreferences("etat", MODE_PRIVATE);
        capteurs = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        gps = (LocationManager) getSystemService(Context.LOCATION_SERVICE);
        thread = new HandlerThread("travail");
        thread.start();
        travail = new Handler(thread.getLooper());
        cam = new Cam(this, travail, this);
        fait(() -> {
            opencv = OpenCVLoader.initLocal();
            charge();
            if (! opencv) {
                erreur("OpenCV ne se charge pas sur ce téléphone");
            }
        });

        web = new WebView(this);
        web.setBackgroundColor(Color.rgb(20, 24, 31));
        web.getSettings().setJavaScriptEnabled(true);
        web.addJavascriptInterface(new Pont(), "Android");
        // Android 15 dessine sous les barres systeme : on s'en ecarte
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().getDecorView().setBackgroundColor(Color.rgb(20, 24, 31));
            getWindow().getDecorView().setOnApplyWindowInsetsListener((v, i) -> {
                android.graphics.Insets s = i.getInsets(
                    WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout()
                    | WindowInsets.Type.ime());
                v.setPadding(s.left, s.top, s.right, s.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        setContentView(web);
        web.loadUrl("file:///android_asset/index.html");
        requestPermissions(new String[] {
            Manifest.permission.CAMERA,
            Manifest.permission.ACCESS_FINE_LOCATION,
            Manifest.permission.ACCESS_COARSE_LOCATION }, 1);
    }

    @Override
    public void onRequestPermissionsResult(int n, String[] p, int[] r) {
        fait(this::camera);
    }

    @Override
    protected void onResume() {
        super.onResume();
        actif = true;
        Sensor s = capteurs.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        if (s != null) {
            capteurs.registerListener(this, s, SensorManager.SENSOR_DELAY_UI,
                travail);
        }
        fait(this::camera);
    }

    @Override
    protected void onPause() {
        actif = false;
        capteurs.unregisterListener(this);
        gps.removeUpdates(this);
        fait(() -> {
            gpsDemande = false;
            cam.ferme();
        });
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        fait(cam::ferme);
        thread.quitSafely();
        web.destroy();
        super.onDestroy();
    }

    /** Execute sur le thread de travail, sans planter l'application */
    private void fait(Runnable r) {
        travail.post(() -> {
            try {
                r.run();
            } catch (Exception e) {
                Log.e(TAG, "erreur", e);
                erreur(String.valueOf(e.getMessage()));
            }
        });
    }

    private void camera() {
        boolean utile = mode.equals("calib") || mode.equals("soleil");
        if (! actif || ! utile) {
            cam.ferme();
        } else if (checkSelfPermission(Manifest.permission.CAMERA)
                   != PackageManager.PERMISSION_GRANTED) {
            erreur("Autorisation caméra refusée");
        } else {
            cam.ouvre(mode.equals("soleil"));
        }
    }

    // ----------------------------------------------------- Pont JavaScript
    private final class Pont {
        @JavascriptInterface
        public void mode(String m) {
            fait(() -> {
                mode = m;
                camera();
                etat();
            });
        }

        @JavascriptInterface
        public void photo() {
            fait(cam::photo);
        }

        @JavascriptInterface
        public void motif(int x, int y) {
            fait(() -> {
                if (x < 3 || y < 3 || x > 30 || y > 30) {
                    erreur("Damier : de 3 à 30 coins internes");
                } else if (x != nx || y != ny) {
                    nx = x;
                    ny = y;
                    vues.clear();
                    sauve();
                }
                etat();
            });
        }

        @JavascriptInterface
        public void effaceCalib() {
            fait(() -> {
                vues.clear();
                calib = null;
                sauve();
                etat();
            });
        }

        @JavascriptInterface
        public void lieu(double la, double lo) {
            fait(() -> fixeLieu(la, lo));
        }

        @JavascriptInterface
        public void gps() {
            fait(MainActivity.this::demandeGps);
        }

        /** Pointage manuel sur la derniere photo, fractions de l'image droite */
        @JavascriptInterface
        public void pointe(double fx, double fy) {
            fait(() -> {
                if (photos.isEmpty()) {
                    return;
                }
                Photo p = photos.get(photos.size() - 1);
                double[] c = Solveur.tourne(fx - 0.5, fy - 0.5, -p.rot);
                p.x = (c[0] + 0.5) * p.w - 0.5;
                p.y = (c[1] + 0.5) * p.h - 0.5;
                p.douteuse = false;
                sauve();
                etat();
            });
        }

        @JavascriptInterface
        public void supprime(int i) {
            fait(() -> {
                if (i >= 0 && i < photos.size()) {
                    photos.remove(i);
                }
                sauve();
                etat();
            });
        }

        @JavascriptInterface
        public void supprimeTout() {
            fait(() -> {
                photos.clear();
                sauve();
                etat();
            });
        }
    }

    private void js(String fonction, Object arg) {
        String s = fonction + "(" + arg + ")";
        runOnUiThread(() -> {
            if (! isDestroyed()) {
                web.evaluateJavascript(s, null);
            }
        });
    }

    @Override
    public void erreur(String msg) {
        js("erreur", JSONObject.quote(msg));
    }

    private static JSONObject json(Object... kv) {
        JSONObject o = new JSONObject();
        try {
            for (int i = 0; i < kv.length; i += 2) {
                Object v = kv[i + 1];
                if (v instanceof Double && ! Double.isFinite((Double) v)) {
                    v = null;
                }
                o.put((String) kv[i], v == null ? JSONObject.NULL : v);
            }
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        return o;
    }

    // --------------------------------------------------------------- Camera
    @Override
    public void apercu(byte[] jpeg) {
        js("apercu", json("src", dataUrl(jpeg), "rot", cam.orientation));
    }

    private static String dataUrl(byte[] jpeg) {
        return "data:image/jpeg;base64,"
            + Base64.encodeToString(jpeg, Base64.NO_WRAP);
    }

    @Override
    public void photo(byte[] jpeg, long ms) {
        // Orientation relevee avant le traitement, qui est long
        int angle = quart();
        fait(() -> {
            if (! opencv) {
                erreur("OpenCV absent");
                return;
            }
            Mat im = Imgcodecs.imdecode(new MatOfByte(jpeg),
                Imgcodecs.IMREAD_COLOR | Imgcodecs.IMREAD_IGNORE_ORIENTATION);
            if (im.empty()) {
                erreur("Photo illisible");
                return;
            }
            Mat gris = new Mat();
            Imgproc.cvtColor(im, gris, Imgproc.COLOR_BGR2GRAY);
            if (mode.equals("soleil")) {
                photoSoleil(im, gris, ms, angle);
            } else {
                photoDamier(im, gris);
            }
            im.release();
            gris.release();
        });
    }

    private void photoDamier(Mat im, Mat gris) {
        Point[] coins = Vision.damier(gris, nx, ny);
        if (coins != null) {
            if (vuesW != im.cols() || vuesH != im.rows()) {
                vues.clear();
            }
            vuesW = im.cols();
            vuesH = im.rows();
            vues.add(coins);
            int r = Math.max(4, im.cols() / 250);
            for (Point p : coins) {
                Imgproc.circle(im, p, r, new Scalar(60, 60, 255), -1);
            }
            Vision.Calib c = Vision.calibre(vues, nx, ny, vuesW, vuesH,
                cam.focaleInit);
            // Un coin mal place ou un damier gondole se voit a l'ecart moyen
            if (c.f > 0.2 * vuesW && c.f < 5 * vuesW
                && Double.isFinite(c.sFocale)
                && c.rmsDerniere < 0.001 * Math.max(vuesW, vuesH)) {
                calib = c;
            } else {
                vues.remove(vues.size() - 1);
                erreur("Photo ignorée, coins incohérents : damier plat, "
                    + "bien éclairé et entier ?");
            }
            sauve();
        }
        vignette(im, cam.orientation, coins != null
            ? "Damier trouvé" : "Damier non trouvé");
        etat();
    }

    private void photoSoleil(Mat im, Mat gris, long ms, int angle) {
        Photo p = new Photo();
        p.t = ms;
        p.w = im.cols();
        p.h = im.rows();
        p.rot = ((cam.orientation - angle) % 360 + 360) % 360;
        Vision.Tache t = Vision.soleil(gris);
        p.x = t == null ? (p.w - 1) / 2.0 : t.x;
        p.y = t == null ? (p.h - 1) / 2.0 : t.y;
        p.douteuse = t == null || t.douteuse;
        photos.add(p);
        sauve();
        vignette(im, p.rot, t == null
            ? "Soleil non trouvé : le toucher sur l'image, ou supprimer"
            : t.douteuse ? "Tache douteuse : vérifier, ou toucher le soleil"
            : "Soleil trouvé (toucher l'image pour corriger)");
        etat();
    }

    private void vignette(Mat im, int rot, String msg) {
        double k = 900.0 / Math.max(im.cols(), im.rows());
        Mat v = new Mat();
        Imgproc.resize(im, v, new Size(), k, k, Imgproc.INTER_AREA);
        if (rot != 0) {
            Mat d = new Mat();
            Core.rotate(v, d, rot == 90 ? Core.ROTATE_90_CLOCKWISE
                : rot == 180 ? Core.ROTATE_180
                : Core.ROTATE_90_COUNTERCLOCKWISE);
            v = d;
        }
        MatOfByte buf = new MatOfByte();
        Imgcodecs.imencode(".jpg", v, buf,
            new MatOfInt(Imgcodecs.IMWRITE_JPEG_QUALITY, 80));
        js("vignette", json("src", dataUrl(buf.toArray()), "msg", msg));
    }

    // ----------------------------------------------------------------- Etat
    private void etat() {
        JSONObject c = null;
        if (calib != null) {
            c = json("f", calib.f, "w", calib.w, "h", calib.h,
                "cx", calib.cx, "cy", calib.cy, "k1", calib.k1, "k2", calib.k2,
                "rms", calib.rms, "s", calib.sFocale, "vues", calib.vues,
                "rayon", calib.rayon);
        }
        boolean lieu = ! Double.isNaN(lat);
        JSONArray l = new JSONArray();
        List<Solveur.Obs> obs = new ArrayList<>();
        List<JSONObject> lignes = new ArrayList<>();
        for (Photo p : photos) {
            double[] s = lieu ? Soleil.position(p.t, lat, lon)
                : new double[] { Double.NaN, Double.NaN };
            double[] f = Solveur.tourne((p.x + 0.5) / p.w - 0.5,
                (p.y + 0.5) / p.h - 0.5, p.rot);
            boolean taille = calib != null && p.w == calib.w && p.h == calib.h;
            JSONObject o = json("t", p.t, "az", s[0], "alt", s[1],
                "x", f[0] + 0.5, "y", f[1] + 0.5, "rot", p.rot,
                "douteuse", p.douteuse, "incompatible", calib != null && ! taille,
                "bord", taille && Math.hypot(p.x - calib.cx, p.y - calib.cy)
                    > 1.1 * calib.rayon);
            l.put(o);
            if (lieu && taille && opencv) {
                Solveur.Obs ob = new Solveur.Obs();
                double[] r = Vision.rayon(calib, p.x, p.y);
                ob.x = r[0];
                ob.y = r[1];
                ob.rot = p.rot;
                ob.az = s[0];
                ob.alt = s[1];
                obs.add(ob);
                lignes.add(o);
            }
        }
        JSONObject res = null;
        if (! obs.isEmpty()) {
            Solveur.Resultat r = Solveur.resout(obs, calib.sFocale);
            res = json("d", r.declinaison, "sd", r.sDeclinaison,
                "az", r.azimut, "incl", r.inclinaison, "si", r.sInclinaison,
                "lacet", r.lacet, "tangage", r.tangage);
            for (int i = 0; i < lignes.size(); ++i) {
                try {
                    lignes.get(i).put("residu", r.residus[i]);
                } catch (JSONException e) {
                    throw new IllegalStateException(e);
                }
            }
        }
        js("etat", json("calib", c, "nx", nx, "ny", ny, "lat", lat, "lon", lon,
            "gps", gpsDemande, "photos", l, "res", res));
    }

    private void sauve() {
        JSONArray l = new JSONArray();
        for (Photo p : photos) {
            l.put(json("t", p.t, "x", p.x, "y", p.y, "rot", p.rot,
                "w", p.w, "h", p.h, "douteuse", p.douteuse));
        }
        JSONObject o = json("nx", nx, "ny", ny, "lat", lat, "lon", lon,
            "photos", l);
        try {
            if (calib != null) {
                o.put("calib", json("w", calib.w, "h", calib.h, "f", calib.f,
                    "cx", calib.cx, "cy", calib.cy, "k1", calib.k1,
                    "k2", calib.k2, "rms", calib.rms, "s", calib.sFocale,
                    "rayon", calib.rayon, "vues", calib.vues));
            }
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        prefs.edit().putString("json", o.toString()).apply();
    }

    private void charge() {
        try {
            JSONObject o = new JSONObject(prefs.getString("json", "{}"));
            nx = o.optInt("nx", nx);
            ny = o.optInt("ny", ny);
            lat = o.optDouble("lat");
            lon = o.optDouble("lon");
            JSONObject c = o.optJSONObject("calib");
            if (c != null) {
                calib = new Vision.Calib();
                calib.w = c.getInt("w");
                calib.h = c.getInt("h");
                calib.f = c.getDouble("f");
                calib.cx = c.getDouble("cx");
                calib.cy = c.getDouble("cy");
                calib.k1 = c.getDouble("k1");
                calib.k2 = c.getDouble("k2");
                calib.rms = c.getDouble("rms");
                calib.sFocale = c.getDouble("s");
                calib.rayon = c.getDouble("rayon");
                calib.vues = c.getInt("vues");
            }
            JSONArray l = o.optJSONArray("photos");
            for (int i = 0; l != null && i < l.length(); ++i) {
                JSONObject q = l.getJSONObject(i);
                Photo p = new Photo();
                p.t = q.getLong("t");
                p.x = q.getDouble("x");
                p.y = q.getDouble("y");
                p.rot = q.getInt("rot");
                p.w = q.getInt("w");
                p.h = q.getInt("h");
                p.douteuse = q.optBoolean("douteuse");
                photos.add(p);
            }
        } catch (JSONException e) {
            Log.w(TAG, "etat illisible", e);
        }
    }

    // --------------------------------------------------------------- Niveau
    @Override
    public void onSensorChanged(SensorEvent e) {
        for (int i = 0; i < 3; ++i) {
            g[i] += 0.2 * (e.values[i] - g[i]);
        }
        long t = System.currentTimeMillis();
        if (t - tNiveau < 200) {
            return;
        }
        tNiveau = t;
        double a = Math.toDegrees(Math.atan2(-g[0], g[1]));
        int q = quart();
        double[] s = Double.isNaN(lat) ? new double[] { Double.NaN, Double.NaN }
            : Soleil.position(t, lat, lon);
        js("niveau", json("quart", q,
            "roulis", ((a - q + 540) % 360) - 180,
            "tangage", Math.toDegrees(Math.atan2(-g[2], Math.hypot(g[0], g[1]))),
            "az", s[0], "alt", s[1]));
    }

    /** Rotation horaire du telephone face a l'ecran : 0, 90, 180 ou 270 */
    private int quart() {
        double a = Math.toDegrees(Math.atan2(-g[0], g[1]));
        return (int) (((Math.round(a / 90) * 90) % 360 + 360) % 360);
    }

    @Override
    public void onAccuracyChanged(Sensor s, int n) {
    }

    // ----------------------------------------------------------------- Lieu
    private void fixeLieu(double la, double lo) {
        if (! (Math.abs(la) <= 90 && Math.abs(lo) <= 180)) {
            erreur("Coordonnées invalides");
            return;
        }
        lat = la;
        lon = lo;
        sauve();
        etat();
    }

    private void demandeGps() {
        boolean fin = checkSelfPermission(
            Manifest.permission.ACCESS_FINE_LOCATION)
            == PackageManager.PERMISSION_GRANTED;
        boolean gros = checkSelfPermission(
            Manifest.permission.ACCESS_COARSE_LOCATION)
            == PackageManager.PERMISSION_GRANTED;
        if (! fin && ! gros) {
            erreur("Autorisation de position refusée : saisir les coordonnées");
            return;
        }
        for (String f : new String[] { LocationManager.GPS_PROVIDER,
                                       LocationManager.NETWORK_PROVIDER }) {
            if (gps.isProviderEnabled(f)
                && (fin || f.equals(LocationManager.NETWORK_PROVIDER))) {
                gps.requestLocationUpdates(f, 1000, 0, this, thread.getLooper());
                gpsDemande = true;
            }
        }
        if (! gpsDemande) {
            erreur("Localisation désactivée dans les réglages");
        }
        etat();
    }

    @Override
    public void onLocationChanged(Location l) {
        // 1 km ne change la hauteur du soleil que de 0.01 degre
        if (l.getAccuracy() < 1000 || Double.isNaN(lat)) {
            if (l.getAccuracy() < 1000) {
                gps.removeUpdates(this);
                gpsDemande = false;
            }
            fixeLieu(l.getLatitude(), l.getLongitude());
        }
    }

    @Override
    public void onProviderEnabled(String p) {
    }

    @Override
    public void onProviderDisabled(String p) {
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onStatusChanged(String p, int n, Bundle b) {
    }
}
