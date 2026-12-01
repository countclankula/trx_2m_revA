#pragma once
#include <stdbool.h>
bool codec_init(void);
void codec_route_rx(float rf_gain_db);
void codec_route_tx(float mic_gain_db);
void codec_set_rx_gain(float db);
