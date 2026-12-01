/* Si5351A: CLK0 = 172 MHz fixed first LO (PLLA, MS0 divide-by-4),
 * CLK1/CLK2 = 24-28 MHz quadrature (PLLB fractional, MS1 = MS2 = 28 integer, CLK2 phase = 90 deg).
 * Tuning changes only the PLLB fraction, so the 90 degree relationship holds without a PLL reset. */
#include "si5351.h"
#ifndef HOST_TEST
#include "hw.h"
#include "board.h"
#endif

#define QDIV 28u            /* even integer divider; VCO = 28 x (24..28 MHz) = 672..784 MHz */
#define PLL_C 1048575u

static double s_xtal = 25000000.0;

void si5351_pll_params(double mult, uint32_t p[3])
{
    uint32_t a = (uint32_t)mult;
    uint32_t b = (uint32_t)((mult - a) * PLL_C + 0.5);
    uint32_t c = PLL_C;
    if (b >= c) { a++; b = 0; }
    uint32_t f = (uint32_t)((128ull * b) / c);
    p[0] = 128u * a + f - 512u;
    p[1] = 128u * b - c * f;
    p[2] = c;
}

void si5351_pack(uint32_t p1, uint32_t p2, uint32_t p3, uint8_t extra, uint8_t out[8])
{
    out[0] = (uint8_t)(p3 >> 8); out[1] = (uint8_t)p3;
    out[2] = (uint8_t)(extra | ((p1 >> 16) & 3u)); out[3] = (uint8_t)(p1 >> 8); out[4] = (uint8_t)p1;
    out[5] = (uint8_t)(((p3 >> 12) & 0xF0u) | ((p2 >> 16) & 0x0Fu)); out[6] = (uint8_t)(p2 >> 8); out[7] = (uint8_t)p2;
}

double si5351_pllb_mult(double if_hz) { return (if_hz * QDIV) / s_xtal; }

/* Frequency actually produced for a requested IF (for host testing) */
double si5351_actual_if(double if_hz)
{
    uint32_t p[3]; si5351_pll_params(si5351_pllb_mult(if_hz), p);
    double a_b_c = (p[0] + 512.0) / 128.0 + (double)p[1] / (128.0 * p[2]);
    return s_xtal * a_b_c / QDIV;
}

void si5351_set_xtal(double hz) { s_xtal = hz; }

#ifndef HOST_TEST
static bool wr(uint8_t reg, uint8_t v) { return i2c_write_reg(I2C_ADDR_SI5351, reg, v); }
static bool wr_block(uint8_t reg, const uint8_t *d)
{
    uint8_t b[9]; b[0] = reg;
    for (int i = 0; i < 8; i++) b[i + 1] = d[i];
    return i2c_write(I2C_ADDR_SI5351, b, 9);
}

bool si5351_init(double first_if_hz)
{
    uint8_t st;
    uint32_t t = g_ms;
    do { if (!i2c_read_regs(I2C_ADDR_SI5351, 0, &st, 1)) return false; } while ((st & 0x80) && (g_ms - t) < 100);
    wr(3, 0xFF);                       /* outputs off */
    wr(16, 0x80); wr(17, 0x80); wr(18, 0x80);
    wr(149, 0x00);                     /* spread spectrum off */
    wr(183, 0x52);                     /* XTAL_CL = 6 pF (TCXO drives XA) */

    uint8_t blk[8];
    uint32_t p[3];
    /* PLLA = 688 MHz */
    si5351_pll_params((double)LO1_HZ * 4.0 / s_xtal, p);
    si5351_pack(p[0], p[1], p[2], 0, blk); wr_block(26, blk);
    /* MS0 divide by 4 (P1 = P2 = 0, P3 = 1, DIVBY4 = 11b) */
    si5351_pack(0, 0, 1, 0x0C, blk); wr_block(42, blk);
    /* PLLB */
    si5351_pll_params(si5351_pllb_mult(first_if_hz), p);
    si5351_pack(p[0], p[1], p[2], 0, blk); wr_block(34, blk);
    /* MS1, MS2 = 28 integer: P1 = 128*28 - 512 */
    si5351_pack(128u * QDIV - 512u, 0, 1, 0, blk); wr_block(50, blk); wr_block(58, blk);
    /* phase: CLK1 0, CLK2 = QDIV (quarter period) */
    wr(165, 0); wr(166, 0); wr(167, (uint8_t)QDIV);
    /* CLK control: 0x4F = integer, PLLA, MS source, 8 mA; 0x6F = PLLB */
    wr(16, 0x4F); wr(17, 0x6F); wr(18, 0x6F);
    wr(177, 0xA0);                     /* reset PLLA + PLLB -> aligns CLK1/CLK2 phase */
    return wr(3, 0xF8);                /* enable CLK0..2 */
}

bool si5351_set_if(double if_hz)
{
    uint32_t p[3]; uint8_t blk[8];
    si5351_pll_params(si5351_pllb_mult(if_hz), p);
    si5351_pack(p[0], p[1], p[2], 0, blk);
    return wr_block(34, blk);
}
#endif
