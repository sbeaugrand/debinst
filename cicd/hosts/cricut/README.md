# Cricut Maker 3 sous Debian

Deux façons d'utiliser la machine :

| | 1. Design Space dans une VM | 2. cutcutgo + CutCraft |
|---|---|---|
| Logiciel | celui du constructeur | libre, natif sous Linux |
| Firmware | d'origine | remplacé par GRBL |
| Compte Cricut, connexion | oui | non |
| Ouvrir la machine | non | oui, avec un programmateur PIC |
| Réversible | oui | **non** |
| État ici | VM automatisée (`make up`, `make usb`) | CutCraft compilé, machine non flashée |

On commence par la VM : rien à démonter, rien à perdre. Après quelques découpes avec
Design Space, l'envie de passer à la solution 2 vient toute seule.

## 1. Design Space dans une VM

Design Space n'existe pas pour Linux, d'où une VM Windows 10 d'évaluation, gérée par
Vagrant et libvirt (8 Go de RAM, 4 CPU, disques dans `/data/tmp/libvirt`).

### Installation

```sh
sudo apt-get install gnome-connections
vagrant plugin install winrm
vagrant plugin install winrm-elevated
make up
make cleanup    # allège Windows et installe Chromium (windows10.bat)
```

Ouvrir ensuite le bureau de la VM avec `gnome-connections` (adresse en
`192.168.121.xxx`), puis y installer Design Space et se connecter.

### Utilisation

```sh
make up
gnome-connections             # 192.168.121.xxx
make usb                      # Cricut branchée et allumée : la donne à la VM
vagrant upload example.svg    # copie un dessin dans la VM
make detach                   # rend la Cricut à l'hôte
make halt
```

- La Cricut s'utilise en USB : `windows10.bat` désactive le service Bluetooth.
- `make usb` attache le périphérique `20d3:0028`. En mode bootloader, la Cricut devient
  `20d3:0027` : `make bootloader` la donne alors à la VM. `lsusb -d 20d3:` montre le
  mode en cours.
- Si `make usb` ne trouve pas le domaine, comparer `DOMAIN` dans le `Makefile` avec
  `sudo virsh list --all`.

## 2. cutcutgo et CutCraft

- [cutcutgo](https://github.com/DnG-Crafts/cutcutgo) (fork DnG-Crafts) : firmware GRBL
  pour la Maker 3, en USB et en Bluetooth.
- [cutcutgo-bl](https://github.com/DnG-Crafts/cutcutgo-bl) : son bootloader.
- [CutCraft](https://github.com/DnG-Crafts/CutCraft) : logiciel de dessin et d'envoi.

> **Irréversible** : flasher le bootloader efface le firmware Cricut, sans restauration
> possible. La solution 1 ne marchera plus avec cette machine.

CutCraft s'essaie sans toucher à la machine, mais ne peut pas la piloter tant qu'elle a
son firmware d'origine.

### Fait : compiler CutCraft

```sh
make cutcraft                # compile avec Docker, dépose build/cutcraft
build/cutcraft --sample      # dessin d'exemple
build/cutcraft fichier.svg
```

- `--network host` : sans cette option, le DNS ne répond pas pendant le build.
- Autre version : changer `CUTCRAFT_REF` dans le `Dockerfile`.
- À l'exécution, il faut `libwebkit2gtk-4.1-0` sur l'hôte.
- Vérifié : le programme démarre et affiche sa fenêtre. L'envoi vers une machine n'est
  pas testé.

### Reste à faire

Sans risque pour la machine :

- [ ] Essayer CutCraft avec un SVG : *Page setup* > *Cricut Maker 3 (cutcutgo firmware)*,
      puis *Make it*.
- [ ] Accès au port série : `sudo adduser $USER dialout`, puis rouvrir la session.
- [ ] Se procurer un programmateur PIC (SNAP ou PICkit) et vérifier que la version de
      MPLAB X installée le prend en charge.

Machine ouverte, **débranchée** :

- [ ] Vérifier le modèle `CXPL303`, la carte `SCM-84-100-X7` et la puce
      `PIC32MK1024MCF100`. Si l'un diffère, s'arrêter là.
- [ ] Contrôler le connecteur au multimètre (tableau ci-dessous).

Connecteur : la rangée verticale de 6 trous à gauche du PIC, broche 1 en bas (pastille
carrée), d'après la photo du
[ticket n°4](https://github.com/DnG-Crafts/CutCraft/issues/4). Les signaux sont
**supposés** (ordre standard PICkit), pas confirmés :

| Connecteur | Signal supposé | Broche du PIC |
|---|---|---|
| 1 | MCLR | 13 |
| 2 | 3,3 V | 2, 16, 37, 46 ou 62 |
| 3 | GND | 15, 36, 45 ou 65 |
| 4 | PGD | 27 (sinon 24 ou 69) |
| 5 | PGC | 26 (sinon 25 ou 70) |
| 6 | non connecté | |

PGD et PGC doivent appartenir à la même paire : 27/26, 24/25 ou 69/70. Ne pas reprendre
le brochage P301/P101 du README de cutcutgo-bl : c'est celui de l'Explore Air 2.

Carte alimentée par sa propre alimentation :

- [ ] Mesurer 3,3 V entre les broches 2 et 3.
- [ ] Dans MPLAB IPE : choisir `PIC32MK1024MCF100`, laisser *Power target circuit from
      tool* décoché, puis *Connect* seulement. La puce doit être reconnue.
- [ ] **Point de non-retour** : *Program* avec `cutcutgo_bl_pic32mk1024mcf100.hex`
      ([release Maker3](https://github.com/DnG-Crafts/cutcutgo-bl/releases/tag/Maker3)).
      SHA-1 attendu : `84ca92b66326b5dd31d95f7e5a99126c23e17522`.
- [ ] Débrancher le programmateur, relier la machine en USB et l'allumer (Power, 1 s
      environ). Un lecteur USB apparaît : y copier `cutcutgo_MAKER_3.uf2`
      ([releases](https://github.com/DnG-Crafts/cutcutgo/releases)).
- [ ] Premier essai au stylo sur du papier, puis avec une lame.

Mises à jour suivantes du firmware : allumer en maintenant Pause, puis copier le nouveau
`.uf2`. Le programmateur n'est plus nécessaire.

## Réglages par matériau

### Pression (Design Space)

Échelle propre à Cricut, sans conversion connue en grammes ou en newtons. Valeurs de
[Hongkiat](https://www.hongkiat.com/blog/cricut-custom-materials-list/) (janvier 2024,
modèle de machine non précisé), à ajuster par pas de 2 à 4 avec un essai à chaque fois.
Référence : la [liste de Cricut](https://help.cricut.com/hc/en-us/articles/360009504773).

La dernière colonne est à remplir avec cutcutgo, au fil des essais : hauteur Z qui coupe
bien, moins hauteur de contact trouvée par *Find a tool height*. Exemple : contact à
Z-8,5 et coupe à Z-9, écart de -0,5.

| Matériau | Pression | Passes | Lame | Écart avec la hauteur de contact (mm) |
|---|---|---|---|---|
| Papier 75 à 120 g/m² | 126 | 1 | pointe fine | |
| Carton léger 176 g/m² | 214 | 1 | pointe fine | |
| Carton moyen 216 g/m² | 320 | 1 | pointe fine | |
| Carton épais 270 g/m² | 310 | 2 | pointe fine | |
| Vinyle | 126 | 1 | pointe fine | |
| Flex « Everyday Iron-On » | 113 | 1 | pointe fine | |
| Carton ondulé | 315 | 1 | pointe fine | |
| Acétate | 350 | 3 | pointe fine | |
| Mousse créative | 180 | 1 | pointe profonde | |
| Cuir | 270 | 2 | pointe profonde | |
| Balsa 1,6 mm | 200 | 4 | couteau | |
| Carton gris 1,5 mm | 500 | 12 | couteau | |

### Hauteur (cutcutgo)

Avec cutcutgo, la pression ne sert plus : on règle une hauteur Z et une vitesse, par
outil et non par matériau. Valeurs de départ pour du papier, d'après le
[wiki de CutCraft](https://github.com/DnG-Crafts/CutCraft/wiki/Cutting-and-Make-It) :

| Outil | Porte-outil | Hauteur | Vitesse |
|---|---|---|---|
| Stylo | A | Z-4 | 600 mm/min |
| Lame à pointe fine | B | Z-9 | 450 mm/min |
| Lame rotative | B | Z-10 | 300 mm/min |
| Couteau | B | Z-9,5 | 300 mm/min |

La hauteur de contact change à chaque remontage de l'outil : la retrouver avec *Find a
tool height*, puis y ajouter l'écart noté pour le matériau.

## Pistes écartées

- [slicebug](https://github.com/XtremeCoder007/slicebug) : demande Windows et Design
  Space, testé seulement sur la première Maker, sans commit depuis janvier 2023.
- Décoder l'USB avec usbmon : protocole chiffré avec une clé secrète et modifiable par
  Cricut, d'après l'[auteur du cutcutgo original](https://tagazok.virtualabs.fr/lehack23_Cutting_ties_of_a_vinyl_cutter.final.pdf).
