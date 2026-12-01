"""Single source of truth for the 2 m CW/SSB transceiver (rev A).

Every part: ref, symbol, footprint, value, MPN, manufacturer, pin->net map, sheet, placement hint.
Generators (gen_sch.py, gen_pcb.py, gen_bom.py) read PARTS from here.
"""
from dataclasses import dataclass, field

@dataclass
class Part:
    ref: str
    sym: tuple            # (lib, name)  lib 'trx' = project library
    fp: str
    value: str
    pins: dict            # pin number or pin name -> net
    mpn: str = ''
    mfr: str = ''
    desc: str = ''
    sheet: str = 'power'
    near: str = ''        # placement: anchor ref to cluster around
    pos: tuple = None     # explicit (x, y, rot) on PCB in mm
    dnp: bool = False
    note: str = ''

PARTS = []
_cur = {'sheet': 'power', 'near': ''}

def sheet(name, near=''):
    _cur['sheet'] = name; _cur['near'] = near

def near(ref):
    _cur['near'] = ref

def P(ref, sym, fp, value, pins, mpn='', mfr='', desc='', pos=None, note='', dnp=False, nr=None):
    p = Part(ref, sym, fp, value, pins, mpn, mfr, desc, _cur['sheet'], nr if nr is not None else _cur['near'], pos, dnp, note)
    PARTS.append(p)
    return p

# ---------------------------------------------------------------- passive helpers
FP_R = {'0805': 'Resistor_SMD:R_0805_2012Metric', '1206': 'Resistor_SMD:R_1206_3216Metric', '2512': 'Resistor_SMD:R_2512_6332Metric'}
FP_C = {'0805': 'Capacitor_SMD:C_0805_2012Metric', '1206': 'Capacitor_SMD:C_1206_3216Metric', '1210': 'Capacitor_SMD:C_1210_3225Metric'}

def _rcode(v):
    # Yageo RC0805FR-07xxxL value code
    v = v.replace('Ω', '').replace('R', '').strip()
    if v.endswith('k'):
        n = v[:-1]
        return (n.replace('.', 'K') if '.' in n else n + 'K')
    if v.endswith('M'):
        n = v[:-1]
        return (n.replace('.', 'M') if '.' in n else n + 'M')
    return (v.replace('.', 'R') if '.' in v else v + 'R')

def R(ref, val, a, b, size='0805', mpn=None, desc='', mfr=None, **kw):
    if mpn is None:
        if size == '0805':
            mpn = f'RC0805FR-07{_rcode(val)}L'
        elif size == '1206':
            mpn = f'RC1206FR-07{_rcode(val)}L'
    return P(ref, ('Device', 'R'), FP_R[size], val, {1: a, 2: b}, mpn, mfr or 'Yageo', desc or f'Resistor {val} 1% {size}', **kw)

# Murata C0G 0805 50 V codes
_C0G = {'1p': '1R0', '1.0p': '1R0', '2.2p': '2R2', '3.3p': '3R3', '4.7p': '4R7', '7p': '7R0', '10p': '100', '12p': '120', '15p': '150',
        '18p': '180', '20p': '200', '22p': '220', '27p': '270', '33p': '330', '36p': '360', '39p': '390', '43p': '430', '47p': '470', '56p': '560', '62p': '620',
        '68p': '680', '100p': '101', '140p': '141', '150p': '151', '160p': '161', '220p': '221', '430p': '431', '470p': '471', '1n': '102', '2.2n': '222'}
_MLCC = {  # value -> (mpn, desc, size)
    '10n': ('GRM21B7U1H103JA01L', '10 nF 50 V C0G-ish/U2J 0805', '0805'),
    '22n': ('GRM21BR71H223KA01L', '22 nF 50 V X7R 0805', '0805'),
    '47n': ('GRM2195C1H473JA01D', '47 nF 50 V C0G 0805 (QSD sampling)', '0805'),
    '100n': ('GRM21BR71H104KA01L', '100 nF 50 V X7R 0805', '0805'),
    '1u': ('GRM21BR71E105KA99L', '1 µF 25 V X7R 0805', '0805'),
    '2.2u': ('GRM21BR71E225KA73L', '2.2 µF 25 V X7R 0805', '0805'),
    '4.7u': ('GRM21BR61E475KA12L', '4.7 µF 25 V X5R 0805', '0805'),
    '10u': ('GRM21BR61E106KA73L', '10 µF 25 V X5R 0805', '0805'),
    '22u': ('GRM31CR61E226KE15L', '22 µF 25 V X5R 1206', '1206'),
    '47u': ('GRM32ER61E476ME15L', '47 µF 25 V X5R 1210', '1210'),
}

def C(ref, val, a, b, mpn=None, desc='', size=None, **kw):
    if val in _MLCC:
        m, d, s = _MLCC[val]
        size = size or s
        mpn = mpn or m; desc = desc or d
    else:
        size = size or '0805'
        code = _C0G.get(val)
        mpn = mpn or (f'GRM2165C2A{code}JA01D' if code else '')
        desc = desc or f'{val} 100 V C0G/NP0 0805'
    return P(ref, ('Device', 'C'), FP_C[size], val, {1: a, 2: b}, mpn, 'Murata', desc, **kw)

def CP(ref, val, a, b, **kw):  # polarised-looking but MLCC; symbol C
    return C(ref, val, a, b, **kw)

def L(ref, val, a, b, fp, mpn, mfr='Coilcraft', desc='', **kw):
    return P(ref, ('Device', 'L'), fp, val, {1: a, 2: b}, mpn, mfr, desc or f'Inductor {val}', **kw)

def TRIM(ref, a, b, **kw):
    return P(ref, ('Device', 'C_Trim'), 'Capacitor_SMD:C_Trimmer_Murata_TZC3', '4.5-20p', {1: a, 2: b},
             'TZC3Z200A110R00', 'Murata', 'Trimmer capacitor 4.5–20 pF', **kw)

FB = lambda ref, a, b, **kw: P(ref, ('Device', 'FerriteBead_Small'), 'Inductor_SMD:L_0805_2012Metric', '600R@100M', {1: a, 2: b},
                              'BLM21PG601SN1D', 'Murata', 'Ferrite bead 600 Ω @100 MHz 1.3 A 0805', **kw)
FP_L1515 = 'Inductor_SMD:L_Coilcraft_1515SQ-47N'
FP_L1008HQ = 'Inductor_SMD:L_Coilcraft_1008HQ_2520Metric'
FP_L1008 = 'Inductor_SMD:L_1008_2520Metric'
FP_AIR = 'trx:AirCoil_Pads_P4.0mm'

# =================================================================== SHEET: power
sheet('power', 'U1')
# Battery connector: 3S pack with balance taps + 2 NTCs on cells
P('J1', ('Connector_Generic', 'Conn_01x06'), 'Connector_JST:JST_XH_B6B-XH-A_1x06_P2.50mm_Vertical', 'BATTERY 3S',
  {1: 'BAT0', 2: 'BAT1', 3: 'BAT2', 4: 'BATP', 5: 'NTC_BMS', 6: 'NTC_CHG'}, 'B6B-XH-A(LF)(SN)', 'JST',
  '3S pack: 1=cell- 2=tap1 3=tap2 4=pack+ 5/6=10k NTCs to BAT0', pos=(78, 4.5, 0))
# BQ77915 protector (3S) – low-side FETs, system ground = PACK- = GND
near('U1')
P('U1', ('trx', 'BQ77915'), 'Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm', 'BQ7791502PWR',
  {'VDD': 'BMS_VDD', 'AVDD': 'BMS_AVDD', 'VC5': 'BMS_VC3', 'VC4': 'BMS_VC3', 'VC3': 'BMS_VC3', 'VC2': 'BMS_VC2', 'VC1': 'BMS_VC1',
   'VC0': 'BMS_VC0', 'VSS': 'BAT0', 'SRP': 'BMS_SRP', 'SRN': 'BMS_SRN', 'DSG': 'BMS_DSG', 'CHG': 'BMS_CHG', 'LD': 'BMS_LD',
   'LPWR': None, 'CBI': 'BAT0', 'OCDP': 'BMS_OCDP', 'TS': 'NTC_BMS', 'VTB': 'BMS_VTB', 'CCFG': 'BAT0', 'CBO': None,
   'PRES': 'BMS_PRES', 'CTRC': 'BAT0', 'CTRD': 'BAT0'},
  'BQ7791502PWR', 'Texas Instruments', '3S–5S Li-ion protector, 4.20 V OV, autonomous balancing', pos=(84, 15, 0))
R('R1', '1k', 'BATP', 'BMS_VDD'); C('C1', '1u', 'BMS_VDD', 'BAT0')
C('C2', '1u', 'BMS_AVDD', 'BAT0')
for i, (tap, vc) in enumerate([('BATP', 'BMS_VC3'), ('BAT2', 'BMS_VC2'), ('BAT1', 'BMS_VC1'), ('BAT0', 'BMS_VC0')]):
    R(f'R{2+i}', '33', tap, vc, size='1206', desc='Cell input filter 33 Ω 1206 (internal balancing)')
    C(f'C{3+i}', '1u', vc, 'BAT0')
R('R6', '5m', 'BAT0', 'BMS_SNS', size='2512', mpn='WSL2512R0050FEA', mfr='Vishay Dale', desc='Sense resistor 5 mΩ 1% 2512 1 W')
R('R7', '100', 'BAT0', 'BMS_SRP'); R('R8', '100', 'BMS_SNS', 'BMS_SRN'); C('C7', '100n', 'BMS_SRP', 'BMS_SRN')
# DSG FET: source at sense node, drain common; CHG FET: source at PACK- (GND), drain common
P('Q1', ('Transistor_FET', 'AO3400A'), 'Package_TO_SOT_SMD:SOT-23', 'AO3400A', {'G': 'BMS_DSG_G', 'S': 'BMS_SNS', 'D': 'BMS_MID'},
  'AO3400A', 'Alpha & Omega', 'N-MOSFET 30 V 5.7 A (discharge)')
P('Q2', ('Transistor_FET', 'AO3400A'), 'Package_TO_SOT_SMD:SOT-23', 'AO3400A', {'G': 'BMS_CHG_G', 'S': 'GND', 'D': 'BMS_MID'},
  'AO3400A', 'Alpha & Omega', 'N-MOSFET 30 V 5.7 A (charge)')
R('R9', '4.7k', 'BMS_DSG', 'BMS_DSG_G'); R('R10', '1M', 'BMS_DSG_G', 'BMS_SNS')
R('R11', '1k', 'BMS_CHG', 'BMS_CHG_G'); R('R12', '1M', 'BMS_CHG_G', 'GND')
R('R13', '470k', 'BMS_LD', 'GND', desc='LD to PACK-')
R('R14', '604k', 'BMS_OCDP', 'BAT0', desc='OCD delay 700/350 ms')
R('R15', '10k', 'BMS_VTB', 'NTC_BMS', desc='NTC pull-up 10k 1%')
R('R16', '10k', 'BMS_PRES', 'BMS_VDD', desc='PRES pull-up (NORMAL mode)')

# USB-C input + ESD
near('U2')
P('J2', ('Connector', 'USB_C_Receptacle_USB2.0_16P'), 'Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal', 'USB-C',
  {'VBUS': 'VBUS', 'GND': 'GND', 'CC1': 'USB_CC1', 'CC2': 'USB_CC2', 'D+': 'USB_DP', 'D-': 'USB_DM', 'SBU1': None, 'SBU2': None, 'SHIELD': 'GND'},
  'USB4105-GF-A', 'GCT', 'USB-C receptacle, USB 2.0, top mount', pos=(142.2, 15.5, 90))
R('R17', '5.1k', 'USB_CC1', 'GND'); R('R18', '5.1k', 'USB_CC2', 'GND')
P('U3', ('Power_Protection', 'USBLC6-2SC6'), 'Package_TO_SOT_SMD:SOT-23-6', 'USBLC6-2SC6',
  {'I/O1': 'USB_DP', 'I/O2': 'USB_DM', 'VBUS': 'VBUS', 'GND': 'GND'}, 'USBLC6-2SC6', 'STMicroelectronics', 'USB ESD protection')

# BQ25798 charger (3S, 1.5 MHz), SYS = VSYS main rail
P('U2', ('Battery_Management', 'BQ25798'), 'Package_DFN_QFN:Texas_RQM0029A_VQFN-29_4x4mm_P0.4mm', 'BQ25798RQMR',
  {'VBUS': 'VBUS', 'VAC1': 'VBUS', 'VAC2': 'VBUS', 'ACDRV1': 'GND', 'ACDRV2': 'GND', 'D-': 'USB_DM', 'D+': 'USB_DP',
   'SCL': 'I2C_SCL', 'SDA': 'I2C_SDA', '~{INT}': 'CHG_INT', '~{CE}': 'GND', '~{QON}': None, 'ILIM_HIZ': 'CHG_ILIM',
   'PROG': 'CHG_PROG', 'TS': 'CHG_TS', 'GND': 'GND', 'PMID': 'CHG_PMID', 'BTST1': 'CHG_BT1', 'SW1': 'CHG_SW1', 'SW2': 'CHG_SW2',
   'BTST2': 'CHG_BT2', 'STAT': 'CHG_STAT', 'REGN': 'CHG_REGN', 'SYS': 'VSYS', 'BAT': 'BATP', 'SDRV': 'CHG_SDRV', 'BATP': 'CHG_BATP'},
  'BQ25798RQMR', 'Texas Instruments', 'I2C 1–4S 5 A buck-boost charger, USB-C input', pos=(128, 14, 0))
C('C8', '10u', 'VBUS', 'GND'); C('C9', '10u', 'VBUS', 'GND'); C('C10', '100n', 'VBUS', 'GND')
for i in range(3): C(f'C{11+i}', '10u', 'CHG_PMID', 'GND')
C('C14', '100n', 'CHG_PMID', 'GND')
for i in range(4): C(f'C{15+i}', '10u', 'VSYS', 'GND')
C('C19', '100n', 'VSYS', 'GND')
C('C20', '10u', 'BATP', 'GND'); C('C21', '10u', 'BATP', 'GND')
C('C22', '47n', 'CHG_BT1', 'CHG_SW1', mpn='GRM21BR71H473KA01L', desc='47 nF 50 V X7R 0805')
C('C23', '47n', 'CHG_BT2', 'CHG_SW2', mpn='GRM21BR71H473KA01L', desc='47 nF 50 V X7R 0805')
C('C24', '4.7u', 'CHG_REGN', 'GND')
L('L1', '1u', 'CHG_SW1', 'CHG_SW2', 'Inductor_SMD:L_Bourns_SRN6045TA', 'SRN6045TA-1R0Y', 'Bourns', 'Power inductor 1.0 µH ~8 A 6x6 mm')
C('C25', '1n', 'CHG_SDRV', 'GND')
R('R19', '100', 'CHG_BATP', 'BATP', desc='BATP series 100 Ω')
R('R20', '10.5k', 'CHG_PROG', 'GND', mpn='RC0805FR-0710K5L', desc='PROG: 3S, 1.5 MHz')
R('R21', '10k', 'CHG_REGN', 'CHG_ILIM'); R('R22', '21k', 'CHG_ILIM', 'GND', mpn='RC0805FR-0721KL', desc='ILIM ≈3 A')
R('R23', '5.23k', 'CHG_REGN', 'CHG_TS', mpn='RC0805FR-075K23L', desc='TS RT1 (JEITA, 103AT)')
R('R24', '30.1k', 'CHG_TS', 'GND', mpn='RC0805FR-0730K1L', desc='TS RT2')
R('R25', '0', 'CHG_TS', 'NTC_CHG', mpn='RC0805JR-070RL', desc='0 Ω link to pack NTC (fit) ')
R('R26', '10k', 'CHG_STAT', 'LED_CHG_K')
P('D1', ('Device', 'LED'), 'LED_SMD:LED_0805_2012Metric', 'CHG', {1: 'LED_CHG_K', 2: '+3V3'}, 'LTST-C171KRKT', 'Lite-On', 'Red LED 0805 (charging)')
R('R27', '10k', 'CHG_INT', '+3V3')

# Main power switch: VSYS -> VRAD (P-FET, slide switch pulls gate)
near('Q3')
P('Q3', ('Transistor_FET', 'AO3401A'), 'Package_TO_SOT_SMD:SOT-23', 'AO3401A', {'G': 'PWR_G', 'S': 'VSYS', 'D': 'VRAD'},
  'AO3401A', 'Alpha & Omega', 'P-MOSFET −30 V −4 A (power switch)', nr='SW1')
R('R28', '100k', 'VSYS', 'PWR_G'); R('R29', '10k', 'PWR_G', 'PWR_SW')
P('SW1', ('Switch', 'SW_SPDT'), 'Button_Switch_SMD:SW_SPDT_CK_JS102011SAQN', 'POWER', {1: None, 2: 'PWR_SW', 3: 'GND'},
  'JS102011SAQN', 'C&K', 'Slide switch SPDT (power)', pos=(86, 71.5, 0))
C('C26', '22u', 'VRAD', 'GND'); R('R30', '100k', 'VRAD', 'VRAD_SENSE'); R('R31', '22k', 'VRAD_SENSE', 'GND'); C('C27', '100n', 'VRAD_SENSE', 'GND')

# 5 V buck (digital), 3.3 V and 1.8 V LDOs
near('U4')
P('U4', ('Regulator_Switching', 'AP63205WU'), 'Package_TO_SOT_SMD:TSOT-23-6', 'AP63205WU-7',
  {'IN': 'VRAD', 'EN': 'VRAD', 'GND': 'GND', 'SW': 'BUCK5_SW', 'BST': 'BUCK5_BST', 'FB': '+5V'},
  'AP63205WU-7', 'Diodes Inc', '3.8–32 V in, 5 V 2 A buck', pos=(74, 68, 0))
C('C28', '10u', 'VRAD', 'GND'); C('C29', '100n', 'BUCK5_BST', 'BUCK5_SW')
L('L2', '4.7u', 'BUCK5_SW', '+5V', 'Inductor_SMD:L_Bourns_SRN6045TA', 'SRN6045TA-4R7M', 'Bourns', 'Power inductor 4.7 µH 4 A')
C('C30', '22u', '+5V', 'GND'); C('C31', '22u', '+5V', 'GND')
P('U5', ('Regulator_Linear', 'AP2112K-3.3'), 'Package_TO_SOT_SMD:SOT-23-5', 'AP2112K-3.3TRG1',
  {'VIN': '+5V', 'EN': '+5V', 'GND': 'GND', 'NC': None, 'VOUT': '+3V3'}, 'AP2112K-3.3TRG1', 'Diodes Inc', 'LDO 3.3 V 600 mA (digital)')
C('C32', '1u', '+5V', 'GND'); C('C33', '4.7u', '+3V3', 'GND')
P('U6', ('Regulator_Linear', 'AP2112K-1.8'), 'Package_TO_SOT_SMD:SOT-23-5', 'AP2112K-1.8TRG1',
  {'VIN': '+3V3', 'EN': '+3V3', 'GND': 'GND', 'NC': None, 'VOUT': '+1V8'}, 'AP2112K-1.8TRG1', 'Diodes Inc', 'LDO 1.8 V (codec core)')
C('C34', '1u', '+1V8', 'GND')
# analog rails
near('U7')
P('U7', ('Regulator_Linear', 'ADP7142ARDZ'), 'Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.29x3mm', 'ADP7142ARDZ-R7',
  {'VIN': 'VRAD', 'EN': 'VRAD', 'GND': 'GND', 'VOUT': 'A8V', 'SENSE/ADJ': 'A8V_ADJ', 'SS': 'A8V_SS'},
  'ADP7142ARDZ-R7', 'Analog Devices', '40 V low-noise LDO, adj → 8.0 V', pos=(60, 70, 0))
R('R32', '56k', 'A8V', 'A8V_ADJ'); R('R33', '10k', 'A8V_ADJ', 'GND'); C('C35', '10n', 'A8V_SS', 'GND')
C('C36', '10u', 'VRAD', 'GND'); C('C37', '10u', 'A8V', 'GND')
P('U8', ('Regulator_Linear', 'ADP7142ARDZ-5.0'), 'Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.29x3mm', 'ADP7142ARDZ-5.0-R7',
  {'VIN': 'VRAD', 'EN': 'VRAD', 'GND': 'GND', 'VOUT': 'A5V', 'SENSE/ADJ': 'A5V', 'SS': 'A5V_SS'},
  'ADP7142ARDZ-5.0-R7', 'Analog Devices', 'Low-noise LDO 5.0 V (analog)', nr='U7')
C('C38', '10n', 'A5V_SS', 'GND', nr='U7'); C('C39', '10u', 'A5V', 'GND', nr='U7')
P('U9', ('Regulator_Linear', 'AP2112K-3.3'), 'Package_TO_SOT_SMD:SOT-23-5', 'AP2112K-3.3TRG1',
  {'VIN': 'A5V', 'EN': 'A5V', 'GND': 'GND', 'NC': None, 'VOUT': 'A3V3'}, 'AP2112K-3.3TRG1', 'Diodes Inc', 'LDO 3.3 V (LO + TCXO only)', nr='Y1')
C('C40', '1u', 'A5V', 'GND', nr='Y1'); C('C41', '4.7u', 'A3V3', 'GND', nr='Y1')
# PA supply: 7.5 V buck, only enabled on transmit
near('U10')
P('U10', ('Regulator_Switching', 'LMR33630ADDA'), 'Package_SO:Texas_HSOP-8-1EP_3.9x4.9mm_P1.27mm_ThermalVias', 'LMR33630ADDAR',
  {'VIN': 'VRAD', 'EN': 'PA_EN', 'VCC': 'PAB_VCC', 'GND': 'GND', 'BOOT': 'PAB_BOOT', 'SW': 'PAB_SW', 'FB': 'PAB_FB', 'PG': None},
  'LMR33630ADDAR', 'Texas Instruments', '36 V 3 A buck, 400 kHz → VPA 7.5 V (TX only)', pos=(44, 24, 0))
C('C42', '10u', 'VRAD', 'GND'); C('C43', '10u', 'VRAD', 'GND'); C('C44', '100n', 'VRAD', 'GND')
C('C45', '1u', 'PAB_VCC', 'GND'); C('C46', '100n', 'PAB_BOOT', 'PAB_SW')
L('L3', '6.8u', 'PAB_SW', 'VPA', 'Inductor_SMD:L_Bourns_SRP7028A_7.3x6.6mm', 'SRP7028A-6R8M', 'Bourns', 'Power inductor 6.8 µH 5 A')
R('R34', '100k', 'VPA', 'PAB_FB'); R('R35', '15.4k', 'PAB_FB', 'GND', mpn='RC0805FR-0715K4L')
C('C47', '22u', 'VPA', 'GND'); C('C48', '22u', 'VPA', 'GND'); C('C49', '47u', 'VPA', 'GND')
R('R36', '100k', 'PA_EN', 'GND', desc='PA buck off by default')
# T/R switching: TX12V (PIN bias) and RX5V (LNA)
near('Q4')
P('Q4', ('Transistor_FET', 'AO3401A'), 'Package_TO_SOT_SMD:SOT-23', 'AO3401A', {'G': 'TXSW_G', 'S': 'VRAD', 'D': 'TX12V'},
  'AO3401A', 'Alpha & Omega', 'P-MOSFET (TX12V switch)', pos=(32, 27, 0))
P('Q5', ('Transistor_FET', '2N7002'), 'Package_TO_SOT_SMD:SOT-23', '2N7002', {'G': 'TX_EN', 'S': 'GND', 'D': 'TXSW_N'},
  '2N7002-7-F', 'Diodes Inc', 'N-MOSFET (TX switch driver)')
R('R37', '47k', 'VRAD', 'TXSW_G'); R('R38', '10k', 'TXSW_G', 'TXSW_N'); R('R39', '100k', 'TX_EN', 'GND')
near('Q6')
P('Q6', ('Transistor_FET', 'AO3401A'), 'Package_TO_SOT_SMD:SOT-23', 'AO3401A', {'G': 'RXSW_G', 'S': 'A5V', 'D': 'RX5V'},
  'AO3401A', 'Alpha & Omega', 'P-MOSFET (RX5V switch)', pos=(44, 52, 0))
P('Q7', ('Transistor_FET', '2N7002'), 'Package_TO_SOT_SMD:SOT-23', '2N7002', {'G': 'RX_EN', 'S': 'GND', 'D': 'RXSW_N'},
  '2N7002-7-F', 'Diodes Inc', 'N-MOSFET (RX switch driver)')
R('R40', '47k', 'A5V', 'RXSW_G'); R('R41', '10k', 'RXSW_G', 'RXSW_N'); R('R42', '100k', 'RX_EN', 'GND')
C('C50', '1u', 'RX5V', 'GND')

# =================================================================== SHEET: antenna / LPF / TR
sheet('antenna', 'J3')
P('J3', ('Connector', 'Conn_Coaxial'), 'Connector_Coaxial:SMA_Molex_73251-1153_EdgeMount_Horizontal', 'ANT SMA',
  {1: 'ANT', 2: 'GND'}, '0732511153', 'Molex', 'SMA edge-mount jack 50 Ω', pos=(4.6, 37, 0))
C('C51', '22p', 'ANT', 'GND', nr='J3')
L('L4', '68n', 'ANT', 'LPF1', FP_L1515, '1515SQ-68NJEB', desc='Air-core 68 nH 1515SQ (LPF)')
C('C52', '39p', 'LPF1', 'GND')
L('L5', '82n', 'LPF1', 'LPF2', FP_L1515, '1515SQ-82NJEB', desc='Air-core 82 nH 1515SQ (LPF)')
C('C53', '39p', 'LPF2', 'GND')
L('L6', '68n', 'LPF2', 'LPF3', FP_L1515, '1515SQ-68NJEB', desc='Air-core 68 nH 1515SQ (LPF)')
C('C54', '22p', 'LPF3', 'GND')
C('C55', '1n', 'LPF3', 'TR_NODE')
# TX branch: PIN D1 series, bias from TX12V
P('D2', ('Device', 'D'), 'Diode_SMD:D_SOD-323', 'BAR64-03W', {1: 'TR_NODE', 2: 'TR_PA'}, 'BAR6403WE6327HTSA1', 'Infineon', 'PIN diode (TX series)')
C('C56', '1n', 'PA_OUT', 'TR_PA')
L('L7', '330n', 'TR_PA', 'TR_BIAS', FP_L1008, '1008CS-331XJLC', desc='RF choke 330 nH 1008')
R('R43', '470', 'TR_BIAS', 'TX12V', size='2512', mpn='RC2512FK-07470RL', desc='PIN bias 470 Ω 1 W 2512 (15–23 mA)')
C('C57', '1n', 'TR_BIAS', 'GND')
# RX branch: lumped lambda/4 + shunt PIN
C('C58', '22p', 'TR_NODE', 'GND')
L('L8', '56n', 'TR_NODE', 'TR_RX', FP_L1515, '1515SQ-56NJEB', desc='Air-core 56 nH (λ/4 at 146 MHz)')
C('C59', '22p', 'TR_RX', 'GND')
P('D3', ('Device', 'D'), 'Diode_SMD:D_SOD-323', 'BAR64-03W', {1: 'GND', 2: 'TR_RX'}, 'BAR6403WE6327HTSA1', 'Infineon', 'PIN diode (RX shunt)')
C('C60', '1n', 'TR_RX', 'RX_RF')

# =================================================================== SHEET: receive
sheet('receive', 'U11')
def bpf2m(pfx, nin, nout, r0, c0, l0):
    """3-pole top-C coupled 2 m BPF: returns next indices."""
    nodes = [f'{pfx}1', f'{pfx}2', f'{pfx}3']
    C(f'C{c0}', '3.3p', nin, nodes[0]); C(f'C{c0+1}', '1p', nodes[0], nodes[1]); C(f'C{c0+2}', '1p', nodes[1], nodes[2]); C(f'C{c0+3}', '3.3p', nodes[2], nout)
    for i, n in enumerate(nodes):
        L(f'L{l0+i}', '47n', n, 'GND', FP_L1515, '1515SQ-47NJEB', desc='Air-core 47 nH (BPF resonator)')
        C(f'C{c0+4+i}', '12p', n, 'GND')
        TRIM(f'VC{r0+i}', n, 'GND')
    return c0 + 7, l0 + 3, r0 + 3
c, l, vc = bpf2m('RXBPF', 'RX_RF', 'LNA_IN', 1, 61, 9)      # C61..C67, L9..L11, VC1..VC3
P('U11', ('RF_Amplifier', 'SPF5189Z'), 'Package_TO_SOT_SMD:SOT-89-3', 'SPF5189Z', {1: 'LNA_IN_DC', 2: 'GND', 3: 'LNA_OUT'},
  'SPF5189ZSR', 'Qorvo', 'LNA 50–4000 MHz, 0.6 dB NF', pos=(46, 62, 0))
C('C68', '1n', 'LNA_IN', 'LNA_IN_DC')
L('L12', '470n', 'LNA_OUT', 'LNA_V', FP_L1008, '1008CS-471XJLC', desc='RF choke 470 nH')
C('C69', '1n', 'LNA_V', 'GND'); R('R44', '10', 'RX5V', 'LNA_V')
C('C70', '1n', 'LNA_OUT', 'LNA_ATT')
R('R45', '300', 'LNA_ATT', 'GND'); R('R46', '18', 'LNA_ATT', 'MIXR_RF'); R('R47', '300', 'MIXR_RF', 'GND')
P('U12', ('trx', 'ADE-1'), 'RF_Mini-Circuits:Mini-Circuits_CD636_H4.11mm', 'ADE-1+',
  {'LO': 'LO_RX', 'RF': 'MIXR_RF', 'IF': 'MIXR_IF', 'GND': 'GND'}, 'ADE-1+', 'Mini-Circuits', 'Level-7 DBM 0.5–500 MHz', pos=(56, 62, 270))
# diplexer + IF amp
near('U13')
C('C71', '22p', 'MIXR_IF', 'DPX_T'); R('R48', '51', 'DPX_T', 'GND')
L('L13', '1u', 'MIXR_IF', 'DPX_S', FP_L1008, '1008CS-102XJLC', desc='1.0 µH 1008 (diplexer)')
C('C72', '39p', 'DPX_S', 'IFA_IN')
P('U13', ('trx', 'ERA-5'), 'trx:MiniCircuits_MicroX', 'ERA-5+', {'IN': 'IFA_IN', 'OUT': 'IFA_OUT', 'GND': 'GND'},
  'ERA-5+', 'Mini-Circuits', 'MMIC amp DC–4 GHz +20 dB (IF amp)', pos=(68, 62, 0))
L('L14', '10u', 'IFA_OUT', 'IFA_V', FP_L1008, '1008PS-103KRB', desc='RF choke 10 µH 1008')
R('R49', '47', 'IFA_V', 'A8V', size='1206', desc='ERA-5 bias 47 Ω 1206'); C('C73', '10n', 'IFA_V', 'GND')
C('C74', '10n', 'IFA_OUT', 'IFF1')
def iff(pfx, nin, nout, c0, l0, v0):
    L(f'L{l0}', '1u', nin, 'GND', FP_L1008, '1008CS-102XJLC', desc='1.0 µH 1008 (IF BPF)')
    C(f'C{c0}', '27p', nin, 'GND'); TRIM(f'VC{v0}', nin, 'GND')
    C(f'C{c0+1}', '4.7p', nin, nout)
    L(f'L{l0+1}', '1u', nout, 'GND', FP_L1008, '1008CS-102XJLC', desc='1.0 µH 1008 (IF BPF)')
    C(f'C{c0+2}', '27p', nout, 'GND'); TRIM(f'VC{v0+1}', nout, 'GND')
iff('IFF', 'IFF1', 'IF_RX', 75, 15, 4)   # C75..77, L15..16, VC4..5

# =================================================================== SHEET: LO and IQ
sheet('lo_iq', 'U14')
P('Y1', ('trx', 'TCXO_4pin'), 'Oscillator:Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm', '25 MHz TCXO',
  {'VC': None, 'GND': 'GND', 'OUT': 'TCXO_OUT', 'VCC': 'A3V3'}, 'ECS-TXO-3225MV-250-TR', 'ECS', 'TCXO 25 MHz ±0.5 ppm 3.3 V clipped sine', pos=(70, 40, 0))
C('C78', '100n', 'A3V3', 'GND', nr='Y1')
C('C79', '10n', 'TCXO_OUT', 'SI_XA', nr='Y1')
P('U14', ('Oscillator', 'Si5351A-B-GT'), 'Package_SO:MSOP-10_3x3mm_P0.5mm', 'SI5351A-B-GTR',
  {'XA': 'SI_XA', 'XB': None, 'SCL': 'I2C_SCL', 'SDA': 'I2C_SDA', 'VDD': 'A3V3', 'GND': 'GND', 'VDDO': 'A3V3',
   'CLK0': 'SI_CLK0', 'CLK1': 'SI_CLK1', 'CLK2': 'SI_CLK2'}, 'SI5351A-B-GTR', 'Skyworks', '3-output clock generator (LO)', pos=(70, 31, 0))
C('C80', '100n', 'A3V3', 'GND'); C('C81', '1u', 'A3V3', 'GND')
# LO buffer: 6 dB pad -> ERA-5 -> 3 dB pad -> resistive splitter
R('R50', '33', 'SI_CLK0', 'LOB_A')
R('R51', '150', 'LOB_A', 'GND'); R('R52', '39', 'LOB_A', 'LOB_B'); R('R53', '150', 'LOB_B', 'GND')
C('C82', '1n', 'LOB_B', 'LOB_IN')
P('U15', ('trx', 'ERA-5'), 'trx:MiniCircuits_MicroX', 'ERA-5+', {'IN': 'LOB_IN', 'OUT': 'LOB_OUT', 'GND': 'GND'},
  'ERA-5+', 'Mini-Circuits', 'MMIC amp (LO buffer)', pos=(60, 31, 0))
L('L17', '470n', 'LOB_OUT', 'LOB_V', FP_L1008, '1008CS-471XJLC', desc='RF choke 470 nH')
R('R54', '47', 'LOB_V', 'A8V', size='1206', desc='ERA-5 bias 47 Ω'); C('C83', '10n', 'LOB_V', 'GND')
C('C84', '1n', 'LOB_OUT', 'LOS')
R('R55', '16.5', 'LOS', 'LO_RX', mpn='RC0805FR-0716R5L'); R('R56', '16.5', 'LOS', 'LO_TX', mpn='RC0805FR-0716R5L')
# QSD / QSE
near('U16')
P('U16', ('Analog_Switch', 'SN74CBT3253'), 'Package_SO:TSSOP-16_4.4x5mm_P0.65mm', 'SN74CBT3253PWR',
  {'1A': 'QSD_IN', '2A': 'QSE_OUT', 'S0': 'CLK_I', 'S1': 'CLK_Q', '1~{OE}': 'RX_OE', '2~{OE}': 'TX_OE', 'VCC': 'A5V', 'GND': 'GND',
   '1B1': 'QSD0', '1B2': 'QSD90', '1B3': 'QSD180', '1B4': 'QSD270', '2B1': 'QSE_IP', '2B2': 'QSE_QP', '2B3': 'QSE_IN', '2B4': 'QSE_QN'},
  'SN74CBT3253PWR', 'Texas Instruments', 'Dual 1:4 FET bus switch (Tayloe QSD/QSE)', pos=(82, 46, 0))
C('C85', '100n', 'A5V', 'GND')
R('R58', '33', 'SI_CLK1', 'CLK_I'); R('R59', '33', 'SI_CLK2', 'CLK_Q')
R('R60', '10k', 'RX_OE', '+3V3'); R('R61', '10k', 'TX_OE', '+3V3')
C('C86', '100n', 'IF_RX', 'QSD_IN')
R('R62', '10k', 'QSD_IN', 'QSD_BIAS'); R('R63', '10k', 'A5V', 'QSD_BIAS'); R('R64', '10k', 'QSD_BIAS', 'GND'); C('C87', '10u', 'QSD_BIAS', 'GND')
for i, n in enumerate(['QSD0', 'QSD90', 'QSD180', 'QSD270']):
    C(f'C{88+i}', '47n', n, 'GND')
for i, (n, m) in enumerate([('QSD0', 'COD_IN1LP'), ('QSD180', 'COD_IN1LM'), ('QSD90', 'COD_IN1RP'), ('QSD270', 'COD_IN1RM')]):
    C(f'C{92+i}', '1u', n, m)
for i, (n, m) in enumerate([('COD_LOP', 'QSE_IP'), ('COD_ROP', 'QSE_QP'), ('COD_LOM', 'QSE_IN'), ('COD_ROM', 'QSE_QN')]):
    R(f'R{65+i}', '47', n, m)
C('C96', '100n', 'QSE_OUT', 'TXIF_IN')
# TX IF filter -> TX mixer
near('U17')
iff('TXF', 'TXIF_IN', 'TXIF_OUT', 97, 18, 6)   # C97..99, L18..19, VC6..7
P('U17', ('trx', 'ADE-1'), 'RF_Mini-Circuits:Mini-Circuits_CD636_H4.11mm', 'ADE-1+',
  {'LO': 'LO_TX', 'RF': 'MIXT_RF', 'IF': 'TXIF_OUT', 'GND': 'GND'}, 'ADE-1+', 'Mini-Circuits', 'Level-7 DBM (TX up-mixer)', pos=(70, 12, 0))

# =================================================================== SHEET: transmit
sheet('transmit', 'U18')
c, l, vc = bpf2m('TXBPF', 'MIXT_RF', 'DRV1_IN', 8, 100, 20)  # C100..106, L20..22, VC8..10
P('U18', ('trx', 'ERA-5'), 'trx:MiniCircuits_MicroX', 'ERA-5+', {'IN': 'DRV1_IN_DC', 'OUT': 'DRV1_OUT', 'GND': 'GND'},
  'ERA-5+', 'Mini-Circuits', 'MMIC amp (TX pre-driver)', pos=(47.5, 12, 0))
C('C107', '1n', 'DRV1_IN', 'DRV1_IN_DC')
L('L23', '470n', 'DRV1_OUT', 'DRV1_V', FP_L1008, '1008CS-471XJLC', desc='RF choke 470 nH')
R('R69', '39', 'DRV1_V', 'VPA', size='1206', desc='ERA-5 bias 39 Ω 1206 from VPA (TX only)'); C('C108', '10n', 'DRV1_V', 'GND')
C('C109', '1n', 'DRV1_OUT', 'DRV_ATT')
R('R70', '300', 'DRV_ATT', 'GND'); R('R71', '18', 'DRV_ATT', 'DRV2_IN'); R('R72', '300', 'DRV2_IN', 'GND')
# RD01MUS2B driver (Mitsubishi AN-VHF-055 values as starting point)
near('Q8')
P('Q8', ('trx', 'RD01MUS2B'), 'Package_TO_SOT_SMD:SOT-89-3', 'RD01MUS2B-T113', {'G': 'Q8_G', 'S': 'GND', 'D': 'Q8_D'},
  'RD01MUS2B-T113', 'Mitsubishi Electric', 'RF MOSFET 7.2 V 1 W VHF/UHF (driver)', pos=(37.5, 12, 0))
C('C110', '160p', 'DRV2_IN', 'Q8_M1'); C('C111', '36p', 'Q8_M1', 'GND')
L('L24', '40n', 'Q8_M1', 'Q8_GR', FP_L1008HQ, '1008HQ-39NXGLB', desc='39 nH 1008HQ air-core ceramic')
R('R73', '100', 'Q8_GR', 'Q8_G', desc='Gate stopper 100 Ω')
R('R74', '4.7k', 'VGG1', 'Q8_G'); C('C112', '22n', 'VGG1', 'GND')
L('L25', '220n', 'Q8_D', 'VPA_D1', FP_L1008, '1008CS-221XJLC', desc='Drain choke 220 nH')
C('C113', '1n', 'VPA_D1', 'GND'); C('C114', '22n', 'VPA_D1', 'GND'); R('R75', '0', 'VPA_D1', 'VPA', mpn='RC0805JR-070RL', desc='0 Ω (Idd measurement point)')
C('C115', '22p', 'Q8_D', 'GND')
L('L26', '40n', 'Q8_D', 'Q8_M2', FP_L1008HQ, '1008HQ-39NXGLB', desc='39 nH 1008HQ')
C('C116', '27p', 'Q8_M2', 'GND'); C('C117', '430p', 'Q8_M2', 'PA_IN', pos=(32, 9, 180))
# RD07MUS2B PA (Mitsubishi 135–175 MHz EVB as starting point)
near('Q9')
P('Q9', ('trx', 'RD07MUS2B'), 'trx:Mitsubishi_SLP_RD07', 'RD07MUS2B-T612', {'G': 'Q9_G', 'S': 'GND', 'D': 'Q9_D'},
  'RD07MUS2B-T612', 'Mitsubishi Electric', 'RF MOSFET 7.2 V 7 W VHF/UHF (PA)', pos=(13, 14, 270))
C('C118', '100p', 'PA_IN', 'Q9_M1', pos=(28, 9, 180)); C('C119', '62p', 'Q9_M1', 'GND', pos=(26, 5.5, 90))
L('L27', '5n', 'Q9_M1', 'Q9_M2', FP_AIR, 'hand-wound', '', '≈5 nH: 2 t 0.4 mm on 1.7 mm former (see notes)', pos=(23, 9, 180))
C('C120', '22p', 'Q9_M2', 'GND', pos=(19.5, 5.5, 90))
R('R76', '2.2', 'Q9_M2', 'Q9_G', size='1206', mpn='RC1206FR-072R2L', desc='Gate series 2.2 Ω (stability)', pos=(16.5, 9, 180))
R('R77', '4.7k', 'VGG2', 'Q9_G'); C('C121', '1n', 'VGG2', 'GND'); C('C122', '22n', 'VGG2', 'GND')
L('L28', '22n', 'Q9_D', 'VPA_D2', FP_AIR, 'hand-wound', '', 'Drain feed ≈22 nH: 6 t 0.4 mm on 1.7 mm former', pos=(6.5, 19.5, 180))
C('C123', '1n', 'VPA_D2', 'GND'); C('C124', '22n', 'VPA_D2', 'GND'); C('C125', '22u', 'VPA_D2', 'GND')
R('R78', '0', 'VPA_D2', 'VPA', size='1206', mpn='RC1206JR-070RL', desc='0 Ω 1206 (Idd measurement point)')
L('L29', '5n', 'Q9_D', 'Q9_O1', FP_AIR, 'hand-wound', '', '≈5 nH: 2 t 0.4 mm on 1.7 mm former', pos=(13, 21.5, 90))
C('C126', '22p', 'Q9_O1', 'GND', pos=(17, 25.5, 90))
L('L30', '12n', 'Q9_O1', 'Q9_O2', FP_AIR, 'hand-wound', '', '≈12 nH: 4 t 0.5 mm on 1.7 mm former', pos=(13, 28, 90))
C('C127', '43p', 'Q9_O2', 'GND', pos=(17, 30.5, 90)); C('C128', '20p', 'Q9_O2', 'GND', pos=(9, 30, 90))
C('C129', '100p', 'Q9_O2', 'PA_OUT', pos=(13, 34, 90))
# gate bias from VPA (exists only during TX)
near('RV1')
P('RV1', ('Device', 'R_Potentiometer_Trim'), 'Potentiometer_SMD:Potentiometer_Bourns_3314J_Vertical', '10k', {1: 'VGG_TOP', 2: 'VGG1', 3: 'GND'},
  '3314J-1-103E', 'Bourns', 'Trimmer 10k (driver Idq ≈ 40 mA)', pos=(27, 24, 0))
P('RV2', ('Device', 'R_Potentiometer_Trim'), 'Potentiometer_SMD:Potentiometer_Bourns_3314J_Vertical', '10k', {1: 'VGG_TOP', 2: 'VGG2', 3: 'GND'},
  '3314J-1-103E', 'Bourns', 'Trimmer 10k (PA Idq ≈ 250 mA)', pos=(21, 24, 0))
R('R79', '10k', 'VPA', 'VGG_TOP', desc='Bias divider top: VGG ≤ 2.5 V'); C('C130', '1u', 'VGG_TOP', 'GND')

# =================================================================== SHEET: MCU + codec + UI
sheet('mcu', 'U19')
mcu = {
    'PE2': 'SAI_MCK', 'PE3': 'SAI_SDB', 'PE4': 'SAI_FS', 'PE5': 'SAI_SCK', 'PE6': 'SAI_SDA',
    'PB6': 'I2C_SCL', 'PB7': 'I2C_SDA', 'PA5': 'LCD_SCK', 'PA7': 'LCD_SI', 'PA3': 'LCD_CS', 'PA4': 'SIDETONE',
    'PA11': 'USB_DM', 'PA12': 'USB_DP', 'PA13': 'SWDIO', 'PA14': 'SWCLK', 'PB3': 'SWO',
    'PH0': 'HSE_IN', 'PH1': 'HSE_OUT', 'NRST': 'NRST', 'BOOT0': 'BOOT0',
    'PD12': 'ENC_A', 'PD13': 'ENC_B', 'PD14': 'ENC_SW', 'PD0': 'BTN_MODE', 'PD1': 'BTN_FILT', 'PD4': 'PTT', 'PD5': 'KEY_DIT', 'PD6': 'KEY_DAH',
    'PB0': 'TX_EN', 'PB1': 'RX_EN', 'PE7': 'TX_OE', 'PE8': 'RX_OE', 'PE9': 'PA_EN', 'PE10': 'AMP_EN', 'PE11': 'COD_RST',
    'PE12': 'CHG_INT', 'PE13': 'PH_DET', 'PE14': 'LED_STAT', 'PC0': 'VRAD_SENSE',
    'VDD': '+3V3', 'VSS': 'GND', 'VBAT': '+3V3', 'VDDA': 'VDDA', 'VREF+': 'VDDA', 'VSSA': 'GND', 48: 'VCAP1', 73: 'VCAP2',
}
P('U19', ('MCU_ST_STM32H7', 'STM32H743VITx'), 'Package_QFP:LQFP-100_14x14mm_P0.5mm', 'STM32H743VIT6', mcu,
  'STM32H743VIT6', 'STMicroelectronics', 'Cortex-M7 480 MHz MCU (DSP)', pos=(110, 32, 0))
for i in range(6): C(f'C{131+i}', '100n', '+3V3', 'GND')
C('C137', '4.7u', '+3V3', 'GND'); C('C138', '2.2u', 'VCAP1', 'GND'); C('C139', '2.2u', 'VCAP2', 'GND')
FB('FB1', '+3V3', 'VDDA'); C('C140', '1u', 'VDDA', 'GND'); C('C141', '100n', 'VDDA', 'GND')
R('R80', '10k', 'BOOT0', 'GND'); C('C142', '100n', 'NRST', 'GND')
P('Y2', ('Device', 'Crystal_GND24'), 'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm', '25 MHz', {1: 'HSE_IN', 2: 'GND', 3: 'HSE_OUT', 4: 'GND'},
  'ABM8-25.000MHZ-B2-T', 'Abracon', 'Crystal 25 MHz 18 pF 3.2x2.5')
C('C143', '18p', 'HSE_IN', 'GND'); C('C144', '18p', 'HSE_OUT', 'GND')
R('R81', '4.7k', 'I2C_SCL', '+3V3'); R('R82', '4.7k', 'I2C_SDA', '+3V3')
P('J4', ('Connector_Generic', 'Conn_01x06'), 'Connector:Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical', 'SWD',
  {1: '+3V3', 2: 'SWDIO', 3: 'NRST', 4: 'SWCLK', 5: 'GND', 6: 'SWO'}, '', '', 'Tag-Connect TC2030-NL footprint (no part)')
R('R83', '1k', 'LED_STAT', 'LED_STAT_A')
P('D4', ('Device', 'LED'), 'LED_SMD:LED_0805_2012Metric', 'STAT', {1: 'GND', 2: 'LED_STAT_A'}, 'LTST-C171GKT', 'Lite-On', 'Green LED 0805')
# codec
near('U20')
P('U20', ('trx', 'TLV320AIC3104'), 'Package_DFN_QFN:Texas_RHB0032E_VQFN-32-1EP_5x5mm_P0.5mm_EP3.45x3.45mm_ThermalVias', 'TLV320AIC3104IRHBR',
  {'MCLK': 'SAI_MCK', 'BCLK': 'SAI_SCK', 'WCLK': 'SAI_FS', 'DIN': 'SAI_SDA', 'DOUT': 'SAI_SDB', 'DVSS': 'GND', 'IOVDD': '+3V3',
   'SCL': 'I2C_SCL', 'SDA': 'I2C_SDA', 'MIC1LP': 'COD_IN1LP', 'MIC1LM': 'COD_IN1LM', 'MIC1RP': 'COD_IN1RP', 'MIC1RM': 'COD_IN1RM',
   'MIC2L': 'COD_MIC', 'MICBIAS': 'MICBIAS', 'MIC2R': None, 'AVSS1': 'GND', 'DRVDD': 'AVDD_COD', 'HPLOUT': 'HP_L_DC',
   'HPLCOM': None, 'DRVSS': 'GND', 'HPRCOM': 'SPK_AUDIO', 'HPROUT': 'HP_R_DC', 'AVDD': 'AVDD_COD', 'AVSS2': 'GND',
   'LEFT_LOP': 'COD_LOP', 'LEFT_LOM': 'COD_LOM', 'RIGHT_LOP': 'COD_ROP', 'RIGHT_LOM': 'COD_ROM', 'RESET': 'COD_RST', 'DVDD': '+1V8', 'EP': 'GND'},
  'TLV320AIC3104IRHBR', 'Texas Instruments', 'Stereo codec, diff inputs/line outs, HP driver', pos=(91, 30, 0))
FB('FB2', '+3V3', 'AVDD_COD'); C('C145', '10u', 'AVDD_COD', 'GND'); C('C146', '100n', 'AVDD_COD', 'GND'); C('C147', '100n', 'AVDD_COD', 'GND')
C('C148', '100n', '+3V3', 'GND'); C('C149', '100n', '+1V8', 'GND'); C('C150', '1n', 'COD_RST', 'GND')
C('C151', '47u', 'HP_L_DC', 'HP_L'); C('C152', '47u', 'HP_R_DC', 'HP_R')
R('R84', '10k', 'HP_L', 'GND'); R('R85', '10k', 'HP_R', 'GND')
C('C153', '1u', 'MIC_SIG', 'COD_MIC'); R('R86', '2.2k', 'MICBIAS', 'MIC_SIG')
# headphone / mic / key jacks (right edge)
near('J5')
P('J5', ('Connector_Audio', 'AudioJack3_SwitchT'), 'Connector_Audio:Jack_3.5mm_CUI_SJ-3524-SMT_Horizontal', 'PHONES',
  {'T': 'HP_L', 'R': 'HP_R', 'S': 'GND', 'TN': 'PH_DET'}, 'SJ-3524-SMT-TR', 'Same Sky (CUI)', '3.5 mm stereo jack, tip switch (phones detect)', pos=(137.5, 30, 270))
R('R87', '100k', 'PH_DET', '+3V3')
P('J6', ('Connector_Audio', 'AudioJack3_SwitchT'), 'Connector_Audio:Jack_3.5mm_CUI_SJ-3524-SMT_Horizontal', 'MIC/PTT',
  {'T': 'MIC_SIG', 'R': 'PTT', 'S': 'GND', 'TN': 'MIC_INT'}, 'SJ-3524-SMT-TR', 'Same Sky (CUI)', '3.5 mm jack: T=mic, R=PTT; tip switch drops internal mic', pos=(137.5, 44, 270))
P('J7', ('Connector_Audio', 'AudioJack3_SwitchT'), 'Connector_Audio:Jack_3.5mm_CUI_SJ-3524-SMT_Horizontal', 'KEY',
  {'T': 'KEY_DIT_J', 'R': 'KEY_DAH_J', 'S': 'GND', 'TN': None}, 'SJ-3524-SMT-TR', 'Same Sky (CUI)', '3.5 mm jack: iambic paddle', pos=(137.5, 58, 270))
for i, (a, b) in enumerate([('KEY_DIT_J', 'KEY_DIT'), ('KEY_DAH_J', 'KEY_DAH')]):
    R(f'R{88+i}', '100', a, b); C(f'C{154+i}', '1n', b, 'GND')
P('MK1', ('Device', 'Microphone'), 'trx:Mic_Electret_9.7mm_Pads', 'Electret', {2: 'MIC_INT', 1: 'GND'},
  'CMA-4544PF-W', 'Same Sky (CUI)', 'Electret mic 9.7 mm (wire-lead or pad mount to lid)', pos=(88, 58, 0))
# speaker amp
near('U21')
P('U21', ('Amplifier_Audio', 'PAM8302AAS'), 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 'PAM8302AASCR',
  {'IN+': 'AMP_INP', 'IN-': 'AMP_INN', '~{SD}': 'AMP_EN', 'VDD': '+5V', 'GND': 'GND', 'NC': None, 'OUT+': 'SPK_P', 'OUT-': 'SPK_N'},
  'PAM8302AASCR', 'Diodes Inc', '2.5 W mono class-D', pos=(98, 56, 0))
C('C156', '1u', 'SPK_AUDIO', 'AMP_A'); R('R90', '10k', 'AMP_A', 'AMP_INP')
C('C157', '1u', 'SIDETONE', 'AMP_B'); R('R91', '22k', 'AMP_B', 'AMP_INP')
C('C158', '1u', 'GND', 'AMP_C'); R('R92', '10k', 'AMP_C', 'AMP_INN')
C('C159', '10u', '+5V', 'GND'); C('C160', '100n', '+5V', 'GND'); R('R93', '100k', 'AMP_EN', 'GND')
P('J8', ('Connector_Generic', 'Conn_01x02'), 'Connector_JST:JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical', 'SPEAKER',
  {1: 'SPK_P', 2: 'SPK_N'}, 'B2B-PH-K-S(LF)(SN)', 'JST', 'Speaker connector (4 Ω 2–3 W, 40–50 mm)')
# memory LCD FPC
near('J9')
P('J9', ('Connector_Generic', 'Conn_01x10'), 'Connector_FFC-FPC:Hirose_FH12-10S-0.5SH_1x10-1MP_P0.50mm_Horizontal', 'LCD FPC',
  {1: 'LCD_SCK', 2: 'LCD_SI', 3: 'LCD_CS', 4: 'GND', 5: '+3V3', 6: '+3V3', 7: '+3V3', 8: 'GND', 9: 'GND', 10: 'GND'},
  'FH12-10S-0.5SH(55)', 'Hirose', '10-pin 0.5 mm FPC for LS013B7DH03 (check contact side)', pos=(110, 7, 0))
C('C161', '1u', '+3V3', 'GND')
P('DS1', ('trx', 'LS013B7DH03'), '', 'LS013B7DH03', {}, 'LS013B7DH03', 'Sharp', '1.28" 128×128 memory LCD (mounts in lid, plugs into J9)')
# controls
near('SW2')
P('SW2', ('Device', 'RotaryEncoder_Switch'), 'Rotary_Encoder:RotaryEncoder_Alps_EC11E-Switch_Vertical_H20mm', 'TUNE',
  {'A': 'ENC_A', 'B': 'ENC_B', 'C': 'GND', 'S1': 'ENC_SW', 'S2': 'GND'}, 'PEC11R-4215F-S0024', 'Bourns', 'Encoder 24 PPR with push switch', pos=(104, 49, 0))
for i, n in enumerate(['ENC_A', 'ENC_B', 'ENC_SW']):
    R(f'R{94+i}', '10k', n, '+3V3'); C(f'C{162+i}', '10n', n, 'GND')
for i, (ref, n, xy) in enumerate([('SW3', 'BTN_MODE', (96, 66)), ('SW4', 'BTN_FILT', (107, 66)), ('SW5', 'PTT', (118, 66))]):
    P(ref, ('Switch', 'SW_Push'), 'Button_Switch_THT:SW_PUSH_6mm_H13mm', ['MODE', 'FILTER', 'PTT'][i], {1: n, 2: 'GND'},
      'B3F-1052', 'Omron', '6 mm tact switch, tall actuator (check height vs lid)', pos=(xy[0], xy[1], 0))
    C(f'C{165+i}', '10n', n, 'GND', nr=ref)
for i, n in enumerate(['BTN_MODE', 'BTN_FILT', 'PTT', 'KEY_DIT', 'KEY_DAH']):
    R(f'R{97+i}', '10k', n, '+3V3')

# mounting holes
for i, (x, y) in enumerate([(5, 5), (141, 5), (5, 69), (141, 69)]):
    P(f'H{i+1}', ('Mechanical', 'MountingHole'), 'MountingHole:MountingHole_3.2mm_M3', 'M3', {}, '', '', 'M3 mounting hole', pos=(x, y, 0))

# power flags (schematic only)
sheet('power', '')
for i, n in enumerate(['GND', 'BAT0', 'BMS_VDD', 'VBUS', 'VRAD', '+5V', 'VPA']):
    P(f'#FLG{i+1:02d}', ('power', 'PWR_FLAG'), '', 'PWR_FLAG', {1: n})
P('#FLG10', ('power', 'PWR_FLAG'), '', 'PWR_FLAG', {1: 'TX12V'})
P('#FLG11', ('power', 'PWR_FLAG'), '', 'PWR_FLAG', {1: 'RX5V'})
sheet('mcu', '')
P('#FLG08', ('power', 'PWR_FLAG'), '', 'PWR_FLAG', {1: 'VDDA'})
P('#FLG09', ('power', 'PWR_FLAG'), '', 'PWR_FLAG', {1: 'AVDD_COD'})
# drop placeholder None entries
PARTS[:] = [p for p in PARTS if p is not None]
# de-duplicate (R6 helper produced once)
_seen = {}
for p in PARTS:
    assert p.ref not in _seen, f'duplicate ref {p.ref}'
    _seen[p.ref] = p
