/* TLV320AIC3104 set-up (page 0 registers). Codec is I2S slave; MCLK = 12.288 MHz from SAI1, PLL off, Q = 2.
 * RX: LINE1L/R differential (QSD I/Q) -> ADC L/R;  DAC L/R -> HPLOUT/HPROUT (phones) and HPRCOM (speaker amp).
 * TX: MIC2L -> left ADC;  DAC L/R (I/Q) -> LEFT_LOP/M and RIGHT_LOP/M (differential, drive the QSE).
 * Register numbers follow the TLV320AIC3104 datasheet (SLAS510) – check them on first bring-up. */
#include "codec.h"
#include "hw.h"
#include "board.h"

static bool w(uint8_t r, uint8_t v) { return i2c_write_reg(I2C_ADDR_CODEC, r, v); }

static uint8_t pga(float db) { int v = (int)(db * 2.0f + 0.5f); if (v < 0) v = 0; if (v > 119) v = 119; return (uint8_t)v; }

bool codec_init(void)
{
    pin_clr(P_COD_RST); delay_ms(2); pin_set(P_COD_RST); delay_ms(2);
    if (!w(0, 0x00)) return false;         /* page 0 */
    w(1, 0x80);                            /* soft reset */
    delay_ms(2);
    w(3, 0x10);                            /* PLL off, Q = 2: fsref = 12.288 MHz / 256 = 48 kHz */
    w(101, 0x01);                          /* CODEC_CLKIN = CLKDIV_OUT */
    w(102, 0x02);                          /* CLKDIV_IN = MCLK */
    w(2, 0x00);                            /* ADC and DAC fs = fsref */
    w(7, 0x0A);                            /* fsref 48 kHz, left data -> left DAC, right -> right DAC */
    w(8, 0x00);                            /* BCLK, WCLK inputs (slave) */
    w(9, 0x30);                            /* I2S, 32-bit words */
    w(10, 0x00);
    w(25, 0x40);                           /* MICBIAS 2.0 V */
    w(14, 0x80);                           /* high-power outputs AC-coupled */
    w(37, 0xC0);                           /* DACs powered, HPLCOM differential (unused) */
    w(38, 0x10);                           /* HPRCOM independent single-ended (speaker feed) */
    w(43, 0x00); w(44, 0x00);              /* DAC digital volume 0 dB, unmuted */
    w(51, 0x09); w(65, 0x09); w(72, 0x09); /* HPLOUT, HPROUT, HPRCOM: unmuted, powered */
    w(86, 0x09); w(93, 0x09);              /* LEFT_LOP/M, RIGHT_LOP/M: unmuted, powered */
    codec_route_rx(30.0f);
    return true;
}

void codec_route_rx(float rf_gain_db)
{
    w(17, 0xFF); w(18, 0xFF);              /* MIC2/LINE2 not connected to ADCs */
    w(19, 0x84);                           /* LINE1L differential, 0 dB, left ADC on */
    w(22, 0x84);                           /* LINE1R differential, 0 dB, right ADC on */
    w(15, pga(rf_gain_db)); w(16, pga(rf_gain_db));
    w(82, 0x00); w(92, 0x00);              /* DAC -> line outs off (QSE) */
    w(47, 0x80); w(64, 0x80); w(71, 0x80); /* DAC -> phones + speaker, 0 dB */
}

void codec_route_tx(float mic_gain_db)
{
    w(47, 0x00); w(64, 0x00); w(71, 0x00); /* phones/speaker off during TX (sidetone uses MCU DAC) */
    w(19, 0xFC); w(22, 0xFC);              /* LINE1 inputs disconnected, ADCs stay powered */
    w(17, 0x0F);                           /* MIC2L -> left ADC 0 dB */
    w(15, pga(mic_gain_db)); w(16, pga(0));
    w(82, 0x80); w(92, 0x80);              /* DAC L/R -> line outs (I/Q to QSE) */
}

void codec_set_rx_gain(float db) { w(15, pga(db)); w(16, pga(db)); }
