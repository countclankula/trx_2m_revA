#pragma once
#include <stdbool.h>

typedef enum { MODE_USB = 0, MODE_LSB, MODE_CW, MODE_COUNT } rmode_t;
typedef enum { FIL_2400 = 0, FIL_800, FIL_500, FIL_COUNT } filter_t;

#define CW_PITCH_HZ 700.0f

typedef struct {
    float volume;      /* 0..1 */
    float agc_target;  /* output level the AGC aims for, 0..1 */
    float agc_max_db;  /* maximum AGC gain */
    float drive;       /* TX I/Q level 0..1 */
    float mic_gain;    /* digital mic gain (linear) */
} dsp_params_t;

extern dsp_params_t g_dsp;
extern volatile float g_smeter_dbfs;   /* RX signal level after filter, dBFS */
extern volatile float g_tx_level;      /* TX peak level 0..1 */

void dsp_init(void);
void dsp_set_mode(rmode_t m, filter_t f);
/* interleaved stereo blocks (L = I, R = Q on input; L = R = audio on output) */
void dsp_rx_block(const float *in, float *out, int frames);
/* in: interleaved, mic on L. out: L = I, R = Q */
void dsp_tx_ssb_block(const float *in, float *out, int frames);
/* key: true while keyed (envelope shaped internally). out: L = I, R = Q */
void dsp_tx_cw_block(bool key, float *out, int frames);
void dsp_reset_state(void);
/* design helpers (exposed for host tests) */
void dsp_design_bandpass(float *h, int n, float f1, float f2, float fs);
void dsp_design_hilbert(float *h, int n);
