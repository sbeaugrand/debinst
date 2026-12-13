// --------------------------------------------------------------------------- #
/// \file mesh.cpp
/// \author Sebastien Beaugrand
/// \brief Réception (sans émission) des réseaux Meshtastic et MeshCore
///        avec un module SX1276, code commun aux deux montages (voir hal.h) :
///        Arduino Uno + Dragino LoRa Shield, Seeed XIAO RP2350 + RFM95W
/// \note  Commandes série (115200 sur Uno, USB CDC sur XIAO) :
///          t : Meshtastic seul
///          c : MeshCore seul
///          a : alternance Meshtastic / MeshCore
///          s : statistiques
///          h : aide
///        Seuls les canaux publics par défaut sont déchiffrés
///        (Meshtastic LongFast, MeshCore Public).
// --------------------------------------------------------------------------- #
#include <string.h>
#include "hal.h"
#include "sx1276.h"
#include "aes.h"

#define PREAMBLE_LEN 16
#define SLOT_MS 30000UL  // durée d'écoute de chaque réseau en alternance
#define RETRY_MS 5000UL  // nouvel essai d'initialisation de la radio

// Europe 868 MHz
static const SxConfig netConfig[2] = {
    // Meshtastic EU_868 LongFast : 869.525 MHz BW 250 kHz SF11 CR 4/5
    { SX_FRF(869525000), SX_BW_250KHZ, 11, SX_CR_4_5, 0x2b, PREAMBLE_LEN },
    // MeshCore EU/UK (Narrow) : 869.618 MHz BW 62.5 kHz SF8 CR 4/8
    { SX_FRF(869618000), SX_BW_62_5KHZ, 8, SX_CR_4_8, 0x12, PREAMBLE_LEN }
};

enum Net { MESHTASTIC, MESHCORE };

// Clé par défaut du canal Meshtastic LongFast (AQ==)
static const uint8_t mtKey[16] = {
    0xd4, 0xf1, 0xbb, 0x3a, 0x20, 0x29, 0x07, 0x59,
    0xf0, 0xbc, 0xff, 0xab, 0xcf, 0x4e, 0x69, 0x01
};
#define MT_CHANNEL_HASH 0x08  // xor("LongFast") ^ xor(clé)

// Clé du canal MeshCore Public
static const uint8_t mcKey[16] = {
    0x8b, 0x33, 0x87, 0xe9, 0xc5, 0xcd, 0xea, 0x6a,
    0xc9, 0xe5, 0xed, 0xba, 0xa1, 0x15, 0xcd, 0x72
};
#define MC_CHANNEL_HASH 0x11  // sha256(clé)[0]

static uint8_t buf[256];
static Net net;
static bool alternate = true;
static bool radioOk;
static uint32_t slotStart;
static uint16_t count[2];

// --------------------------------------------------------------------------- #
// Affichage
// --------------------------------------------------------------------------- #
/// Chaîne en flash (PSTR) sur AVR, en mémoire sur RP2350
static void
outStr(const char* s)
{
    char c;
    while ((c = pgm_read_byte(s++)) != 0) {
        halPutc(c);
    }
}
#define OUT(s) outStr(PSTR(s))

static void
outNl()
{
    halPutc('\r');
    halPutc('\n');
}

static void
outU32(uint32_t v)
{
    char d[10];
    uint8_t n = 0;
    do {
        d[n++] = '0' + v % 10;
        v /= 10;
    } while (v != 0);
    while (n > 0) {
        halPutc(d[--n]);
    }
}

static void
outI32(int32_t v)
{
    if (v < 0) {
        halPutc('-');
        outU32(0 - (uint32_t) v);
    } else {
        outU32(v);
    }
}

static void
printHex(uint8_t v)
{
    static const char digits[] = "0123456789ABCDEF";
    halPutc(digits[v >> 4]);
    halPutc(digits[v & 15]);
}

static void
printHex32(uint32_t v)
{
    for (int8_t s = 24; s >= 0; s -= 8) {
        printHex(v >> s);
    }
}

static void
printText(const uint8_t* p, uint8_t len)
{
    for (uint8_t i = 0; i < len && p[i] != 0; ++i) {
        halPutc((p[i] < 0x20) ? '.' : p[i]);
    }
}

/// Coordonnée en 1e-7 (Meshtastic) ou 1e-6 (MeshCore) degrés
static void
printCoord(int32_t v, uint8_t decimals)
{
    if (v < 0) {
        halPutc('-');
        v = -v;
    }
    uint32_t div = 1;
    for (uint8_t i = 0; i < decimals; ++i) {
        div *= 10;
    }
    outU32((uint32_t) v / div);
    halPutc('.');
    uint32_t frac = (uint32_t) v % div;
    for (uint32_t d = div / 10; d > 1 && frac < d; d /= 10) {
        halPutc('0');
    }
    outU32(frac);
}

static uint32_t
le32(const uint8_t* p)
{
    return (uint32_t) p[0] | ((uint32_t) p[1] << 8) |
        ((uint32_t) p[2] << 16) | ((uint32_t) p[3] << 24);
}

// --------------------------------------------------------------------------- #
// Protobuf minimal
// --------------------------------------------------------------------------- #
struct PbField {
    uint8_t num;
    uint8_t type;
    uint32_t value;      // varint, fixed32
    const uint8_t* ptr;  // len-delimited
};

static bool
pbVarint(const uint8_t*& p, const uint8_t* end, uint32_t& v)
{
    v = 0;
    for (uint8_t s = 0; p < end && s < 64; s += 7) {
        uint8_t b = *p++;
        if (s < 32) {
            v |= (uint32_t) (b & 0x7f) << s;
        }
        if ((b & 0x80) == 0) {
            return true;
        }
    }
    return false;
}

/// \return false en fin de message ou si le message est invalide
static bool
pbNext(const uint8_t*& p, const uint8_t* end, PbField& f, bool& error)
{
    uint32_t tag;
    if (p >= end) {
        return false;
    }
    if (! pbVarint(p, end, tag) || (tag >> 3) == 0) {
        error = true;
        return false;
    }
    f.num = (tag >> 3 > 255) ? 255 : tag >> 3;
    f.type = tag & 7;
    f.ptr = p;
    switch (f.type) {
    case 0:
        if (! pbVarint(p, end, f.value)) {
            error = true;
            return false;
        }
        return true;
    case 1:
        p += 8;
        break;
    case 2:
        if (! pbVarint(p, end, f.value)) {
            error = true;
            return false;
        }
        f.ptr = p;
        p += f.value;
        break;
    case 5:
        f.value = (p + 4 <= end) ? le32(p) : 0;
        p += 4;
        break;
    default:
        error = true;
        return false;
    }
    if (p > end) {
        error = true;
        return false;
    }
    return true;
}

// --------------------------------------------------------------------------- #
// Meshtastic
// --------------------------------------------------------------------------- #
static void
mtPrintPort(uint32_t port)
{
    switch (port) {
    case 1: OUT("TEXT"); break;
    case 3: OUT("POSITION"); break;
    case 4: OUT("NODEINFO"); break;
    case 5: OUT("ROUTING"); break;
    case 6: OUT("ADMIN"); break;
    case 8: OUT("WAYPOINT"); break;
    case 67: OUT("TELEMETRY"); break;
    case 70: OUT("TRACEROUTE"); break;
    case 71: OUT("NEIGHBORINFO"); break;
    case 73: OUT("MAP_REPORT"); break;
    default: OUT("port "); outU32(port); break;
    }
}

static void
mtDecodeData(const uint8_t* p, uint8_t len)
{
    const uint8_t* end = p + len;
    PbField f;
    bool error = false;
    uint32_t port = 0;
    const uint8_t* payload = 0;
    uint8_t plen = 0;

    while (pbNext(p, end, f, error)) {
        if (f.num == 1 && f.type == 0) {
            port = f.value;
        } else if (f.num == 2 && f.type == 2) {
            payload = f.ptr;
            plen = f.value;
        }
    }
    if (error || port == 0) {
        OUT(" (déchiffrement invalide)"); outNl();
        return;
    }
    halPutc(' ');
    mtPrintPort(port);
    if (payload == 0) {
        outNl();
        return;
    }
    end = payload + plen;
    p = payload;
    switch (port) {
    case 1:  // TEXT_MESSAGE_APP
        OUT(" : ");
        printText(payload, plen);
        break;
    case 3: {  // POSITION_APP
        int32_t lat = 0, lon = 0;
        bool has = false;
        while (pbNext(p, end, f, error)) {
            if (f.num == 1 && f.type == 5) {
                lat = f.value;
                has = true;
            } else if (f.num == 2 && f.type == 5) {
                lon = f.value;
            }
        }
        if (has) {
            halPutc(' ');
            printCoord(lat, 7);
            halPutc(',');
            printCoord(lon, 7);
        }
        break;
    }
    case 4:  // NODEINFO_APP : User
        while (pbNext(p, end, f, error)) {
            if (f.type == 2 && f.num >= 1 && f.num <= 3) {
                halPutc(' ');
                if (f.num == 3) {
                    halPutc('[');
                }
                printText(f.ptr, f.value);
                if (f.num == 3) {
                    halPutc(']');
                }
            }
        }
        break;
    default:
        break;
    }
    outNl();
}

static void
mtDecode(uint8_t* p, uint8_t len)
{
    if (len < 16) {
        OUT("trop court"); outNl();
        return;
    }
    uint32_t to = le32(p);
    uint32_t from = le32(p + 4);
    uint8_t flags = p[12];
    uint8_t channel = p[13];

    halPutc('!');
    printHex32(from);
    OUT(" -> ");
    if (to == 0xffffffff) {
        OUT("tous");
    } else {
        halPutc('!');
        printHex32(to);
    }
    OUT(" hop ");
    outU32(flags & 7);
    halPutc('/');
    outU32(flags >> 5);
    if (channel != MT_CHANNEL_HASH) {
        OUT(" canal 0x");
        printHex(channel);
        outStr(channel == 0 ? PSTR(" (PKI)") : PSTR(" (inconnu)"));
        outNl();
        return;
    }
    // nonce = id (64 bits LE) | from (32 bits LE) | 0
    uint8_t nonce[16] = { 0 };
    memcpy(nonce, p + 8, 4);
    memcpy(nonce + 8, p + 4, 4);
    aesCtr(p + 16, len - 16, mtKey, nonce);
    mtDecodeData(p + 16, len - 16);
}

// --------------------------------------------------------------------------- #
// MeshCore
// --------------------------------------------------------------------------- #
static void
mcPrintType(uint8_t type)
{
    switch (type) {
    case 0x00: OUT("REQ"); break;
    case 0x01: OUT("RESPONSE"); break;
    case 0x02: OUT("TXT_MSG"); break;
    case 0x03: OUT("ACK"); break;
    case 0x04: OUT("ADVERT"); break;
    case 0x05: OUT("GRP_TXT"); break;
    case 0x06: OUT("GRP_DATA"); break;
    case 0x07: OUT("ANON_REQ"); break;
    case 0x08: OUT("PATH"); break;
    case 0x09: OUT("TRACE"); break;
    case 0x0a: OUT("MULTIPART"); break;
    default: OUT("type "); outU32(type); break;
    }
}

static void
mcAdvert(const uint8_t* p, uint8_t len)
{
    // clé publique (32), horodatage (4), signature (64), données
    if (len < 101) {
        return;
    }
    OUT(" id ");
    printHex(p[0]);
    printHex(p[1]);
    uint8_t flags = p[100];
    const uint8_t* end = p + len;
    p += 101;
    switch (flags & 0x0f) {
    case 1: OUT(" chat"); break;
    case 2: OUT(" répéteur"); break;
    case 3: OUT(" salon"); break;
    case 4: OUT(" capteur"); break;
    default: break;
    }
    bool hasLoc = (flags & 0x10) && p + 8 <= end;
    int32_t lat = hasLoc ? (int32_t) le32(p) : 0;
    int32_t lon = hasLoc ? (int32_t) le32(p + 4) : 0;
    if (flags & 0x10) {
        p += 8;
    }
    if (flags & 0x20) {
        p += 2;
    }
    if (flags & 0x40) {
        p += 2;
    }
    if ((flags & 0x80) && p < end) {
        halPutc(' ');
        printText(p, end - p);
    }
    if (hasLoc && (lat != 0 || lon != 0)) {
        halPutc(' ');
        printCoord(lat, 6);
        halPutc(',');
        printCoord(lon, 6);
    }
}

static void
mcGroupText(uint8_t* p, uint8_t len)
{
    // hash du canal (1), MAC (2), texte chiffré
    if (len < 3 + 16) {
        return;
    }
    OUT(" canal 0x");
    printHex(p[0]);
    if (p[0] != MC_CHANNEL_HASH) {
        OUT(" (inconnu)");
        return;
    }
    uint8_t clen = (len - 3) & ~15;
    p += 3;
    aesEcbDecrypt(p, clen, mcKey);
    // horodatage (4), type (1), "nom: message"
    if ((p[4] >> 2) != 0) {
        OUT(" (type inconnu)");
        return;
    }
    OUT(" : ");
    printText(p + 5, clen - 5);
}

static void
mcDecode(uint8_t* p, uint8_t len)
{
    uint8_t* end = p + len;
    uint8_t header = *p++;
    uint8_t route = header & 3;
    uint8_t type = (header >> 2) & 0x0f;

    if (route == 0 || route == 3) {  // codes de transport
        p += 4;
    }
    if (p >= end) {
        OUT("trop court"); outNl();
        return;
    }
    uint8_t pathLen = *p++;
    uint8_t hops = pathLen & 0x3f;
    p += hops * ((pathLen >> 6) + 1);
    if (p > end) {
        OUT("trop court"); outNl();
        return;
    }
    mcPrintType(type);
    outStr((route == 1 || route == 0) ? PSTR(" flood") : PSTR(" direct"));
    OUT(" hops ");
    outU32(hops);
    if ((header >> 6) != 0) {
        OUT(" v");
        outU32((header >> 6) + 1);
    } else if (type == 0x04) {
        mcAdvert(p, end - p);
    } else if (type == 0x05) {
        mcGroupText(p, end - p);
    }
    outNl();
}

// --------------------------------------------------------------------------- #
// Radio
// --------------------------------------------------------------------------- #
static void
setNet(Net n)
{
    net = n;
    sxConfigure(netConfig[net]);
    slotStart = halMillis();
}

static void
printNet()
{
    outStr(net == MESHTASTIC ? PSTR("Meshtastic") : PSTR("MeshCore"));
}

static void
help()
{
    OUT("t: Meshtastic  c: MeshCore  a: alternance  s: stats"); outNl();
}

static void
stats()
{
    OUT("écoute ");
    printNet();
    outStr(alternate ? PSTR(" (alternance)") : PSTR(""));
    OUT(", Meshtastic ");
    outU32(count[MESHTASTIC]);
    OUT(", MeshCore ");
    outU32(count[MESHCORE]);
    OUT(", CRC err ");
    outU32(sxCrcErrors());
    outNl();
}

static void
command(char c)
{
    switch (c) {
    case 't': alternate = false; setNet(MESHTASTIC); break;
    case 'c': alternate = false; setNet(MESHCORE); break;
    case 'a': alternate = true; break;
    case 's': break;
    default: help(); return;
    }
    stats();
}

static void
radioInit()
{
    radioOk = sxInit();
    if (radioOk) {
        setNet(MESHTASTIC);
        help();
        stats();
    } else {
        OUT("erreur init SX1276"); outNl();
        slotStart = halMillis();
    }
}

void
setup()
{
    halInit();
    OUT("mesh (" MONTAGE_NAME ")"); outNl();
    radioInit();
}

void
loop()
{
    if (! radioOk) {
        if (halMillis() - slotStart >= RETRY_MS) {
            radioInit();
        }
        return;
    }
    int16_t len = sxReceive(buf);
    if (len > 0) {
        ++count[net];
        outU32(halMillis() / 1000);
        OUT("s ");
        printNet();
        OUT(" rssi ");
        outI32(sxRssi());
        OUT(" snr ");
        outI32(sxSnr4() / 4);
        OUT(" len ");
        outU32(len);
        OUT(" : ");
        if (net == MESHTASTIC) {
            mtDecode(buf, len);
        } else {
            mcDecode(buf, len);
        }
    }
    int c = halGetc();
    if (c >= 0) {
        command(c);
    }
    if (alternate && halMillis() - slotStart >= SLOT_MS && ! sxBusy()) {
        setNet(net == MESHTASTIC ? MESHCORE : MESHTASTIC);
    }
}
