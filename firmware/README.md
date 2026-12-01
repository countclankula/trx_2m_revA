# trx_2m_revA firmware (v0.1)

Bare-metal firmware for the rev A 2 m CW/SSB transceiver board (STM32H743VIT6).
Register-level CMSIS, no HAL, no RTOS. Prebuilt images are in `build/`:

| File | Use |
|---|---|
| `build/trx2m_revA.elf` | Debugging (has symbols), OpenOCD / STM32CubeProgrammer |
| `build/trx2m_revA.bin` | Raw image, load at `0x08000000` |
| `build/trx2m_revA.hex` | Intel HEX, address included |

Built with Arm GNU Toolchain 13.2.rel1 (Ubuntu `gcc-arm-none-eabi`), `-O2`, newlib-nano.
Memory: about 24 KB flash, 69 KB DTCM (DSP state, stack, heap), 3 KB D2 SRAM (DMA buffers).

## Rebuilding

```sh
sudo apt install gcc-arm-none-eabi libnewlib-arm-none-eabi make
cd firmware
cp trx2m.mk Makefile   # shipped under this name; or run: make -f trx2m.mk
git clone --depth 1 https://github.com/STMicroelectronics/cmsis-device-h7.git ext/cmsis-device-h7
git clone --depth 1 https://github.com/STMicroelectronics/cmsis-core.git    ext/cmsis-core
make            # -> build/trx2m_revA.{elf,bin,hex}
make test       # host-side DSP and Si5351 tests (plain gcc), no hardware needed
```

## Flashing

You can use either of two methods:

- **SWD (TC2030 Tag-Connect footprint) with an ST-Link V2/V3:**
  - `make flash` uses stlink-tools.
  - `make flash-openocd` uses OpenOCD.
  - Or load the `.hex` with STM32CubeProgrammer.
- **USB DFU (no programmer needed):**
  1. Hold BOOT0 high while powering up, or bridge the BOOT0 pad to 3V3.
  2. Connect USB-C.
  3. Run `make dfu`, or use `dfu-util -a 0 -s 0x08000000:leave -D build/trx2m_revA.bin`.

## Controls

| Control | Action |
|---|---|
| Encoder | Tune (in a menu: change the selected value) |
| Encoder push | Cycle tuning step 10 Hz / 100 Hz / 1 kHz / 10 kHz (underlined digit). Hold: back to 10 Hz. In a menu: next item |
| MODE | USB → LSB → CW. Hold 0.7 s: open/close menu. Press in menu: exit |
| FILTER | In CW: 500 Hz ↔ 800 Hz (SSB is fixed at 300–2700 Hz). In menu: next item; hold: previous item |
| PTT | SSB transmit (debounced) |
| Paddle DIT/DAH | CW: iambic B keyer with semi break-in. Straight key: wire it to DIT and pick "Straight" in the menu |

Menu items: Volume, RF gain (codec PGA 0–59.5 dB), AGC max, Mic gain, TX drive, Keyer WPM (5–40),
Keyer (Iambic B / reversed / Straight), CW hang (break-in delay), Ref cal (25 MHz crystal correction in Hz).
Settings are not yet saved to flash; they reset at power-on.

Display: mode and filter, `TX` flag (or `T/O!` after the 5-minute TX timeout; release PTT or key to clear),
frequency, S-meter (or TX level bar), volume/WPM/RF/drive, battery voltage, `PHONES`, and charger state.

## How it works

- **Clocks.** 25 MHz HSE feeds PLL1 at 400 MHz (core). PLL2 is fractional at 49.152 MHz for SAI1, giving MCLK 12.288 MHz and 48 kHz frames.
- **Audio.** TLV320AIC3104 on I2S, 32-bit slots, 24-bit data.
  - In RX, the codec ADC digitises I/Q from the QSD, and the DAC carries audio to the phones/speaker.
  - In TX, the ADC takes the mic and the DAC drives I/Q into the QSE.
  - DMA runs circularly with 64-frame half-blocks (1.33 ms), and processing happens in the DMA interrupt.
- **DSP (phasing method).**
  - 511-tap Hilbert transformer.
  - 1023-tap band-pass filters: SSB 300–2700 Hz; CW 300–1100 Hz or 450–950 Hz.
  - Pitch 700 Hz. AGC: 2 ms attack, 300 ms hang, 250 ms release.
  - TX has a soft limiter. CW keying uses 5 ms raised-cosine edges.
  - Host-tested results: about 107 dB opposite-sideband rejection at 1 kHz, 71 dB TX unwanted-sideband suppression, filter stopbands at −80 dB or lower.
- **Si5351A.**
  - CLK0 is a fixed 172 MHz first LO (PLLA 688 MHz ÷ 4).
  - CLK1/CLK2 are the 24–28 MHz quadrature LO (PLLB fractional, MS1/MS2 integer 28 with a 90° phase offset). Tuning error is under 0.5 Hz.
  - In CW the carrier sits 700 Hz below the dial, so the dial reads the received/transmitted carrier frequency.
- **T/R sequencing** runs on a 1 ms SysTick.
  - To TX: mute → LNA off, QSD off → PA supply on → about 6 ms (and wait for the codec to be rerouted) → PIN switch to TX → QSE on → audio.
  - Back to RX: reverse order with 3 ms of settling.
  - The codec is rerouted over I2C (400 kHz) from the main loop, never from an interrupt.
  - Expect the first CW element to be shortened by about 6–10 ms on a cold key-down.
- **Sidetone** is DAC1 (PA4) to the speaker amp only. The codec DAC carries I/Q during TX, so there is **no sidetone in headphones** on rev A.
- **Charger (BQ25798)** is read only. Its strap defaults (3S, 12.6 V, 1 A) are used. Set `CHARGER_CONFIGURE` in `src/charger.h` only after checking the register map.

## Bring-up order

1. **Power only, MCU not flashed.** Check the 3V3, 5V, 7.5V (PA buck enabled by PE9) and codec rails.
2. **Flash.** The LED blinks every 2 s in normal running. Error codes:
   - 2 blinks: codec not answering on I2C.
   - 3 blinks: Si5351 not answering on I2C.
   - The LCD also shows the error text.
3. **LCD.** The splash screen "2m CW/SSB" should appear. If it doesn't, check SPI1 (PA5/PA7) and that CS (PA3) is active high.
4. **Si5351.**
   - Use the NanoVNA or a scope, or a frequency counter on CLK0. It should read 172 MHz, +/- the crystal error. Trim it with *Ref cal*.
   - CLK1 and CLK2 should be 90° apart at (172 MHz − dial).
5. **RX.**
   - Inject a weak carrier from a signal generator, or the NanoVNA CW output through an attenuator, at the dial + 1 kHz in USB. You should hear a 1 kHz tone.
   - If USB and LSB are swapped (the tone is heard in LSB instead), set `IQ_SWAP 1` in `src/board.h` and rebuild.
6. **TX, always into the dummy load.**
   - Start with *TX drive* at 20%.
   - Check the carrier with CW key-down, then whistle into the mic in USB.
   - Raise the drive until the output stops increasing, then back off 10%.
   - Use the NanoVNA as a crude spectrum check: a reading at the image (dial − 2× the audio tone) shows how well the unwanted sideband is suppressed.

## Things to verify on the real hardware

These were written from datasheets but haven't been tested on a board yet:

- **TLV320AIC3104 page-0 register values** in `src/codec.c`: routing, PGA, and the HP/line-out drivers. This is the most likely place for a silent-audio bug.
- **BQ25798 register addresses** (REG1C status, REG48 part ID) in `src/charger.c`.
- **DMAMUX request IDs** for SAI1_A/B (87/88) and DAC1_CH1 (67) in RM0433.
- **SAI clock-strobe edges** (`CKSTR`). If audio is noisy or full-scale garbage, flip `CKSTR` on block B.
- **Encoder** counts per detent (`encoder_delta` assumes 4).
- **CPU load.** The DSP is about 1300 multiply-adds per sample in RX. Toggle a spare pin in `run_block()` to measure. Expect around 30–40% at 400 MHz.

## Source map

| File | Contents |
|---|---|
| `src/board.h` | Pin map, I2C addresses, frequency plan, `IQ_SWAP` |
| `src/hw.c` | Clocks, GPIO, I2C1, SPI1, ADC1 (battery), TIM4 encoder, DAC sidetone, SysTick |
| `src/sai_audio.c` | SAI1 + DMA double buffering, int ↔ float |
| `src/codec.c` | TLV320AIC3104 set-up and RX/TX routing |
| `src/si5351.c` | Si5351A PLL math and register writes |
| `src/dsp.c` | Hilbert/band-pass design, RX demod, AGC, TX SSB/CW |
| `src/lcd.c`, `src/font5x7.h` | Sharp LS013B7DH03 memory-LCD driver and text |
| `src/charger.c` | BQ25798 status |
| `src/radio.c` | T/R state machine, keyer, PTT, time-out, UI, menu, display |
| `src/main.c` | Init order and main loop |
| `stm32h743_flash.ld` | Linker script |
| `test/test_host.c` | Host tests for DSP and Si5351 |
