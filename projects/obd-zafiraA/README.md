# obd_zafira.py — Diagnostic OBD-II pollution pour Opel Zafira A

Script Python de diagnostic OBD-II / EOBD piloté sur port série via une interface ELM327,
orienté pollution : sondes lambda (O2), catalyseur et corrections de richesse.

Cible : Opel Zafira A, moteurs essence Z16XE / Z18XE / Z22SE (à partir de 2000-2001, compatibles EOBD).

## Installation

```bash
pip install pyserial        # ou : apt install python3-serial
chmod +x obd_zafira.py
```

Matériel : une interface ELM327 en USB (`/dev/ttyUSB0`) ou en Bluetooth (`/dev/rfcomm0`).

## Commandes

```bash
./obd_zafira.py -p /dev/ttyUSB0 info       # PIDs supportés, voyant moteur, état des moniteurs (catalyseur, sondes O2…)
./obd_zafira.py -p /dev/ttyUSB0 dtc        # codes mémorisés et en attente, avec leur description, plus le freeze frame
./obd_zafira.py -p /dev/ttyUSB0 o2test     # tests des sondes O2 faits par le calculateur (mode 05) et moniteurs (mode 06)
./obd_zafira.py -p /dev/ttyUSB0 live --csv live.csv     # données en temps réel
./obd_zafira.py -p /dev/ttyUSB0 lambda --duree 90       # analyse des sondes, du catalyseur et de la richesse
./obd_zafira.py -p /dev/ttyUSB0 rapport    # tout à la suite
./obd_zafira.py --simulation rapport       # pour essayer sans voiture
./obd_zafira.py -p /dev/ttyUSB0 clear      # efface les codes (demande de taper OUI)
./obd_zafira.py -i kline -p /dev/ttyUSB0 sonde   # identifie le protocole d'un calculateur non EOBD
./obd_zafira.py -i kline --kline-protocole opel info   # Opel d'avant 2001 (voir plus bas)
```

Options :

- `-b 9600` ou `-b 115200` : vitesse du port, selon le modèle d'ELM327 (38400 par défaut).
- `-v` : affiche les échanges bruts avec l'interface.
- `live --periode N` : période minimale entre deux lectures, en secondes.
- `lambda --csv fichier.csv` : enregistre les tensions des sondes pour les tracer ensuite en courbe.
- `lambda --temp-mini N` / `rapport --temp-mini N` : température moteur minimale avant la mesure (80 °C par défaut).

## Sans ELM327 : interface K-line passive (schéma Perquin, câble KKL…)

Avec `-i kline`, le script gère lui-même le protocole sur la ligne K (broche 7 de la prise OBD),
sans ELM327. Il faut alors une interface « passive » qui se contente d'adapter les niveaux
électriques entre le port série et la ligne K (12 V).

```bash
./obd_zafira.py -i kline -p /dev/ttyUSB0 rapport
./obd_zafira.py -i kline -p /dev/ttyUSB0 -v info                    # trace des octets échangés
./obd_zafira.py -i kline --kline-protocole kwp-rapide -p /dev/ttyUSB0 dtc
```

- **Protocoles :** ISO 9141-2 et KWP2000 (ISO 14230-4) avec initialisation à 5 bauds, ou
  KWP2000 avec initialisation rapide. En mode `auto`, le script essaie deux fois l'init 5 bauds,
  puis l'init rapide.
- **Écho :** il est détecté automatiquement (la plupart des interfaces renvoient ce que le PC
  émet, puisque l'émission et la réception partagent le même fil).
- **Session :** le calculateur coupe la session après 5 s sans échange. Le script la relance
  tout seul, ce qui prend environ 2,5 s.
- **Alimentation :** si l'interface est alimentée par les lignes DTR/RTS du port série, les
  forcer avec `--dtr 1` et/ou `--rts 1`.
- **Port RS-232 natif** (`/dev/ttyS0`, avec une interface prévue pour le RS-232, pas celle de Perquin) : 10400 bauds n'est pas une vitesse standard. Si
  l'ouverture échoue : `setserial /dev/ttyS0 spd_cust divisor 11` (10473 bauds, toléré).
- La ligne L (broche 15) n'est pas gérée ; elle est facultative pour la plupart des calculateurs.

### Schéma Perquin + adaptateur Whadda WPI440 (FT232RL, USB ↔ TTL)

Le schéma de Perquin (« Microcontroller-OBD Interface ») est prévu pour les
broches série **TTL** d'un microcontrôleur ATmega8. Il se branche donc directement sur le WPI440,
qui sort lui aussi du TTL : pas d'inversion à programmer, pas de MAX232.

**Fonctionnement du schéma :**
- **Émission :** TXD → R1 → Q1 → R5 → Q2 → ligne K. Les deux transistors BC547 inversent chacun
  le signal, donc au final il n'est pas inversé : TXD à 1 → ligne K à 12 V (par R4), TXD à 0 →
  ligne K à la masse. Le « break » du FT232RL met bien la ligne K à la masse pour les
  initialisations 5 bauds et rapide.
- **Réception :** ligne K → R2 (10 kΩ) → RXD. RXD lit aussi ce que le PC émet : l'interface
  renvoie un **écho**, que le script détecte tout seul.
- **Alimentation :** le 12 V vient de la broche 16 de la prise OBD. Pas besoin de `--dtr` ni de
  `--rts`. Pas de ligne L.

**Câblage :**

| WPI440 | Schéma Perquin    | Prise OBD |
|--------|-------------------|-----------|
| TXD    | PIN3_TXD (→ R1)   |           |
| RXD    | PIN2_RXD (← R2)   |           |
| GND    | PIN8_GND / GND    | broche 5 (et 4) |
|        | +12V              | broche 16 |
|        | K-LINE            | broche 7  |

Mettre le cavalier du WPI440 sur **5 V**, puis lancer :
`./obd_zafira.py -i kline -p /dev/ttyUSB0 -v info`

**⚠ Protéger l'entrée RXD.** Au repos la ligne K est à 12 V, et R2 envoie donc 12 V sur RXD.
Sur l'ATmega8 d'origine, ce sont les diodes de protection internes de la puce qui absorbent
l'excès (environ 0,7 mA). Le FT232RL n'est pas garanti pour ça (entrées limitées à VCCIO + 0,5 V).
Ajouter une résistance entre RXD et GND, pour former un pont diviseur avec R2 :
- **4,7 kΩ** avec le cavalier sur 5 V : 12 V → 3,8 V ;
- **3,3 kΩ** sur 3,3 V : 12 V → 3,0 V.

Le niveau bas de la ligne K reste lu comme un 0.

Le schéma complet, avec R6 et R4 à 1 kΩ (`perquin_wpi440.svg`) :

![Schéma Perquin adapté au WPI440, avec R6 et R4 à 1 kΩ](perquin_wpi440.svg)

**R4 à 1 kΩ (au lieu de 10 kΩ), indispensable pour le calculateur moteur Simtec :** avec
10 kΩ, l'ABS répond mais le calculateur moteur reste muet (essai sur Zafira X18XE1 de 1999).
**R4 à 1 kΩ (au lieu de 10 kΩ) :** R4 tire la ligne K vers le 12 V. Avec 10 kΩ, c'est beaucoup
plus faible que les 510 Ω de la norme ISO 9141, et les fronts montants risquent d'être trop lents.
À 1 kΩ, Q2 absorbe environ 12 mA à l'état bas, sans problème pour un BC547. La résistance dissipe
0,14 W, donc ¼ W suffit.

**Ne jamais brancher ce montage sur un vrai port RS-232** (`/dev/ttyS0`) : il attend du 0/5 V,
pas du ±12 V.

**Ne jamais relier le WPI440 seul à la prise OBD :** les 12 V détruiraient le FT232RL.

**Latence :** le script passe automatiquement le timer de latence FTDI de 16 ms à 1 ms, si les
droits le permettent. Sinon, une fois :
`echo 1 | sudo tee /sys/bus/usb-serial/devices/ttyUSB0/latency_timer`

La partie K-line a été testée avec un calculateur simulé (ISO 9141, KWP 5 bauds et rapide, avec
et sans écho), pas encore sur véhicule.

## Protocole Opel (`--kline-protocole opel`) : Zafira A d'avant 2001

Pour les calculateurs Opel non EOBD qui parlent le KWP2000 en adressage physique, relevé sur un
Zafira A X18XE1 de 1999 (Siemens Simtec) : ligne K sur la broche 7, init rapide à 10400 bauds,
calculateur moteur à l'adresse 0x11. Il faut l'interface K-line passive avec **R4 à 1 kΩ**
(avec 10 kΩ le calculateur moteur ne répond pas). L'ELM327 ne convient pas.

```bash
./obd_zafira.py -i kline --kline-protocole opel -p /dev/ttyUSB0 info    # identification + codes défaut
./obd_zafira.py -i kline --kline-protocole opel -p /dev/ttyUSB0 ident   # identification seule
./obd_zafira.py -i kline --kline-protocole opel -p /dev/ttyUSB0 dtc     # codes défaut
./obd_zafira.py -i kline --kline-protocole opel -p /dev/ttyUSB0 bloc --csv bloc.csv
./obd_zafira.py -i kline --kline-protocole opel --cible 28 ident        # ABS (Bosch 5.3)
./obd_zafira.py --simulation -i kline --kline-protocole opel info       # sans voiture
```

- **`ident`** : VIN, référence GM du calculateur, fabricant, code moteur, logiciel (service `1A`).
- **`dtc`** : codes défaut avec leur description (service `18 00 FF 00`). L'octet d'état est
  affiché en hexa ; seul son bit 7 est interprété (« voyant demandé »), sous réserve, car son
  codage Opel exact n'est pas confirmé.
- **`bloc`** : lit en boucle le bloc de valeurs `21 01` (85 octets), dont le décodage est
  propre à Opel et encore partiellement connu. Le script affiche le régime et la température
  moteur probable (marquée « (?) » : conversion non vérifiée), la première lecture avec l'indice
  de chaque octet, puis à chaque lecture les valeurs décodées et les autres octets qui changent.
  À la fin : mini et maxi des valeurs décodées et de chaque octet qui a varié. Le CSV contient
  les valeurs décodées puis tous les octets bruts. Options : `--id` (autre bloc, en hexa), `--duree`, `--periode`, `--csv`.
  Pour décoder : enregistrer contact mis, puis au ralenti, à 2500 tr/min, moteur froid puis
  chaud, et repérer les octets qui suivent le régime, la température ou la sonde lambda.
- **Décodage du bloc `21 01` (Zafira X18XE1, en cours)**, d'après un enregistrement de 4 min
  moteur tournant (ralenti, 2500 tr/min, coups d'accélérateur) :

  | Octets | Contenu | Certitude |
  |---|---|---|
  | 00-06 | copie des codes défaut : nombre, puis 3 octets par code (code + état) | sûr |
  | 18-19 | régime en tr/min, sur 16 bits (≈ 820 au ralenti, 4692 au maxi relevé) | sûr |
  | 11 | monte régulièrement pendant la chauffe (166 → 190) : température moteur ? (0,75 × x − 48 donnerait 77 → 95 °C) | hypothèse |
  | 08, 12, 17, 46, 64 | suivent la charge (doublent à 2500 tr/min) : débit d'air, temps d'injection, papillon ? | à identifier |
  | 13-16, 60-63, 77-84 | quatre valeurs semblables : grandeurs par cylindre (cliquetis, ratés ?) | hypothèse |

  La tension de la sonde lambda amont n'est pas identifiée : aucun octet n'oscille comme une
  sonde qui régule, ce qui colle avec le code P0130. Pendant l'enregistrement, l'état de P0130
  (octet 06) est passé de 0xE4 à 0x24 pendant 25 s : le calculateur a refait le test de la sonde
  (octet 35 passé de 128 à 192, octets 28 et 30 qui descendent), puis est revenu à 0xE4. Le
  défaut est donc présent, pas seulement mémorisé.
- Pas encore disponibles dans ce mode : `live`, `lambda`, `o2test`, `clear`, `rapport`
  (elles reposent sur l'OBD normalisé). L'effacement des codes n'a pas été essayé.
- Essais sur le véhicule (Zafira X18XE1) : `info` (donc `ident` et `dtc`) sur le calculateur
  moteur et sur l'ABS (`--cible 28`), `bloc` pendant 4 min moteur tournant (828 lectures sans
  erreur). L'affichage du régime et de la température dans `bloc`, ajouté ensuite, n'a été
  essayé qu'avec le simulateur et sur cet enregistrement.

## Commande `sonde` : identifier un calculateur non EOBD

Pour les Zafira A d'avant 2001 (voir « Limites »), le protocole du calculateur n'est pas
l'OBD normalisé et n'est pas connu d'avance. `sonde` ne suppose rien : elle essaie plusieurs
adresses de calculateur et plusieurs vitesses, et affiche tout ce qui revient. Elle ne lit
encore ni codes ni valeurs : elle sert à savoir quoi programmer ensuite.

```bash
./obd_zafira.py -i kline -p /dev/ttyUSB0 sonde                     # interface Perquin (recommandé)
./obd_zafira.py -i kline -p /dev/ttyUSB0 sonde --adresses 11,10 --vitesses 10400,8192
./obd_zafira.py -i kline -p /dev/ttyUSB0 sonde --tout              # ne s'arrête pas à la 1re synchro
./obd_zafira.py -i kline -p /dev/ttyUSB0 sonde --balayage | tee sonde.txt   # 256 adresses, ~18 min
./obd_zafira.py -p /dev/rfcomm0 sonde                              # ELM327 (essais limités)
```

À faire contact mis, moteur arrêté. Défauts : adresses `11,10,12,33,15,16`, vitesses
`10400,9600,8192,4800`.

**Avec l'interface K-line (`-i kline`)** : pour chaque adresse et chaque vitesse, init 5 bauds
(environ 6 s par essai, jusqu'à 2 min 30 s en tout), puis init rapide KWP2000 en adressage
physique à 10400 bauds. Lecture du résultat :

- `SYNCHRO 0x55, KB=xx yy, ~adresse reçue` : le calculateur a répondu. On connaît l'adresse,
  la vitesse et les octets clés, qui indiquent la famille de protocole. La ligne `suite` montre
  les octets que le calculateur envoie ensuite de lui-même (certains protocoles Opel émettent
  sans être interrogés) : à conserver pour la suite.
- `octets illisibles (autre vitesse ?)` : le calculateur répond à cette adresse, mais à une
  vitesse qui n'est pas celle essayée.
- `rien` : pas de réponse à cette adresse.

**Avec un ELM327** : seulement l'init 5 bauds vers une autre adresse (`ATIIA`) et l'init rapide
en adressage physique (`ATSH`), à 10400 et 9600 bauds ; ni 8192 ni 4800 bauds. Beaucoup de
clones « v1.5 » répondent `OK` à des commandes qu'ils n'exécutent pas : le script le détecte
(`ATIIA` sans argument doit répondre `?`) et prévient qu'un échec ne prouve alors rien. C'est le
cas de l'ELM327 Bluetooth essayé sur un Zafira X18XE1 de 1999 : `BUS INIT: ...ERROR` partout,
résultat non concluant.

**`--balayage`** (interface K-line seulement) : init 5 bauds vers les 256 adresses (sauf 0xF1,
le testeur), environ 18 minutes. Le premier passage écoute à une seule vitesse (la première de
`--vitesses`) et note toute réaction, même illisible : les octets reçus à une mauvaise vitesse
arrivent quand même, déformés. Les adresses qui ont réagi sont ensuite réessayées aux autres
vitesses pour obtenir l'octet 0x55 et les octets clés. Le faire **moteur au ralenti, dehors**
(ou avec un chargeur) : 18 minutes contact mis sans moteur déchargent la batterie.

**Premiers résultats sur un Zafira A X18XE1 de 1999** (interface Perquin, contact mis) :

- Init rapide KWP2000 sur les 256 adresses : seul le module ABS/ASR Bosch 5.3 répond. Il se
  présente sous l'adresse 0x28 (octets clés `6B 8F`, identification `1A 80` :
  « 90581418 EC … ASR5.3 »). Il répond aussi à l'init vers 0x10, mais pas aux requêtes
  adressées à 0x10.
- Init 5 bauds vers 0x10, 0x11, 0x12, 0x15, 0x16 et 0x33, à 10400, 9600, 8192 et 4800 bauds :
  aucune réponse.
- `--balayage`, moteur au ralenti : aucune réaction sur les 255 adresses. Écoute passive de la
  ligne K (10 s à 10400, 9600, 8192, 4800 et 1200 bauds, sans rien émettre) : aucun octet.
- Broches garnies sur la prise OBD : 3, 4, 5, 6, 7, 12, 16. Tensions contact mis, montage
  débranché : broche 6 à 11,78 V, broche 7 à 0,3 V (l'ABS ne tire pas la ligne au 12 V lui-même,
  c'est R4 qui le fait), broches 3 et 12 à quelques dizaines de mV.
- **Broche 6 : liée au voyant moteur, ne pas y brancher la ligne K.** Avec la ligne K du montage
  sur la broche 6, le voyant moteur s'allumait et s'éteignait au rythme des essais : la broche
  est reliée au circuit du voyant (les 11,78 V arrivent sans doute à travers l'ampoule). Q2
  (BC547, 100 mA maxi) laisse alors passer le courant de l'ampoule. Aucune réponse sur cette
  broche (sonde, écoute passive), alors que le test d'écho y était correct.
- Broche 12 (K-line chez Opel d'après les brochages trouvés : ABS, airbag, combiné…) : sonde
  courte avec en plus 0x60 et 0xE0 (adresse KW82 d'un combiné d'instruments selon
  muki01/OBD2_KLine_Library, en 7O1), balayage rapide KWP2000 et `--balayage` moteur au
  ralenti : aucune réponse. Test d'écho correct.
- Broche 3 (K-line chez Opel : radio, boîte auto, antidémarrage…) : sonde courte (avec 0x60 et
  0xE0), balayage rapide KWP2000 et `--balayage` moteur au ralenti : aucune réponse. Test
  d'écho correct.
- Réserve : l'init 5 bauds n'a jamais été validée face à un calculateur qui y répond (l'ABS ne
  répond qu'en init rapide). Un défaut de cette partie n'est donc pas exclu.
- **Solution : R4 à 1 kΩ.** Avec R4 à 10 kΩ, le calculateur moteur restait muet. Une
  documentation d'outil de programmation des Siemens Simtec 70/71 (mdflasher.info) précise qu'il
  faut relier la ligne K (broche 7) au +12 V (broche 16) par environ 1 kΩ, faute de quoi il n'y a
  pas de communication. Avec R4 ramenée à environ 1 kΩ (1,2 kΩ en parallèle sur les 10 kΩ), le
  calculateur répond sur la **broche 7**, en **init rapide KWP2000, adressage physique, adresse
  0x11** (il répond aussi à l'init vers 0x10) : `83 F1 11 C1 EF 8F C4`, octets clés `EF 8F`.
  L'ABS (0x28) répond toujours.
- Requêtes en lecture seule acceptées par le calculateur moteur (trames `8x 11 F1 ...`) :
  - `3E` (maintien de session) → `7E` ;
  - `1A 80` à `1A 9B` (identification) : `1A 91` référence GM « 90582539 », `1A 92` fabricant
    « SIE » (Siemens), `1A 97` moteur « X18XE1 », `1A 9B` « 710sD000 », `1A 90` le VIN ;
  - `18 00 FF 00` (codes défaut par état) → `58 02 01 31 28 01 30 E4` : deux codes,
    **P0131** (état 0x28) et **P0130** (état 0xE4), tous deux sur la sonde lambda amont (B1S1) ;
  - `21 01` : un bloc d'environ 90 octets de valeurs, encore à décoder ;
  - refusées : `13`, `01 00`, `03 00` (`7F xx 11`, service non pris en charge), `21 00` et
    `21 02` à `21 10` (`7F 21 12`).

## Analyse `lambda`

À faire moteur chaud (le ventilateur doit s'être déjà déclenché une fois), au point mort,
à environ 2500 tr/min stables, puis à refaire au ralenti pour comparer.

Si la température moteur est lisible et inférieure au seuil (80 °C par défaut, réglable avec
`--temp-mini`), le script attend la chauffe en affichant sa progression : température, pente
en °C/min et temps restant estimé. Un bip signale que le moteur est chaud. Appuyer sur Entrée
pendant l'attente lance quand même la mesure à froid, et l'interprétation le signale alors.

```
  01:24     71 °C |#########################     | 80 °C  pente +3.2 °C/min  reste ~3 min
```

Si la température ne monte plus et reste sous 80-85 °C, le thermostat est probablement bloqué
ouvert.

- **Sonde amont (B1S1)** : elle doit osciller entre environ 0,1 et 0,9 V. Le script signale une
  sonde bloquée en pauvre, bloquée en riche, plate autour de 0,45 V (sonde morte ou chauffage HS)
  ou lente.
- **Sonde aval (B1S2)** : elle doit rester stable vers 0,6 à 0,8 V. Si elle suit les variations
  de la sonde amont, le **catalyseur est usé**, ce qui correspond au code P0420.
- **Corrections de richesse** (court terme + long terme) : au-delà de ±10 % le mélange tend à
  être pauvre ou riche, et au-delà de ±20 % il y a un vrai défaut (prise d'air, débitmètre,
  injecteurs, pression d'essence…).
- **Conditions de mesure** : le script vérifie que le calculateur régule bien avec la sonde
  (boucle fermée) et que le moteur est chaud. Sur Z16XE/Z18XE, un thermostat bloqué ouvert est
  une cause fréquente de pollution trop élevée.

## Effacement des codes

`clear` efface les codes défaut, le freeze frame **et** remet à zéro les moniteurs de
préparation. Il faut ensuite rouler plusieurs cycles avant qu'ils repassent à « OK » :
ne pas le faire juste avant le contrôle technique.

## Limites

- **Protocole lent** : le Zafira A n'utilise pas le CAN mais l'ISO 9141 ou le KWP2000, soit
  quelques lectures par seconde seulement. Le comptage des basculements de la sonde n'est donc
  qu'indicatif. Les tensions mini/maxi et la comparaison entre sondes amont et aval sont plus
  fiables.
- **Modes 05, 06 et VIN** : ils ne sont pas toujours pris en charge par le calculateur Opel.
  Le script l'indique simplement.
- **Zafira A d'avant 2001** (moteurs X16XEL, X18XE1, X20XEV…) : non compatibles EOBD. Leurs
  calculateurs (Multec, Simtec 71…) parlent un protocole propre à Opel sur la broche 7, que ni
  l'ELM327 ni l'interface K-line passive ne gèrent : l'ELM327 répond `BUS INIT: ...ERROR` en
  ISO 9141-2 comme en KWP2000. Il faut un outil Opel (OP-COM, Tech2). La commande `sonde`
  aide à identifier leur protocole, première étape pour les prendre en charge. Au contrôle
  technique, la pollution de ces véhicules est mesurée à l'analyseur de gaz, pas par la prise OBD.
- **Diesel** (Y20DTH/Y22DTR) : il n'y a pas de sonde lambda. La pollution se mesure alors à
  l'opacité des fumées, et l'OBD standard donne peu d'informations sur ces moteurs.
- Le script a été testé avec le simulateur intégré (`--simulation`), pas encore sur véhicule.
