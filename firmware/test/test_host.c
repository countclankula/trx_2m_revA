/* Host tests: sideband sense and rejection (RX and TX), filter response, CW keying, Si5351 maths. */
#include <stdio.h>
#include <math.h>
#include <complex.h>
#include "../src/dsp.h"
#include "../src/si5351.h"

#define FS 48000.0
#define N 48000
static float in[2 * 256], out[2 * 256];
static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL: "); } else printf("ok:   "); printf(__VA_ARGS__); printf("\n"); } while (0)

/* RX: rf_offset_hz = signal RF minus carrier RF. Baseband freq = -rf_offset (high-side LO1). Returns output RMS (last 0.5 s), AGC off */
static double rx_rms(rmode_t m, filter_t f, double rf_offset_hz)
{
    dsp_init(); dsp_set_mode(m, f); dsp_reset_state();
    g_dsp.agc_max_db = 0; g_dsp.agc_target = 1e9f; g_dsp.volume = 1;   /* agc gain clamps at 1 */
    double w = 2 * M_PI * (-rf_offset_hz) / FS, acc = 0; int cnt = 0;
    for (int b = 0; b < N / 64; b++) {
        for (int k = 0; k < 64; k++) { int n = b * 64 + k; in[2 * k] = 0.1f * cos(w * n); in[2 * k + 1] = 0.1f * sin(w * n); }
        dsp_rx_block(in, out, 64);
        if (b > N / 128) for (int k = 0; k < 64; k++) { acc += out[2 * k] * out[2 * k]; cnt++; }
    }
    return sqrt(acc / cnt);
}

static void tx_sense(rmode_t m, double tone, double *pos, double *neg)
{
    dsp_init(); dsp_set_mode(m, FIL_2400); dsp_reset_state();
    g_dsp.mic_gain = 1; g_dsp.drive = 1;
    double complex P = 0, M = 0; double w = 2 * M_PI * tone / FS;
    for (int b = 0; b < N / 64; b++) {
        for (int k = 0; k < 64; k++) { int n = b * 64 + k; in[2 * k] = 0.05f * sin(w * n); in[2 * k + 1] = 0; }
        dsp_tx_ssb_block(in, out, 64);
        if (b > N / 128) for (int k = 0; k < 64; k++) {
            int n = b * 64 + k; double complex z = out[2 * k] + I * out[2 * k + 1];
            P += z * cexp(-I * w * n); M += z * cexp(I * w * n);
        }
    }
    *pos = cabs(P); *neg = cabs(M);
}

int main(void)
{
    double usb = rx_rms(MODE_USB, FIL_2400, 1000), usb_opp = rx_rms(MODE_USB, FIL_2400, -1000);
    double rej = 20 * log10(usb / usb_opp);
    CHECK(rej > 40, "RX USB opposite-sideband rejection at 1 kHz: %.1f dB", rej);
    double lsb = rx_rms(MODE_LSB, FIL_2400, -1000), lsb_opp = rx_rms(MODE_LSB, FIL_2400, 1000);
    CHECK(20 * log10(lsb / lsb_opp) > 40, "RX LSB rejection at 1 kHz: %.1f dB", 20 * log10(lsb / lsb_opp));
    double r400 = 20 * log10(rx_rms(MODE_USB, FIL_2400, 400) / rx_rms(MODE_USB, FIL_2400, -400));
    CHECK(r400 > 30, "RX USB rejection at 400 Hz: %.1f dB", r400);
    double p0 = rx_rms(MODE_USB, FIL_2400, 1500), p3 = rx_rms(MODE_USB, FIL_2400, 3500), p1 = rx_rms(MODE_USB, FIL_2400, 150);
    CHECK(20 * log10(p0 / p3) > 50, "2.4 kHz filter: 3.5 kHz down %.1f dB", 20 * log10(p0 / p3));
    CHECK(20 * log10(p0 / p1) > 30, "2.4 kHz filter: 150 Hz down %.1f dB", 20 * log10(p0 / p1));
    for (int f = FIL_800; f <= FIL_500; f++) {
        double c = rx_rms(MODE_CW, f, 700), e = rx_rms(MODE_CW, f, f == FIL_800 ? 1500 : 1250), im = rx_rms(MODE_CW, f, -700);
        CHECK(20 * log10(c / e) > 40, "CW %s: off-channel (%s) down %.1f dB, image down %.1f dB", f == FIL_800 ? "800" : "500",
              f == FIL_800 ? "+800 Hz" : "+550 Hz", 20 * log10(c / e), 20 * log10(c / im));
    }
    double edge = 20 * log10(rx_rms(MODE_CW, FIL_500, 700) / rx_rms(MODE_CW, FIL_500, 950));
    CHECK(edge > 3 && edge < 9, "CW 500 Hz filter: band edge (950 Hz) at -%.1f dB", edge);

    double pos, neg;
    tx_sense(MODE_USB, 1000, &pos, &neg);
    CHECK(neg / pos > 100, "TX USB: negative-baseband (=RF upper) dominant, suppression %.1f dB", 20 * log10(neg / pos));
    tx_sense(MODE_LSB, 1000, &pos, &neg);
    CHECK(pos / neg > 100, "TX LSB: positive-baseband dominant, suppression %.1f dB", 20 * log10(pos / neg));

    /* CW: TX tone must be at negative baseband (USB sense) at the pitch; RX hears dial frequency at pitch */
    dsp_init(); dsp_set_mode(MODE_CW, FIL_500);
    double complex Pc = 0, Mc = 0; double wp = 2 * M_PI * CW_PITCH_HZ / FS;
    for (int b = 0; b < 400; b++) {
        dsp_tx_cw_block(true, out, 64);
        if (b > 100) for (int k = 0; k < 64; k++) { int n = b * 64 + k; double complex z = out[2 * k] + I * out[2 * k + 1];
            Pc += z * cexp(-I * wp * n); Mc += z * cexp(I * wp * n); }
    }
    CHECK(cabs(Mc) / cabs(Pc) > 1000, "TX CW tone sense correct (USB, %.0f dB clean)", 20 * log10(cabs(Mc) / cabs(Pc)));

    /* Si5351 */
    double worst = 0;
    for (double rf = 144e6; rf <= 148e6; rf += 12345.67) {
        double want = 172e6 - rf, got = si5351_actual_if(want);
        if (fabs(got - want) > worst) worst = fabs(got - want);
    }
    CHECK(worst < 1.0, "Si5351 quadrature LO error across band: worst %.3f Hz", worst);
    uint32_t p[3]; si5351_pll_params(688e6 / 25e6, p);
    double mult = (p[0] + 512.0) / 128.0 + (double)p[1] / (128.0 * p[2]);
    CHECK(fabs(mult * 25e6 / 4 - 172e6) < 1, "Si5351 LO1: %.3f Hz", mult * 25e6 / 4);
    for (double rf = 144e6; rf <= 148e6; rf += 1e6) {
        double m2 = si5351_pllb_mult(172e6 - rf);
        CHECK(m2 * 25 >= 600 && m2 * 25 <= 900, "PLLB VCO at %.0f MHz RF: %.1f MHz", rf / 1e6, m2 * 25);
    }
    printf(fails ? "\n%d FAILED\n" : "\nall passed\n", fails);
    return fails != 0;
}
