/* ------------------------------------------------------------------------- *//**
 * \file Test.java
 * \author Sebastien Beaugrand
 * \sa http://beaugrand.chez.com/
 * \copyright CeCILL 2.1 Free Software license
 * \brief Tests sur PC du calcul (sans OpenCV) : make test
 */
import fr.sbeaugrand.declinaison.Soleil;
import fr.sbeaugrand.declinaison.Solveur;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;

public final class Test {
    static int erreurs = 0;

    static void verifie(String nom, double obtenu, double attendu, double tol) {
        boolean ok = Math.abs(obtenu - attendu) <= tol;
        System.out.printf("%s %-42s %9.3f attendu %9.3f +-%.3f%n",
            ok ? "ok    " : "ECHEC ", nom, obtenu, attendu, tol);
        if (! ok) {
            ++erreurs;
        }
    }

    /**
     * Simulation ecrite independamment du solveur, par vecteurs est/nord/haut :
     * mur de declinaison d et d'inclinaison incl, telephone tourne de rot0
     * (sens horaire vu face a l'ecran), capteur monte a 270 degres, defaut
     * d'alignement lacet/tangage lie au telephone, bruit en degres.
     */
    static Solveur.Obs simule(long ms, double lat, double lon, double d,
                              double incl, int rot0, double lacet,
                              double tangage, double bruit, Random rnd) {
        double[] s = Soleil.position(ms, lat, lon);
        double a = Math.toRadians(s[0]);
        double h = Math.toRadians(s[1]);
        double[] sol = { Math.cos(h) * Math.sin(a), Math.cos(h) * Math.cos(a),
                         Math.sin(h) };
        double n = Math.toRadians(d + 180);
        double t = Math.toRadians(incl);
        double[] z = { Math.sin(n) * Math.cos(t), Math.cos(n) * Math.cos(t),
                       Math.sin(t) };
        double[] haut = { -Math.sin(n) * Math.sin(t), -Math.cos(n) * Math.sin(t),
                          Math.cos(t) };
        double[] droite = { Math.cos(n), -Math.sin(n), 0 };
        // Cotes du telephone, vu depuis le mur : tourner dans le sens horaire
        // face a l'ecran est anti-horaire vu de derriere
        double r = Math.toRadians(rot0);
        double[] tx = new double[3];
        double[] ty = new double[3];
        for (int i = 0; i < 3; ++i) {
            ty[i] = Math.cos(r) * haut[i] - Math.sin(r) * droite[i];
            tx[i] = Math.cos(r) * droite[i] + Math.sin(r) * haut[i];
        }
        // Axe optique decale, dans le repere du telephone
        double lx = Math.tan(Math.toRadians(lacet));
        double ly = Math.tan(Math.toRadians(tangage));
        double u = dot(sol, tx) / dot(sol, z) - lx;
        double v = -dot(sol, ty) / dot(sol, z) + ly;
        Solveur.Obs o = new Solveur.Obs();
        o.az = s[0];
        o.alt = s[1];
        // image droite = image capteur tournee de 270 horaire
        // donc capteur = image droite tournee de 90 horaire
        o.x = -v + Math.toRadians(bruit) * rnd.nextGaussian();
        o.y = u + Math.toRadians(bruit) * rnd.nextGaussian();
        o.rot = 270 - rot0;
        return o;
    }

    static double dot(double[] a, double[] b) {
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    }

    public static void main(String[] args) {
        // Exemple de reference NREL SPA : 2003-10-17 19:30:30 UTC
        double[] s = Soleil.position(1066419030000L, 39.742476, -105.1786);
        verifie("azimut NREL SPA", s[0], 194.34024, 0.01);
        verifie("hauteur NREL SPA", s[1], 90 - 50.11162, 0.01);

        double lat = 48.8;
        double lon = 2.1;
        long t0 = 1798196400000L;  // 2026-12-25 11:00 UTC
        Random rnd = new Random(1);
        for (double d : new double[] { -50, -12.3, 0, 20, 40 }) {
            for (int rot : new int[] { 0, 90, 180, 270 }) {
                List<Solveur.Obs> l = new ArrayList<>();
                l.add(simule(t0, lat, lon, d, 0, rot, 0, 0, 0, rnd));
                verifie("1 photo, D=" + d + " rot=" + rot,
                    Solveur.resout(l, 0.003).declinaison, d, 0.01);
            }
        }
        List<Solveur.Obs> l = new ArrayList<>();
        l.add(simule(t0, lat, lon, 15, 1.5, 0, 0.8, -0.6, 0, rnd));
        Solveur.Resultat r1 = Solveur.resout(l, 0.003);
        verifie("1 photo, camera de travers de 0.8", r1.declinaison, 15, 1.2);
        verifie("  ecart type annonce", r1.sDeclinaison, 1, 0.3);
        l.add(simule(t0 + 300000, lat, lon, 15, 1.5, 180, 0.8, -0.6, 0, rnd));
        Solveur.Resultat r2 = Solveur.resout(l, 0.003);
        verifie("2 photos dont une a 180", r2.declinaison, 15, 0.05);
        verifie("  inclinaison du mur", r2.inclinaison, 1.5, 0.05);
        verifie("  ecart type annonce", r2.sDeclinaison, 0.15, 0.1);

        // Bruit : l'ecart type annonce doit etre realiste
        double somme = 0;
        double annonce = 0;
        int nb = 300;
        for (int k = 0; k < nb; ++k) {
            l.clear();
            double lacet = rnd.nextGaussian();
            double tang = rnd.nextGaussian();
            for (int i = 0; i < 6; ++i) {
                l.add(simule(t0 + i * 1200000L, lat, lon, -30, 0,
                    i % 2 * 180, lacet, tang, 0.15, rnd));
            }
            Solveur.Resultat r = Solveur.resout(l, 0.003);
            somme += Math.pow(r.declinaison + 30, 2);
            annonce += r.sDeclinaison / nb;
        }
        verifie("6 photos bruitees, ecart type reel", Math.sqrt(somme / nb),
            annonce, 0.5 * annonce);
        System.out.println(erreurs == 0 ? "Tests OK" : erreurs + " echec(s)");
        System.exit(erreurs == 0 ? 0 : 1);
    }
}
