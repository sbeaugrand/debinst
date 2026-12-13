// --------------------------------------------------------------------------- #
/// \file sx1276.cpp
/// \author Sebastien Beaugrand
/// \brief Pilote minimal SX1276 (RFM95W, Dragino) en réception LoRa
/// \note  Registres : datasheet HopeRF RFM95W/96W/98W, chapitre 6.4.
///        Les interruptions (DIO0) ne sont pas utilisées : RegIrqFlags est
///        interrogé par SPI.
// --------------------------------------------------------------------------- #
#include "sx1276.h"
#include "hal.h"

#define REG_FIFO           0x00
#define REG_OP_MODE        0x01
#define REG_FRF_MSB        0x06
#define REG_LNA            0x0c
#define REG_FIFO_ADDR_PTR  0x0d
#define REG_FIFO_RX_BASE   0x0f
#define REG_FIFO_RX_CURR   0x10
#define REG_IRQ_FLAGS      0x12
#define REG_RX_NB_BYTES    0x13
#define REG_MODEM_STAT     0x18
#define REG_PKT_SNR        0x19
#define REG_PKT_RSSI       0x1a
#define REG_MODEM_CONFIG1  0x1d
#define REG_MODEM_CONFIG2  0x1e
#define REG_PREAMBLE_MSB   0x20
#define REG_PREAMBLE_LSB   0x21
#define REG_MODEM_CONFIG3  0x26
#define REG_SYNC_WORD      0x39
#define REG_VERSION        0x42

#define MODE_LORA          0x80  // LowFrequencyModeOn = 0 : port HF (868)
#define MODE_SLEEP         0x00
#define MODE_STDBY         0x01
#define MODE_RX_CONTINUOUS 0x05

#define IRQ_RX_DONE        0x40
#define IRQ_CRC_ERROR      0x20

#define LNA_G1_BOOST_HF    0x23
#define CONFIG2_CRC_ON     0x04
#define CONFIG3_LDRO       0x08
#define CONFIG3_AGC_AUTO   0x04

#define RSSI_OFFSET_HF     (-157)

static int16_t rssi;
static int8_t snr4;
static uint16_t crcErrors;

static uint8_t
readReg(uint8_t reg)
{
    halSpiSelect(true);
    halSpiTransfer(reg & 0x7f);
    uint8_t v = halSpiTransfer(0);
    halSpiSelect(false);
    return v;
}

static void
writeReg(uint8_t reg, uint8_t v)
{
    halSpiSelect(true);
    halSpiTransfer(reg | 0x80);
    halSpiTransfer(v);
    halSpiSelect(false);
}

bool
sxInit()
{
    halRadioReset();
    if (readReg(REG_VERSION) != 0x12) {
        return false;
    }
    // LongRangeMode ne se modifie qu'en sommeil
    writeReg(REG_OP_MODE, MODE_SLEEP);
    writeReg(REG_OP_MODE, MODE_LORA | MODE_SLEEP);
    writeReg(REG_OP_MODE, MODE_LORA | MODE_STDBY);
    return readReg(REG_OP_MODE) == (MODE_LORA | MODE_STDBY);
}

void
sxConfigure(const SxConfig& c)
{
    writeReg(REG_OP_MODE, MODE_LORA | MODE_STDBY);
    writeReg(REG_FRF_MSB, c.frf >> 16);
    writeReg(REG_FRF_MSB + 1, c.frf >> 8);
    writeReg(REG_FRF_MSB + 2, c.frf);
    writeReg(REG_MODEM_CONFIG1, (c.bw << 4) | (c.cr << 1));  // en-tête explicite
    writeReg(REG_MODEM_CONFIG2, (c.sf << 4) | CONFIG2_CRC_ON);
    // LowDataRateOptimize obligatoire si un symbole dure plus de 16 ms
    uint8_t cfg3 = CONFIG3_AGC_AUTO;
    if (c.bw >= SX_BW_62_5KHZ &&
        (1000UL << c.sf) / (62500UL << (c.bw - SX_BW_62_5KHZ)) > 16) {
        cfg3 |= CONFIG3_LDRO;
    }
    writeReg(REG_MODEM_CONFIG3, cfg3);
    writeReg(REG_SYNC_WORD, c.sync);
    writeReg(REG_PREAMBLE_MSB, c.preamble >> 8);
    writeReg(REG_PREAMBLE_LSB, c.preamble);
    writeReg(REG_LNA, LNA_G1_BOOST_HF);
    writeReg(REG_FIFO_RX_BASE, 0);
    writeReg(REG_IRQ_FLAGS, 0xff);
    writeReg(REG_OP_MODE, MODE_LORA | MODE_RX_CONTINUOUS);
}

int16_t
sxReceive(uint8_t* buf)
{
    uint8_t irq = readReg(REG_IRQ_FLAGS);
    if ((irq & IRQ_RX_DONE) == 0) {
        return 0;
    }
    writeReg(REG_IRQ_FLAGS, 0xff);
    if (irq & IRQ_CRC_ERROR) {
        ++crcErrors;
        return -1;
    }
    uint8_t len = readReg(REG_RX_NB_BYTES);
    writeReg(REG_FIFO_ADDR_PTR, readReg(REG_FIFO_RX_CURR));
    halSpiSelect(true);
    halSpiTransfer(REG_FIFO);
    for (uint8_t i = 0; i < len; ++i) {
        buf[i] = halSpiTransfer(0);
    }
    halSpiSelect(false);
    snr4 = (int8_t) readReg(REG_PKT_SNR);
    rssi = RSSI_OFFSET_HF + readReg(REG_PKT_RSSI);
    if (snr4 < 0) {
        rssi += snr4 / 4;
    }
    return len;
}

int16_t
sxRssi()
{
    return rssi;
}

int8_t
sxSnr4()
{
    return snr4;
}

uint16_t
sxCrcErrors()
{
    return crcErrors;
}

bool
sxBusy()
{
    // signal détecté, synchronisé, en-tête valide
    return readReg(REG_MODEM_STAT) & 0x0b;
}
