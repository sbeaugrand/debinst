/* ------------------------------------------------------------------------- *//**
 * \file Cam.java
 * \author Sebastien Beaugrand
 * \sa http://beaugrand.chez.com/
 * \copyright CeCILL 2.1 Free Software license
 * \brief Camera frontale (Camera2) : apercu et photo
 */
package fr.sbeaugrand.declinaison;

import android.annotation.SuppressLint;
import android.content.Context;
import android.graphics.ImageFormat;
import android.graphics.Rect;
import android.graphics.YuvImage;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CameraMetadata;
import android.hardware.camera2.CaptureFailure;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.Image;
import android.media.ImageReader;
import android.os.Build;
import android.os.Handler;
import android.util.Range;
import android.util.Size;
import android.util.SizeF;
import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.util.Arrays;

/**
 * Tous les reglages geometriques (mise au point, zoom, stabilisation,
 * correction de distorsion) sont figes et identiques pour le damier et pour le
 * soleil : sinon la calibration ne vaudrait rien. Toutes les methodes sont a
 * appeler depuis le thread du Handler.
 */
final class Cam {
    interface Ecouteur {
        void apercu(byte[] jpeg);
        void photo(byte[] jpeg, long ms);
        void erreur(String msg);
    }

    private static final long PERIODE_APERCU = 120;  // ms
    private static final long PIXELS_MAX = 13000000;

    private final CameraManager manager;
    private final Handler handler;
    private final Ecouteur ecouteur;
    private CameraCharacteristics carac;
    private CameraDevice device;
    private CameraCaptureSession session;
    private ImageReader lecteurApercu;
    private ImageReader lecteurPhoto;
    private boolean soleil;
    private boolean ouverte;    // ouverture demandee
    private long dernierApercu;
    private long tPhoto;

    int orientation;     // rotation horaire qui redresse l'image, telephone droit
    int largeur;
    int hauteur;
    double focaleInit;   // pixels, d'apres le constructeur

    Cam(Context ctx, Handler h, Ecouteur e) {
        manager = (CameraManager) ctx.getSystemService(Context.CAMERA_SERVICE);
        handler = h;
        ecouteur = e;
    }

    @SuppressLint("MissingPermission")
    void ouvre(boolean modeSoleil) {
        if (ouverte) {
            if (soleil != modeSoleil) {
                soleil = modeSoleil;
                repete();
            }
            return;
        }
        soleil = modeSoleil;
        try {
            String id = null;
            for (String s : manager.getCameraIdList()) {
                carac = manager.getCameraCharacteristics(s);
                Integer face = carac.get(CameraCharacteristics.LENS_FACING);
                if (face != null && face == CameraMetadata.LENS_FACING_FRONT) {
                    id = s;
                    break;
                }
            }
            if (id == null) {
                ecouteur.erreur("Pas de caméra frontale");
                return;
            }
            prepare();
            ouverte = true;
            manager.openCamera(id, new CameraDevice.StateCallback() {
                @Override
                public void onOpened(CameraDevice d) {
                    if (! ouverte) {
                        d.close();
                        return;
                    }
                    device = d;
                    demarre();
                }
                @Override
                public void onDisconnected(CameraDevice d) {
                    d.close();
                    if (device == d) {
                        ferme();
                    }
                }
                @Override
                public void onError(CameraDevice d, int code) {
                    d.close();
                    ferme();
                    ecouteur.erreur("Caméra indisponible (code " + code + ")");
                }
            }, handler);
        } catch (Exception e) {
            ferme();
            ecouteur.erreur("Caméra : " + e.getMessage());
        }
    }

    void ferme() {
        ouverte = false;
        session = null;
        if (device != null) {
            device.close();
            device = null;
        }
        if (lecteurApercu != null) {
            lecteurApercu.close();
            lecteurApercu = null;
        }
        if (lecteurPhoto != null) {
            lecteurPhoto.close();
            lecteurPhoto = null;
        }
    }

    /** Choix des tailles : meme format que le capteur, donc sans recadrage */
    private void prepare() {
        orientation = carac.get(CameraCharacteristics.SENSOR_ORIENTATION);
        Rect actif = carac.get(
            CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE);
        double format = (double) actif.width() / actif.height();
        StreamConfigurationMap map = carac.get(
            CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
        Size photo = taille(map.getOutputSizes(ImageFormat.JPEG),
            format, PIXELS_MAX);
        Size apercu = taille(map.getOutputSizes(ImageFormat.YUV_420_888),
            format, 800 * 600);
        largeur = photo.getWidth();
        hauteur = photo.getHeight();

        focaleInit = 0.8 * largeur;
        float[] foc = carac.get(
            CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS);
        SizeF phys = carac.get(
            CameraCharacteristics.SENSOR_INFO_PHYSICAL_SIZE);
        Size pix = carac.get(
            CameraCharacteristics.SENSOR_INFO_PIXEL_ARRAY_SIZE);
        if (foc != null && foc.length > 0 && phys != null && pix != null
            && phys.getWidth() > 0) {
            double f = foc[0] / phys.getWidth() * pix.getWidth()
                * largeur / actif.width();
            if (f > 0.3 * largeur && f < 3 * largeur) {
                focaleInit = f;
            }
        }

        lecteurPhoto = ImageReader.newInstance(largeur, hauteur,
            ImageFormat.JPEG, 2);
        lecteurPhoto.setOnImageAvailableListener(r -> {
            try (Image im = r.acquireNextImage()) {
                if (im == null) {
                    return;
                }
                ByteBuffer b = im.getPlanes()[0].getBuffer();
                byte[] jpeg = new byte[b.remaining()];
                b.get(jpeg);
                ecouteur.photo(jpeg, tPhoto);
            }
        }, handler);
        lecteurApercu = ImageReader.newInstance(apercu.getWidth(),
            apercu.getHeight(), ImageFormat.YUV_420_888, 2);
        lecteurApercu.setOnImageAvailableListener(r -> {
            try (Image im = r.acquireLatestImage()) {
                long t = System.currentTimeMillis();
                if (im != null && t - dernierApercu >= PERIODE_APERCU) {
                    dernierApercu = t;
                    ecouteur.apercu(jpeg(im));
                }
            }
        }, handler);
    }

    private static Size taille(Size[] tailles, double format, long max) {
        Size best = null;
        double note = 0;
        for (Size s : tailles) {
            double aire = (double) s.getWidth() * s.getHeight();
            double ecart = Math.abs((double) s.getWidth() / s.getHeight()
                / format - 1);
            // Le format prime, puis la plus grande taille sous la limite
            double n = (ecart < 0.02 ? 10 : 1 / (1 + ecart))
                + (aire <= max ? aire / max : max / aire - 1);
            if (best == null || n > note) {
                best = s;
                note = n;
            }
        }
        return best;
    }

    @SuppressWarnings("deprecation")
    private void demarre() {
        try {
            device.createCaptureSession(Arrays.asList(
                lecteurApercu.getSurface(), lecteurPhoto.getSurface()),
                new CameraCaptureSession.StateCallback() {
                    @Override
                    public void onConfigured(CameraCaptureSession s) {
                        if (ouverte) {
                            session = s;
                            repete();
                        }
                    }
                    @Override
                    public void onConfigureFailed(CameraCaptureSession s) {
                        ecouteur.erreur("Configuration caméra refusée");
                    }
                }, handler);
        } catch (Exception e) {
            ecouteur.erreur("Caméra : " + e.getMessage());
        }
    }

    private void repete() {
        if (session == null) {
            return;
        }
        try {
            CaptureRequest.Builder b = device.createCaptureRequest(
                CameraDevice.TEMPLATE_PREVIEW);
            b.addTarget(lecteurApercu.getSurface());
            regle(b);
            session.setRepeatingRequest(b.build(), null, handler);
        } catch (Exception e) {
            ecouteur.erreur("Aperçu : " + e.getMessage());
        }
    }

    void photo() {
        if (session == null) {
            ecouteur.erreur("Caméra pas prête");
            return;
        }
        try {
            CaptureRequest.Builder b = device.createCaptureRequest(
                CameraDevice.TEMPLATE_STILL_CAPTURE);
            b.addTarget(lecteurPhoto.getSurface());
            regle(b);
            b.set(CaptureRequest.JPEG_ORIENTATION, 0);
            b.set(CaptureRequest.JPEG_QUALITY, (byte) 95);
            tPhoto = System.currentTimeMillis();
            session.capture(b.build(),
                new CameraCaptureSession.CaptureCallback() {
                    @Override
                    public void onCaptureStarted(CameraCaptureSession s,
                        CaptureRequest r, long ts, long n) {
                        tPhoto = System.currentTimeMillis();
                    }
                    @Override
                    public void onCaptureFailed(CameraCaptureSession s,
                        CaptureRequest r, CaptureFailure f) {
                        ecouteur.erreur("Photo ratée, recommencer");
                    }
                }, handler);
        } catch (Exception e) {
            ecouteur.erreur("Photo : " + e.getMessage());
        }
    }

    private void regle(CaptureRequest.Builder b) {
        // Mise au point a l'infini, y compris pour le damier : la focale
        // effective change avec la distance de mise au point
        Float dmin = carac.get(
            CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE);
        b.set(CaptureRequest.CONTROL_AF_MODE, CameraMetadata.CONTROL_AF_MODE_OFF);
        if (dmin != null && dmin > 0) {
            b.set(CaptureRequest.LENS_FOCUS_DISTANCE, 0f);
        }
        b.set(CaptureRequest.CONTROL_VIDEO_STABILIZATION_MODE,
            CameraMetadata.CONTROL_VIDEO_STABILIZATION_MODE_OFF);
        if (contient(CameraCharacteristics.LENS_INFO_AVAILABLE_OPTICAL_STABILIZATION,
                CameraMetadata.LENS_OPTICAL_STABILIZATION_MODE_OFF)) {
            b.set(CaptureRequest.LENS_OPTICAL_STABILIZATION_MODE,
                CameraMetadata.LENS_OPTICAL_STABILIZATION_MODE_OFF);
        }
        if (Build.VERSION.SDK_INT >= 28 && contient(
                CameraCharacteristics.DISTORTION_CORRECTION_AVAILABLE_MODES,
                CameraMetadata.DISTORTION_CORRECTION_MODE_OFF)) {
            b.set(CaptureRequest.DISTORTION_CORRECTION_MODE,
                CameraMetadata.DISTORTION_CORRECTION_MODE_OFF);
        }
        if (! soleil) {
            return;
        }

        // Soleil : pose la plus courte possible
        Range<Long> pose = carac.get(
            CameraCharacteristics.SENSOR_INFO_EXPOSURE_TIME_RANGE);
        Range<Integer> iso = carac.get(
            CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE);
        if (pose != null && iso != null && contient(
                CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES,
                CameraMetadata.REQUEST_AVAILABLE_CAPABILITIES_MANUAL_SENSOR)) {
            b.set(CaptureRequest.CONTROL_AE_MODE,
                CameraMetadata.CONTROL_AE_MODE_OFF);
            b.set(CaptureRequest.SENSOR_EXPOSURE_TIME, pose.getLower());
            b.set(CaptureRequest.SENSOR_SENSITIVITY, iso.getLower());
        } else {
            Range<Integer> comp = carac.get(
                CameraCharacteristics.CONTROL_AE_COMPENSATION_RANGE);
            if (comp != null) {
                b.set(CaptureRequest.CONTROL_AE_EXPOSURE_COMPENSATION,
                    comp.getLower());
            }
        }
    }

    private boolean contient(CameraCharacteristics.Key<int[]> cle, int val) {
        int[] modes = carac.get(cle);
        if (modes != null) {
            for (int m : modes) {
                if (m == val) {
                    return true;
                }
            }
        }
        return false;
    }

    private static byte[] jpeg(Image im) {
        int w = im.getWidth();
        int h = im.getHeight();
        byte[] nv21 = new byte[w * h + 2 * ((w + 1) / 2) * ((h + 1) / 2)];
        Image.Plane[] pl = im.getPlanes();
        copie(pl[0], w, h, nv21, 0, 1);
        copie(pl[2], w / 2, h / 2, nv21, w * h, 2);
        copie(pl[1], w / 2, h / 2, nv21, w * h + 1, 2);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        new YuvImage(nv21, ImageFormat.NV21, w, h, null)
            .compressToJpeg(new Rect(0, 0, w, h), 60, out);
        return out.toByteArray();
    }

    private static void copie(Image.Plane p, int w, int h, byte[] dst,
                              int debut, int pas) {
        ByteBuffer b = p.getBuffer();
        byte[] src = new byte[b.remaining()];
        b.get(src);
        int k = debut;
        for (int j = 0; j < h; ++j) {
            int i = j * p.getRowStride();
            for (int n = 0; n < w; ++n, i += p.getPixelStride(), k += pas) {
                dst[k] = src[i];
            }
        }
    }
}
