#pragma once
#include <stdbool.h>
#include <stdint.h>

void clock_init(void);
void gpio_init(void);
void i2c_init(void);
bool i2c_write(uint8_t addr, const uint8_t *d, unsigned n);
bool i2c_write_reg(uint8_t addr, uint8_t reg, uint8_t val);
bool i2c_read_regs(uint8_t addr, uint8_t reg, uint8_t *d, unsigned n);
void spi_init(void);
void spi_send(const uint8_t *d, unsigned n);
void adc_init(void);
float adc_vrad(void);
void encoder_init(void);
int  encoder_delta(void);
void sidetone_init(float hz, float level);
void sidetone_on(bool on);

/* audio (sai_audio.c) */
#define AUDIO_BLOCK 64                       /* stereo frames per DMA half-buffer */
void audio_init(void);
void audio_start(void);
/* called from DMA ISR for every block: in/out are interleaved L,R float in [-1,1) */
void audio_process(const float *in, float *out, int frames);

/* radio.c */
void radio_tick_1ms(void);
