#pragma once
#define LCD_W 128
#define LCD_H 128
void lcd_init(void);
void lcd_clear(void);
void lcd_pixel(int x, int y, int on);
void lcd_fill(int x, int y, int w, int h, int on);
int  lcd_text(int x, int y, const char *s, int scale, int inv);
void lcd_flush(void);
void lcd_toggle_vcom(void);
