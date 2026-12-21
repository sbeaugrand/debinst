/******************************************************************************!
 * \file main.c
 * \author Sebastien Beaugrand
 * \sa http://beaugrand.chez.com/
 * \copyright CeCILL 2.1 Free Software license
 * \note https://github.com/raspberrypi/pico-examples/tree/master/pio/hello_pio
 * \note TCP protocol (client.py) :
 *       "?\n"            -> "<nonce>\n", 128 random bits in hexadecimal,
 *                           valid once and for 5 s
 *       "<enc> <mac>\n"  -> "ok\n" or "ko\n", in hexadecimal,
 *                           code on 32 bits big endian,
 *                           enc = code ^ AES-128(aes.key, nonce ^ (1 || 0^120))
 *                           (first 4 bytes),
 *                           mac = AES-128(aes.key, nonce ^ (0^96 || code))
 ******************************************************************************/
#include <string.h>
#include <hardware/pio.h>
#include <pico/rand.h>
#include "rc-switch.pio.h"
#include "CH9120.h"
#include "aes.h"
#ifdef NTP_CLOCK
# include "clock.h"
# define SYNC_PERIOD_US (24ull * 3600 * 1000000)
# define SYNC_RETRY_US (60ull * 1000000)
#endif

// 150 us per bit
// factor(150) = [ 2 3 5 5 ] = 3 symbols per bit, 10 x 5 us per symbol
#define FREQ 200000  // 5 us
#define PIN 22

#define NONCE_TIMEOUT_US 5000000
#define LINE_MAX 64

extern UCHAR CH9120_Mode;
extern UCHAR CH9120_GATEWAY[4];

PIO gPio;
uint gSm;

void send(uint32_t k)
{
    pio_sm_put_blocking(gPio, gSm, ~k << (32 - rc_switch_LEN));
    sleep_us(1000 + rc_switch_LEN * 150);
    pio_sm_put_blocking(gPio, gSm, ~k << (32 - rc_switch_LEN));
    sleep_us(1000 + rc_switch_LEN * 150);
    pio_sm_put_blocking(gPio, gSm, ~k << (32 - rc_switch_LEN));
    sleep_us(1000 + rc_switch_LEN * 150);
}

static const uint8_t gKey[16] = { AES_KEY };
static uint8_t gNonce[16];
static absolute_time_t gNonceEnd;
static bool gNonceValid = false;

/******************************************************************************!
 * \fn reply
 ******************************************************************************/
static void
reply(const char* msg)
{
    if (uart_is_writable(UART_ID1)) {
        uart_puts(UART_ID1, msg);
    }
}

/******************************************************************************!
 * \fn newNonce
 * \brief "?" : 128 random bits (TRNG of the RP2350), valid once and for
 *        NONCE_TIMEOUT_US
 ******************************************************************************/
static void
newNonce(void)
{
    rng_128_t r;
    char msg[34];

    get_rand_128(&r);
    memcpy(gNonce, r.r, 16);
    gNonceEnd = make_timeout_time_us(NONCE_TIMEOUT_US);
    gNonceValid = true;
    for (int i = 0; i < 16; ++i) {
        sprintf(msg + 2 * i, "%02x", gNonce[i]);
    }
    strcpy(msg + 32, "\n");
    reply(msg);
}

/******************************************************************************!
 * \fn hexToBytes
 ******************************************************************************/
static bool
hexToBytes(const char* hex, uint8_t* out, int n, char end)
{
    for (int i = 0; i < 2 * n; ++i) {
        char c = hex[i];
        int v;
        if (c >= '0' && c <= '9') {
            v = c - '0';
        } else if (c >= 'a' && c <= 'f') {
            v = c - 'a' + 10;
        } else if (c >= 'A' && c <= 'F') {
            v = c - 'A' + 10;
        } else {
            return false;
        }
        out[i / 2] = (uint8_t) (i & 1 ? out[i / 2] << 4 | v : v);
    }
    return hex[2 * n] == end;
}

/******************************************************************************!
 * \fn checkCode
 * \brief "<enc> <mac>", the code is never sent in clear :
 *        - enc : code xor the first 4 bytes of AES-128(key, nonce ^ 1 || 0^120)
 *          (counter mode keystream),
 *        - mac : AES-128(key, nonce ^ (0^96 || code)), the two AES inputs
 *          differ in byte 0 or in bytes 12 to 15, hence never equal
 ******************************************************************************/
static bool
checkCode(const char* line, uint32_t* code)
{
    uint32_t k;
    uint8_t enc[4];
    uint8_t mac[16];
    uint8_t block[16];
    uint8_t diff = 0;

    if (! gNonceValid) {
        return false;
    }
    gNonceValid = false;  // single use, even on failure
    if (time_reached(gNonceEnd)) {
        return false;
    }
    if (! hexToBytes(line, enc, 4, ' ') ||
        ! hexToBytes(line + 9, mac, 16, '\0')) {
        return false;
    }
    // Decryption
    memcpy(block, gNonce, 16);
    block[0] ^= 1;
    aes128_encrypt(gKey, block, block);
    k = (uint32_t) (enc[0] ^ block[0]) << 24 |
        (uint32_t) (enc[1] ^ block[1]) << 16 |
        (uint32_t) (enc[2] ^ block[2]) << 8 |
        (uint32_t) (enc[3] ^ block[3]);
    // Authentication
    memcpy(block, gNonce, 16);
    block[12] ^= (uint8_t) (k >> 24);
    block[13] ^= (uint8_t) (k >> 16);
    block[14] ^= (uint8_t) (k >> 8);
    block[15] ^= (uint8_t) k;
    aes128_encrypt(gKey, block, block);
    for (int i = 0; i < 16; ++i) {
        diff |= block[i] ^ mac[i];
    }
    if (diff != 0 || (k & 0xfe000000u)) {
        return false;
    }
    *code = k;
    return true;
}

/******************************************************************************!
 * \fn main
 ******************************************************************************/
int
main()
{
    uint offset;
    char line[LINE_MAX + 1];
    int len = 0;

    bool success =
        pio_claim_free_sm_and_add_program_for_gpio_range(
            &rc_switch_program, &gPio, &gSm, &offset, PIN, 1, true);
    hard_assert(success);
    rc_switch_program_init(gPio, gSm, offset, PIN, FREQ);

    CH9120_Mode = TCP_SERVER;
    CH9120_GATEWAY[3] = 254;
    CH9120_init();

#ifdef NTP_CLOCK
    clock_init();
    absolute_time_t nextSync = get_absolute_time();
#endif

    for (;;) {
#ifdef NTP_CLOCK
        if (time_reached(nextSync)) {
            nextSync = make_timeout_time_us(clock_sync() ?
                                            SYNC_PERIOD_US : SYNC_RETRY_US);
            len = 0;
            gNonceValid = false;
        }
#endif
        if (uart_is_readable(UART_ID1)) {
            char c = (char) uart_getc(UART_ID1);
            if (c == '\r') {
                continue;
            }
            if (c != '\n') {
                if (len < LINE_MAX) {
                    line[len] = c;
                }
                ++len;  // too long lines are refused at the end of line
                continue;
            }
            if (len > LINE_MAX) {
                gNonceValid = false;
                reply("ko\n");
            } else {
                line[len] = '\0';
                uint32_t k;
                if (strcmp(line, "?") == 0) {
                    newNonce();
                } else if (checkCode(line, &k)) {
                    send(k);
                    reply("ok\n");  // the code is not repeated in clear
                } else {
                    reply("ko\n");
                }
            }
            len = 0;
        }
    }
}
