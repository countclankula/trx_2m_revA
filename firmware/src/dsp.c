/* Phasing-method SSB/CW DSP at 48 kHz.
 *
 * Sign conventions (see README "Sideband sense"):
 *   RX: z = I + jQ. Positive baseband = IF above the QSD LO = RF *below* the carrier (high-side LO1 inverts).
 *       USB at RF -> out = I_d + H{Q};  LSB -> out = I_d - H{Q}.  (IQ_SWAP in board.h flips both.)
 *   TX: USB at RF needs negative baseband: I = m_d, Q = -H{m};  LSB: Q = +H{m}.
 *   CW: carrier set pitch below the dial; RX demodulates as USB; TX sends a USB-sense tone at +pitch. */
#include "dsp.h"
#include <math.h>
#include <string.h>
#ifndef HOST_TEST
#include "board.h"
#else
#define IQ_SWAP 0
#endif

#define FS 48000.0f
#define NBP 1023          /* audio band-pass taps */
#define NH  511           /* Hilbert taps (odd, type III) */
#define HD  ((NH - 1) / 2) /* Hilbert group delay */

dsp_params_t g_dsp = { .volume = 0.5f, .agc_target = 0.3f, .agc_max_db = 80.0f, .drive = 0.7f, .mic_gain = 4.0f };
volatile float g_smeter_dbfs = -140.0f;
volatile float g_tx_level;

static float h_bp[NBP];
static float h_hil[NH];
static float h_hil_odd[(NH + 1) / 2];   /* non-zero taps only (sized generously) */
static float h_mic[NBP];

/* delay lines stored twice for contiguous convolution */
typedef struct { float *buf; int n; int pos; } dline_t;
static float dl_i[2 * NH], dl_q[2 * NH], dl_bp[2 * NBP], dl_mic[2 * NBP], dl_txh[2 * NH];
static dline_t L_i = { dl_i, NH, 0 }, L_q = { dl_q, NH, 0 }, L_bp = { dl_bp, NBP, 0 }, L_mic = { dl_mic, NBP, 0 }, L_txh = { dl_txh, NH, 0 };

static rmode_t s_mode = MODE_USB;
static float agc_env = 1e-4f, agc_gain = 1.0f;
static int agc_hang;
static float cw_env, cw_phase;
static float comp_env = 1e-3f;

static inline float *dl_push(dline_t *d, float x)
{
    d->pos = (d->pos == 0) ? d->n - 1 : d->pos - 1;
    d->buf[d->pos] = x;
    d->buf[d->pos + d->n] = x;
    return &d->buf[d->pos];          /* p[0] = newest, p[k] = x[n-k] */
}

static inline float fir(const float *h, const float *p, int n)
{
    float a0 = 0, a1 = 0, a2 = 0, a3 = 0;
    int k = 0;
    for (; k + 3 < n; k += 4) { a0 += h[k] * p[k]; a1 += h[k + 1] * p[k + 1]; a2 += h[k + 2] * p[k + 2]; a3 += h[k + 3] * p[k + 3]; }
    for (; k < n; k++) a0 += h[k] * p[k];
    return (a0 + a1) + (a2 + a3);
}

/* Hilbert: only taps at odd distance from the centre are non-zero */
#define HK0 ((HD % 2 == 0) ? 1 : 0)        /* first non-zero tap index */
#define NHN ((NH - HK0 + 1) / 2)          /* number of non-zero taps */
static inline float hilbert(const float *p)
{
    float a0 = 0, a1 = 0;
    const float *q = p + HK0;
    int j = 0;
    for (; j + 1 < NHN; j += 2) { a0 += h_hil_odd[j] * q[2 * j]; a1 += h_hil_odd[j + 1] * q[2 * j + 2]; }
    for (; j < NHN; j++) a0 += h_hil_odd[j] * q[2 * j];
    return a0 + a1;
}

static float blackman(int i, int n) { return 0.42f - 0.5f * cosf(2 * (float)M_PI * i / (n - 1)) + 0.08f * cosf(4 * (float)M_PI * i / (n - 1)); }

void dsp_design_bandpass(float *h, int n, float f1, float f2, float fs)
{
    int c = (n - 1) / 2;
    float w1 = 2 * (float)M_PI * f1 / fs, w2 = 2 * (float)M_PI * f2 / fs;
    for (int i = 0; i < n; i++) {
        int k = i - c;
        float v = (k == 0) ? (w2 - w1) / (float)M_PI : (sinf(w2 * k) - sinf(w1 * k)) / ((float)M_PI * k);
        h[i] = v * blackman(i, n);
    }
}

void dsp_design_hilbert(float *h, int n)
{
    int c = (n - 1) / 2;
    for (int i = 0; i < n; i++) {
        int k = i - c;
        h[i] = (k % 2 == 0) ? 0.0f : (2.0f / ((float)M_PI * k)) * blackman(i, n);
    }
}

void dsp_reset_state(void)
{
    memset(dl_i, 0, sizeof dl_i); memset(dl_q, 0, sizeof dl_q); memset(dl_bp, 0, sizeof dl_bp);
    memset(dl_mic, 0, sizeof dl_mic); memset(dl_txh, 0, sizeof dl_txh);
    cw_env = 0; agc_env = 1e-4f; agc_gain = 1.0f;
}

void dsp_init(void)
{
    dsp_design_hilbert(h_hil, NH);
    /* p[k] = x[n-k]; output y[n] = sum h[i] x[n-i]. Store odd-k taps in order of delay. */
    for (int j = 0; j < NHN; j++) h_hil_odd[j] = h_hil[HK0 + 2 * j];
    dsp_design_bandpass(h_mic, NBP, 300.0f, 2700.0f, FS);
    dsp_set_mode(MODE_USB, FIL_2400);
    dsp_reset_state();
}

void dsp_set_mode(rmode_t m, filter_t f)
{
    s_mode = m;
    float lo = 300, hi = 2700;
    if (f == FIL_800) { lo = CW_PITCH_HZ - 400; hi = CW_PITCH_HZ + 400; }
    if (f == FIL_500) { lo = CW_PITCH_HZ - 250; hi = CW_PITCH_HZ + 250; }
    dsp_design_bandpass(h_bp, NBP, lo, hi, FS);
}

static inline int rx_usb_sign(void)
{
    int s = (s_mode == MODE_LSB) ? -1 : +1;     /* USB and CW use the USB path */
    return IQ_SWAP ? -s : s;
}

void dsp_rx_block(const float *in, float *out, int frames)
{
    const float sgn = (float)rx_usb_sign();
    const float att = expf(-1.0f / (0.002f * FS)), rel = expf(-1.0f / (0.25f * FS));
    const float gmax = powf(10.0f, g_dsp.agc_max_db / 20.0f);
    float pk = 0, msum = 0;
    for (int n = 0; n < frames; n++) {
        float *pi = dl_push(&L_i, in[2 * n]);
        float *pq = dl_push(&L_q, in[2 * n + 1]);
        float y = pi[HD] + sgn * hilbert(pq);
        float *pb = dl_push(&L_bp, y);
        float a = fir(h_bp, pb, NBP);
        msum += a * a;
        /* AGC: fast attack, 300 ms hang, slow release */
        float m = fabsf(a);
        if (m > agc_env) { agc_env = att * agc_env + (1 - att) * m; agc_hang = (int)(0.3f * FS); }
        else if (agc_hang > 0) agc_hang--;
        else agc_env = rel * agc_env + (1 - rel) * m;
        float g = g_dsp.agc_target / (agc_env + 1e-9f);
        if (g > gmax) g = gmax;
        agc_gain = 0.999f * agc_gain + 0.001f * g;
        float o = a * agc_gain * g_dsp.volume;
        if (fabsf(o) > pk) pk = fabsf(o);
        out[2 * n] = o; out[2 * n + 1] = o;
    }
    float db = 10.0f * log10f(msum / frames + 1e-20f);
    g_smeter_dbfs = 0.8f * g_smeter_dbfs + 0.2f * db;
}

void dsp_tx_ssb_block(const float *in, float *out, int frames)
{
    /* USB: Q = -H{m};  LSB: Q = +H{m} */
    float sgn = (s_mode == MODE_LSB) ? +1.0f : -1.0f;
    if (IQ_SWAP) sgn = -sgn;
    const float att = expf(-1.0f / (0.005f * FS)), rel = expf(-1.0f / (0.5f * FS));
    float pk = 0;
    for (int n = 0; n < frames; n++) {
        float *pm = dl_push(&L_mic, in[2 * n] * g_dsp.mic_gain);
        float m = fir(h_mic, pm, NBP);
        /* gentle compressor / limiter: normalise to 0.5 peak, max 20 dB gain */
        float a = fabsf(m);
        comp_env = (a > comp_env) ? att * comp_env + (1 - att) * a : rel * comp_env + (1 - rel) * a;
        float g = 0.5f / (comp_env + 0.05f);
        if (g > 10.0f) g = 10.0f;
        m *= g;
        if (m > 0.9f) m = 0.9f;
        if (m < -0.9f) m = -0.9f;
        float *ph = dl_push(&L_txh, m);
        float I = ph[HD] * g_dsp.drive, Q = sgn * hilbert(ph) * g_dsp.drive;
        if (fabsf(I) > pk) pk = fabsf(I);
        out[2 * n] = I; out[2 * n + 1] = Q;
    }
    g_tx_level = pk;
}

void dsp_tx_cw_block(bool key, float *out, int frames)
{
    /* 5 ms raised-cosine edges */
    const float step = 1.0f / (0.005f * FS);
    const float dph = 2 * (float)M_PI * CW_PITCH_HZ / FS;
    float sgn = IQ_SWAP ? 1.0f : -1.0f;      /* USB sense: Q = -sin */
    for (int n = 0; n < frames; n++) {
        cw_env += key ? step : -step;
        if (cw_env > 1) cw_env = 1;
        if (cw_env < 0) cw_env = 0;
        float e = 0.5f - 0.5f * cosf((float)M_PI * cw_env);
        cw_phase += dph;
        if (cw_phase > 2 * (float)M_PI) cw_phase -= 2 * (float)M_PI;
        out[2 * n] = e * cosf(cw_phase) * g_dsp.drive;
        out[2 * n + 1] = sgn * e * sinf(cw_phase) * g_dsp.drive;
    }
    g_tx_level = 0.5f - 0.5f * cosf((float)M_PI * cw_env);
}
