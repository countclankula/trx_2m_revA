/* Sharp LS013B7DH03 128x128 memory LCD over SPI1 (LSB first, CS active high).
 * EXTMODE tied low on the board -> VCOM toggled with the M1 bit in each command. */
#include "lcd.h"
#include "font5x7.h"
#include <string.h>
#ifndef HOST_TEST
#include "hw.h"
#include "board.h"
#endif

static uint8_t fb[LCD_H][LCD_W / 8];   /* 1 = black pixel (inverted when sent: LCD bit 1 = white) */
static uint32_t dirty[LCD_H / 32];
static uint8_t vcom;

void lcd_clear(void) { memset(fb, 0, sizeof fb); memset(dirty, 0xFF, sizeof dirty); }

void lcd_pixel(int x, int y, int on)
{
    if (x < 0 || y < 0 || x >= LCD_W || y >= LCD_H) return;
    uint8_t m = (uint8_t)(1u << (x & 7));     /* LSB-first: bit 0 = leftmost pixel */
    if (on) fb[y][x >> 3] |= m; else fb[y][x >> 3] &= (uint8_t)~m;
    dirty[y >> 5] |= 1u << (y & 31);
}

void lcd_fill(int x, int y, int w, int h, int on)
{
    for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) lcd_pixel(i, j, on);
}

int lcd_text(int x, int y, const char *s, int scale, int inv)
{
    for (; *s; s++) {
        int c = (unsigned char)*s;
        if (c < 32 || c > 126) c = '?';
        const uint8_t *g = font5x7[c - 32];
        for (int col = 0; col < 6; col++) {
            uint8_t bits = col < 5 ? g[col] : 0;
            for (int row = 0; row < 8; row++) {
                int on = ((bits >> row) & 1) ^ inv;
                for (int a = 0; a < scale; a++) for (int b = 0; b < scale; b++)
                    lcd_pixel(x + col * scale + a, y + row * scale + b, on);
            }
        }
        x += 6 * scale;
    }
    return x;
}

#ifndef HOST_TEST
void lcd_init(void)
{
    uint8_t c[2] = { (uint8_t)(0x04 | vcom), 0x00 };   /* all clear */
    pin_set(P_LCD_CS); delay_us(6);
    spi_send(c, 2);
    delay_us(2); pin_clr(P_LCD_CS);
    lcd_clear();
}

void lcd_flush(void)
{
    static uint8_t buf[2 + LCD_H * (LCD_W / 8 + 2)];
    int n = 0;
    buf[n++] = (uint8_t)(0x01 | vcom);                  /* write lines (LSB first: M0 is bit 0) */
    for (int y = 0; y < LCD_H; y++) {
        if (!(dirty[y >> 5] & (1u << (y & 31)))) continue;
        buf[n++] = (uint8_t)(y + 1);                      /* gate line address, 1-based */
        for (int i = 0; i < LCD_W / 8; i++) buf[n++] = (uint8_t)~fb[y][i];
        buf[n++] = 0;                                     /* 8 dummy clocks */
    }
    if (n == 1) return;
    buf[n++] = 0;
    pin_set(P_LCD_CS); delay_us(6);
    spi_send(buf, (unsigned)n);
    delay_us(2); pin_clr(P_LCD_CS);
    memset(dirty, 0, sizeof dirty);
}

void lcd_toggle_vcom(void)
{
    vcom ^= 0x02;                                         /* M1 */
    uint8_t c[2] = { vcom, 0x00 };
    pin_set(P_LCD_CS); delay_us(6);
    spi_send(c, 2);
    delay_us(2); pin_clr(P_LCD_CS);
}
#endif
