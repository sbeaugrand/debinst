/* ------------------------------------------------------------------------- *//**
 * \file Soleil.java
 * \author Sebastien Beaugrand
 * \sa http://beaugrand.chez.com/
 * \copyright CeCILL 2.1 Free Software license
 * \brief Position du soleil (Meeus, precision ~0.01 degre)
 */
package fr.sbeaugrand.declinaison;

public final class Soleil {
    private Soleil() {}

    /**
     * \param ms  temps UTC en ms depuis 1970
     * \param lat latitude en degres, nord positif
     * \param lon longitude en degres, est positif
     * \return { azimut depuis le nord vers l'est, hauteur apparente (refraction
     *         comprise) } en degres
     */
    public static double[] position(long ms, double lat, double lon) {
        double jd = ms / 86400000.0 + 2440587.5;
        double tu = (jd - 2451545.0) / 36525;
        double t = tu + 69.2 / 86400 / 36525;  // TT - UTC
        double l0 = 280.46646 + t * (36000.76983 + t * 0.0003032);
        double m = Math.toRadians(357.52911 + t * (35999.05029 - t * 0.0001537));
        double c = (1.914602 - t * (0.004817 + t * 0.000014)) * Math.sin(m)
            + (0.019993 - 0.000101 * t) * Math.sin(2 * m)
            + 0.000289 * Math.sin(3 * m);
        double om = Math.toRadians(125.04 - 1934.136 * t);
        double lambda = Math.toRadians(l0 + c - 0.00569 - 0.00478 * Math.sin(om));
        double eps0 = 23.4392911 - t * (0.0130042 + t * 0.00000016);
        double eps = Math.toRadians(eps0 + 0.00256 * Math.cos(om));
        double ra = Math.atan2(Math.cos(eps) * Math.sin(lambda), Math.cos(lambda));
        double dec = Math.asin(Math.sin(eps) * Math.sin(lambda));

        // Temps sideral apparent
        double gst = 280.46061837 + 360.98564736629 * (jd - 2451545.0)
            + 0.000387933 * tu * tu - 0.00478 * Math.sin(om) * Math.cos(eps);
        double ha = Math.toRadians(gst + lon) - ra;

        double phi = Math.toRadians(lat);
        double alt = Math.asin(Math.sin(phi) * Math.sin(dec)
            + Math.cos(phi) * Math.cos(dec) * Math.cos(ha));
        double az = Math.atan2(-Math.cos(dec) * Math.sin(ha),
            Math.sin(dec) * Math.cos(phi)
            - Math.cos(dec) * Math.sin(phi) * Math.cos(ha));

        double h = Math.toDegrees(alt);
        h -= 0.00244 * Math.cos(alt);  // parallaxe
        if (h > -1) {
            h += 1.02 / 60
                / Math.tan(Math.toRadians(h + 10.3 / (h + 5.11)));  // refraction
        }
        double a = Math.toDegrees(az) % 360;
        return new double[] { a < 0 ? a + 360 : a, h };
    }
}
