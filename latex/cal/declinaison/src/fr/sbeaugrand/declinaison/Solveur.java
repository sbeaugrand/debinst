/* ------------------------------------------------------------------------- *//**
 * \file Solveur.java
 * \author Sebastien Beaugrand
 * \sa http://beaugrand.chez.com/
 * \copyright CeCILL 2.1 Free Software license
 * \brief Declinaison du mur par moindres carres
 */
package fr.sbeaugrand.declinaison;

import java.util.List;

/**
 * Repere du mur : x a droite, y en bas, z selon la normale sortante (on regarde
 * dehors, dos au mur). Le niveau a bulle rend l'axe x horizontal.
 *
 * Inconnues : azimut de la normale, inclinaison du mur, defaut d'alignement
 * camera/telephone (3 petits angles, lies au telephone) et erreur relative de
 * focale. Les 4 dernieres ont un a priori centre sur 0 : une seule photo suffit
 * donc, et retourner le telephone de 180 degres permet de separer le defaut
 * d'alignement (qui change de signe) de l'orientation du mur (qui reste).
 */
public final class Solveur {
    private static final double D2R = Math.PI / 180;
    private static final double S_MESURE = 0.15 * D2R;  // bulle + pointage
    private static final double S_INCL = 10 * D2R;
    private static final double S_CAMERA = 1 * D2R;     // lacet, tangage
    private static final double S_ROULIS = 0.5 * D2R;
    private static final int N = 6;

    public static final class Obs {
        public double az;   // soleil, degres
        public double alt;
        public double x;    // rayon dans l'image du capteur, sans distorsion
        public double y;
        public int rot;     // rotation horaire qui redresse l'image
    }

    public static final class Resultat {
        public double azimut;         // normale du mur, depuis le nord
        public double declinaison;    // 0 = plein sud, + vers l'ouest
        public double sDeclinaison;   // ecart type
        public double inclinaison;    // + si le mur regarde vers le haut
        public double sInclinaison;
        public double lacet;          // defaut camera, repere capteur
        public double tangage;
        public double[] residus;      // degres
    }

    private Solveur() {}

    /** Rotation horaire (y en bas) multiple de 90 degres */
    public static double[] tourne(double x, double y, int rot) {
        switch (((rot % 360) + 360) % 360) {
        case 90: return new double[] { -y, x };
        case 180: return new double[] { -x, -y };
        case 270: return new double[] { y, -x };
        default: return new double[] { x, y };
        }
    }

    /** Rayon mesure moins rayon predit, vecteurs unitaires, repere capteur */
    private static double[] ecart(Obs o, double[] p) {
        double h = o.alt * D2R;
        double a = o.az * D2R - p[0];
        double sx = Math.cos(h) * Math.sin(a);
        double sy = -Math.sin(h);
        double sz = Math.cos(h) * Math.cos(a);
        double ct = Math.cos(p[1]);
        double st = Math.sin(p[1]);
        double vy = sy * ct + sz * st;
        double vz = -sy * st + sz * ct;
        double[] v = tourne(sx, vy, -o.rot);
        double cx = v[0] + p[3] * vz - p[4] * v[1];
        double cy = v[1] + p[4] * v[0] - p[2] * vz;
        double cz = vz + p[2] * v[1] - p[3] * v[0];
        double n = Math.sqrt(cx * cx + cy * cy + cz * cz);
        double mx = o.x * (1 + p[5]);
        double my = o.y * (1 + p[5]);
        double m = Math.sqrt(mx * mx + my * my + 1);
        return new double[] { mx / m - cx / n, my / m - cy / n, 1 / m - cz / n };
    }

    /** \param sFocale ecart type relatif de la focale */
    public static Resultat resout(List<Obs> obs, double sFocale) {
        if (obs.isEmpty()) {
            return null;
        }
        double[] sigma = { 1e3, S_INCL, S_CAMERA, S_CAMERA, S_ROULIS,
                           Math.max(sFocale, 1e-4) };
        double[] p = new double[N];

        // Depart : cos(h) sin(az - normale) = composante x du rayon
        Obs o0 = obs.get(0);
        double[] u = tourne(o0.x, o0.y, o0.rot);
        double s = u[0] / Math.sqrt(u[0] * u[0] + u[1] * u[1] + 1)
            / Math.cos(o0.alt * D2R);
        p[0] = o0.az * D2R - Math.asin(Math.max(-1, Math.min(1, s)));

        double[][] inv = null;
        for (int iter = 0; iter < 20; ++iter) {
            double[][] a = new double[N][N];
            double[] b = new double[N];
            for (int j = 0; j < N; ++j) {
                double w = 1 / (sigma[j] * sigma[j]);
                a[j][j] = w;
                b[j] = j == 0 ? 0 : -w * p[j];
            }
            for (Obs o : obs) {
                double[] r = ecart(o, p);
                double[][] jac = new double[N][];
                for (int j = 0; j < N; ++j) {
                    double[] q = p.clone();
                    q[j] += 1e-6;
                    jac[j] = ecart(o, q);
                    for (int k = 0; k < 3; ++k) {
                        jac[j][k] = (jac[j][k] - r[k]) / 1e-6;
                    }
                }
                double w = 1 / (S_MESURE * S_MESURE);
                for (int i = 0; i < N; ++i) {
                    for (int k = 0; k < 3; ++k) {
                        b[i] -= w * jac[i][k] * r[k];
                        for (int j = 0; j < N; ++j) {
                            a[i][j] += w * jac[i][k] * jac[j][k];
                        }
                    }
                }
            }
            inv = inverse(a);
            double max = 0;
            for (int i = 0; i < N; ++i) {
                double d = 0;
                for (int j = 0; j < N; ++j) {
                    d += inv[i][j] * b[j];
                }
                p[i] += d;
                max = Math.max(max, Math.abs(d));
            }
            if (max < 1e-9) {
                break;
            }
        }

        Resultat res = new Resultat();
        res.azimut = ((p[0] / D2R) % 360 + 360) % 360;
        res.declinaison = res.azimut - 180;
        res.sDeclinaison = Math.sqrt(inv[0][0]) / D2R;
        res.inclinaison = p[1] / D2R;
        res.sInclinaison = Math.sqrt(inv[1][1]) / D2R;
        res.tangage = p[2] / D2R;
        res.lacet = p[3] / D2R;
        res.residus = new double[obs.size()];
        for (int i = 0; i < res.residus.length; ++i) {
            double[] r = ecart(obs.get(i), p);
            res.residus[i] =
                Math.sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2]) / D2R;
        }
        return res;
    }

    /** Gauss-Jordan avec pivot partiel */
    private static double[][] inverse(double[][] m) {
        int n = m.length;
        double[][] a = new double[n][2 * n];
        for (int i = 0; i < n; ++i) {
            System.arraycopy(m[i], 0, a[i], 0, n);
            a[i][n + i] = 1;
        }
        for (int c = 0; c < n; ++c) {
            int piv = c;
            for (int i = c + 1; i < n; ++i) {
                if (Math.abs(a[i][c]) > Math.abs(a[piv][c])) {
                    piv = i;
                }
            }
            double[] tmp = a[c];
            a[c] = a[piv];
            a[piv] = tmp;
            double d = a[c][c];
            for (int j = 0; j < 2 * n; ++j) {
                a[c][j] /= d;
            }
            for (int i = 0; i < n; ++i) {
                if (i != c) {
                    double f = a[i][c];
                    for (int j = 0; j < 2 * n; ++j) {
                        a[i][j] -= f * a[c][j];
                    }
                }
            }
        }
        double[][] r = new double[n][n];
        for (int i = 0; i < n; ++i) {
            System.arraycopy(a[i], n, r[i], 0, n);
        }
        return r;
    }
}
