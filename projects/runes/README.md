# Installation des fontes
```sh
cd ../..
vi install-ob-/install-13-fonts/runes/runes.mf +/px  # px 0.65 py 0.55 pour utiliser le contour
rm install-ob-/install-13-fonts/runes/runes.ttf ~/.local/share/fonts/truetype/runes.ttf
./0install.sh install-ob-/install-13-fonts.sh
cd -
```

# Construction du fichier rune.svg
```sh
inkscape
```
Outil Rectangle

Objet => Fond et Contour => Fond ```Pas de remplissage``` Contour ```Aplat``` Style du contour => Épaisseur ```0.1mm```

Objet => Propriétés de l'objet ```L 20 H 30 Rx 4 Ry 4```

Édition => Ajuster la taille de la page à la selection

Affichage => Zoom => Dessin

Outil Texte

Texte => Texte et police => Police ```rune``` Taille de police ```56```

Outil sélection

Objet => Aligner et distribuer => Centrer

Outil Rectangle ```L 4 H 2 Rx 1 Ry 1``` + Centrer

Outil sélection Y ```2```

Copier Coller + Centrer + ```Y 26```

Enregistrer

# Construction des fichiers dagaz.svg, oxalan.svg et raido.svg
```sh
make svg  # make -B svg si la fonte a changé
```
Remplace la lettre de rune.svg et recentre le texte

Pour ajouter une rune, compléter ```letter``` et ```runes``` dans le Makefile

# Construction du fichier rune.ngc
```sh
inkscape raido.svg  # ou dagaz.svg ou oxalan.svg
```
Edition => Tout sélectionner dans tous les calques

Chemin => Objet en chemin

Extensions => Gcodetools => Chemin vers G-code
```sh
make
```

# Gravure laser
```sh
~/install/debinst/projects/gcodesender/gcodesender.py rune.ngc  # 5 secondes pour tourner le potentiometre
```
Découper le contreplaqué en bouleau à la scie à métaux avec une marge de 5mm

Approfondir les bords au couteau de précision

Casser les bords à la pince plate

Percer au diamètre 2mm le centre les oblongues puis agrandir

Colorier au feutre rose corail ou rose saumon pour obtenir du rouge clair

# Construction du fichier runes.pdf
```sh
make pdf  # make -B pdf si la fonte a changé
```
Page A4 avec les trois runes et ces instructions, à imprimer en taille réelle
