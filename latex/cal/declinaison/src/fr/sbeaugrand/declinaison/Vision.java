/* ------------------------------------------------------------------------- *//**
 * \file Vision.java
 * \author Sebastien Beaugrand
 * \sa http://beaugrand.chez.com/
 * \copyright CeCILL 2.1 Free Software license
 * \brief Calibration par damier et detection du soleil (OpenCV)
 */
package fr.sbeaugrand.declinaison;

import java.util.ArrayList;
import java.util.List;
import org.opencv.calib3d.Calib3d;
import org.opencv.core.Core;
import org.opencv.core.CvType;
import org.opencv.core.Mat;
import org.opencv.core.MatOfDouble;
import org.opencv.core.MatOfPoint2f;
import org.opencv.core.MatOfPoint3f;
import org.opencv.core.Point;
import org.opencv.core.Point3;
import org.opencv.core.Scalar;
import org.opencv.core.Size;
import org.opencv.core.TermCriteria;
import org.opencv.imgproc.Imgproc;

public final class Vision {
    public static final class Calib {
        public int w;
        public int h;
        public double f;
        public double cx;
        public double cy;
        public double k1;
        public double k2;
        public double rms;       // pixels
        public double rmsDerniere;
        public double sFocale;   // ecart type relatif
        public double rayon;     // rayon image couvert par le damier, pixels
        public int vues;
    }

    public static final class Tache {
        public double x;
        public double y;
        public double diametre;  // pixels
        public boolean douteuse;
    }

    private Vision() {}

    /** Coins internes du damier (nx x ny), ou null */
    public static Point[] damier(Mat gris, int nx, int ny) {
        Size motif = new Size(nx, ny);
        double k = Math.min(1, 1600.0 / Math.max(gris.cols(), gris.rows()));
        Mat petit = new Mat();
        Imgproc.resize(gris, petit, new Size(), k, k, Imgproc.INTER_AREA);
        MatOfPoint2f coins = new MatOfPoint2f();
        // findChessboardCornersSB est moins fiable sur les images floues
        // (mise au point a l'infini) : vues ratees, coins aberrants
        if (! Calib3d.findChessboardCorners(petit, motif, coins,
                Calib3d.CALIB_CB_ADAPTIVE_THRESH
                | Calib3d.CALIB_CB_NORMALIZE_IMAGE)) {
            return null;
        }
        Point[] p = coins.toArray();
        double pas = 1e9;  // plus petite distance entre coins voisins
        for (int i = 0; i < p.length; ++i) {
            p[i].x = (p[i].x + 0.5) / k - 0.5;
            p[i].y = (p[i].y + 0.5) / k - 0.5;
            if (i % nx > 0) {
                pas = Math.min(pas, Math.hypot(p[i].x - p[i - 1].x,
                                               p[i].y - p[i - 1].y));
            }
            if (i >= nx) {
                pas = Math.min(pas, Math.hypot(p[i].x - p[i - nx].x,
                                               p[i].y - p[i - nx].y));
            }
        }
        int fen = (int) Math.max(3, Math.min(40, pas / 4));
        coins.fromArray(p);
        Imgproc.cornerSubPix(gris, coins, new Size(fen, fen), new Size(-1, -1),
            new TermCriteria(TermCriteria.EPS + TermCriteria.COUNT, 50, 0.005));
        return coins.toArray();
    }

    /**
     * Modele pinhole + distorsion radiale. Le centre optique n'est libere qu'a
     * partir de 5 vues : en dessous il est mal determine, et son erreur est
     * absorbee par le retournement du telephone (cf. Solveur).
     */
    public static Calib calibre(List<Point[]> vues, int nx, int ny,
                                int w, int h, double fInit) {
        List<Mat> obj = new ArrayList<>();
        List<Mat> img = new ArrayList<>();
        Point3[] plan = new Point3[nx * ny];
        for (int i = 0; i < plan.length; ++i) {
            plan[i] = new Point3(i % nx, i / nx, 0);
        }
        double cx = (w - 1) / 2.0;
        double cy = (h - 1) / 2.0;
        double rayon = 0;
        for (Point[] v : vues) {
            obj.add(new MatOfPoint3f(plan));
            img.add(new MatOfPoint2f(v));
            for (Point p : v) {
                rayon = Math.max(rayon, Math.hypot(p.x - cx, p.y - cy));
            }
        }
        Mat k = Mat.eye(3, 3, CvType.CV_64F);
        k.put(0, 0, fInit, 0, cx, 0, fInit, cy, 0, 0, 1);
        Mat d = Mat.zeros(5, 1, CvType.CV_64F);
        int flags = Calib3d.CALIB_USE_INTRINSIC_GUESS
            | Calib3d.CALIB_FIX_ASPECT_RATIO
            | Calib3d.CALIB_ZERO_TANGENT_DIST
            | Calib3d.CALIB_FIX_K3;
        if (vues.size() < 5) {
            flags |= Calib3d.CALIB_FIX_PRINCIPAL_POINT;
        }
        Mat sIntr = new Mat();
        Calib c = new Calib();
        List<Mat> rvecs = new ArrayList<>();
        Mat rmsVues = new Mat();
        c.rms = Calib3d.calibrateCameraExtended(obj, img, new Size(w, h), k, d,
            rvecs, new ArrayList<Mat>(), sIntr, new Mat(), rmsVues, flags,
            new TermCriteria(TermCriteria.EPS + TermCriteria.COUNT, 200, 1e-10));
        c.w = w;
        c.h = h;
        c.f = k.get(0, 0)[0];
        c.cx = k.get(0, 2)[0];
        c.cy = k.get(1, 2)[0];
        c.k1 = d.get(0, 0)[0];
        c.k2 = d.get(1, 0)[0];
        // Avec un rapport d'aspect fixe, OpenCV n'estime que fy.
        // Marge x2 : les erreurs de coins ne sont pas independantes.
        double sf = Math.max(sIntr.get(0, 0)[0], sIntr.get(1, 0)[0]);
        // Centre fige (moins de 5 vues) : ~1 % d'erreur constate en simulation
        c.sFocale = Math.max(vues.size() < 5 ? 0.01 : 0.003, 2 * sf / c.f);
        // Damier vu de face : focale et distance indiscernables, et l'ecart
        // type d'OpenCV n'a plus de sens
        double penche = 0;
        for (Mat r : rvecs) {
            Mat rot = new Mat();
            Calib3d.Rodrigues(r, rot);
            penche = Math.max(penche, Math.toDegrees(
                Math.acos(Math.min(1, Math.abs(rot.get(2, 2)[0])))));
        }
        if (sf <= 0 || penche < 15) {
            c.sFocale = Math.max(c.sFocale, 0.1);
        }
        c.rmsDerniere = rmsVues.get(vues.size() - 1, 0)[0];
        c.rayon = rayon;
        c.vues = vues.size();
        return c;
    }

    /** Pixel -> rayon (x/z, y/z) sans distorsion */
    public static double[] rayon(Calib c, double x, double y) {
        Mat k = Mat.eye(3, 3, CvType.CV_64F);
        k.put(0, 0, c.f, 0, c.cx, 0, c.f, c.cy, 0, 0, 1);
        MatOfPoint2f dst = new MatOfPoint2f();
        Calib3d.undistortPoints(new MatOfPoint2f(new Point(x, y)), dst, k,
            new MatOfDouble(c.k1, c.k2, 0, 0));
        Point p = dst.toArray()[0];
        return new double[] { p.x, p.y };
    }

    /** Barycentre de la tache la plus lumineuse, ou null si rien de net */
    public static Tache soleil(Mat gris) {
        int w = gris.cols();
        int h = gris.rows();
        int noyau = Math.max(3, Math.max(w, h) / 400 * 2 + 1);
        Mat flou = new Mat();
        Imgproc.GaussianBlur(gris, flou, new Size(noyau, noyau), 0);
        Core.MinMaxLocResult mm = Core.minMaxLoc(flou);
        double moyenne = Core.mean(flou).val[0];
        if (mm.maxVal < 40 || mm.maxVal < 2 * moyenne) {
            return null;
        }
        Mat bin = new Mat();
        Core.compare(flou, new Scalar(0.85 * mm.maxVal), bin, Core.CMP_GE);
        Mat labels = new Mat();
        Mat stats = new Mat();
        Mat centres = new Mat();
        int n = Imgproc.connectedComponentsWithStats(bin, labels, stats, centres);
        int best = 0;
        double aire = 0;
        for (int i = 1; i < n; ++i) {
            double a = stats.get(i, Imgproc.CC_STAT_AREA)[0];
            if (a > aire) {
                aire = a;
                best = i;
            }
        }
        if (best == 0 || aire > 0.05 * w * h) {
            return null;
        }
        double x0 = stats.get(best, Imgproc.CC_STAT_LEFT)[0];
        double y0 = stats.get(best, Imgproc.CC_STAT_TOP)[0];
        double bw = stats.get(best, Imgproc.CC_STAT_WIDTH)[0];
        double bh = stats.get(best, Imgproc.CC_STAT_HEIGHT)[0];
        Tache t = new Tache();
        t.x = centres.get(best, 0)[0];
        t.y = centres.get(best, 1)[0];
        t.diametre = 2 * Math.sqrt(aire / Math.PI);
        t.douteuse = x0 <= 0 || y0 <= 0 || x0 + bw >= w || y0 + bh >= h
            || Math.max(bw, bh) > 1.6 * Math.min(bw, bh)
            || t.diametre > 0.08 * Math.max(w, h);
        return t;
    }
}
