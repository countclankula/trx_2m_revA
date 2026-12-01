/* 2 m CW/SSB transceiver rev A – firmware entry point. */
#include "board.h"
#include "hw.h"
#include "dsp.h"
#include "si5351.h"
#include "codec.h"
#include "lcd.h"
#include "radio.h"

static void fail_blink(int n)
{
    for (;;) {
        for (int i = 0; i < n; i++) { pin_set(P_LED); delay_ms(150); pin_clr(P_LED); delay_ms(250); }
        delay_ms(1200);
    }
}

int main(void)
{
    SCB_EnableICache();          /* D-cache stays off: DMA buffers need no maintenance */
    clock_init();
    gpio_init();
    i2c_init();
    spi_init();
    adc_init();
    encoder_init();
    sidetone_init(CW_PITCH_HZ, 0.5f);

    lcd_init();
    lcd_text(4, 40, "2m CW/SSB", 2, 0);
    lcd_text(28, 64, "rev A fw 0.1", 1, 0);
    lcd_flush();

    dsp_init();
    audio_init();
    audio_start();               /* MCLK must run before the codec is configured */
    delay_ms(10);
    if (!codec_init()) { lcd_text(0, 90, "CODEC I2C FAIL", 1, 1); lcd_flush(); fail_blink(2); }
    if (!si5351_init(LO1_HZ - 145050000.0)) { lcd_text(0, 90, "Si5351 I2C FAIL", 1, 1); lcd_flush(); fail_blink(3); }
    radio_init();
    delay_ms(300);

    for (;;) {
        radio_loop();
        __WFI();
    }
}
