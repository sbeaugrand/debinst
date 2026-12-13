// --------------------------------------------------------------------------- #
/// \file aes.h
/// \author Sebastien Beaugrand
/// \brief AES-128 compact (tables en PROGMEM) pour Meshtastic et MeshCore
// --------------------------------------------------------------------------- #
#ifndef AES_H
#define AES_H
#include <stdint.h>

#define AES_KEYEXP_LEN 176

void aesExpandKey(uint8_t* rk, const uint8_t* key);
void aesEncryptBlock(uint8_t* block, const uint8_t* rk);
void aesDecryptBlock(uint8_t* block, const uint8_t* rk);
/// AES-128-CTR, compteur big-endian sur les 4 derniers octets (Meshtastic)
void aesCtr(uint8_t* data, uint8_t len, const uint8_t* key,
            const uint8_t* nonce);
/// AES-128-ECB déchiffrement, len multiple de 16 (MeshCore)
void aesEcbDecrypt(uint8_t* data, uint8_t len, const uint8_t* key);

#endif
