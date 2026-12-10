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
  définition `NTP_CLOCK`).

Le répertoire `../CH9120` n'est pas modifié : `clock.c` déclare lui-même
les fonctions et variables de `CH9120.c` qu'il utilise.

## Fonctionnement
- **Un seul socket :** le CH9120 n'en a qu'un. Pendant la synchro,
  `clock_sync()` le passe en UDP client vers le serveur NTP, puis le remet
  en TCP serveur. Le service rc-switch est donc coupé quelques secondes une
  fois par jour.
- **Serveur NTP :** le CH9120 ne fait pas de DNS, l'IP est fixe :
  time.cloudflare.com (`162.159.200.1`), modifiable avec `NTP_SERVER`.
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
et GP27 pour les deux derniers chiffres).

| Fonction       | Broche afficheur | GPIO                          |
|----------------|------------------|-------------------------------|
| segment a      | 11               | GP0, via résistance           |
| segment b      | 7                | GP1, via résistance           |
| segment c      | 4                | GP2, via résistance           |
| segment d      | 2                | GP3, via résistance           |
| segment e      | 1                | GP4, via résistance           |
| segment f      | 10               | GP5, via résistance           |
| segment g      | 5                | GP6, via résistance           |
| dp (deux points) | 3              | GP7, via résistance           |
| cathode Dig1 (dizaines h) | 12    | GP8, via NPN                  |
| cathode Dig2 (unités h)   | 9     | GP9, via NPN                  |
| cathode Dig3 (dizaines min) | 8   | GP26, via NPN                 |
| cathode Dig4 (unités min) | 6     | GP27, via NPN                 |

- **Segments :** déjà reliés en parallèle sur les 4 chiffres à
  l'intérieur de l'afficheur. Résistance de 220 Ω par segment : avec
  Vf ≈ 1,85 V (Hyper Red), ~6 mA crête par segment, ~50 mA au total avec
  8 segments allumés, soit ~1,5 mA moyen (rapport cyclique 1/4).
  Sortance des GPIO réglée à 8 mA.
- **Deux points :** la broche 3 allume le point du haut (DP5) avec Dig3
  et celui du bas (DP6) avec Dig4. Les points décimaux DP1 à DP4 ne sont
  pas câblés.
- **Transistors :** un BC337 par chiffre, émetteur à la masse,
  collecteur sur la cathode commune, base reliée au GPIO par 2,2 kΩ
  (~1,2 mA de base, largement saturé pour 50 mA).

## À savoir
- **EEPROM du CH9120 :** sa bibliothèque enregistre la configuration en
  EEPROM à chaque changement de mode, soit 2 écritures par jour.
