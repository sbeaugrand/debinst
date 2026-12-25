# Déclinaison d'un mur au soleil

Application Android : un damier calibre la caméra frontale, puis le téléphone,
dos au mur sur un niveau à bulle, photographie le soleil.

    make            # telecharge OpenCV (112 Mo, une fois) et construit l'APK
    make install    # telephone branche, debogage USB actif
    make test       # calcul seul, sur le PC

## Mode d'emploi

1. **Damier** : imprimer `damier.svg` (A4, 9 x 6 coins internes) ou l'afficher
   sur un écran plat. Une photo inclinée de 30 à 45° suffit (~0,3° d'erreur) ;
   5 photos variées ou plus donnent bien mieux.
2. **Lieu** : GPS ou saisie en degrés décimaux.
3. **Soleil** : téléphone sur le niveau, dos à plat contre le mur. Au moins une
   photo à l'endroit et une retournée de 180°.
4. **Résultat** : 0° = plein sud, + vers l'ouest, − vers l'est, à ± 2 écarts types.

Ne pas regarder le soleil. Si le bloc photo dépasse au dos, intercaler une cale
plane ou une coque : le retournement ne corrige que ce qui est lié au téléphone.
Le soleil doit être dans le champ (hauteur inférieure à 30-40° environ).

Non recommandés :

- **Filtre** : inutile, la pose est la plus courte possible et seul le centre de
  la tache compte, même saturée.
- **Objectif fisheye** : la distorsion est modélisée pour un objectif normal,
  l'angle serait faux loin du centre. Si le soleil est trop haut, attendre
  qu'il descende.

## Sources

- `Soleil.java` : azimut et hauteur du soleil (Meeus, ~0,01°)
- `Solveur.java` : moindres carrés (mur, défaut d'alignement, focale)
- `Vision.java` : damier, calibration, détection du soleil (OpenCV)
- `Cam.java` : Camera2 ; mise au point et corrections figées
- `MainActivity.java` : WebView, capteurs, GPS ; IHM dans `assets/index.html`
