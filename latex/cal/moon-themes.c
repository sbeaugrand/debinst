/******************************************************************************!
 * \file moon-themes.c
 * \author Sebastien Beaugrand
 * \sa http://beaugrand.chez.com/
 * \copyright CeCILL 2.1 Free Software license
 * \brief Constellation traversee par la lune, pour le jardinage lunaire
 * \note Position geocentrique, sans parallaxe, comme les calendriers lunaires
 ******************************************************************************/
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "algos.h"

// Duree a eviter avant et apres un noeud ou un perigee, en heures.
// C'est une convention, variable suivant les calendriers.
#define AVOID_HOURS 5

struct sign {
    double start;  // longitude ecliptique de l'entree dans la constellation
    const char* name;
    const char* type;
};

// Frontieres calees sur les heures de app.jardinages.com, du 24/12/2026 au
// 02/02/2027. 0.1 degre decale l'heure d'environ 12 mn.
//FIXME: CA, VE et PO sont approximatives, a 3 degres pres (6 h)
static const struct sign signs[] = {
    {  33.50, "BE", "graines et fruits" },
    {  51.42, "TA", "racines" },
    {  93.87, "GE", "fleurs" },
    { 120.12, "CN", "feuilles" },
    { 136.02, "LI", "graines et fruits" },
    { 174.07, "VI", "racines" },
    { 224.56, "BA", "fleurs" },
    { 242.97, "SC", "feuilles" },
    { 271.92, "SA", "graines et fruits" },
    { 302.30, "CA", "racines" },
    { 314.20, "VE", "fleurs" },
    { 350.50, "PO", "feuilles" }
};
#define SIGNS_COUNT ((int) (sizeof(signs) / sizeof(signs[0])))

/******************************************************************************!
 * \fn longitude
 * \return Longitude de la lune entre 0 et 360 degres
 ******************************************************************************/
static double
longitude(double jde)
{
    double t = julianTime(jde);
    double L = moonMeanLongitude(t);
    double D = moonMeanElongation1(t);
    double M = sunMeanAnomaly(t);
    double Mp = moonMeanAnomalyChapront(t);
    double F = moonArgumentOfLatitudeChapront(t);
    double E = moonMaximumDeclinationE(t);

    return reduceAngle(moonApparentLongitude(t, L, D, M, Mp, F, E));
}

/******************************************************************************!
 * \fn theme
 ******************************************************************************/
static const struct sign*
theme(double jde)
{
    double l = longitude(jde);
    for (int i = SIGNS_COUNT - 1; i >= 0; --i) {
        if (l >= signs[i].start) {
            return &signs[i];
        }
    }
    // Les Poissons contiennent le point vernal
    return &signs[SIGNS_COUNT - 1];
}

/******************************************************************************!
 * \fn localMidnight
 * \return Jour julien (UT) de 0h en heure locale
 ******************************************************************************/
static double
localMidnight(int year, int month, int day)
{
    struct tm tmp = {
        0
    };
    tmp.tm_year = year - 1900;
    tmp.tm_mon = month - 1;
    tmp.tm_mday = day;
    tmp.tm_isdst = -1;
    return mktime(&tmp) / 86400.0 + 2440587.5;
}

/******************************************************************************!
 * \fn printTime
 * \brief Affiche l'heure locale
 ******************************************************************************/
static void
printTime(double jd)
{
    time_t t = (jd - 2440587.5) * 86400 + 0.5;  // arrondi a la seconde
    struct tm* tmp = localtime(&t);
    printf("%d:%02d", tmp->tm_hour, tmp->tm_min);
}

/******************************************************************************!
 * \fn themeChange
 * \brief Cherche un changement de constellation entre j1 et j2.
 *        Il y en a au plus un par jour : la lune parcourt au plus 15.4 degres
 *        et la plus petite constellation en fait 15.9.
 * \return Jour julien du changement, ou 0
 ******************************************************************************/
static double
themeChange(double j1, double j2)
{
    const struct sign* s1 = theme(j1);
    if (theme(j2) == s1) {
        return 0;
    }
    while (j2 - j1 > 1.0 / 86400) {
        double j = j1 + (j2 - j1) / 2;
        if (theme(j) == s1) {
            j1 = j;
        } else {
            j2 = j;
        }
    }
    return j2;
}

/******************************************************************************!
 * \fn perigee
 ******************************************************************************/
static double
perigee(double k)
{
    double t = moonApogeeOrPerigeeT(k);
    return moonJulianEphemerisDay(k, t) +
           moonPerigee(t, moonMeanElongation(k, t), moonSunMeanAnomaly(k, t),
                       moonArgumentOfLatitude(k, t));
}

/******************************************************************************!
 * \fn node
 * \param k Entier pour le noeud ascendant, entier + 0.5 pour le descendant
 ******************************************************************************/
static double
node(double k)
{
    double t = moonNodeT(k);
    double omega = moonNodeOmega(k, t);
    return moonNode(k, t, moonNodeD(k, t), moonNodeM(k, t), moonNodeMp(k, t),
                    omega, moonNodeV(t), moonNodeP(omega, t),
                    moonMaximumDeclinationE(t));
}

/******************************************************************************!
 * \fn northernDeclination
 * \brief Debut de la lune descendante
 ******************************************************************************/
static double
northernDeclination(double k)
{
    double t = moonMaximumDeclinationT(k);
    return moonNorthernMaximumDeclination(
        k, t,
        moonNorthernMaximumDeclinationD(k, t),
        moonNorthernMaximumDeclinationM(k, t),
        moonNorthernMaximumDeclinationMp(k, t),
        moonNorthernMaximumDeclinationF(k, t),
        moonMaximumDeclinationE(t));
}

/******************************************************************************!
 * \fn southernDeclination
 * \brief Debut de la lune montante
 ******************************************************************************/
static double
southernDeclination(double k)
{
    double t = moonMaximumDeclinationT(k);
    return moonSouthernMaximumDeclination(
        k, t,
        moonSouthernMaximumDeclinationD(k, t),
        moonSouthernMaximumDeclinationM(k, t),
        moonSouthernMaximumDeclinationMp(k, t),
        moonSouthernMaximumDeclinationF(k, t),
        moonMaximumDeclinationE(t));
}

/******************************************************************************!
 * \fn printPeriod
 * \brief Affiche la partie de la periode [from, to] comprise dans [j1, j2]
 ******************************************************************************/
static void
printPeriod(double j1, double j2, double from, double to)
{
    printTime((from > j1) ? from : j1);
    printf("-");
    if (to < j2) {
        printTime(to);
    } else {
        printf("24:00");
    }
}

/******************************************************************************!
 * \fn printAvoid
 ******************************************************************************/
static void
printAvoid(double j1, double j2, double event, const char* name)
{
    double from = event - AVOID_HOURS / 24.0;
    double to = event + AVOID_HOURS / 24.0;
    if (to <= j1 || from >= j2) {
        return;
    }
    printf("  ");
    printPeriod(j1, j2, from, to);
    printf(" à éviter (%s)\n", name);
}

/******************************************************************************!
 * \fn printGardening
 ******************************************************************************/
static void
printGardening(double j1, double j2, double change, double year)
{
    // Constellations
    if (change == 0) {
        change = j2;
    }
    printf("  ");
    printPeriod(j1, j2, j1, change);
    printf(" %s : jour %s\n", theme(j1)->name, theme(j1)->type);
    if (change < j2) {
        printf("  ");
        printPeriod(j1, j2, change, j2);
        printf(" %s : jour %s\n", theme(change)->name, theme(change)->type);
    }

    // Lune montante ou descendante
    double last = 0;
    double next = 0;
    int descending = 0;
    double k = moonMaximumDeclinationK(year);
    for (int i = -2; i <= 2; ++i) {
        double events[] = {
            southernDeclination(k + i), northernDeclination(k + i)
        };
        for (int north = 0; north < 2; ++north) {
            if (events[north] > j1 && events[north] < j2) {
                next = events[north];
            } else if (events[north] <= j1 && events[north] > last) {
                last = events[north];
                descending = north;
            }
        }
    }
    const char* names[] = {
        "montante", "descendante"
    };
    printf("  lune %s", names[descending]);
    if (next > 0) {
        printf(", puis %s à ", names[! descending]);
        printTime(next);
    }
    printf("\n");

    // Noeuds et perigees
    k = moonNodeK(year);
    for (int i = -2; i <= 2; ++i) {
        printAvoid(j1, j2, node(k + i), "nœud ascendant");
        printAvoid(j1, j2, node(k + i + 0.5), "nœud descendant");
    }
    k = moonApogeeOrPerigeeK(year);
    for (int i = -2; i <= 2; ++i) {
        printAvoid(j1, j2, perigee(k + i), "périgée");
    }
}

/******************************************************************************!
 * \fn main
 ******************************************************************************/
int
main(int argc, const char* argv[])
{
    int year;
    int month;
    int day;

    if ((argc != 2 && (argc != 3 || strcmp(argv[2], "j") != 0)) ||
        sscanf(argv[1], "%d-%d-%d", &year, &month, &day) != 3) {
        fprintf(stderr, "Usage: %s <YYYY-mm-dd> [j]\n", argv[0]);
        fprintf(stderr, "  j: détail pour le jardinage\n");
        return EXIT_FAILURE;
    }

    double j1 = localMidnight(year, month, day);
    double j2 = localMidnight(year, month, day + 1);
    double change = themeChange(j1, j2);

    if (argc == 3) {
        printf("%d-%02d-%02d\n", year, month, day);
        printGardening(j1, j2, change, yearWithDecimals(year, month, day));
        return EXIT_SUCCESS;
    }

    // Format lu par cal.tex
    printf("%s\n", theme(j1)->name);
    if (change > 0) {
        printf("%s\n ", theme(change)->name);
        printTime(change);
        printf("\n");
    }

    return EXIT_SUCCESS;
}
