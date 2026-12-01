#pragma once
#include <stdbool.h>
#include <stdint.h>
/* BQ25798 buck-boost charger (I2C 0x6B). Read-only by default. */
#define CHARGER_CONFIGURE 0      /* 1 = write the settings in charger.c (verify register map first!) */
bool charger_init(void);
/* returns charge state 0..7 from REG1C[7:5], or -1 if the charger did not answer */
int  charger_state(void);
const char *charger_state_name(int s);
