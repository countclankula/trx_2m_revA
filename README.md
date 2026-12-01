# 2 m CW/SSB portable transceiver – rev A (first pass)

KiCad 9 project, generated from `design.py`. **Not built, not simulated.** Everything here is a starting point to be checked before ordering boards.

## What's in the box

| File | What it is |
|---|---|
| `kicad/trx.kicad_pro` / `trx.kicad_sch` (+6 sub-sheets) | Schematic: power, antenna/T-R, receive, LO/IQ, transmit, MCU/audio. Drawn as wired circuits: signal flow left to right, shunt parts hanging to ground, power symbols for supplies, global labels only for signals that cross sheets, net labels around the MCU/codec pins. ERC: 0 errors (only library-table warnings when run without a global KiCad library table). |
| `kicad/trx.kicad_pcb` | 146 × 74 mm, 4-layer board. Placed, RF/PA nets routed, GND fan-out + stitching vias, GND pours on all layers. |
| `kicad/trx.kicad_sym`, `kicad/trx.pretty` | Project symbols/footprints (codec, BMS, mixer, MMIC, Mitsubishi RF FETs, TCXO, hand-wound coil pads, mic). |
| `trx_BOM.csv` | Grouped BOM with manufacturer part numbers – upload to the DigiKey/Mouser BOM manager. |
| `trx_schematic.pdf` | Printable schematic. |
| `gen_sch.py`, `sch_engine.py`, `sch_layouts.py` | Schematic generator: `sch_layouts.py` places each block, `sch_engine.py` adds power symbols, routes the wires and writes the sheets. `check_netlist.py` proves the drawn schematic has exactly the connectivity of `design.py`; `sync_pcb_nets.py` renames the PCB nets to the schematic's names so *Update PCB from Schematic* finds nothing to change. |
| `design.py` + `build.sh` | The single source. Edit `design.py`, run `./build.sh` to regenerate schematic, placement and RF routing (needs KiCad 9 Python). **Running build.sh overwrites the .kicad_pcb – once you start hand-routing, edit in KiCad instead.** |

## Architecture (as built here)

* RX: SMA → 7-pole LPF → PIN T/R → 3-pole 2 m BPF → SPF5189Z LNA → 3 dB pad → ADE-1 mixer (LO 172 MHz, high side) → diplexer → ERA-5 → 24–28 MHz BPF → SN74CBT3253 Tayloe QSD → TLV320AIC3104 differential inputs (codec PGA does the baseband gain; no separate op-amps).
* TX: codec differential line outputs (I+, I−, Q+, Q−) → second half of the same CBT3253 as QSE → 24–28 MHz BPF → ADE-1 up-mixer → 2 m BPF → ERA-5 → RD01MUS2B (1 W) → RD07MUS2B (7 W capable, run ~5 W) → LPF.
* LO: 25 MHz TCXO → Si5351A. CLK0 = 172 MHz fixed → ERA-5 buffer → splitter → both mixers. CLK1/CLK2 = 24–28 MHz quadrature, tuned.
* DSP: STM32H743VIT6 (LQFP-100), SAI1 to codec, I²C shared (codec 0x18, Si5351 0x60, charger 0x6B).
* Power: 3S 18650 → BQ77915 protector (low side) → BQ25798 USB-C buck-boost charger (3S, 1.5 MHz via PROG = 10.5 k) → VSYS → power switch → VRAD.
  VRAD → AP63205 5 V buck (digital) → 3.3 V / 1.8 V LDOs; VRAD → ADP7142 8 V and 5 V low-noise LDOs (RF); LMR33630 7.5 V buck → PA, enabled only on TX (PA_EN).

## Changes from the earlier sketch, and why

* **Teensy + audio board → bare STM32H743 + TLV320AIC3104.** You asked for no modules. A Teensy is a module and its i.MX RT is BGA. The H743 in LQFP is hand-solderable and runs the same class of DSP. The UHSDR/mcHF firmware family already targets STM32H7.
* **WM8731 / TLV320AIC23B / SGTL5000 not used.** The first two are obsolete. The AIC3104 is TI's listed replacement and has differential line outputs, which drive the QSE directly.
* **RD06HVF1 / RD00HVS1 → RD07MUS2B + RD01MUS2B (7.2 V parts).** The 12.5 V parts are discontinued (new-old-stock only). The PA now runs from its own 7.5 V buck that is only on during TX.
* **The 12.6 V question is gone.** The PA voltage is regulated, so output power doesn't sag as the pack discharges.

## Parts that need hot air (or a hot plate)

BQ25798 (VQFN-29 0.4 mm), TLV320AIC3104 (VQFN-32 with exposed pad), RD07MUS2B (SLP – solder under the body). Everything else is SOIC/TSSOP/MSOP/LQFP/SOT/0805 and hand-solderable.

## Board stack-up and routing rules

Assumed fab: JLCPCB 4-layer, JLC04161H-7628 (≈0.21 mm prepreg F.Cu→In1).

| Layer | Use |
|---|---|
| F.Cu | Components, RF microstrip (0.36 mm ≈ 50 Ω over In1), signals |
| In1.Cu | **Solid GND plane – never route on it.** Marked as a power plane. |
| In2.Cu | Free for power and low-speed signals (GND pour fills the rest) |
| B.Cu | Bottom-side passives, signals, GND pour |

Net classes (set in the board): Default 0.25 mm / 0.15 mm clearance; POWER 0.6 mm; RF 0.36 mm / 0.25 mm; PA 1.0 mm / 0.3 mm (necked to 0.6 mm at the FET pads).

### What is routed

* **All 54 RF and PA nets** (antenna → LPF → T/R → BPFs → LNA → mixers → IF → QSD/QSE input/output, LO distribution, TX driver and PA). This was done by a simple grid A* router: F.Cu first, B.Cu plus vias only where blocked.
* GND: one fan-out via per GND SMD pad where it fitted, plus a 2.5 mm stitching-via grid, and GND pours on all four layers.

### What is NOT routed (ratsnest)

* All power rails, the MCU/codec digital buses, the UI, the charger and BMS, and the remaining GND pads on fine-pitch ICs. That's about 400 connections.
* **Route these yourself, or autoroute:**
  1. In KiCad, install the Freerouting plugin (Plugin and Content Manager → "Freerouting").
  2. Lock all existing RF tracks first: select them → right-click → Locked. Otherwise the autorouter rips them up.
  3. Run Freerouting, then refill zones (B) and run DRC.
  4. Route the power nets (VRAD, VSYS, +5V, VPA, BAT*, CHG_SW*) by hand first, at 0.6–1.0 mm. Autorouters make poor power trees.

### How to override the default RF routing

The auto-routed RF is a *default*, not an optimised layout. Expect to improve:

1. **PA output (Q9 drain → L29 → L30 → C129 → T/R).** Keep it on F.Cu, as short and wide as possible. Don't run any other net under it on In2/B.Cu.
2. **LPF and T/R area.** Put shunt caps right at their node, with their GND side straight into a via. Keep the coil axes alternating (rotate every second 1515SQ 90°) to cut coupling.
3. **LO lines (LO_RX, LO_TX, SI_CLK*).** These are square-wave 172 MHz/28 MHz and the worst radiators on the board. Keep them on F.Cu with GND vias either side, and away from the RX BPF and LNA input.
4. **QSD/QSE.** Keep the 4 sampling caps (C88–C91) and the 1 µF codec couplers within ~5 mm of U16, as a symmetrical group.
5. To re-route a net: select its tracks → Delete → route with the interactive router (X). Width follows the net class (use the track-width dropdown for necks).
6. Re-run DRC (`Inspect → Design Rules Checker`), then refill zones.
7. Add shield cans after layout (e.g. Laird BMI-S-2xx frames) over: PA + driver, LO (Si5351 + LO buffer), RX front end. Draw a GND ring of vias on the frame footprint.

## Enclosure and front panel

**Hammond 1555J2GY.** Polycarbonate, 160 × 90 × 61 mm outside, 152.9 × 78.9 × 52 mm inside, IP68 as supplied, about NZ$45.

* The PCB (146 × 74 mm, 6 mm corner radius) mounts in the **base**, component side up, on 4 × M3 standoffs about 25 mm tall, using the holes at the corners. The 3 × 18650 holders sit on the base floor underneath.
* **The 7 mm corner bosses in the box are not modelled.** Check the corner clearance against the real box before ordering, and trim the outline in `gen_pcb.py` if needed.
* **Right end wall:** USB-C (top), then PHONES, MIC/PTT and KEY 3.5 mm jacks. **Left end wall:** SMA antenna.
* **Front wall, bottom edge:** POWER slide switch (SW1).
* **Lid (operator face), looking down:**
  * Memory LCD window, top centre, over J9.
  * TUNE encoder, centre-right.
  * MODE, FILTER and PTT buttons in a row along the bottom.
  * Speaker grille, top-left (speaker glued under the lid, wired to J8).
  * Mic hole near MK1.
* **Panel layout.** Measure from the PCB because the lid sits directly above it:
  * Drill the lid at the X/Y positions of SW2, SW3–SW5 and MK1, and cut a 24 × 24 mm window over J9 for the LCD.
* **Height check:**
  * Encoder shaft is 20 mm. The button actuators (B3F-1052 family) must reach the lid.
  * With 25 mm standoffs plus a 1.6 mm board in a 52 mm interior, the lid is ~25 mm above the board top. Use 13 mm button caps or taller actuators. **Measure first.**
* **IP65.** Doable for little cost. Holes reduce the box rating, so seal each opening:
  * SMA: bulkhead seal or O-ring.
  * Jacks: silicone dust caps (e.g. Switchcraft/Kycon caps).
  * USB-C: waterproof cap.
  * Encoder: O-ring under the nut.
  * Buttons: silicone boot over each cap (APEM U5 series).
  * Speaker and mic: back them with an acoustic vent membrane (e.g. Gore GAW334).

  Realistically you'll get IP54–IP65 depending on care. This was not tested.

## Verify before ordering PCBs (most important first)

1. **RD07MUS2B footprint (`trx:Mitsubishi_SLP_RD07`).** Built from Mitsubishi app note AN-GEN-034 (pad 1 drain, 2 source, 3 gate; 0.8 × 2.0 end pads, 3.4 × 4.7 source pad). Check against the current datasheet outline.
2. **RD01MUS2B pinout.** Assumed SOT-89 1 = G, 2 = S, 3 = D, as on other Mitsubishi SOT-89 parts.
3. **ERA-5+ Micro-X footprint.** Approximate. Check against Mini-Circuits case VV105 / land pattern.
4. **TCXO (ECS-TXO-3225MV-250).** Pin 1 left open – check whether it is VC or enable on the exact part you buy.
5. **LS013B7DH03 FPC.** The FH12 connector is a top/bottom contact choice. Sharp recommends bottom-contact for their bend spec, so confirm before ordering (alternative: Molex 51441-1093).
6. **BQ25798.** The ILIM divider (10 k / 21 k ≈ 3 A) and TS divider (5.23 k / 30.1 k) are calculated, not copied from TI's reference design. Firmware must also set charge current/voltage over I²C if you want different from POR (3S, 12.6 V, 1 A).
7. **BQ77915.** VC4/VC5 tied to VC3 for 3S. Confirm against the datasheet's 3S application figure. Cell input caps go to VSS here; TI may show them across adjacent cells.
8. **PA matching values** come from Mitsubishi's 135–175 MHz evaluation boards. The **topology order is inferred** because the datasheet figures weren't machine-readable. Tune with a NanoVNA (S11 at the PA input and output with the FET unpowered) and a dummy load before any on-air TX.
9. **Filter values are starting points.** Tune all BPFs/IF filters with the trimmers (VC1–VC10) on the NanoVNA. LPF target: < 0.3 dB loss at 144–148 MHz, > 40 dB at 290 MHz.
10. **Some passive MPNs are pattern-generated** (Yageo RC0805FR-07…, Murata GRM21…). The DigiKey/Mouser BOM tool will flag any that don't exist; pick the nearest equivalent.
11. **Corner clearance** to the Hammond's internal bosses.
12. **USB D+/D−** are shared between the charger's BC1.2 detection and the STM32 USB (DFU). Fine in principle, but if either misbehaves, cut the link and drive one only.

## Firmware notes (not written)

* Base on UHSDR (mcHF/OVI40) or write from STM32Cube + CMSIS-DSP.
* **RX:** codec ADC at 48 kHz, I/Q; Hilbert/Weaver demod; 2.4 kHz/800 Hz/500 Hz filters; AGC; NR. The DSP must invert sideband sense because the first LO is high side.
* **TX:** mic → ADC (MIC2L), DSP SSB generation → DAC line outputs → QSE. CW: generate a keyed I/Q tone; sidetone via DAC1 (PA4) into the speaker amp.
* **T/R sequence:**
  * TX: RX_EN=0 and RX_OE=1 → PA_EN=1 (wait for VPA) → TX_EN=1 → TX_OE=0 → drive.
  * RX: reverse the order.
* **Bias:** set Idq with RV1 (driver ≈ 40 mA) and RV2 (PA ≈ 250 mA). Do this with no drive, measured across the 0 Ω links R75/R78 (lift them and insert an ammeter).
