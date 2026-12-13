// --------------------------------------------------------------------------- #
/// \file hal.h
/// \author Sebastien Beaugrand
/// \brief Couche matérielle : choix du montage par compilation conditionnelle
///        MONTAGE_UNO_DRAGINO : Arduino Uno + Dragino LoRa Shield (Makefile)
///        MONTAGE_XIAO_RFM95W : Seeed XIAO RP2350 + RFM95W (CMakeLists.txt)
// --------------------------------------------------------------------------- #
#ifndef HAL_H
#define HAL_H
#include <stdint.h>

#if defined(MONTAGE_UNO_DRAGINO)
# define MONTAGE_NAME "Arduino Uno + Dragino LoRa Shield"
# include <avr/pgmspace.h>
#elif defined(MONTAGE_XIAO_RFM95W)
# define MONTAGE_NAME "XIAO RP2350 + RFM95W"
# define PSTR(s) (s)
# define pgm_read_byte(p) (*(const uint8_t*) (p))
#else
# error "définir MONTAGE_UNO_DRAGINO ou MONTAGE_XIAO_RFM95W"
#endif

void halInit();
uint32_t halMillis();
void halPutc(char c);
/// \return -1 si aucun caractère reçu
int halGetc();
/// Impulsion sur RESET du module radio puis attente de son démarrage
void halRadioReset();
void halSpiSelect(bool on);
uint8_t halSpiTransfer(uint8_t v);

// Application (mesh.cpp), liaison C comme dans Arduino.h
extern "C" {
void setup(void);
void loop(void);
}

#endif
