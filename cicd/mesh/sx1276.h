// --------------------------------------------------------------------------- #
/// \file sx1276.h
/// \author Sebastien Beaugrand
/// \brief Pilote minimal SX1276 (RFM95W, Dragino) en réception LoRa
// --------------------------------------------------------------------------- #
#ifndef SX1276_H
#define SX1276_H
#include <stdint.h>

/// Valeur des registres de fréquence (Fxosc = 32 MHz), calculée à la
/// compilation pour une constante
#define SX_FRF(hz) ((uint32_t) (((uint64_t) (hz) << 19) / 32000000))

// RegModemConfig1 : bande passante et taux de codage
#define SX_BW_62_5KHZ 6
#define SX_BW_125KHZ  7
#define SX_BW_250KHZ  8
#define SX_BW_500KHZ  9
#define SX_CR_4_5 1
#define SX_CR_4_6 2
#define SX_CR_4_7 3
#define SX_CR_4_8 4

struct SxConfig {
    uint32_t frf;
    uint8_t bw;
    uint8_t sf;
    uint8_t cr;
    uint8_t sync;
    uint16_t preamble;
};

/// \return false si le module ne répond pas
bool sxInit();
/// Configure le modem puis passe en réception continue
void sxConfigure(const SxConfig& c);
/// \return taille du paquet reçu dans buf (256 octets), 0 si aucun,
///         -1 si erreur CRC
int16_t sxReceive(uint8_t* buf);
/// Puissance du dernier paquet en dBm
int16_t sxRssi();
/// SNR du dernier paquet en quarts de dB
int8_t sxSnr4();
uint16_t sxCrcErrors();
/// Réception en cours (préambule détecté, en-tête valide...)
bool sxBusy();

#endif
