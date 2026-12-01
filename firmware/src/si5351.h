#pragma once
#include <stdint.h>
#include <stdbool.h>
void si5351_pll_params(double mult, uint32_t p[3]);
void si5351_pack(uint32_t p1, uint32_t p2, uint32_t p3, uint8_t extra, uint8_t out[8]);
double si5351_pllb_mult(double if_hz);
double si5351_actual_if(double if_hz);
void si5351_set_xtal(double hz);
bool si5351_init(double first_if_hz);
bool si5351_set_if(double if_hz);
