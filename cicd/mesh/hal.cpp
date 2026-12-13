// --------------------------------------------------------------------------- #
/// \file hal.cpp
/// \author Sebastien Beaugrand
/// \brief Couche matérielle des deux montages (voir hal.h)
// --------------------------------------------------------------------------- #
#include "hal.h"

#if defined(MONTAGE_UNO_DRAGINO)
// --------------------------------------------------------------------------- #
// Arduino Uno + Dragino LoRa Shield v1.4
// SCK=D13 MISO=D12 MOSI=D11 NSS=D10 RESET=D9 (DIO0=D2 non utilisé)
// --------------------------------------------------------------------------- #
#include <Arduino.h>
#include <SPI.h>

#define PIN_NSS   10
#define PIN_RESET 9

void
halInit()
{
    Serial.begin(115200);
    pinMode(PIN_NSS, OUTPUT);
    digitalWrite(PIN_NSS, HIGH);
    SPI.begin();
}

uint32_t
halMillis()
{
    return millis();
}

void
halPutc(char c)
{
    Serial.write(c);
}

int
halGetc()
{
    return Serial.read();
}

void
halRadioReset()
{
    pinMode(PIN_RESET, OUTPUT);
    digitalWrite(PIN_RESET, LOW);
    delay(1);
    pinMode(PIN_RESET, INPUT);
    delay(10);
}

void
halSpiSelect(bool on)
{
    if (on) {
        SPI.beginTransaction(SPISettings(4000000, MSBFIRST, SPI_MODE0));
        digitalWrite(PIN_NSS, LOW);
    } else {
        digitalWrite(PIN_NSS, HIGH);
        SPI.endTransaction();
    }
}

uint8_t
halSpiTransfer(uint8_t v)
{
    return SPI.transfer(v);
}

#elif defined(MONTAGE_XIAO_RFM95W)
// --------------------------------------------------------------------------- #
// Seeed XIAO RP2350 + RFM95W, SPI0
// SCK=D8 (GP2) MISO=D9 (GP4) MOSI=D10 (GP3) NSS=D3 (GP5) RESET=D2 (GP28)
// --------------------------------------------------------------------------- #
#include <pico/stdlib.h>
#include <pico/stdio_usb.h>
#include <hardware/spi.h>

#define SPI       spi0
#define PIN_SCK   2
#define PIN_MOSI  3
#define PIN_MISO  4
#define PIN_NSS   5
#define PIN_RESET 28

void
halInit()
{
    stdio_init_all();
    // attente (3 s max) de la console USB pour voir le message d'accueil
    for (int i = 0; i < 30 && ! stdio_usb_connected(); ++i) {
        sleep_ms(100);
    }
    spi_init(SPI, 4000000);
    gpio_set_function(PIN_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_MOSI, GPIO_FUNC_SPI);
    gpio_set_function(PIN_MISO, GPIO_FUNC_SPI);
    gpio_init(PIN_NSS);
    gpio_put(PIN_NSS, 1);
    gpio_set_dir(PIN_NSS, GPIO_OUT);
}

uint32_t
halMillis()
{
    return to_ms_since_boot(get_absolute_time());
}

void
halPutc(char c)
{
    putchar_raw(c);
}

int
halGetc()
{
    int c = getchar_timeout_us(0);
    return (c < 0) ? -1 : c;
}

void
halRadioReset()
{
    gpio_init(PIN_RESET);
    gpio_put(PIN_RESET, 0);
    gpio_set_dir(PIN_RESET, GPIO_OUT);
    sleep_ms(1);
    gpio_set_dir(PIN_RESET, GPIO_IN);
    sleep_ms(10);
}

void
halSpiSelect(bool on)
{
    gpio_put(PIN_NSS, ! on);
}

uint8_t
halSpiTransfer(uint8_t v)
{
    uint8_t r;
    spi_write_read_blocking(SPI, &v, &r, 1);
    return r;
}

int
main()
{
    setup();
    for (;;) {
        loop();
    }
}

#endif
