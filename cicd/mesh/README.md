# mesh

Réception (sans émission) des réseaux LoRa [Meshtastic](https://meshtastic.org)
et [MeshCore](https://github.com/meshcore-dev/MeshCore) avec un module SX1276.
Les messages reçus sont affichés sur la console série.

Deux montages, choisis par compilation conditionnelle (`hal.h`) :

| Montage                           | Macro                 | Build            |
|-----------------------------------|-----------------------|------------------|
| Arduino Uno + Dragino LoRa Shield | `MONTAGE_UNO_DRAGINO` | `Makefile`       |
| Seeed XIAO RP2350 + RFM95W        | `MONTAGE_XIAO_RFM95W` | `CMakeLists.txt` |

Seul `hal.cpp` (broches, SPI, console, `main`) diffère entre les montages.
Le pilote radio `sx1276.cpp`, les décodeurs `mesh.cpp` et `aes.cpp` sont
communs.

## Matériel

| SX1276 | Dragino / Uno | RFM95W | XIAO RP2350 |
|--------|---------------|--------|-------------|
| NSS    | D10           | NSS    | D3 (GP5)    |
| RESET  | D9            | RESET  | D2 (GP28)   |
| SCK    | D13           | SCK    | D8 (GP2)    |
| MISO   | D12           | MISO   | D9 (GP4)    |
| MOSI   | D11           | MOSI   | D10 (GP3)   |
|        |               | 3.3V   | 3V3         |
|        |               | GND    | GND         |

DIO0 n'est pas utilisé : les drapeaux d'interruption sont lus par SPI.
Pour un autre câblage, modifier les `PIN_*` dans `hal.cpp`.

Le RFM95W est la version 868/915 MHz ; le RFM96W (433/470 MHz) ne convient
pas aux préréglages européens ci-dessous.

## Build
Arduino Uno + Dragino LoRa Shield :
```sh
sudo apt install arduino-core-avr avrdude
make PROJECT=mesh hex
make PROJECT=mesh flash
```

Seeed XIAO RP2350 + RFM95W ([pico-sdk](../../projects/rp2350-eth/rp2350-eth.md)) :
```sh
make xiao  # PICO_SDK_PATH=~/data/tmp/install-build/pico-sdk par défaut
make xiao-flash  # ou : cp build-xiao/mesh.uf2 /media/$USER/RP2350/
```

## Utilisation
```sh
xterm -e "screen /dev/ttyACM0 115200" &  # quitter : ctrl-a \
```

Sur le XIAO, la console est l'USB CDC ; le démarrage attend la connexion
jusqu'à 3 s. Sans console, `s` ou `h` réaffiche l'état. En cas d'erreur
d'initialisation de la radio, un nouvel essai a lieu toutes les 5 s.

| Touche | Action                                    |
|--------|-------------------------------------------|
| `t`    | écoute Meshtastic seul                    |
| `c`    | écoute MeshCore seul                      |
| `a`    | alternance Meshtastic / MeshCore (défaut) |
| `s`    | statistiques                              |
| `h`    | aide                                      |

Les deux réseaux utilisent des paramètres radio différents : le module ne peut
en écouter qu'un à la fois. En alternance, chaque réseau est écouté 30 s
(`SLOT_MS`) ; le changement attend la fin d'un paquet en cours de réception.

| Réseau     | Préréglage       | Fréquence   | BW       | SF | CR  | Sync |
|------------|------------------|-------------|----------|----|-----|------|
| Meshtastic | EU_868 LongFast  | 869.525 MHz | 250 kHz  | 11 | 4/5 | 0x2B |
| MeshCore   | EU/UK (Narrow)   | 869.618 MHz | 62.5 kHz | 8  | 4/8 | 0x12 |

Ces paramètres se modifient dans `netConfig` en tête de `mesh.cpp`.

Chaque paquet reçu produit une ligne avec le RSSI et le SNR.

Seuls les canaux publics par défaut sont déchiffrés :

- Meshtastic, canal LongFast (clé `AQ==`) : messages texte, nom des nœuds
  (NODEINFO), positions ; les autres types sont seulement nommés.
- MeshCore, canal Public : messages de groupe (GRP_TXT) ; les annonces de nœuds
  (ADVERT : nom, type, position) ne sont pas chiffrées.

Les autres canaux et les messages privés sont affichés comme chiffrés
(`canal 0x.. (inconnu)`, `PKI`). Le MAC des messages MeshCore n'est pas
vérifié ; le hash du canal (1 octet) peut donc rarement donner un faux
positif.

Ces réseaux étant peu utilisés, les messages peuvent être rares.

## AES : pourquoi pas AESLib

Le déchiffrement utilise `aes.cpp` (AES-128 en C, tables en PROGMEM, ~200
lignes, validé contre la bibliothèque Python `cryptography`) plutôt qu'un
sous-module [AESLib](https://github.com/DavyLandman/AESLib) :

- AESLib ne fournit pas le mode CTR utilisé par Meshtastic (seulement des
  blocs simples, CBC, et OFB via `bcal`). La boucle CTR, avec le compteur
  big-endian sur 4 octets propre à Meshtastic, resterait à écrire : seules les
  fonctions de bloc seraient remplacées.
- AESLib est sous licence GPLv3 (issue d'avr-crypto-lib) : le firmware lié
  deviendrait GPLv3.
- Une quinzaine de fichiers dont 7 en assembleur (`.S`) : règles supplémentaires
  dans le Makefile, contre un seul `aes.o`.
- Le gain de vitesse de l'assembleur est inutile : au plus 15 blocs par paquet
  et quelques paquets par minute, déchiffrés en quelques millisecondes.
- Dernière mise à jour en mars 2022.

AESLib deviendrait intéressante pour l'émission ou la vérification des MAC
MeshCore (HMAC-SHA256), mais elle ne fournit pas SHA-256 : une autre
bibliothèque serait nécessaire de toute façon.

## Radio : pourquoi pas RadioHead

La radio est pilotée par `sx1276.cpp` (~160 lignes, registres de la datasheet
RFM95W) plutôt que par le sous-module
[RadioHead](https://github.com/PaulStoffregen/RadioHead) (`RH_RF95`) :

- RadioHead repose sur l'API Arduino (`SPI`, `digitalWrite`,
  `attachInterrupt`...) : elle ne compile pas avec le pico-sdk du montage XIAO
  sans couche de compatibilité ou sans le cœur arduino-pico. Le pilote commun
  n'a besoin que de 3 fonctions SPI de `hal.cpp`.
- `RH_RF95` est conçu pour son propre protocole : il retire les 4 premiers
  octets de chaque paquet comme en-tête RadioHead. Il fallait passer en mode
  `setPromiscuous` et reconstituer ces octets (`headerTo()`, `headerFrom()`...)
  avant de décoder les paquets Meshtastic et MeshCore.
- La réception utilise une interruption sur DIO0. Ici, lire `RegIrqFlags` par
  SPI dans `loop()` suffit et libère une broche.
- `setFrequency()` calcule en `float`, ce qui ajoute la bibliothèque flottante
  sur AVR. `SX_FRF()` calcule la valeur des registres à la compilation.
- 5 fichiers (`RH_RF95`, `RHSPIDriver`, `RHGenericSPI`, `RHHardwareSPI`,
  `RHGenericDriver`) et un sous-module pour la réception seule. Le pilote
  commun ne gère ni l'émission, ni le CAD, ni les gestionnaires
  (datagrammes fiables, routage) inutiles ici.
- RadioHead est sous licence GPLv2 (ou commerciale) : le firmware lié
  deviendrait GPLv2.

Pour l'émission, les gestionnaires de RadioHead resteraient inutiles : leurs
protocoles ne sont pas compatibles avec Meshtastic et MeshCore. La référence
serait plutôt [RadioLib](https://github.com/jgromes/RadioLib) (licence MIT),
utilisée par les firmwares Meshtastic et MeshCore.

## BOM
|Article|TTC|Nombre|Total|
|-------------------------------------------------------------------------------------------------------------------------------------------|-----:|-------|-----:|
|[Carte Seeed Studio XIAO RP2350](https://fr.rs-online.com/web/p/kits-et-cartes-compatibles-arduino/0830747)                                |  6.49|1      |  6.49|
|[Module LoRa Seeed Studio](https://fr.rs-online.com/web/p/lpwan/0316157)                                                                   |  9.72|1      |  9.72|
|[Antenne SMA mâle 868MHz](https://fr.rs-online.com/web/p/antennes-de-telemetrie/1895359)                                                   |  8.41|1      |  8.41|
|==Total==                                                                                                                                  | 24.62|       | 24.62|
|**Alternative**|**TTC**|**Nombre**|**Total**|
|[Arduino UNO R3](https://fr.rs-online.com/web/p/arduino/7154081)                                                                           | 29.89|1      | 29.89|
|[Dragino LoRa Shield 868 MHz](https://www.mantec.be/accessoires/2818-outils-de-developpement-rf-dragino-lora-shield-868-1149906150002.html)| 46.10|1      | 46.10|

## Liens
[XIAO RP2350 pinout](https://wiki.seeedstudio.com/xiao_rp2350_microblocks/)<br/>
[RFM95W datasheet](https://docs.rs-online.com/248c/A700000012844337.pdf)<br/>
[Arduino UNO pinout](https://upload.wikimedia.org/wikipedia/commons/c/c9/Pinout_of_ARDUINO_Board_and_ATMega328PU.svg)<br/>
[Lora Shield v1.4.sch.pdf](https://github.com/dragino/Lora/blob/master/Lora%20Shield/hardware/v1.4/Lora%20Shield%20v1.4.sch.pdf)<br/>
