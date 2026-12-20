# Horloge NTP

Affichage de l'heure sur un afficheur 7 segments 4 chiffres
CC56-21SURKWA (Kingbright, cathode commune, datasheet
`0900766b813c8668.pdf`), heure récupérée par NTP via le CH9120.

## Compilation
```sh
mkdir -p build && cd build
cmake .. -DPICO_SDK_PATH=~/data/tmp/install-build/pico-sdk -DPICO_BOARD=waveshare_rp2350_eth -DNTP_CLOCK=ON
make -j`nproc`
```
Sans `-DNTP_CLOCK=ON`, le firmware rc-switch est inchangé.

## Fichiers
- `clock.c` / `clock.h` : multiplexage de l'affichage, requête NTP,
  heure locale.
- `main.c` : sous `#ifdef NTP_CLOCK`, synchro au démarrage puis toutes
  les 24 h, nouvel essai au bout de 60 s en cas d'échec.
- `CMakeLists.txt` : option `NTP_CLOCK` (ajoute `clock.c` et la
  définition `NTP_CLOCK`), et `NTP_SERVER` pour changer de serveur.
- `ntpd-test.py` : mini serveur NTP de test pour le dépannage.

Le répertoire `../CH9120` n'est pas modifié : `clock.c` déclare lui-même
les fonctions et variables de `CH9120.c` qu'il utilise.

## Fonctionnement
- **Un seul socket :** le CH9120 n'en a qu'un. Pendant la synchro,
  `clock_sync()` le passe en UDP client vers le serveur NTP, puis le remet
  en TCP serveur. Le service rc-switch est donc coupé quelques secondes une
  fois par jour.
- **Serveur NTP :** le CH9120 ne fait pas de DNS, l'IP est fixe :
  time.cloudflare.com (`162.159.200.1`), modifiable à la compilation avec
  `-DNTP_SERVER=a,b,c,d`.
- **Entre deux synchros :** l'heure est tenue par le timer du RP2350, à
  partir du décalage mesuré.
- **Heure de Paris :** UTC+1, heure d'été du dernier dimanche de mars au
  dernier dimanche d'octobre (1 h UTC). Calcul comparé à
  `TZ=Europe/Paris` toutes les ~30 min de 2000 à 2100 : aucun écart.
- **Affichage :** `HH:MM`, sans zéro devant les heures, les deux points
  clignotent à la seconde. `----` tant qu'aucune synchro n'a
  réussi. Le multiplexage tourne sur interruption timer (2,5 ms par
  chiffre) et continue pendant l'émission radio.

## Câblage
Numéros de GPIO modifiables avec `SEG_PIN` et `DIG_PIN0` … `DIG_PIN3`
dans `clock.c` (GP10 et GP11 ne sont pas sortis sur la carte, d'où GP26
et GP27 pour les deux derniers chiffres). Les segments sont câblés dans
l'ordre inverse (a sur GP7, dp sur GP0) et Dig3/Dig4 sur GP27/GP26 pour
simplifier le routage : la police de `clock.c` en tient compte.

| Fonction       | Broche afficheur | GPIO                          |
|----------------|------------------|-------------------------------|
| segment a      | 11               | GP7, via résistance           |
| segment b      | 7                | GP6, via résistance           |
| segment c      | 4                | GP5, via résistance           |
| segment d      | 2                | GP4, via résistance           |
| segment e      | 1                | GP3, via résistance           |
| segment f      | 10               | GP2, via résistance           |
| segment g      | 5                | GP1, via résistance           |
| dp (deux points) | 3              | GP0, via résistance           |
| cathode Dig1 (dizaines h) | 12    | GP8, via NPN                  |
| cathode Dig2 (unités h)   | 9     | GP9, via NPN                  |
| cathode Dig3 (dizaines min) | 8   | GP27, via NPN                 |
| cathode Dig4 (unités min) | 6     | GP26, via NPN                 |

- **Segments :** déjà reliés en parallèle sur les 4 chiffres à
  l'intérieur de l'afficheur. Résistance de 220 Ω ou 330 Ω par segment,
  avec Vf ≈ 1,85 V (Hyper Red) et un rapport cyclique de 1/4 :
  - 220 Ω : ~6 mA crête par segment, ~50 mA au total avec 8 segments
    allumés, soit ~1,5 mA moyen ;
  - 330 Ω : ~4 mA crête par segment, ~33 mA au total, soit ~1 mA moyen
    (environ un tiers moins lumineux).

  Sortance des GPIO réglée à 8 mA.
- **Deux points :** la broche 3 allume le point du haut (DP5) avec Dig3
  et celui du bas (DP6) avec Dig4. Les points décimaux DP1 à DP4 ne sont
  pas câblés.
- **Transistors :** un BC337 par chiffre, émetteur à la masse,
  collecteur sur la cathode commune, base reliée au GPIO par 2,2 kΩ
  (~1,2 mA de base, largement saturé pour 50 mA ; valeur inchangée avec
  330 Ω sur les segments).

## PCB
Projet KiCad 9 dans `kicad/` (`clock.kicad_sch`, `clock.kicad_pcb`), simple
face (pistes de 0,8 mm sur B.Cu, isolation mini 0,4 mm), 55,88 × 78,74 mm,
4 trous M3. Pastilles sur la grille de 2,54 mm, pistes sur la grille de
1,27 mm avec des angles à 45°. Typon et sérigraphie : `cd kicad && make`
(kibot).

- **Module :** RP2350-ETH couché, composants vers le haut, RJ45 sur le
  bord gauche (il dépasse de 0,34 mm), USB-C à droite, GP0 à GP9 en
  haut côté résistances. À monter sur barrettes femelles : des pistes
  passent sous le module.
  Empreinte et symbole propres au projet (`clock.pretty`,
  `clock.kicad_sym`), empreinte vue de dessus (composants du module
  vers le haut, USB-C à gauche) : VBUS à GP22 en haut, GP0 à GP9 en bas,
  d'où la rotation de 180° sur le PCB. Attention, le
  pinout du wiki Waveshare montre le module vu de dessous. Les autres
  empreintes viennent de `common`.
- **Afficheur** en haut. R1 à R8 (220 Ω ou 330 Ω) entre l'afficheur et
  le module, Q1 et Q2 à gauche, Q3 et Q4 à droite avec R9 à R12 (2,2 kΩ).
- **Sans strap :** les croisements passent entre les pastilles des
  résistances (GP2 sous R2 à R5, et sous R8, R10 et R12).
- **R1 à R6** au pas de 2,54 mm : prendre des résistances de
  1/4 W de petit diamètre (≤ 2,3 mm) ou de 1/6 W.
- **J1 :** émetteur 433 MHz de rc-switch, de gauche à droite `-` = GND
  (broche 1), `+` = VBUS (broche 2, 5 V de l'USB, relié à la broche 1
  de U1), `D` = GP22 (broche 3). L'émetteur fonctionne en 5 V.
- **GND :** les broches GND 3 et 8 du module (côté VBUS) ne sont pas
  câblées, elles sont reliées aux broches 17 et 22 dans le module.

## À savoir
- **EEPROM du CH9120 :** sa bibliothèque enregistre la configuration en
  EEPROM à chaque changement de mode, soit 2 écritures par jour.
- **Dépannage (`----` permanent) :** compiler avec
  `-DNTP_SERVER=192,168,1,10` (IP du PC) et lancer sur le PC
  `sudo python3 -I ntpd-test.py`, qui affiche chaque requête reçue. Si
  l'heure s'affiche, la carte fonctionne et le blocage est sur la box.
  Cas rencontré le 2026-12-12 : le service UPnP de la Freebox était
  activé. Après l'avoir désactivé, la synchro est revenue.
