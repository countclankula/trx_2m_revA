/* Board definitions – 2 m CW/SSB transceiver rev A (STM32H743VIT6, LQFP-100).
 * Pin map matches trx_2m_revA/design.py. */
#pragma once
#include "stm32h7xx.h"
#include <stdint.h>
#include <stdbool.h>

/* ---------------- clocks ---------------- */
#define HSE_HZ          25000000u
#define SYSCLK_HZ       400000000u
#define HCLK_HZ         200000000u
#define PCLK_HZ         100000000u   /* APB1..4 */
#define FS_HZ           48000u       /* audio sample rate */

/* ---------------- GPIO helpers ---------------- */
typedef struct { GPIO_TypeDef *port; uint8_t pin; } pin_t;
#define PIN(p, n) ((pin_t){ GPIO##p, n })

static inline void pin_set(pin_t p)   { p.port->BSRR = 1u << p.pin; }
static inline void pin_clr(pin_t p)   { p.port->BSRR = 1u << (p.pin + 16); }
static inline void pin_write(pin_t p, bool v) { if (v) pin_set(p); else pin_clr(p); }
static inline bool pin_read(pin_t p)  { return (p.port->IDR >> p.pin) & 1u; }

/* control outputs */
#define P_TX_EN     PIN(B, 0)   /* high: TX12V on (PIN-diode bias)        */
#define P_RX_EN     PIN(B, 1)   /* high: RX5V on (LNA)                     */
#define P_TX_OE     PIN(E, 7)   /* low: QSE (transmit) mux section active  */
#define P_RX_OE     PIN(E, 8)   /* low: QSD (receive) mux section active   */
#define P_PA_EN     PIN(E, 9)   /* high: 7.5 V PA buck on                  */
#define P_AMP_EN    PIN(E, 10)  /* high: speaker amp on                    */
#define P_COD_RST   PIN(E, 11)  /* low: codec reset                        */
#define P_LED       PIN(E, 14)
#define P_LCD_CS    PIN(A, 3)   /* memory LCD chip select (active HIGH)    */
/* inputs (external 10k pull-ups, active low unless noted) */
#define P_CHG_INT   PIN(E, 12)
#define P_PH_DET    PIN(E, 13)  /* HIGH = headphones plugged in            */
#define P_ENC_SW    PIN(D, 14)
#define P_BTN_MODE  PIN(D, 0)
#define P_BTN_FILT  PIN(D, 1)
#define P_PTT       PIN(D, 4)
#define P_KEY_DIT   PIN(D, 5)
#define P_KEY_DAH   PIN(D, 6)

/* ---------------- I2C addresses (7-bit) ---------------- */
#define I2C_ADDR_SI5351   0x60
#define I2C_ADDR_CODEC    0x18
#define I2C_ADDR_CHARGER  0x6B

/* ---------------- RF frequency plan ---------------- */
#define LO1_HZ          172000000u   /* fixed first LO, high side */
#define BAND_LO_HZ      144000000u
#define BAND_HI_HZ      148000000u
/* Set to 1 if the Tayloe I/Q phase order turns out reversed on the real board
 * (symptom: USB and LSB swapped, and CW pitch on the wrong side). */
#define IQ_SWAP         0

/* ---------------- shared helpers ---------------- */
extern volatile uint32_t g_ms;            /* SysTick milliseconds */
void delay_ms(uint32_t ms);
void delay_us(uint32_t us);
