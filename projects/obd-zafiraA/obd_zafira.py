#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Diagnostic OBD-II / EOBD via interface ELM327 sur port série
Cible : Opel Zafira A (moteurs essence Z16XE / Z18XE / Z22SE)
Orienté pollution : sondes lambda (O2), corrections de richesse, catalyseur.

Dépendance : pyserial  (pip install pyserial  ou  apt install python3-serial)

Exemples :
  ./obd_zafira.py -p /dev/ttyUSB0 info
  ./obd_zafira.py -p /dev/ttyUSB0 dtc
  ./obd_zafira.py -p /dev/ttyUSB0 live --csv live.csv
  ./obd_zafira.py -p /dev/ttyUSB0 lambda --duree 90 --csv lambda.csv
  ./obd_zafira.py -p /dev/ttyUSB0 rapport
  ./obd_zafira.py --simulation rapport          (test sans voiture)
  ./obd_zafira.py -i kline -p /dev/ttyS0 rapport (interface K-line passive, sans ELM327)
  ./obd_zafira.py -i kline --kline-protocole opel info   (Opel d'avant 2001, ex. X18XE1)
  ./obd_zafira.py -i kline --kline-protocole opel bloc --csv bloc.csv

Remarque : le Zafira A n'a pas de bus CAN côté diagnostic moteur. Le protocole
est ISO 9141-2 ou KWP2000 (ISO 14230), donc lent : ~3 à 8 requêtes/seconde.
"""

import argparse
import csv
import math
import os
import re
import select
import statistics
import sys
import time
from datetime import datetime

try:
    import serial
except ImportError:
    serial = None


# --------------------------------------------------------------------------
# Transport : ELM327 réel
# --------------------------------------------------------------------------
class ELM327:
    def __init__(self, port, baud=38400, verbose=False):
        if serial is None:
            sys.exit("pyserial absent : pip install pyserial")
        self.verbose = verbose
        self.ser = serial.Serial(port, baud, timeout=0.1)

    def send(self, cmd, timeout=5.0):
        """Envoie une commande, attend le prompt '>' et renvoie les lignes."""
        self.ser.reset_input_buffer()
        self.ser.write((cmd + "\r").encode("ascii"))
        buf = b""
        t0 = time.time()
        while time.time() - t0 < timeout:
            chunk = self.ser.read(self.ser.in_waiting or 1)
            if chunk:
                buf += chunk
                if b">" in buf:
                    break
        text = buf.decode("ascii", errors="ignore").replace(">", "")
        lines = [l.strip() for l in re.split(r"[\r\n]+", text)]
        lines = [l for l in lines if l and l.replace(" ", "") != cmd.replace(" ", "")]
        if self.verbose:
            print(f"  >> {cmd:10s} << {lines}", file=sys.stderr)
        return lines

    def close(self):
        self.ser.close()


# --------------------------------------------------------------------------
# Transport : interface K-line passive (schéma Perquin, câble KKL...) sans ELM327
# Le PC gère lui-même le protocole ISO 9141-2 / ISO 14230-4 (KWP2000).
# Cette classe imite les réponses d'un ELM327 (ATH0, ATS1) pour que la couche
# OBD reste identique.
# --------------------------------------------------------------------------
class KLine:
    ISO, KWP = "iso", "kwp"
    P3_MIN = 0.060      # délai mini entre fin de réponse et nouvelle requête (55 ms)
    P3_MAX = 4.5        # au-delà de 5 s sans échange la session est perdue
    P4 = 0.005          # délai entre octets envoyés par le testeur (ISO : 5-20 ms)
    GAP = 0.080         # silence marquant la fin d'une réponse (P2max 50 ms + latence USB)

    def __init__(self, port, protocole="auto", dtr=None, rts=None, verbose=False, cible=None):
        if serial is None:
            sys.exit("pyserial absent : pip install pyserial")
        try:
            self.ser = serial.Serial(port, 10400, timeout=0)
        except (ValueError, serial.SerialException) as e:
            sys.exit(f"Impossible d'ouvrir {port} à 10400 bauds : {e}\n"
                     "Port RS-232 natif : essayer  setserial /dev/ttyS0 spd_cust divisor 11 "
                     "(115200/11 = 10473 bauds, toléré par l'ECU).")
        if dtr is not None:
            self.ser.dtr = bool(dtr)    # alimentation éventuelle de l'interface
        if rts is not None:
            self.ser.rts = bool(rts)
        self.protocole = protocole
        self.verbose = verbose
        # adressage physique (protocole Opel : calculateur moteur 0x11, ABS 0x28) ;
        # None = adressage fonctionnel OBD (0x33)
        self.cible = cible
        self._latence_ftdi(port)
        self.mode = None          # ISO ou KWP
        self.init_type = None     # "5baud" ou "rapide"
        self.echo = None          # l'interface renvoie-t-elle ce qu'on émet ?
        self.ready = False
        self.kb = b""
        self.last = 0.0

    @staticmethod
    def _latence_ftdi(port):
        """Adaptateur FTDI (ex. Whadda WPI440 / FT232RL) : le timer de latence vaut
        16 ms par défaut, trop pour les délais K-line (W4 = 25-50 ms). On le passe à 1 ms."""
        f = f"/sys/bus/usb-serial/devices/{os.path.basename(os.path.realpath(port))}/latency_timer"
        if not os.path.exists(f):
            return
        try:
            with open(f) as h:
                if int(h.read()) <= 2:
                    return
            with open(f, "w") as h:
                h.write("1")
        except OSError:
            print(f"  [!] Latence FTDI à 16 ms : lancer une fois  echo 1 | sudo tee {f}",
                  file=sys.stderr)

    # --- utilitaires bas niveau ------------------------------------------
    def _log(self, msg):
        if self.verbose:
            print(f"  [K] {msg}", file=sys.stderr)

    @staticmethod
    def _until(t):
        """Attente précise jusqu'à l'instant perf_counter() t."""
        while True:
            r = t - time.perf_counter()
            if r <= 0:
                return
            time.sleep(r - 0.002 if r > 0.003 else 0)

    def _read(self, n, timeout):
        buf, end = b"", time.monotonic() + timeout
        while len(buf) < n and time.monotonic() < end:
            c = self.ser.read(n - len(buf))
            if c:
                buf += c
            else:
                time.sleep(0.001)
        return buf

    def _read_response(self, first_timeout):
        """Lit jusqu'à un silence de GAP après le dernier octet reçu."""
        buf = b""
        end = time.monotonic() + first_timeout
        while True:
            c = self.ser.read(256)
            now = time.monotonic()
            if c:
                buf += c
                end = now + self.GAP
            elif now >= end:
                break
            else:
                time.sleep(0.001)
        self.last = time.monotonic()
        return buf

    # --- initialisations -------------------------------------------------
    def _init_5baud(self, addr=0x33):
        self.ser.break_condition = False
        time.sleep(0.4)                                   # W5 : bus libre >= 300 ms
        bits = [0] + [(addr >> i) & 1 for i in range(8)] + [1]
        t = time.perf_counter()
        for i, b in enumerate(bits):                      # 10 bits à 5 bauds = 2 s
            if i == 9:
                self.ser.reset_input_buffer()             # on jette l'écho du bit-bang
            self.ser.break_condition = (b == 0)           # break = ligne K au niveau bas
            t += 0.2
            self._until(t)
        end = time.monotonic() + 0.4                      # W1 <= 300 ms : attente 0x55
        sync = False
        while time.monotonic() < end:
            c = self._read(1, 0.05)
            if c == b"\x55":
                sync = True
                break
        if not sync:
            self._log("5 bauds : pas d'octet de synchro 0x55")
            return False
        kb = self._read(2, 0.1)                           # octets clés KB1 KB2
        if len(kb) < 2:
            self._log("5 bauds : octets clés absents")
            return False
        time.sleep(0.030)                                 # W4 25-50 ms
        inv = (~kb[1]) & 0xFF
        self.ser.write(bytes([inv]))
        r = self._read(2, 0.25)
        naddr = (~addr) & 0xFF
        if r[:2] == bytes([inv, naddr]):
            self.echo = True
        elif r[:1] == bytes([naddr]):
            self.echo = False
        else:
            self._log(f"5 bauds : pas de confirmation ~adresse (reçu {r.hex(' ')})")
            return False
        self.kb = kb
        self.mode = self.KWP if kb[1] == 0x8F else self.ISO
        self.init_type = "5baud"
        self.last = time.monotonic()
        self._log(f"5 bauds OK : KB={kb.hex(' ')} mode={self.mode} écho={self.echo}")
        return True

    def _init_fast(self):
        self.ser.break_condition = False
        time.sleep(0.3)                                   # Tidle
        t = time.perf_counter()
        self.ser.break_condition = True                   # TiniL = 25 ms bas
        self._until(t + 0.025)
        self.ser.break_condition = False                  # puis 25 ms haut
        self._until(t + 0.050)
        self.ser.reset_input_buffer()
        self.mode, self.init_type = self.KWP, "rapide"
        self.last = 0.0
        fr = self._transact(bytes([0x81]), first_timeout=0.3)   # StartCommunication
        if fr and fr[0][:1] == b"\xC1":
            self.kb = fr[0][1:3]
            self._log(f"init rapide OK : KB={self.kb.hex(' ')} écho={self.echo}")
            return True
        self._log("init rapide : pas de réponse StartCommunication")
        return False

    def _init(self):
        self.ready = False
        self.echo = None
        essais = {"auto": (self._init_5baud, self._init_5baud, self._init_fast),
                  "iso9141": (self._init_5baud, self._init_5baud),
                  "kwp-lent": (self._init_5baud, self._init_5baud),
                  "kwp-rapide": (self._init_fast, self._init_fast),
                  "opel": (self._init_fast, self._init_fast)}[self.protocole]
        for f in essais:
            if f():
                self.ready = True
                time.sleep(self.P3_MIN)
                return True
        return False

    # --- trames ----------------------------------------------------------
    def _frame(self, data):
        if self.cible is not None:                        # KWP2000, adressage physique
            f = bytes([0x80 | len(data), self.cible, 0xF1]) + data
        elif self.mode == self.ISO:
            f = bytes([0x68, 0x6A, 0xF1]) + data
        else:
            f = bytes([0xC0 | len(data), 0x33, 0xF1]) + data
        return f + bytes([sum(f) & 0xFF])

    def _split(self, buf):
        """Découpe le flux reçu en trames valides (somme de contrôle), renvoie les données."""
        frames, i = [], 0
        while i < len(buf):
            if self.mode == self.KWP:
                fmt = buf[i]
                hl, ln = (3 if fmt & 0xC0 else 1), fmt & 0x3F
                if ln == 0:
                    if i + hl >= len(buf):
                        break
                    ln, hl = buf[i + hl], hl + 1
                f = buf[i:i + hl + ln + 1]
                if len(f) == hl + ln + 1 and sum(f[:-1]) & 0xFF == f[-1]:
                    frames.append(f[hl:-1])
                    i += len(f)
                    continue
            else:
                for n in range(5, min(11, len(buf) - i) + 1):
                    f = buf[i:i + n]
                    if (f[0] == 0x48 and sum(f[:-1]) & 0xFF == f[-1]
                            and (i + n == len(buf) or buf[i + n] == 0x48)):
                        frames.append(f[3:-1])
                        i += n
                        break
                else:
                    i += 1
                continue
            i += 1                                        # resynchronisation
        return frames

    def _transact(self, data, first_timeout=1.0):
        """Envoie une requête, renvoie la liste des données des trames réponse
        (None si collision / écho incohérent)."""
        self._until_p3()
        req = self._frame(data)
        self.ser.reset_input_buffer()
        for b in req:
            self.ser.write(bytes([b]))
            self.ser.flush()
            time.sleep(self.P4)
        self._log(f"TX {req.hex(' ')}")
        head = b""
        if self.echo is not False:                        # on lit d'abord l'écho éventuel
            head = self._read(len(req), 0.3)
            if head == req:
                self.echo, head = True, b""
            elif self.echo:
                self._log(f"écho incorrect : {head.hex(' ')}")
                return None
            else:
                self.echo = False                         # ces octets sont déjà la réponse
        frames, deadline = [], time.monotonic() + 5.0
        while True:
            buf = head + self._read_response(first_timeout)
            head = b""
            self._log(f"RX {buf.hex(' ')}")
            got = self._split(buf)
            frames += [f for f in got if not (f[:1] == b"\x7F" and f[2:3] == b"\x78")]
            # KWP : 7F xx 78 = "réponse en attente", l'ECU va répondre plus tard
            if any(f[:1] == b"\x7F" and f[2:3] == b"\x78" for f in got) and time.monotonic() < deadline:
                continue
            return frames

    def _until_p3(self):
        w = self.last + self.P3_MIN - time.monotonic()
        if w > 0:
            time.sleep(w)

    # --- interface "ELM327" ----------------------------------------------
    def send(self, cmd, timeout=5.0):
        c = cmd.upper().replace(" ", "")
        if c.startswith("AT"):
            dp = {(self.ISO, "5baud"): ("3", "ISO 9141-2 (init 5 bauds)"),
                  (self.KWP, "5baud"): ("4", "ISO 14230-4 KWP2000 (init 5 bauds)"),
                  (self.KWP, "rapide"): ("5", "ISO 14230-4 KWP2000 (init rapide)")
                  }.get((self.mode, self.init_type), ("0", "non initialisé"))
            if self.cible is not None and self.init_type:
                dp = ("5", f"KWP2000 Opel (init rapide, adresse 0x{self.cible:02X})")
            return {"ATZ": ["Interface K-line directe (sans ELM327)"],
                    "ATI": ["Interface K-line directe (sans ELM327)"],
                    "ATDPN": [dp[0]], "ATDP": [dp[1] + f", écho {'oui' if self.echo else 'non'}"],
                    "ATRV": ["non mesurable avec une interface K-line"]}.get(c, ["OK"])
        if not is_hex(c):
            return ["?"]
        for essai in range(2):
            if not self.ready or time.monotonic() - self.last > self.P3_MAX:
                self._log("(ré)initialisation de la ligne K")
                if not self._init():
                    return ["UNABLE TO CONNECT"]
            fr = self._transact(bytes.fromhex(c), first_timeout=min(timeout, 1.0))
            if fr is not None:
                return [f.hex(" ").upper() for f in fr] or ["NO DATA"]
            self.ready = False
        return ["BUS ERROR"]

    def close(self):
        try:
            self.ser.break_condition = False
        finally:
            self.ser.close()


# --------------------------------------------------------------------------
# Transport : simulateur (catalyseur fatigué + mélange légèrement pauvre)
# --------------------------------------------------------------------------
class SimulatedELM:
    def __init__(self, verbose=False):
        self.t0 = time.time()
        self.verbose = verbose

    @staticmethod
    def _h(*b):
        return " ".join(f"{x:02X}" for x in b)

    def send(self, cmd, timeout=5.0):
        cmd = cmd.upper().replace(" ", "")
        if cmd.startswith("AT"):
            return {"ATZ": ["ELM327 v1.5 (SIMULATION)"], "ATI": ["ELM327 v1.5 (SIMULATION)"],
                    "ATDPN": ["A3"], "ATDP": ["AUTO, ISO 9141-2"],
                    "ATRV": ["14.1V"]}.get(cmd, ["OK"])
        time.sleep(0.03)
        t = time.time() - self.t0
        h = self._h
        up = 0.45 + 0.40 * math.sin(2 * math.pi * 0.8 * t)      # amont qui oscille
        down = 0.50 + 0.25 * math.sin(2 * math.pi * 0.8 * t - 1)  # aval qui oscille aussi -> cata HS
        table = {
            "0100": h(0x41, 0x00, 0xBE, 0x3E, 0xB8, 0x11),
            "0120": h(0x41, 0x20, 0x80, 0x00, 0x00, 0x00),
            "0101": h(0x41, 0x01, 0x82, 0x07, 0x65, 0x00),
            "0103": h(0x41, 0x03, 0x02, 0x00),
            "0104": h(0x41, 0x04, 0x40),
            "0105": h(0x41, 0x05, 40 + int(min(88, 74 + t * 0.5))),
            "0106": h(0x41, 0x06, 0x80 + int(6 * math.sin(t))),
            "0107": h(0x41, 0x07, 0x90),
            "010B": h(0x41, 0x0B, 0x23),
            "010C": h(0x41, 0x0C, 0x0D, 0xAC),
            "010D": h(0x41, 0x0D, 0x00),
            "010E": h(0x41, 0x0E, 0x8C),
            "010F": h(0x41, 0x0F, 0x3C),
            "0111": h(0x41, 0x11, 0x20),
            "0113": h(0x41, 0x13, 0x03),
            "0114": h(0x41, 0x14, int(up / 0.005), 0x80 + int(6 * math.sin(t))),
            "0115": h(0x41, 0x15, int(down / 0.005), 0xFF),
            "011C": h(0x41, 0x1C, 0x06),
            "0121": h(0x41, 0x21, 0x00, 0x2A),
            "0300": "", "03": h(0x43, 0x04, 0x20, 0x01, 0x71, 0x00, 0x00),
            "07": h(0x47, 0x01, 0x33, 0x00, 0x00, 0x00, 0x00),
            "04": h(0x44),
            "020200": h(0x42, 0x02, 0x00, 0x01, 0x71),
            "020300": h(0x42, 0x03, 0x00, 0x02, 0x00),
            "020400": h(0x42, 0x04, 0x00, 0x55),
            "020500": h(0x42, 0x05, 0x00, 0x7B),
            "020600": h(0x42, 0x06, 0x00, 0x99),
            "020700": h(0x42, 0x07, 0x00, 0x9A),
            "020C00": h(0x42, 0x0C, 0x00, 0x0B, 0xB8),
            "020D00": h(0x42, 0x0D, 0x00, 0x32),
            "050101": h(0x45, 0x01, 0x01, 0x78),
            "050201": h(0x45, 0x02, 0x01, 0x3C),
            "050501": h(0x45, 0x05, 0x01, 0x19, 0x00, 0x1E),
            "050601": h(0x45, 0x06, 0x01, 0x23, 0x00, 0x1E),
            "0600": h(0x46, 0x00, 0xC0, 0x00, 0x00, 0x00),
            "0601": h(0x46, 0x01, 0x01, 0x00, 0x96, 0x00, 0xC8),
            "0602": h(0x46, 0x02, 0x81, 0x00, 0x40, 0x00, 0x60),
        }
        r = table.get(cmd)
        lines = [r] if r else ["NO DATA"]
        if self.verbose:
            print(f"  >> {cmd:10s} << {lines}", file=sys.stderr)
        return lines

    def close(self):
        pass


# --------------------------------------------------------------------------
# Tables OBD
# --------------------------------------------------------------------------
def _u16(d):
    return d[0] * 256 + d[1]

PIDS = {
    0x04: ("Charge moteur calculée", "%", lambda d: d[0] * 100 / 255),
    0x05: ("Temp. liquide refroidissement", "°C", lambda d: d[0] - 40),
    0x06: ("Correction CT richesse (STFT) B1", "%", lambda d: (d[0] - 128) * 100 / 128),
    0x07: ("Correction LT richesse (LTFT) B1", "%", lambda d: (d[0] - 128) * 100 / 128),
    0x08: ("Correction CT richesse (STFT) B2", "%", lambda d: (d[0] - 128) * 100 / 128),
    0x09: ("Correction LT richesse (LTFT) B2", "%", lambda d: (d[0] - 128) * 100 / 128),
    0x0B: ("Pression collecteur (MAP)", "kPa", lambda d: d[0]),
    0x0C: ("Régime moteur", "tr/min", lambda d: _u16(d) / 4),
    0x0D: ("Vitesse", "km/h", lambda d: d[0]),
    0x0E: ("Avance allumage", "°", lambda d: d[0] / 2 - 64),
    0x0F: ("Temp. air admission", "°C", lambda d: d[0] - 40),
    0x10: ("Débit d'air (MAF)", "g/s", lambda d: _u16(d) / 100),
    0x11: ("Position papillon", "%", lambda d: d[0] * 100 / 255),
    0x1F: ("Temps depuis démarrage", "s", lambda d: _u16(d)),
    0x21: ("Distance avec voyant MIL allumé", "km", lambda d: _u16(d)),
    0x2F: ("Niveau carburant", "%", lambda d: d[0] * 100 / 255),
    0x31: ("Distance depuis effacement défauts", "km", lambda d: _u16(d)),
    0x33: ("Pression atmosphérique", "kPa", lambda d: d[0]),
    0x3C: ("Temp. catalyseur B1S1", "°C", lambda d: _u16(d) / 10 - 40),
    0x42: ("Tension calculateur", "V", lambda d: _u16(d) / 1000),
    0x44: ("Lambda commandé", "λ", lambda d: _u16(d) * 2 / 65536),
    0x45: ("Position papillon relative", "%", lambda d: d[0] * 100 / 255),
    0x46: ("Temp. ambiante", "°C", lambda d: d[0] - 40),
}

FUEL_STATUS = {
    0x01: "Boucle ouverte (moteur froid)",
    0x02: "Boucle fermée (régulation par sonde lambda) - normal",
    0x04: "Boucle ouverte (charge / décélération)",
    0x08: "Boucle ouverte (DÉFAUT système)",
    0x10: "Boucle fermée mais DÉFAUT sur au moins une sonde O2",
}

OBD_STD = {1: "OBD-II (CARB)", 2: "OBD (EPA)", 3: "OBD + OBD-II", 4: "OBD-I",
           5: "Non OBD", 6: "EOBD (Europe)", 7: "EOBD + OBD-II", 8: "EOBD + OBD",
           9: "EOBD + OBD + OBD-II"}

DTC_TEXT = {
    "P0100": "Débitmètre d'air (MAF) - circuit", "P0101": "Débitmètre MAF - plage/performance",
    "P0102": "Débitmètre MAF - signal bas", "P0103": "Débitmètre MAF - signal haut",
    "P0105": "Capteur MAP - circuit", "P0106": "Capteur MAP - plage/performance",
    "P0107": "Capteur MAP - signal bas", "P0108": "Capteur MAP - signal haut",
    "P0115": "Sonde temp. moteur - circuit", "P0116": "Sonde temp. moteur - plage/performance",
    "P0117": "Sonde temp. moteur - signal bas", "P0118": "Sonde temp. moteur - signal haut",
    "P0125": "Temp. insuffisante pour régulation boucle fermée (thermostat ?)",
    "P0128": "Thermostat - temp. moteur trop basse",
    "P0130": "Sonde O2 B1S1 (amont) - circuit", "P0131": "Sonde O2 B1S1 - tension basse",
    "P0132": "Sonde O2 B1S1 - tension haute", "P0133": "Sonde O2 B1S1 - réponse lente",
    "P0134": "Sonde O2 B1S1 - pas d'activité", "P0135": "Sonde O2 B1S1 - chauffage",
    "P0136": "Sonde O2 B1S2 (aval) - circuit", "P0137": "Sonde O2 B1S2 - tension basse",
    "P0138": "Sonde O2 B1S2 - tension haute", "P0139": "Sonde O2 B1S2 - réponse lente",
    "P0140": "Sonde O2 B1S2 - pas d'activité", "P0141": "Sonde O2 B1S2 - chauffage",
    "P0170": "Correction de richesse B1", "P0171": "Mélange trop pauvre B1",
    "P0172": "Mélange trop riche B1",
    "P0300": "Ratés d'allumage multiples", "P0301": "Ratés cylindre 1",
    "P0302": "Ratés cylindre 2", "P0303": "Ratés cylindre 3", "P0304": "Ratés cylindre 4",
    "P0335": "Capteur vilebrequin", "P0340": "Capteur arbre à cames",
    "P0400": "Recirculation gaz d'échappement (EGR)", "P0401": "EGR - débit insuffisant",
    "P0403": "EGR - circuit", "P0404": "EGR - plage/performance",
    "P0420": "Efficacité catalyseur B1 sous le seuil",
    "P0440": "Système EVAP (canister)", "P0443": "Électrovanne purge canister",
    "P0500": "Capteur vitesse véhicule", "P0505": "Régulation ralenti",
    "P0560": "Tension batterie", "P0601": "Calculateur - mémoire",
    "P1406": "EGR (Opel) - position vanne / signal",
    "P1130": "Sonde O2 amont (Opel) - signal",
    "P1133": "Sonde O2 amont (Opel) - trop peu de commutations",
    "P1134": "Sonde O2 amont (Opel) - rapport de transition",
}

MON_NAMES = ["Catalyseur", "Catalyseur chauffé", "Système EVAP", "Air secondaire",
             "Clim (A/C)", "Sondes O2", "Chauffage sondes O2", "EGR"]

MODE05_TID = {
    0x01: ("Seuil tension riche->pauvre", 0.005, "V"),
    0x02: ("Seuil tension pauvre->riche", 0.005, "V"),
    0x03: ("Tension basse pour calcul temps commutation", 0.005, "V"),
    0x04: ("Tension haute pour calcul temps commutation", 0.005, "V"),
    0x05: ("Temps commutation riche->pauvre", 0.004, "s"),
    0x06: ("Temps commutation pauvre->riche", 0.004, "s"),
    0x07: ("Tension mini pendant le test", 0.005, "V"),
    0x08: ("Tension maxi pendant le test", 0.005, "V"),
    0x09: ("Temps entre transitions", 0.04, "s"),
    0x0A: ("Période sonde", 0.04, "s"),
}


def decode_dtc(a, b):
    return "PCBU"[a >> 6] + str((a >> 4) & 3) + f"{a & 0x0F:X}{b:02X}"


def dtc_desc(code):
    if code in DTC_TEXT:
        return DTC_TEXT[code]
    if code[1] == "1":
        return "(code constructeur Opel)"
    return ""


def is_hex(s):
    return bool(s) and len(s) % 2 == 0 and all(c in "0123456789ABCDEFabcdef" for c in s)


# --------------------------------------------------------------------------
# Couche OBD
# --------------------------------------------------------------------------
class OBD:
    def __init__(self, transport):
        self.t = transport
        self.protocol = None
        self.is_can = False
        self.supported = set()

    # --- connexion -------------------------------------------------------
    def connect(self):
        print("Initialisation ELM327...")
        self.t.send("ATZ", timeout=3)
        time.sleep(1)
        for c in ("ATE0", "ATL0", "ATS0", "ATH0", "ATAT2", "ATSP0"):
            self.t.send(c)
        ver = self.t.send("ATI")
        print(f"  Interface : {ver[0] if ver else '?'}")
        print("  Recherche du protocole (jusqu'à 20 s en ISO 9141 / KWP)...")
        r = self.t.send("0100", timeout=20)
        txt = " ".join(r).upper()
        if "UNABLE" in txt or "ERROR" in txt or not any(is_hex(l.replace(" ", "")) for l in r):
            raise RuntimeError(f"Pas de réponse du calculateur ({txt.strip() or 'vide'}). "
                               "Contact mis ? Prise OBD bien branchée ?")
        dpn = self.t.send("ATDPN")
        self.protocol = (dpn[0] if dpn else "?").lstrip("A")
        self.is_can = self.protocol in ("6", "7", "8", "9", "A", "B", "C")
        dp = self.t.send("ATDP")
        print(f"  Protocole : {dp[0] if dp else '?'} (n°{self.protocol})")
        self.load_supported()

    # --- requêtes brutes -------------------------------------------------
    def request(self, cmd, timeout=5.0):
        """Renvoie la liste des trames (bytes) dont l'octet 0 = mode + 0x40."""
        lines = self.t.send(cmd, timeout=timeout)
        frames, can_buf = [], b""
        for l in lines:
            s = l.replace(" ", "")
            m = re.match(r"^([0-9A-F]):(.*)$", s, re.I)   # CAN multi-trame
            if m:
                if is_hex(m.group(2)):
                    can_buf += bytes.fromhex(m.group(2))
                continue
            if is_hex(s):
                frames.append(bytes.fromhex(s))
        if can_buf:
            frames.append(can_buf)
        want = int(cmd[:2], 16) + 0x40
        return [f for f in frames if f and f[0] == want]

    def pid(self, pid, mode=1, frame=None):
        """Données d'un PID mode 01 (ou 02 avec n° de freeze frame)."""
        cmd = f"{mode:02X}{pid:02X}" + (f"{frame:02X}" if frame is not None else "")
        skip = 3 if frame is not None else 2
        for f in self.request(cmd):
            if len(f) > skip and f[1] == pid:
                return f[skip:]
        return None

    def value(self, pid, mode=1, frame=None):
        if pid not in PIDS:
            return None
        d = self.pid(pid, mode, frame)
        try:
            return PIDS[pid][2](d) if d else None
        except IndexError:
            return None

    # --- PIDs supportés --------------------------------------------------
    def load_supported(self):
        self.supported = set()
        base = 0x00
        while base <= 0xA0:
            d = self.pid(base)
            if not d or len(d) < 4:
                break
            bits = int.from_bytes(d[:4], "big")
            for i in range(32):
                if bits & (1 << (31 - i)):
                    self.supported.add(base + i + 1)
            if not (base + 0x20) in self.supported:
                break
            base += 0x20

    def has(self, pid):
        return pid in self.supported

    # --- sondes O2 -------------------------------------------------------
    def o2_sensors(self):
        """Liste (pid_tension, libellé, n°sonde mode05) des sondes présentes (PID 13)."""
        out = []
        d = self.pid(0x13) if self.has(0x13) else None
        mask = d[0] if d else 0
        for i in range(8):
            pid = 0x14 + i
            if (mask & (1 << i)) or (not d and self.has(pid)):
                bank, sens = i // 4 + 1, i % 4 + 1
                pos = "amont" if sens == 1 else "aval" if sens == 2 else f"n°{sens}"
                out.append((pid, f"B{bank}S{sens} ({pos})", i + 1))
        return out

    def o2(self, pid):
        """(tension V, STFT % ou None) pour sonde bande étroite."""
        d = self.pid(pid)
        if not d or len(d) < 2:
            return None, None
        return d[0] * 0.005, (None if d[1] == 0xFF else (d[1] - 128) * 100 / 128)

    def wideband(self, i):
        """(lambda, tension) sonde large bande PIDs 24-2B."""
        d = self.pid(0x24 + i)
        if not d or len(d) < 4:
            return None, None
        return _u16(d) * 2 / 65536, _u16(d[2:]) * 8 / 65536

    # --- défauts ---------------------------------------------------------
    def dtcs(self, mode=3):
        codes = []
        for f in self.request(f"{mode:02X}", timeout=8):
            data = f[2:] if self.is_can else f[1:]
            for i in range(0, len(data) - 1, 2):
                a, b = data[i], data[i + 1]
                if a or b:
                    c = decode_dtc(a, b)
                    if c not in codes:
                        codes.append(c)
        return codes

    def clear_dtcs(self):
        return bool(self.request("04", timeout=10))

    def vin(self):
        fr = self.request("0902", timeout=8)
        if not fr:
            return None
        if self.is_can:
            raw = fr[0][3:]
        else:
            fr = sorted((f for f in fr if len(f) >= 7 and f[1] == 2), key=lambda f: f[2])
            raw = b"".join(f[3:7] for f in fr)
        s = "".join(chr(c) for c in raw if 32 < c < 127)
        return s or None


# --------------------------------------------------------------------------
# Affichages
# --------------------------------------------------------------------------
def titre(t):
    print("\n" + "=" * 70 + f"\n {t}\n" + "=" * 70)


def fmt(v, unit=""):
    if v is None:
        return "n/d"
    return f"{v:.2f} {unit}".strip() if isinstance(v, float) else f"{v} {unit}".strip()


def cmd_info(obd):
    titre("INFORMATIONS VÉHICULE")
    rv = obd.t.send("ATRV")
    print(f"  Tension batterie (prise OBD) : {rv[0] if rv else 'n/d'}")
    v = obd.vin()
    print(f"  VIN : {v or 'non disponible (normal sur Zafira A)'}")
    d = obd.pid(0x1C) if obd.has(0x1C) else None
    if d:
        print(f"  Norme OBD : {OBD_STD.get(d[0], d[0])}")
    print(f"  PIDs supportés : {' '.join(f'{p:02X}' for p in sorted(obd.supported))}")

    d = obd.pid(0x01)
    if d and len(d) >= 4:
        a, b, c, dd = d[:4]
        titre("ÉTAT DES MONITEURS (préparation contrôle technique)")
        print(f"  Voyant moteur (MIL) : {'ALLUMÉ' if a & 0x80 else 'éteint'}")
        print(f"  Nombre de défauts mémorisés : {a & 0x7F}")
        diesel = bool(b & 0x08)
        print(f"  Type moteur déclaré : {'diesel' if diesel else 'essence'}")
        for i, n in enumerate(["Ratés d'allumage", "Système carburant", "Composants"]):
            if b & (1 << i):
                print(f"  {n:25s}: {'INCOMPLET' if b & (1 << (i + 4)) else 'OK'}")
        if not diesel:
            for i, n in enumerate(MON_NAMES):
                if c & (1 << i):
                    print(f"  {n:25s}: {'INCOMPLET' if dd & (1 << i) else 'OK'}")


def cmd_dtc(obd):
    titre("CODES DÉFAUT")
    for mode, lib in ((3, "Mémorisés (confirmés)"), (7, "En attente (cycle en cours)")):
        codes = obd.dtcs(mode)
        print(f"\n  {lib} : {len(codes)}")
        for c in codes:
            print(f"    {c}  {dtc_desc(c)}")

    d = obd.pid(0x02, mode=2, frame=0)
    if d and len(d) >= 2 and (d[0] or d[1]):
        titre(f"FREEZE FRAME (conditions lors du défaut {decode_dtc(d[0], d[1])})")
        fs = obd.pid(0x03, mode=2, frame=0)
        if fs:
            print(f"  {'État boucle richesse':35s}: {FUEL_STATUS.get(fs[0], hex(fs[0]))}")
        for p in (0x04, 0x05, 0x06, 0x07, 0x0B, 0x0C, 0x0D, 0x0F, 0x10, 0x11):
            v = obd.value(p, mode=2, frame=0)
            if v is not None:
                print(f"  {PIDS[p][0]:35s}: {fmt(float(v), PIDS[p][1])}")


def cmd_clear(obd):
    titre("EFFACEMENT DES DÉFAUTS")
    print("  ATTENTION : efface les codes, le freeze frame ET remet à zéro les")
    print("  moniteurs de préparation. Il faudra rouler (plusieurs cycles) avant")
    print("  qu'ils redeviennent 'OK'. Ne pas faire juste avant le contrôle technique.")
    print("  Moteur à l'arrêt, contact mis.")
    if input("  Confirmer (taper OUI) : ").strip().upper() != "OUI":
        print("  Annulé.")
        return
    print("  Effacement :", "OK" if obd.clear_dtcs() else "pas de confirmation du calculateur")


def cmd_mode05(obd):
    titre("RÉSULTATS TESTS SONDES O2 (mode 05)")
    any_ok = False
    for pid, lib, sid in obd.o2_sensors():
        rows = []
        for tid, (name, scale, unit) in MODE05_TID.items():
            for f in obd.request(f"05{tid:02X}{sid:02X}", timeout=2):
                if len(f) >= 4 and f[1] == tid and f[2] == sid:
                    s = f"    {name:45s}: {f[3] * scale:.3f} {unit}"
                    if len(f) >= 6:
                        lo, hi = f[4] * scale, f[5] * scale
                        ok = lo <= f[3] * scale <= hi if hi else f[3] * scale >= lo
                        s += f"  [min {lo:.3f} max {hi:.3f}] {'OK' if ok else 'HORS LIMITE'}"
                    rows.append(s)
                    break
        if rows:
            any_ok = True
            print(f"\n  Sonde {lib}")
            print("\n".join(rows))
    if not any_ok:
        print("  Mode 05 non supporté par ce calculateur.")


def cmd_mode06(obd):
    titre("RÉSULTATS MONITEURS EMBARQUÉS (mode 06, valeurs brutes constructeur)")
    if obd.is_can:
        print("  Format CAN (MID/TID) : affichage brut")
    fr = obd.request("0600")
    if not fr or len(fr[0]) < 6:
        print("  Mode 06 non supporté par ce calculateur.")
        return
    bits = int.from_bytes(fr[0][2:6], "big")
    tids = [i + 1 for i in range(32) if bits & (1 << (31 - i))]
    for tid in tids:
        if tid in (0x20,):
            continue
        for f in obd.request(f"06{tid:02X}"):
            if obd.is_can or len(f) < 7:
                print(f"  TID {tid:02X} : {f.hex(' ').upper()}")
                continue
            for k in range(2, len(f) - 4, 5):
                cid, val, lim = f[k], _u16(f[k + 1:k + 3]), _u16(f[k + 3:k + 5])
                is_min = bool(cid & 0x80)
                ok = val >= lim if is_min else val <= lim
                print(f"  TID {tid:02X} CID {cid & 0x7F:02X} : valeur {val:5d}  "
                      f"limite {'mini' if is_min else 'maxi'} {lim:5d}  -> {'OK' if ok else 'ÉCHEC'}")


def cmd_live(obd, csv_path=None, period=0.0):
    pids = [p for p in (0x0C, 0x05, 0x04, 0x06, 0x07, 0x0B, 0x10, 0x11, 0x0F, 0x0E, 0x44)
            if obd.has(p)]
    sensors = obd.o2_sensors()
    wide = [i for i in range(8) if obd.has(0x24 + i)]
    writer, fh = None, None
    if csv_path:
        fh = open(csv_path, "w", newline="")
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(["heure", "boucle"] + [PIDS[p][0] for p in pids]
                        + sum([[f"O2 {l} V", f"O2 {l} STFT%"] for _, l, _ in sensors], [])
                        + sum([[f"WB{i} lambda", f"WB{i} V"] for i in wide], []))
    print("Ctrl+C pour arrêter.")
    try:
        while True:
            t0 = time.time()
            fs = obd.pid(0x03)
            row_vals = [obd.value(p) for p in pids]
            o2v = [obd.o2(p) for p, _, _ in sensors]
            wbv = [obd.wideband(i) for i in wide]
            out = ["\033[H\033[J" + datetime.now().strftime("%H:%M:%S") + "  -- données temps réel --\n"]
            if fs:
                out.append(f"  {'Boucle richesse':35s}: {FUEL_STATUS.get(fs[0], hex(fs[0]))}")
            for p, v in zip(pids, row_vals):
                out.append(f"  {PIDS[p][0]:35s}: {fmt(None if v is None else float(v), PIDS[p][1])}")
            for (p, l, _), (v, st) in zip(sensors, o2v):
                bar = "" if v is None else "#" * int(v / 0.025)
                out.append(f"  Sonde O2 {l:26s}: {fmt(v, 'V'):9s} STFT {fmt(st, '%'):9s} |{bar:<36}|")
            for i, (lam, vv) in zip(wide, wbv):
                out.append(f"  Sonde large bande {i + 1:<17}: λ={fmt(lam)}  {fmt(vv, 'V')}")
            print("\n".join(out), flush=True)
            if writer:
                writer.writerow([datetime.now().isoformat(timespec="milliseconds"), fs[0] if fs else ""]
                                + [("" if v is None else round(float(v), 3)) for v in row_vals]
                                + sum([["" if v is None else round(v, 3), "" if s is None else round(s, 1)]
                                       for v, s in o2v], [])
                                + sum([["" if a is None else round(a, 3), "" if b is None else round(b, 3)]
                                       for a, b in wbv], []))
                fh.flush()
            time.sleep(max(0.0, period - (time.time() - t0)))
    except KeyboardInterrupt:
        pass
    finally:
        if fh:
            fh.close()
            print(f"\nEnregistré dans {csv_path}")


# --------------------------------------------------------------------------
# Analyse sondes lambda / catalyseur / richesse
# --------------------------------------------------------------------------
def transitions(volts, lo=0.30, hi=0.60):
    """Nombre de basculements riche<->pauvre avec hystérésis."""
    state, n = None, 0
    for v in volts:
        s = "R" if v > hi else "P" if v < lo else None
        if s and state and s != state:
            n += 1
        if s:
            state = s
    return n


def attendre_chauffe(obd, temp_mini=80):
    """Si la température moteur est lisible et trop basse, affiche sa progression
    jusqu'à ce qu'elle atteigne temp_mini ou que l'utilisateur appuie sur Entrée."""
    if not obd.has(0x05):
        print("  Température moteur non lisible : vérifier vous-même que le moteur est chaud.")
        return
    ect = obd.value(0x05)
    if ect is None or ect >= temp_mini:
        if ect is not None:
            print(f"  Température moteur : {ect:.0f} °C (OK)")
        return
    print(f"\n  Moteur trop froid ({ect:.0f} °C, mini {temp_mini} °C) : la régulation lambda")
    print("  n'est pas représentative. Laisser tourner le moteur (ou rouler).")
    print("  Entrée = démarrer quand même la mesure à froid.\n")
    t0, hist = time.time(), [(0.0, ect)]
    while True:
        t = time.time() - t0
        e = obd.value(0x05)
        if e is not None:
            hist.append((t, e))
            hist = [h for h in hist if t - h[0] <= 120]   # pente sur 2 dernières minutes
            dt = hist[-1][0] - hist[0][0]
            pente = (hist[-1][1] - hist[0][1]) * 60 / dt if dt >= 20 else None
            if pente is None:
                eta = "calcul..."
            elif pente > 0.1:
                eta = f"~{(temp_mini - e) / pente:.0f} min"
            else:
                eta = "température stable (thermostat ouvert ?)"
            bar = "#" * max(0, min(30, int((e - 20) * 30 / (temp_mini - 20)))) if temp_mini > 20 else ""
            sys.stdout.write(f"\r  {int(t) // 60:02d}:{int(t) % 60:02d}  {e:5.0f} °C |{bar:<30}| {temp_mini} °C  "
                             f"pente {'n/d' if pente is None else f'{pente:+.1f} °C/min'}  "
                             f"reste {eta}\033[K")
            sys.stdout.flush()
            if e >= temp_mini:
                print(f"\a\n  Moteur chaud ({e:.0f} °C) en {int(t) // 60} min {int(t) % 60:02d} s.")
                return
        r, _, _ = select.select([sys.stdin], [], [], 2.0)
        if r:
            sys.stdin.readline()
            print(f"\n  Mesure lancée à froid ({hist[-1][1]:.0f} °C) à la demande de l'utilisateur.")
            return True


def cmd_lambda(obd, duree=60, csv_path=None, temp_mini=80):
    titre(f"ANALYSE SONDES LAMBDA / CATALYSEUR ({duree} s)")
    sensors = obd.o2_sensors()
    up = next((s for s in sensors if s[0] == 0x14), None)
    down = next((s for s in sensors if s[0] == 0x15), None)
    if not up:
        print("  Aucune sonde amont B1S1 (PID 14) disponible : moteur diesel ou")
        print("  calculateur sans sonde à bande étroite. Analyse impossible.")
        return
    print("  Conditions idéales : moteur CHAUD (ventilateur déjà déclenché une fois),")
    print("  au point mort, maintenir ~2500 tr/min stable pendant toute la mesure.")
    print("  Puis refaire une mesure au ralenti pour comparer.")
    if not attendre_chauffe(obd, temp_mini):
        input("  Appuyer sur Entrée pour démarrer la mesure...")

    S = {"t": [], "up": [], "up_st": [], "down": []}
    aux = {"rpm": [], "ect": [], "stft": [], "ltft": [], "fs": []}
    fh = open(csv_path, "w", newline="") if csv_path else None
    w = csv.writer(fh, delimiter=";") if fh else None
    if w:
        w.writerow(["t_s", "B1S1_V", "B1S1_STFT%", "B1S2_V"])
    t0, n = time.time(), 0
    try:
        while time.time() - t0 < duree:
            v, st = obd.o2(0x14)
            dv = obd.o2(0x15)[0] if down else None
            t = time.time() - t0
            if v is not None:
                S["t"].append(t); S["up"].append(v); S["up_st"].append(st)
                if dv is not None:
                    S["down"].append(dv)
                if w:
                    w.writerow([f"{t:.2f}", f"{v:.3f}", "" if st is None else f"{st:.1f}",
                                "" if dv is None else f"{dv:.3f}"])
            if n % 8 == 0:   # paramètres lents, moins souvent pour garder la cadence
                for k, p in (("rpm", 0x0C), ("ect", 0x05), ("stft", 0x06), ("ltft", 0x07)):
                    x = obd.value(p) if obd.has(p) else None
                    if x is not None:
                        aux[k].append(x)
                fs = obd.pid(0x03)
                if fs:
                    aux["fs"].append(fs[0])
            n += 1
            sys.stdout.write(f"\r  {t:5.1f}s  B1S1={fmt(v, 'V'):8s} B1S2={fmt(dv, 'V'):8s} "
                             f"({len(S['up'])} échantillons)")
            sys.stdout.flush()
    except KeyboardInterrupt:
        print("\n  Interrompu.")
    finally:
        if fh:
            fh.close()
    print()
    if len(S["up"]) < 10:
        print("  Trop peu d'échantillons.")
        return

    el = S["t"][-1] - S["t"][0] or 1
    rate = len(S["up"]) / el
    mean = lambda a: statistics.fmean(a) if a else None
    up_v = S["up"]
    up_tr = transitions(up_v)
    up_sd = statistics.pstdev(up_v)
    rpm, ect = mean(aux["rpm"]), mean(aux["ect"])
    stft, ltft = mean(aux["stft"]), mean(aux["ltft"])
    total = (stft or 0) + (ltft or 0)

    print(f"\n  Cadence d'échantillonnage : {rate:.1f} mesures/s par sonde")
    print(f"  Régime moyen : {fmt(rpm, 'tr/min')}   Temp. moteur : {fmt(ect, '°C')}")
    if aux["fs"]:
        cl = sum(1 for x in aux["fs"] if x == 0x02) * 100 / len(aux["fs"])
        print(f"  Temps en boucle fermée : {cl:.0f} %")
    print(f"\n  Sonde amont B1S1 : min {min(up_v):.3f} V  max {max(up_v):.3f} V  "
          f"moy {mean(up_v):.3f} V  écart-type {up_sd:.3f}")
    print(f"                     basculements : {up_tr}  ({up_tr / el:.2f} /s)")
    if S["down"]:
        dn = S["down"]
        dn_tr, dn_sd = transitions(dn), statistics.pstdev(dn)
        print(f"  Sonde aval  B1S2 : min {min(dn):.3f} V  max {max(dn):.3f} V  "
              f"moy {mean(dn):.3f} V  écart-type {dn_sd:.3f}")
        print(f"                     basculements : {dn_tr}  ({dn_tr / el:.2f} /s)")
    print(f"  Correction richesse : CT {fmt(stft, '%')}  LT {fmt(ltft, '%')}  "
          f"total {total:+.1f} %")

    # ---------------- diagnostic -----------------
    titre("INTERPRÉTATION")
    msgs = []
    if ect is not None and ect < temp_mini:
        msgs.append(f"[!] Moteur pas chaud ({ect:.0f} °C) : résultats non significatifs. "
                    "Si la température ne dépasse jamais ~85 °C en roulant : THERMOSTAT "
                    "bloqué ouvert (panne très fréquente sur Z16XE/Z18XE) -> mélange "
                    "enrichi, CO élevé au contrôle technique.")
    if aux["fs"] and all(x != 0x02 for x in aux["fs"]):
        msgs.append("[!] Le calculateur n'est jamais passé en boucle fermée : la sonde "
                    "amont n'est pas utilisée (moteur froid, sonde HS, chauffage sonde HS).")
    if 0x10 in aux["fs"]:
        msgs.append("[!] Le calculateur signale une boucle fermée avec défaut sonde O2.")

    amp = max(up_v) - min(up_v)
    if amp < 0.3:
        m = mean(up_v)
        if m < 0.3:
            msgs.append("[X] Sonde amont bloquée en PAUVRE (<0.3 V). Soit vraie pauvreté "
                        "(prise d'air, débitmètre, pression essence), soit sonde morte.")
        elif m > 0.6:
            msgs.append("[X] Sonde amont bloquée en RICHE (>0.6 V). Soit vrai excès de "
                        "carburant (injecteur qui fuit, régulateur pression, sonde temp. "
                        "moteur), soit sonde polluée (huile/liquide de refroidissement).")
        else:
            msgs.append("[X] Sonde amont plate autour de 0.45 V : sonde morte, chauffage "
                        "HS, ou fil coupé (tension de référence du calculateur).")
    else:
        if min(up_v) > 0.2 or max(up_v) < 0.7:
            msgs.append(f"[?] Amplitude amont limitée ({min(up_v):.2f}-{max(up_v):.2f} V, "
                        "attendu ~0.1-0.9 V) : sonde vieillissante/paresseuse possible.")
        if up_tr / el < 0.3 and rate >= 3:
            msgs.append("[?] Peu de basculements amont : sonde lente (à 2500 tr/min une "
                        "sonde saine bascule ~1 à 3 fois/s). NB : la cadence de lecture "
                        "en ISO 9141 est faible, ce critère est indicatif.")
        if not msgs or all(not x.startswith("[X]") for x in msgs):
            msgs.append("[OK] La sonde amont oscille riche/pauvre : régulation active.")

    if S["down"] and amp >= 0.3:
        ratio_sd = dn_sd / up_sd if up_sd else 0
        ratio_tr = dn_tr / up_tr if up_tr else 0
        print(f"  Rapport activité aval/amont : écart-type {ratio_sd:.2f}, basculements {ratio_tr:.2f}")
        if ratio_sd > 0.5 or ratio_tr > 0.5:
            msgs.append("[X] La sonde aval recopie la sonde amont : le CATALYSEUR ne stocke "
                        "plus l'oxygène -> catalyseur usé (cause classique de P0420 et de "
                        "pollution HC/CO trop élevée). Vérifier d'abord l'absence de fuite "
                        "d'échappement avant la sonde aval et de ratés d'allumage.")
        elif mean(dn) < 0.45 and dn_sd < 0.08:
            msgs.append("[?] Aval stable mais bas (<0.45 V) : prise d'air à l'échappement "
                        "près de la sonde aval, ou sonde aval fatiguée.")
        else:
            msgs.append("[OK] Sonde aval stable (~0.6-0.8 V attendu) : catalyseur efficace.")
    elif not S["down"]:
        msgs.append("[i] Pas de sonde aval lue : efficacité catalyseur non évaluable.")

    if ltft is not None or stft is not None:
        if total > 20:
            msgs.append(f"[X] Correction très positive ({total:+.0f} %) : mélange PAUVRE "
                        "compensé. Chercher : prise d'air (durites, joint collecteur, "
                        "vanne EGR qui reste ouverte, reniflard), débitmètre/MAP encrassé, "
                        "pompe/filtre à essence, injecteurs encrassés.")
        elif total > 10:
            msgs.append(f"[?] Correction positive ({total:+.0f} %) : tendance pauvre.")
        elif total < -20:
            msgs.append(f"[X] Correction très négative ({total:+.0f} %) : mélange RICHE "
                        "compensé. Chercher : injecteur qui fuit, pression essence trop "
                        "haute, sonde temp. moteur/thermostat, canister saturé, huile "
                        "diluée par l'essence.")
        elif total < -10:
            msgs.append(f"[?] Correction négative ({total:+.0f} %) : tendance riche.")
        else:
            msgs.append(f"[OK] Correction de richesse dans la norme ({total:+.0f} %, ±10 %).")
        if amp < 0.3 and mean(up_v) < 0.3 and total < 0:
            msgs.append("[X] Sonde amont 'pauvre' alors que le calculateur appauvrit : "
                        "incohérent -> sonde amont défectueuse.")

    for m in msgs:
        print("  " + m)


def cmd_rapport(obd, duree, temp_mini=80):
    cmd_info(obd)
    cmd_dtc(obd)
    cmd_mode05(obd)
    cmd_mode06(obd)
    cmd_lambda(obd, duree, temp_mini=temp_mini)
    titre("PISTES FRÉQUENTES ZAFIRA A (pollution)")
    for l in (
        "- Thermostat bloqué ouvert : moteur < 85 °C -> enrichissement permanent.",
        "- Vanne EGR encrassée (Z18XE/Z16XE, P0400/P1406) : ralenti instable, pauvreté.",
        "- Sondes lambda d'origine souvent > 150 000 km : remplacer l'amont en priorité.",
        "- Bobine/bougies : un raté d'allumage détruit le catalyseur et fait monter HC.",
        "- Fuite d'échappement (joint collecteur/flexible) : fausse les sondes.",
        "- Diesel Y20DTH/Y22DTR : pas de sonde lambda, la pollution = opacité des fumées",
        "  (EGR, injecteurs, débitmètre, filtre à air) ; l'OBD standard y est limité.",
    ):
        print("  " + l)


# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# Protocole Opel : KWP2000 (ISO 14230) en adressage physique, calculateurs d'avant 2001
# --------------------------------------------------------------------------
# Relevé sur Zafira A X18XE1 de 1999 (Siemens Simtec) : broche 7, init rapide,
# calculateur moteur à l'adresse 0x11 (ABS Bosch 5.3 à 0x28), R4 = 1 kOhm obligatoire.
# Services acceptés : 1A (identification), 18 (codes défaut), 21 01 (bloc de valeurs), 3E.

KWP_NRC = {
    0x10: "refus général", 0x11: "service non pris en charge",
    0x12: "sous-fonction non prise en charge", 0x21: "occupé, réessayer",
    0x22: "conditions non correctes", 0x31: "hors limites",
    0x33: "accès refusé (sécurité)", 0x78: "réponse en attente",
}

OPEL_IDENT = [
    (0x90, "VIN", "texte"),
    (0x91, "Référence GM du calculateur", "texte"),
    (0x92, "Fabricant / référence fournisseur", "texte"),
    (0x97, "Code moteur", "texte"),
    (0x9A, "Version (brut)", "hex"),
    (0x9B, "Logiciel", "texte"),
]


class OpelECU:
    """Dialogue KWP2000 avec un calculateur Opel en adressage physique.
    Le transport (KLine avec cible, ou SimulatedOpel) renvoie des lignes hexa."""

    def __init__(self, transport):
        self.t = transport

    def request(self, data, timeout=3.0):
        """Renvoie (données de la réponse positive, None) ou (None, message d'erreur)."""
        r = self.t.send(data, timeout)
        sid = int(data[:2], 16)
        for l in r:
            s = l.replace(" ", "")
            if not is_hex(s):
                continue
            f = bytes.fromhex(s)
            if f[0] == sid + 0x40:
                return f, None
            if f[0] == 0x7F and len(f) >= 3 and f[1] == sid:
                return None, f"refusé : {KWP_NRC.get(f[2], 'code')} (7F {f[1]:02X} {f[2]:02X})"
        return None, " | ".join(r) or "pas de réponse"

    def connecter(self):
        f, err = self.request("3E")
        if f is None:
            raise RuntimeError(f"Pas de réponse du calculateur ({err}). Contact mis ? "
                               "R4 à 1 kOhm ? Ligne K sur la broche 7 ?")
        dp = self.t.send("ATDP")
        print(f"  Protocole : {dp[0] if dp else '?'}")

    def ident(self):
        res = []
        for opt, nom, typ in OPEL_IDENT:
            f, err = self.request(f"1A{opt:02X}")
            if f is None:
                res.append((nom, f"n/d ({err})"))
                continue
            d = f[2:]
            v = (d.decode("ascii", "replace").strip() if typ == "texte" else d.hex(" ").upper())
            res.append((nom, v))
        if all(v.startswith("n/d") for _, v in res):
            # certains calculateurs (ABS Bosch 5.3) n'acceptent que l'identification globale
            f, err = self.request("1A80")
            if f is not None:
                txt = "".join(chr(c) if 32 <= c < 127 else "." for c in f[2:])
                res = [("Identification globale (1A 80)", txt.strip("."))]
        return res

    def dtcs(self):
        """18 00 FF 00 : codes défaut de tous les groupes, quel que soit leur état.
        Renvoie [(code, état)] ou None si refusé."""
        f, err = self.request("1800FF00")
        if f is None:
            raise RuntimeError(f"lecture des codes défaut : {err}")
        n, d = f[1], f[2:]
        codes = [(decode_dtc(d[i], d[i + 1]), d[i + 2]) for i in range(0, min(n * 3, len(d) - 2), 3)]
        return codes

    def bloc(self, lid=1):
        f, err = self.request(f"21{lid:02X}")
        if f is None:
            return None, err
        return f[2:], None


def etat_dtc(e):
    """Octet d'état KWP2000. Seul le bit 7 est interprété, et sous réserve :
    l'usage exact des autres bits chez Opel n'est pas confirmé."""
    s = f"état 0x{e:02X}"
    if e & 0x80:
        s += ", voyant demandé (?)"
    return s


class SimulatedOpel:
    """Réponses enregistrées sur un Zafira X18XE1 (VIN remplacé), pour tester sans voiture."""
    BLOC01 = bytes.fromhex(
        "020131280130e400007b8cbe40808080800a00000000800078af0000"
        "0ccd0ccd0334fa80000001000281a001020013008fafaf000032006f"
        "f601000000000000024929d8cd410000060002e72000000000000000"
        "00"
    )

    def __init__(self, verbose=False):
        self.verbose = verbose
        self.t0 = time.time()

    @staticmethod
    def _txt(sid, opt, s):
        return (bytes([sid + 0x40, opt]) + s.encode()).hex(" ").upper()

    def send(self, cmd, timeout=5.0):
        c = cmd.upper().replace(" ", "")
        if c.startswith("AT"):
            return {"ATDP": ["KWP2000 Opel (simulation, adresse 0x11)"]}.get(c, ["OK"])
        rep = {
            "3E": "7E",
            "1A90": self._txt(0x1A, 0x90, "W0L000000Y0000000"),
            "1A91": self._txt(0x1A, 0x91, "90582539   "),
            "1A92": self._txt(0x1A, 0x92, "SIE  0108102000"),
            "1A97": self._txt(0x1A, 0x97, "X18XE1"),
            "1A9A": "5A 9A 08 04",
            "1A9B": self._txt(0x1A, 0x9B, "710sD000"),
            "1800FF00": "58 02 01 31 28 01 30 E4",
        }
        if c in rep:
            r = [rep[c]]
        elif c == "2101":
            b = bytearray(self.BLOC01)
            x = time.time() - self.t0
            rpm = int(820 + 600 * max(0.0, math.sin(x * 0.8)))   # régime (octets 18-19)
            b[18], b[19] = rpm >> 8, rpm & 0xFF
            b[11] = min(190, 166 + int(x * 2))                   # température (octet 11)
            b[10] = int(128 + 100 * math.sin(x * 3)) & 0xFF      # autre octet qui varie
            r = [(bytes([0x61, 0x01]) + bytes(b)).hex(" ").upper()]
        elif c.startswith("21"):
            r = [f"7F 21 12"]
        else:
            r = [f"7F {c[:2]} 11"]
        if self.verbose:
            print(f"  >> {cmd:10s} << {r}", file=sys.stderr)
        time.sleep(0.05)
        return r

    def close(self):
        pass


# Bloc 21 01 du calculateur moteur (Siemens Simtec, Zafira X18XE1), décodage partiel
# d'après un enregistrement moteur tournant. (nom, octets utilisés, conversion, unité, sûr ?)
OPEL_BLOC01 = [
    ("Régime", (18, 19), lambda d: d[18] * 256 + d[19], "tr/min", True),
    ("Temp. moteur", (11,), lambda d: d[11] * 0.75 - 48, "°C", False),
]


def valeurs_bloc01(d):
    """Valeurs décodées du bloc 21 01 : liste de (nom, valeur, unité, sûr)."""
    res = []
    for nom, octets, conv, unite, sur in OPEL_BLOC01:
        if len(d) > max(octets):
            res.append((nom, conv(d), unite, sur))
    return res


def fmt_bloc01(d):
    return "  ".join(f"{v:5.0f} {u}{'' if sur else '(?)'}" for _, v, u, sur in valeurs_bloc01(d))


def cmd_opel_ident(ecu):
    titre("IDENTIFICATION DU CALCULATEUR (protocole Opel)")
    for nom, v in ecu.ident():
        print(f"  {nom:35s}: {v}")


def cmd_opel_dtc(ecu):
    titre("CODES DÉFAUT (protocole Opel, service 18)")
    codes = ecu.dtcs()
    print(f"  {len(codes)} code(s)")
    for code, e in codes:
        print(f"    {code}  {etat_dtc(e):28s} {dtc_desc(code)}")
    if codes:
        print("\n  L'octet d'état n'est que partiellement interprété : son codage Opel")
        print("  exact n'est pas confirmé. À comparer avec le voyant moteur.")


def cmd_opel_bloc(ecu, lid=1, duree=0, periode=0.0, csv_path=None):
    """Lit en boucle le bloc 21 <lid>. Affiche les octets qui changent par rapport
    à la première lecture, et à la fin les octets qui ont varié (min / max) :
    c'est ce qui permet de trouver régime, température, sondes..."""
    titre(f"BLOC DE VALEURS 21 {lid:02X} (protocole Opel)")
    d0, err = ecu.bloc(lid)
    if d0 is None:
        raise RuntimeError(f"bloc 21 {lid:02X} : {err}")
    connus = set()
    if lid == 1:
        for nom, octets, _, unite, sur in OPEL_BLOC01:
            connus.update(octets)
        print("  Valeurs décodées (« (?) » = conversion supposée, non vérifiée) :")
        for nom, v, u, sur in valeurs_bloc01(d0):
            print(f"    {nom:15s}: {v:.0f} {u}{'' if sur else '  (?)'}")
        print()
    print(f"  {len(d0)} octets. Première lecture (indice : valeur hexa) :")
    for i in range(0, len(d0), 16):
        print("   " + " ".join(f"{j:02d}:{d0[j]:02X}" for j in range(i, min(i + 16, len(d0)))))
    print("\n  Ensuite, seuls les octets différents de la première lecture sont affichés"
          + (", après les valeurs décodées." if connus else "."))
    print("  Faire varier le régime, attendre la chauffe... Ctrl-C pour arrêter.\n")
    mini, maxi = list(d0), list(d0)
    dec_min = [v for _, v, _, _ in valeurs_bloc01(d0)] if connus else []
    dec_max = list(dec_min)
    w = writer = None
    if csv_path:
        w = open(csv_path, "w", newline="")
        writer = csv.writer(w, delimiter=";")
        writer.writerow(["t_s"] + [f"{n} ({u})" for n, _, _, u, _ in OPEL_BLOC01 if connus]
                        + [f"b{i:02d}" for i in range(len(d0))])
    t0 = time.time()
    n = 0
    try:
        while not duree or time.time() - t0 < duree:
            t1 = time.time()
            d, err = ecu.bloc(lid)
            if d is None:
                print(f"  {t1 - t0:7.1f} s  {err}")
                continue
            n += 1
            for i, v in enumerate(d[:len(mini)]):
                mini[i], maxi[i] = min(mini[i], v), max(maxi[i], v)
            if connus:
                for k, (_, v, _, _) in enumerate(valeurs_bloc01(d)):
                    dec_min[k], dec_max[k] = min(dec_min[k], v), max(dec_max[k], v)
            diff = " ".join(f"{i:02d}:{v:02X}" for i, v in enumerate(d)
                            if i not in connus and (i >= len(d0) or v != d0[i]))
            val = (fmt_bloc01(d) + "  |  ") if connus else ""
            print(f"  {t1 - t0:7.1f} s  {val}{diff or '(identique)'}", flush=True)
            if writer:
                dec = [f"{v:.1f}" for _, v, _, _ in valeurs_bloc01(d)] if connus else []
                writer.writerow([f"{t1 - t0:.2f}"] + dec + list(d))
            reste = periode - (time.time() - t1)
            if reste > 0:
                time.sleep(reste)
    except KeyboardInterrupt:
        print()
    finally:
        if w:
            w.close()
    if connus and dec_min:
        titre("VALEURS DÉCODÉES : MINI / MAXI")
        for (nom, _, unite, sur), lo, hi in zip(valeurs_bloc01(d0), dec_min, dec_max):
            print(f"  {nom:15s}: {lo:.0f} à {hi:.0f} {unite}{'' if sur else '  (?)'}")
    titre(f"OCTETS QUI ONT VARIÉ ({n} lectures)")
    var = [i for i in range(len(mini)) if mini[i] != maxi[i]]
    if not var:
        print("  aucun")
    for i in var:
        print(f"  octet {i:02d} : {mini[i]:3d} à {maxi[i]:3d}  (0x{mini[i]:02X} à 0x{maxi[i]:02X})")
    if csv_path:
        print(f"\n  Enregistré dans {csv_path}")


# --------------------------------------------------------------------------
# Sonde : identification du protocole d'un calculateur non EOBD (Opel d'avant 2001)
# --------------------------------------------------------------------------
# On ne suppose rien du protocole : on balaie des adresses et des vitesses, et on
# affiche tout ce qui revient. Un octet 0x55 suivi de deux octets clés après une
# init 5 bauds donne l'adresse, la vitesse et la famille de protocole (KB).
# Des octets illisibles signalent que le calculateur répond, mais à une autre vitesse.

SONDE_ADRESSES = (0x11, 0x10, 0x12, 0x33, 0x15, 0x16)
SONDE_VITESSES = (10400, 9600, 8192, 4800)


def _hex(b, n=24):
    s = b[:n].hex(" ")
    return s + (" ..." if len(b) > n else "") if b else "-"


def sonde_kline(port, adresses, vitesses, dtr=None, rts=None, tout=False, balayage=False):
    if serial is None:
        sys.exit("pyserial absent : pip install pyserial")
    try:
        ser = serial.Serial(port, 10400, timeout=0)
    except (ValueError, serial.SerialException) as e:
        sys.exit(f"Impossible d'ouvrir {port} : {e}")
    if dtr is not None:
        ser.dtr = bool(dtr)
    if rts is not None:
        ser.rts = bool(rts)
    KLine._latence_ftdi(port)

    def lire(duree):
        buf, end = b"", time.monotonic() + duree
        while time.monotonic() < end:
            c = ser.read(256)
            if c:
                buf += c
            else:
                time.sleep(0.001)
        return buf

    def repos(d):
        ser.break_condition = False
        time.sleep(d)                 # le calculateur abandonne une init ratée

    def essai_5bauds(addr, baud, attente=2.5, fenetre=0.4):
        """Init 5 bauds vers addr, écoute à baud. Renvoie (verdict, rx, suite)."""
        repos(attente)
        ser.baudrate = baud
        bits = [0] + [(addr >> i) & 1 for i in range(8)] + [1]
        t = time.perf_counter()
        for i, b in enumerate(bits):
            if i == 9:
                ser.reset_input_buffer()          # on jette l'écho du bit-bang
            ser.break_condition = (b == 0)
            t += 0.2
            KLine._until(t)
        rx = lire(fenetre)                        # W1 <= 300 ms, puis 0x55 KB1 KB2
        verdict, suite = "rien", b""
        k = rx.find(b"\x55")
        if k >= 0 and len(rx) >= k + 3:
            kb = rx[k + 1:k + 3]
            ser.write(bytes([(~kb[1]) & 0xFF]))
            suite = lire(2.0)                     # ~adresse, puis ce que l'ECU envoie seul
            ok = bytes([(~addr) & 0xFF]) in suite[:3]
            verdict = (f"SYNCHRO 0x55, KB={kb.hex(' ')}, "
                       f"{'~adresse reçue' if ok else 'pas de ~adresse'}")
        elif rx:
            verdict = "octets illisibles (autre vitesse ?)"
        return verdict, rx, suite

    def afficher(addr, baud, verdict, rx, suite):
        ligne = f"  0x{addr:02X} {baud:5d} bd : {verdict:44} RX {_hex(rx)}"
        if suite:
            ligne += f"\n{'':22}suite {_hex(suite, 48)}"
        print(ligne, flush=True)

    resultats = []
    try:
        if balayage:
            # 1er passage : toutes les adresses à une seule vitesse, on ne cherche
            # qu'une réaction (n'importe quel octet, même illisible).
            titre(f"Balayage 5 bauds : {len(adresses)} adresses, écoute à {vitesses[0]} bd")
            duree = len(adresses) * 4.1 / 60
            print(f"  environ {duree:.0f} min. Contact mis ou moteur au ralenti.", flush=True)
            t0, reactifs = time.monotonic(), []
            for n, addr in enumerate(adresses, 1):
                verdict, rx, suite = essai_5bauds(addr, vitesses[0], attente=1.5, fenetre=0.6)
                if rx:
                    afficher(addr, vitesses[0], verdict, rx, suite)
                    resultats.append((addr, vitesses[0], verdict, rx, suite))
                    reactifs.append(addr)
                    if suite:
                        repos(5.5)                # laisser expirer une session ouverte
                if n % 16 == 0:
                    reste = (time.monotonic() - t0) / n * (len(adresses) - n) / 60
                    print(f"  ... 0x{addr:02X}, {len(reactifs)} réaction(s), "
                          f"reste ~{reste:.0f} min", flush=True)
            if not reactifs:
                print("  Aucune réaction en init 5 bauds.")
                return resultats
            adresses, vitesses = reactifs, vitesses[1:]
            if not vitesses:
                return resultats
            titre("Adresses qui ont réagi : essai des autres vitesses")
        else:
            titre("Sonde K-line : init 5 bauds (adresse x vitesse)")
            print("  ~6 s par essai. Contact mis, moteur arrêté.")
        for addr in adresses:
            for baud in vitesses:
                verdict, rx, suite = essai_5bauds(addr, baud)
                afficher(addr, baud, verdict, rx, suite)
                resultats.append((addr, baud, verdict, rx, suite))
                if suite:
                    repos(5.5)
                if verdict.startswith("SYNCHRO") and not tout:
                    break
            if (not tout and not balayage
                    and any(r[0] == addr and r[2].startswith("SYNCHRO") for r in resultats)):
                break
        if balayage:
            return resultats

        titre("Sonde K-line : init rapide KWP2000, adressage physique (10400 bd)")
        ser.baudrate = 10400
        for addr in adresses:
            repos(1.0)
            fmt = 0xC1 if addr == 0x33 else 0x81
            req = bytes([fmt, addr, 0xF1, 0x81])
            req += bytes([sum(req) & 0xFF])
            t = time.perf_counter()
            ser.break_condition = True
            KLine._until(t + 0.025)
            ser.break_condition = False
            KLine._until(t + 0.050)
            ser.reset_input_buffer()
            ser.write(req)
            rx = lire(0.5)
            if rx.startswith(req):
                rx = rx[len(req):]                    # écho de l'interface
            if b"\xC1" in rx:
                verdict = f"réponse StartCommunication (émetteur 0x{rx[2]:02X})" \
                    if len(rx) > 2 else "réponse StartCommunication"
                repos(5.5)                            # laisser expirer la session
            else:
                verdict = "octets reçus" if rx else "rien"
            print(f"  0x{addr:02X} : {verdict:44} RX {_hex(rx)}", flush=True)
            resultats.append((addr, 10400, "rapide " + verdict, rx, b""))
    finally:
        ser.break_condition = False
        ser.close()
    return resultats


def sonde_elm(elm, adresses):
    """Ce que l'ELM327 peut essayer : init 5 bauds vers une autre adresse (ATIIA)
    et init rapide en adressage physique (ATSH), à 10400 et 9600 bauds. L'init est
    déclenchée par une vraie requête (3E), pas par ATSI/ATFI que les clones ignorent."""
    def tx(c, t=5.0):
        return " | ".join(elm.send(c, t)) or "-"
    for c in ("ATZ", "ATE0", "ATH1", "ATL0", "ATS1"):
        tx(c)
    titre("Sonde ELM327")
    print(f"  Interface : {tx('ATI')}   tension : {tx('ATRV')}")
    if "?" not in tx("ATIIA"):          # sans argument, un vrai ELM327 répond « ? »
        print("  [!] ATIIA sans argument répond OK : clone qui accepte tout sans forcément\n"
              "      l'appliquer. Un échec ci-dessous ne prouve rien : utiliser -i kline.")
    for sp, nom, vitesses in (("4", "5 bauds", ("10", "96")), ("5", "rapide ", ("10",))):
        for ib in vitesses:
            for addr in adresses:
                a = f"{addr:02X}"
                for c in ("ATPC", f"ATSP{sp}", f"ATIB{ib}", f"ATIIA{a}",
                          f"ATSH{'C1' if addr == 0x33 else '81'}{a}F1"):
                    tx(c)
                r = tx("3E", 15)
                ok = "ERROR" not in r and "UNABLE" not in r
                kw = f"KW {tx('ATKW')}" if ok else ""
                bd = 10400 if ib == "10" else 9600
                print(f"  {nom} 0x{a} {bd:5d} bd : {r:30} {kw}", flush=True)
    tx("ATIB10")
    tx("ATPC")


def main():
    ap = argparse.ArgumentParser(description="Diagnostic OBD-II Zafira A (ELM327 série)")
    ap.add_argument("-p", "--port", default="/dev/ttyUSB0", help="port série (déf. /dev/ttyUSB0)")
    ap.add_argument("-b", "--baud", type=int, default=38400,
                    help="vitesse ELM327 (38400 ou 9600 selon modèle, 115200 pour certains)")
    ap.add_argument("-v", "--verbose", action="store_true", help="affiche les échanges bruts")
    ap.add_argument("--simulation", action="store_true", help="simulateur, sans voiture")
    ap.add_argument("-i", "--interface", choices=("elm327", "kline"), default="elm327",
                    help="elm327 (défaut) ou kline = interface passive type Perquin/KKL")
    ap.add_argument("--kline-protocole", choices=("auto", "iso9141", "kwp-lent", "kwp-rapide", "opel"),
                    default="auto", help="protocole K-line (défaut : auto). opel = KWP2000 en "
                    "adressage physique, calculateurs Opel d'avant 2001 (commandes ident, dtc, bloc)")
    ap.add_argument("--cible", default="11",
                    help="protocole opel : adresse du calculateur en hexa (11 = moteur, 28 = ABS)")
    ap.add_argument("--dtr", type=int, choices=(0, 1), help="forcer DTR (alimentation interface)")
    ap.add_argument("--rts", type=int, choices=(0, 1), help="forcer RTS (alimentation interface)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info", help="infos, PIDs supportés, état des moniteurs")
    sub.add_parser("dtc", help="lecture codes défaut + freeze frame")
    sub.add_parser("clear", help="effacement des codes défaut")
    sub.add_parser("o2test", help="résultats tests sondes O2 (mode 05) et moniteurs (mode 06)")
    p = sub.add_parser("live", help="données temps réel")
    p.add_argument("--csv", help="fichier CSV d'enregistrement")
    p.add_argument("--periode", type=float, default=0.0, help="période mini entre lectures (s)")
    p = sub.add_parser("lambda", help="analyse sondes lambda / catalyseur / richesse")
    p.add_argument("--duree", type=int, default=60)
    p.add_argument("--csv", help="fichier CSV des tensions sondes")
    p.add_argument("--temp-mini", type=int, default=80, help="temp. moteur mini pour la mesure (°C)")
    sub.add_parser("ident", help="protocole opel : identification du calculateur")
    p = sub.add_parser("bloc", help="protocole opel : lecture en boucle d'un bloc de valeurs (21 xx)")
    p.add_argument("--id", default="01", help="identifiant local du bloc, en hexa (déf. 01)")
    p.add_argument("--duree", type=int, default=0, help="durée en s (déf. 0 = jusqu'à Ctrl-C)")
    p.add_argument("--periode", type=float, default=0.0, help="période mini entre lectures (s)")
    p.add_argument("--csv", help="fichier CSV des octets du bloc")
    p = sub.add_parser("rapport", help="diagnostic complet")
    p.add_argument("--duree", type=int, default=60)
    p.add_argument("--temp-mini", type=int, default=80, help="temp. moteur mini pour la mesure (°C)")
    p = sub.add_parser("sonde", help="identifie le protocole d'un calculateur non EOBD "
                                     "(Opel d'avant 2001) : balaie adresses et vitesses")
    p.add_argument("--adresses", default=",".join(f"{x:02X}" for x in SONDE_ADRESSES),
                   help="adresses à essayer, en hexa (déf. %(default)s)")
    p.add_argument("--vitesses", default=",".join(map(str, SONDE_VITESSES)),
                   help="vitesses K-line à essayer (déf. %(default)s)")
    p.add_argument("--tout", action="store_true",
                   help="continuer après une première synchro réussie")
    p.add_argument("--balayage", action="store_true",
                   help="K-line : init 5 bauds sur les 256 adresses (~18 min), écoute à la "
                        "1re vitesse de --vitesses, puis les autres vitesses sur les adresses "
                        "qui ont réagi")
    a = ap.parse_args()

    if a.cmd == "sonde":
        adresses = [int(x, 16) for x in a.adresses.split(",")]
        if a.interface == "kline":
            vitesses = [int(x) for x in a.vitesses.split(",")]
            if a.balayage and a.adresses == ",".join(f"{x:02X}" for x in SONDE_ADRESSES):
                adresses = [x for x in range(0x100) if x != 0xF1]   # F1 = le testeur
            sonde_kline(a.port, adresses, vitesses, a.dtr, a.rts, a.tout, a.balayage)
        elif a.simulation:
            sys.exit("sonde : pas de simulateur, il faut le véhicule")
        elif a.balayage:
            sys.exit("sonde --balayage : seulement avec -i kline")
        else:
            elm = ELM327(a.port, a.baud, a.verbose)
            try:
                sonde_elm(elm, adresses)
            finally:
                elm.close()
        return

    if a.kline_protocole == "opel" or a.cmd in ("ident", "bloc"):
        if a.kline_protocole != "opel":
            sys.exit(f"{a.cmd} : seulement avec  -i kline --kline-protocole opel")
        if a.cmd not in ("ident", "dtc", "bloc", "info"):
            sys.exit(f"{a.cmd} : pas disponible en protocole opel (ident, dtc, bloc, info)")
        if a.simulation:
            tr = SimulatedOpel(a.verbose)
        elif a.interface != "kline":
            sys.exit("protocole opel : seulement avec -i kline (l'ELM327 ne convient pas)")
        else:
            tr = KLine(a.port, "opel", a.dtr, a.rts, a.verbose, cible=int(a.cible, 16))
        ecu = OpelECU(tr)
        try:
            ecu.connecter()
            if a.cmd in ("ident", "info"):
                cmd_opel_ident(ecu)
            if a.cmd in ("dtc", "info"):
                cmd_opel_dtc(ecu)
            if a.cmd == "bloc":
                cmd_opel_bloc(ecu, int(a.id, 16), a.duree, a.periode, a.csv)
        except RuntimeError as e:
            print(f"ERREUR : {e}", file=sys.stderr)
            sys.exit(1)
        finally:
            tr.close()
        return

    if a.simulation:
        tr = SimulatedELM(a.verbose)
    elif a.interface == "kline":
        tr = KLine(a.port, a.kline_protocole, a.dtr, a.rts, a.verbose)
    else:
        tr = ELM327(a.port, a.baud, a.verbose)
    obd = OBD(tr)
    try:
        obd.connect()
        if a.cmd == "info":
            cmd_info(obd)
        elif a.cmd == "dtc":
            cmd_dtc(obd)
        elif a.cmd == "clear":
            cmd_clear(obd)
        elif a.cmd == "o2test":
            cmd_mode05(obd)
            cmd_mode06(obd)
        elif a.cmd == "live":
            cmd_live(obd, a.csv, a.periode)
        elif a.cmd == "lambda":
            cmd_lambda(obd, a.duree, a.csv, a.temp_mini)
        elif a.cmd == "rapport":
            cmd_rapport(obd, a.duree, a.temp_mini)
    except RuntimeError as e:
        print(f"ERREUR : {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        tr.close()


if __name__ == "__main__":
    main()
