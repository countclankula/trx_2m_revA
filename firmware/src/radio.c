/* Radio state: tuning, modes, T/R sequencing, iambic keyer, PTT, UI and display. */
#include "radio.h"
#include "board.h"
#include "hw.h"
#include "dsp.h"
#include "si5351.h"
#include "codec.h"
#include "lcd.h"
#include "charger.h"
#include <stdio.h>
#include <string.h>

/* ------------------------------------------------------------------ settings */
typedef enum { KEY_IAMBIC_B = 0, KEY_IAMBIC_B_REV, KEY_STRAIGHT, KEY_MODES } keymode_t;
static struct {
    uint32_t freq;        /* dial frequency, Hz */
    rmode_t mode;
    filter_t cw_filter;
    uint32_t step;
    int wpm;
    keymode_t keymode;
    float rf_gain_db;     /* codec ADC PGA in RX */
    float mic_pga_db;     /* codec ADC PGA in TX */
    int cal_hz;           /* reference-oscillator correction, Hz at 25 MHz */
    int cw_hang_ms;
} S = { 145050000u, MODE_USB, FIL_500, 100, 18, KEY_IAMBIC_B, 30.0f, 20.0f, 0, 400 };

/* ------------------------------------------------------------------ T/R state (SysTick owned) */
typedef enum { TR_RX, TR_TO_TX, TR_TX, TR_TO_RX } tr_t;
static volatile tr_t tr = TR_RX;
static volatile int tr_timer;
static volatile bool want_tx;              /* PTT or keyer asking for TX */
static volatile bool key_out;              /* keyer output (element on) */
static volatile uint32_t tx_ms;            /* time in TX, for time-out */
static volatile bool tx_timeout;
static volatile bool retune_pending = true;
static volatile int audio_state;
static volatile bool codec_is_tx;           /* set by main loop once codec routing is done */
static volatile int tr_wait;           /* 0 mute, 1 rx, 2 tx ssb, 3 tx cw */
#define TX_TIMEOUT_MS (5u * 60u * 1000u)

static double carrier_if(void)
{
    /* CW: carrier pitch below the dial so the dial frequency is heard at the pitch */
    double rf = (double)S.freq - (S.mode == MODE_CW ? CW_PITCH_HZ : 0.0);
    return (double)LO1_HZ - rf;
}

/* ------------------------------------------------------------------ audio ISR dispatch */
void audio_process(const float *in, float *out, int frames)
{
    switch (audio_state) {
    case 1: dsp_rx_block(in, out, frames); break;
    case 2: dsp_tx_ssb_block(in, out, frames); break;
    case 3: dsp_tx_cw_block(key_out && tr == TR_TX, out, frames); break;
    default: memset(out, 0, sizeof(float) * 2 * (unsigned)frames); break;
    }
}

/* ------------------------------------------------------------------ keyer (1 ms) */
static int k_state, k_timer, k_last;       /* state 0 idle, 1 element, 2 space; last 1 dit 2 dah */
static bool k_dit_mem, k_dah_mem;

static void keyer_tick(void)
{
    bool dit = !pin_read(P_KEY_DIT), dah = !pin_read(P_KEY_DAH);
    if (S.keymode == KEY_IAMBIC_B_REV) { bool t = dit; dit = dah; dah = t; }
    if (S.keymode == KEY_STRAIGHT) { key_out = dit; return; }
    int dot = 1200 / S.wpm;
    if (k_state == 1) {                     /* sending: remember the other paddle (iambic B) */
        if (k_last == 1 && dah) k_dah_mem = true;
        if (k_last == 2 && dit) k_dit_mem = true;
    }
    if (k_timer > 0) { k_timer--; return; }
    if (k_state == 1) { key_out = false; k_state = 2; k_timer = dot - 1; return; }
    /* idle or end of space: choose the next element */
    int next = 0;
    if (k_last == 1) next = (dah || k_dah_mem) ? 2 : (dit ? 1 : 0);
    else if (k_last == 2) next = (dit || k_dit_mem) ? 1 : (dah ? 2 : 0);
    else next = dit ? 1 : (dah ? 2 : 0);
    k_dit_mem = k_dah_mem = false;
    if (next) { k_last = next; k_state = 1; key_out = true; k_timer = (next == 1 ? dot : 3 * dot) - 1; }
    else { k_state = 0; k_last = 0; }
}

/* ------------------------------------------------------------------ 1 ms tick: keyer, PTT, T/R sequencing */
static int ptt_cnt, cw_hang;
void radio_tick_1ms(void)
{
    keyer_tick();
    bool ptt = !pin_read(P_PTT);
    ptt_cnt = ptt ? (ptt_cnt < 20 ? ptt_cnt + 1 : 20) : (ptt_cnt > 0 ? ptt_cnt - 1 : 0);
    bool ptt_on = ptt_cnt > 10;

    if (S.mode == MODE_CW) {
        if (key_out) cw_hang = S.cw_hang_ms;
        else if (cw_hang > 0) cw_hang--;
        want_tx = (key_out || cw_hang > 0) && !tx_timeout;
    } else {
        want_tx = ptt_on && !tx_timeout;
    }
    if (!ptt_on && !key_out) tx_timeout = false;          /* release clears the time-out */

    switch (tr) {
    case TR_RX:
        if (want_tx) {
            audio_state = 0;                               /* mute */
            pin_clr(P_RX_EN); pin_set(P_RX_OE);            /* LNA off, QSD off */
            pin_clr(P_AMP_EN);
            pin_set(P_PA_EN);                              /* PA supply up */
            tr_timer = 6; tr_wait = 50; tr = TR_TO_TX;
        }
        break;
    case TR_TO_TX:
        if (tr_timer > 0) tr_timer--;
        if (tr_wait > 0) tr_wait--;
        if (tr_timer == 0 && (codec_is_tx || tr_wait == 0)) {
            pin_set(P_TX_EN);                              /* PIN diodes: antenna -> PA */
            dsp_reset_state();
            pin_clr(P_TX_OE);                              /* QSE on */
            audio_state = (S.mode == MODE_CW) ? 3 : 2;
            if (S.mode == MODE_CW) { pin_set(P_AMP_EN); sidetone_on(true); }
            tx_ms = 0; tr = TR_TX;
        }
        break;
    case TR_TX:
        if (S.mode == MODE_CW) sidetone_on(key_out);
        if (++tx_ms > TX_TIMEOUT_MS) tx_timeout = true;
        if (!want_tx) {
            audio_state = 0;
            sidetone_on(false);
            pin_set(P_TX_OE);
            tr_timer = 3; tr = TR_TO_RX;
        }
        break;
    case TR_TO_RX:
        if (--tr_timer == 0) {
            pin_clr(P_TX_EN); pin_clr(P_PA_EN);
            pin_set(P_RX_EN); pin_clr(P_RX_OE);
            dsp_reset_state();
            audio_state = 1;
            tr = TR_RX;
        }
        break;
    }
}

bool radio_is_tx(void) { return tr != TR_RX; }

/* ------------------------------------------------------------------ UI */
enum { MI_VOL, MI_RFG, MI_AGC, MI_MIC, MI_DRIVE, MI_WPM, MI_KEY, MI_HANG, MI_CAL, MI_COUNT };
static const char *menu_names[MI_COUNT] = { "Volume", "RF gain", "AGC max", "Mic gain", "TX drive", "Keyer WPM", "Keyer", "CW hang", "Ref cal" };
static int menu = -1;                      /* -1 = normal tuning */
static const uint32_t steps[] = { 10, 100, 1000, 10000 };

static float clampf(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }
static int clampi(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }

static void menu_adjust(int d)
{
    switch (menu) {
    case MI_VOL:   g_dsp.volume = clampf(g_dsp.volume + 0.05f * d, 0, 1); break;
    case MI_RFG:   S.rf_gain_db = clampf(S.rf_gain_db + d, 0, 59.5f);
                   if (!radio_is_tx()) codec_set_rx_gain(S.rf_gain_db);
                   break;
    case MI_AGC:   g_dsp.agc_max_db = clampf(g_dsp.agc_max_db + 5.0f * d, 0, 100); break;
    case MI_MIC:   S.mic_pga_db = clampf(S.mic_pga_db + d, 0, 59.5f); break;
    case MI_DRIVE: g_dsp.drive = clampf(g_dsp.drive + 0.02f * d, 0, 1); break;
    case MI_WPM:   S.wpm = clampi(S.wpm + d, 5, 40); break;
    case MI_KEY:   S.keymode = (keymode_t)(((int)S.keymode + d + KEY_MODES * 4) % KEY_MODES); break;
    case MI_HANG:  S.cw_hang_ms = clampi(S.cw_hang_ms + 50 * d, 50, 2000); break;
    case MI_CAL:   S.cal_hz += d; si5351_set_xtal(25000000.0 + S.cal_hz); retune_pending = true; break;
    }
}

static void menu_value(int i, char *b, int n)
{
    static const char *km[] = { "Iambic B", "Iambic rev", "Straight" };
    switch (i) {
    case MI_VOL:   snprintf(b, n, "%d%%", (int)(g_dsp.volume * 100 + 0.5f)); break;
    case MI_RFG:   snprintf(b, n, "%d dB", (int)S.rf_gain_db); break;
    case MI_AGC:   snprintf(b, n, "%d dB", (int)g_dsp.agc_max_db); break;
    case MI_MIC:   snprintf(b, n, "%d dB", (int)S.mic_pga_db); break;
    case MI_DRIVE: snprintf(b, n, "%d%%", (int)(g_dsp.drive * 100 + 0.5f)); break;
    case MI_WPM:   snprintf(b, n, "%d", S.wpm); break;
    case MI_KEY:   snprintf(b, n, "%s", km[S.keymode]); break;
    case MI_HANG:  snprintf(b, n, "%d ms", S.cw_hang_ms); break;
    case MI_CAL:   snprintf(b, n, "%+d Hz", S.cal_hz); break;
    }
}

static void apply_mode(void)
{
    dsp_set_mode(S.mode, S.mode == MODE_CW ? S.cw_filter : FIL_2400);
    retune_pending = true;
}

typedef struct { pin_t p; int cnt; bool down; uint32_t t0; bool long_fired; } btn_t;
static btn_t b_mode = { .p = P_BTN_MODE }, b_filt = { .p = P_BTN_FILT }, b_enc = { .p = P_ENC_SW };

/* returns 1 short press (on release), 2 long press (once, while held) */
static int button(btn_t *b)
{
    bool raw = !pin_read(b->p);
    if (raw != b->down) { if (++b->cnt > 3) { b->down = raw; b->cnt = 0;
        if (raw) { b->t0 = g_ms; b->long_fired = false; }
        else if (!b->long_fired) return 1; } }
    else b->cnt = 0;
    if (b->down && !b->long_fired && (g_ms - b->t0) > 700) { b->long_fired = true; return 2; }
    return 0;
}

static float vbat;
static int chg_state = -1;

static void draw(void)
{
    char buf[32];
    lcd_clear();
    static const char *mn[] = { "USB", "LSB", "CW" };
    static const char *fn[] = { "2.4k", "800", "500" };
    filter_t f = S.mode == MODE_CW ? S.cw_filter : FIL_2400;
    snprintf(buf, sizeof buf, "%-3s %-4s", mn[S.mode], fn[f]);
    lcd_text(0, 0, buf, 1, 0);
    if (radio_is_tx()) lcd_text(104, 0, " TX ", 1, 1);
    else if (tx_timeout) lcd_text(98, 0, "T/O!", 1, 1);
    uint32_t mhz = S.freq / 1000000u, khz = (S.freq / 1000u) % 1000u, hz = (S.freq % 1000u) / 10u;
    snprintf(buf, sizeof buf, "%3lu.%03lu.%02lu", (unsigned long)mhz, (unsigned long)khz, (unsigned long)hz);
    lcd_text(4, 16, buf, 2, 0);
    /* step underline */
    int digit_from_right = S.step == 10 ? 0 : S.step == 100 ? 1 : S.step == 1000 ? 3 : 4;   /* skips the '.' */
    int x = 4 + (9 - digit_from_right) * 12;
    lcd_fill(x, 33, 10, 2, 1);

    if (menu < 0) {
        /* S-meter / power bar */
        float lvl = radio_is_tx() ? g_tx_level * 100.0f : (g_smeter_dbfs + 120.0f);
        lvl = clampf(lvl, 0, 100);
        lcd_text(0, 42, radio_is_tx() ? "PWR" : "S", 1, 0);
        lcd_fill(22, 42, 104, 8, 0);
        lcd_fill(22, 43, (int)lvl, 6, 1);
        snprintf(buf, sizeof buf, "Vol %d%%  WPM %d", (int)(g_dsp.volume * 100 + 0.5f), S.wpm); lcd_text(0, 58, buf, 1, 0);
        snprintf(buf, sizeof buf, "RF %ddB  Drv %d%%", (int)S.rf_gain_db, (int)(g_dsp.drive * 100 + 0.5f)); lcd_text(0, 70, buf, 1, 0);
        snprintf(buf, sizeof buf, "Bat %d.%dV %s", (int)vbat, (int)(vbat * 10) % 10, pin_read(P_PH_DET) ? "PHONES" : "");
        lcd_text(0, 112, buf, 1, 0);
        if (chg_state > 0) lcd_text(98, 112, charger_state_name(chg_state), 1, 1);
        lcd_text(0, 90, "MODE hold: menu", 1, 0);
    } else {
        for (int i = 0; i < 6; i++) {
            int idx = (menu / 6) * 6 + i;
            if (idx >= MI_COUNT) break;
            char v[16]; menu_value(idx, v, sizeof v);
            snprintf(buf, sizeof buf, "%-9s %s", menu_names[idx], v);
            lcd_text(0, 42 + i * 12, buf, 1, idx == menu);
        }
    }
}

void radio_init(void)
{
    charger_init();
    si5351_set_xtal(25000000.0 + S.cal_hz);
    apply_mode();
    pin_set(P_RX_EN); pin_clr(P_RX_OE); pin_set(P_TX_OE);
    audio_state = 1;
}

void radio_loop(void)
{
    static uint32_t t_draw, t_vcom, t_slow;
    /* encoder */
    int d = encoder_delta();
    if (d) {
        if (menu >= 0) menu_adjust(d);
        else if (!radio_is_tx()) {
            int64_t f = (int64_t)S.freq + (int64_t)d * S.step;
            f -= f % S.step;
            if (f < BAND_LO_HZ) f = BAND_LO_HZ;
            if (f > BAND_HI_HZ) f = BAND_HI_HZ;
            S.freq = (uint32_t)f;
            retune_pending = true;
        }
    }
    switch (button(&b_enc)) {
    case 1: if (menu < 0) { int i = 0; while (steps[i] != S.step) i++; S.step = steps[(i + 1) % 4]; } else menu = (menu + 1) % MI_COUNT; break;
    case 2: S.step = 10; break;
    }
    switch (button(&b_mode)) {
    case 1: if (menu < 0 && !radio_is_tx()) { S.mode = (rmode_t)((S.mode + 1) % MODE_COUNT); apply_mode(); } else if (menu >= 0) menu = -1; break;
    case 2: menu = (menu < 0) ? 0 : -1; break;
    }
    switch (button(&b_filt)) {
    case 1:
        if (menu >= 0) menu = (menu + 1) % MI_COUNT;
        else if (S.mode == MODE_CW) { S.cw_filter = (S.cw_filter == FIL_500) ? FIL_800 : FIL_500; apply_mode(); }
        break;
    case 2: if (menu >= 0) menu = (menu + MI_COUNT - 1) % MI_COUNT; break;
    }
    /* retune (only while receiving; TX uses the same LO) */
    if (retune_pending && !radio_is_tx()) { retune_pending = false; si5351_set_if(carrier_if()); }

    /* codec routing follows the T/R state (I2C must not run from the SysTick ISR) */
    static tr_t routed = TR_RX;
    tr_t now = tr;
    if (now != routed) {
        if (now == TR_TO_TX || now == TR_TX) {
            if (!codec_is_tx) { codec_route_tx(S.mic_pga_db); codec_is_tx = true; }
        } else if (now == TR_RX && codec_is_tx) { codec_route_rx(S.rf_gain_db); codec_is_tx = false; }
        routed = now;
    }
    /* speaker amp: on in RX unless phones are plugged in */
    if (tr == TR_RX) pin_write(P_AMP_EN, !pin_read(P_PH_DET));

    if (g_ms - t_slow > 2000) {
        t_slow = g_ms;
        vbat = adc_vrad();
        chg_state = charger_state();
        pin_write(P_LED, !pin_read(P_LED));
    }
    if (g_ms - t_draw > 100) { t_draw = g_ms; draw(); lcd_flush(); }
    if (g_ms - t_vcom > 500) { t_vcom = g_ms; lcd_toggle_vcom(); }
}
