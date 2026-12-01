/* BQ25798 charger – status only. The chip's power-on defaults (set by the
 * PROG resistor: 3S, 12.6 V, 1 A) are what the board needs, so nothing is
 * written unless CHARGER_CONFIGURE is set after checking the datasheet. */
#include "charger.h"
#include "board.h"
#include "hw.h"

#define REG_PART_INFO   0x48   /* REG48 Part Information */
#define REG_CHG_STAT1   0x1C   /* REG1C Charger Status 1, CHG_STAT[7:5] */
#define REG_WD_CTRL     0x10   /* REG10 Charger Control 1, WATCHDOG[2:0] */

bool charger_init(void)
{
    uint8_t id;
    if (!i2c_read_regs(I2C_ADDR_CHARGER, REG_PART_INFO, &id, 1)) return false;
#if CHARGER_CONFIGURE
    /* Example: disable the I2C watchdog so host settings are not reverted.
     * Read-modify-write so other bits are kept. */
    uint8_t v;
    if (i2c_read_regs(I2C_ADDR_CHARGER, REG_WD_CTRL, &v, 1))
        i2c_write_reg(I2C_ADDR_CHARGER, REG_WD_CTRL, v & ~0x07u);
#endif
    return true;
}

int charger_state(void)
{
    uint8_t st;
    if (!i2c_read_regs(I2C_ADDR_CHARGER, REG_CHG_STAT1, &st, 1)) return -1;
    return (st >> 5) & 7;
}

const char *charger_state_name(int s)
{
    static const char *n[] = { "", "TRKL", "PRE", "CC", "CV", "?", "TOP", "FULL" };
    return (s < 0 || s > 7) ? "" : n[s];
}
