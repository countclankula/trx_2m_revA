"""Generate project symbol library trx.kicad_sym and footprint library trx.pretty."""
import os
OUT = os.path.dirname(os.path.abspath(__file__)) + '/kicad'
os.makedirs(OUT + '/trx.pretty', exist_ok=True)

F = '(effects (font (size 1.27 1.27)))'

def sym(name, ref, left, right, top=(), bottom=(), w=None, fp='', desc='', kw='', h=None, tb=2.54):
    """left/right/top/bottom: lists of (num, name, type)."""
    n = max(len(left), len(right), 1)
    h = h or (n + 1) * 2.54
    if w is None:
        w = max(15.24, 2.54 * round((max([len(x[1]) for x in left] + [0]) + max([len(x[1]) for x in right] + [0])) * 0.9 / 2.54 + 4))
    hw = round(w / 2 / 2.54) * 2.54
    top_y = round(h / 2 / 2.54) * 2.54
    out = [f'(symbol "{name}" (exclude_from_sim no) (in_bom yes) (on_board yes)',
           f'(property "Reference" "{ref}" (at 0 {top_y + 2.54:.2f} 0) {F})',
           f'(property "Value" "{name}" (at 0 {-top_y - 2.54:.2f} 0) {F})',
           f'(property "Footprint" "{fp}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
           f'(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
           f'(property "Description" "{desc}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
           f'(symbol "{name}_0_1" (rectangle (start {-hw:.2f} {top_y:.2f}) (end {hw:.2f} {-top_y:.2f}) (stroke (width 0.254) (type default)) (fill (type background))))',
           f'(symbol "{name}_1_1"']
    def pin(num, nm, typ, x, y, ang):
        return f'(pin {typ} line (at {x:.2f} {y:.2f} {ang}) (length 2.54) (name "{nm}" {F}) (number "{num}" {F}))'
    for i, (num, nm, typ) in enumerate(left):
        out.append(pin(num, nm, typ, -hw - 2.54, top_y - 2.54 * (i + 1), 0))
    for i, (num, nm, typ) in enumerate(right):
        out.append(pin(num, nm, typ, hw + 2.54, top_y - 2.54 * (i + 1), 180))
    for i, (num, nm, typ) in enumerate(top):
        out.append(pin(num, nm, typ, -hw + tb * (i + 1), top_y + 2.54, 270))
    for i, (num, nm, typ) in enumerate(bottom):
        out.append(pin(num, nm, typ, -hw + tb * (i + 1), -top_y - 2.54, 90))
    out.append(')')
    out.append(')')
    return '\n'.join(out)

I, O, B, PW, PS = 'input', 'output', 'bidirectional', 'power_in', 'passive'
syms = []
syms.append(sym('TLV320AIC3104', 'U',
    [('1', 'MCLK', I), ('2', 'BCLK', B), ('3', 'WCLK', B), ('4', 'DIN', I), ('5', 'DOUT', O), ('8', 'SCL', I), ('9', 'SDA', B), ('31', 'RESET', I),
     ('10', 'MIC1LP', I), ('11', 'MIC1LM', I), ('12', 'MIC1RP', I), ('13', 'MIC1RM', I), ('14', 'MIC2L', I), ('16', 'MIC2R', I), ('15', 'MICBIAS', O)],
    [('19', 'HPLOUT', O), ('20', 'HPLCOM', O), ('23', 'HPROUT', O), ('22', 'HPRCOM', O), ('27', 'LEFT_LOP', O), ('28', 'LEFT_LOM', O),
     ('29', 'RIGHT_LOP', O), ('30', 'RIGHT_LOM', O)],
    top=[('7', 'IOVDD', PW), ('32', 'DVDD', PW), ('25', 'AVDD', PW), ('18', 'DRVDD', PW), ('24', 'DRVDD', PW)],
    bottom=[('6', 'DVSS', PW), ('17', 'AVSS1', PW), ('21', 'DRVSS', PW), ('26', 'AVSS2', PW), ('33', 'EP', PW)],
    w=45.72, tb=7.62, fp='Package_DFN_QFN:Texas_RHB0032E_VQFN-32-1EP_5x5mm_P0.5mm_EP3.45x3.45mm_ThermalVias', desc='Stereo audio codec'))
syms.append(sym('BQ77915', 'U',
    [('1', 'VDD', PW), ('2', 'AVDD', PS), ('3', 'VC5', I), ('4', 'VC4', I), ('5', 'VC3', I), ('6', 'VC2', I), ('7', 'VC1', I), ('8', 'VC0', I),
     ('9', 'VSS', PW), ('10', 'SRP', I), ('11', 'SRN', I)],
    [('12', 'DSG', O), ('13', 'CHG', O), ('14', 'LD', I), ('15', 'LPWR', O), ('16', 'CBI', I), ('17', 'OCDP', I), ('18', 'TS', I),
     ('19', 'VTB', O), ('20', 'CCFG', I), ('21', 'CBO', O), ('22', 'PRES', I), ('23', 'CTRC', I), ('24', 'CTRD', I)],
    w=20.32, fp='Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm', desc='3-5S Li-ion protector'))
syms.append(sym('ADE-1', 'U', [('3', 'RF', PS), ('6', 'LO', PS)], [('2', 'IF', PS)], bottom=[('1', 'GND', PS), ('4', 'GND', PS), ('5', 'GND', PS)],
    w=15.24, h=10.16, fp='RF_Mini-Circuits:Mini-Circuits_CD636_H4.11mm', desc='Double-balanced mixer'))
syms.append(sym('ERA-5', 'U', [('1', 'IN', PS)], [('3', 'OUT', PS)], bottom=[('2', 'GND', PS), ('4', 'GND', PS)], w=15.24, h=10.16,
    fp='trx:MiniCircuits_MicroX', desc='MMIC amplifier'))
syms.append(sym('RD01MUS2B', 'Q', [('1', 'G', I)], [('3', 'D', PS)], bottom=[('2', 'S', PS)], w=12.7, h=10.16, fp='Package_TO_SOT_SMD:SOT-89-3',
    desc='RF MOSFET 1 W 7.2 V'))
syms.append(sym('RD07MUS2B', 'Q', [('3', 'G', I)], [('1', 'D', PS)], bottom=[('2', 'S', PS)], w=12.7, h=10.16, fp='trx:Mitsubishi_SLP_RD07',
    desc='RF MOSFET 7 W 7.2 V'))
syms.append(sym('TCXO_4pin', 'Y', [('1', 'VC', I)], [('3', 'OUT', O)], top=[('4', 'VCC', PW)], bottom=[('2', 'GND', PW)], w=15.24, h=10.16,
    fp='Oscillator:Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm', desc='TCXO'))
syms.append(sym('LS013B7DH03', 'DS', [], [], w=15.24, desc='Sharp memory LCD (FPC to J9)'))
open(OUT + '/trx.kicad_sym', 'w').write('(kicad_symbol_lib (version 20241209) (generator "trx_gen") (generator_version "9.0")\n' + '\n'.join(syms) + '\n)\n')

# ---------------------------------------------------------------- footprints
def fp(name, body, desc, attr='smd'):
    txt = (f'(footprint "{name}" (version 20241229) (generator "trx_gen") (generator_version "9.0") (layer "F.Cu")\n'
           f'(descr "{desc}")\n(attr {attr})\n'
           '(property "Reference" "REF**" (at 0 -4 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))\n'
           f'(property "Value" "{name}" (at 0 4 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))\n'
           + body + '\n)\n')
    open(f'{OUT}/trx.pretty/{name}.kicad_mod', 'w').write(txt)

def smd(num, x, y, w, h, shape='rect'):
    return f'(pad "{num}" smd {shape} (at {x} {y}) (size {w} {h}) (layers "F.Cu" "F.Paste" "F.Mask"))'
def line_rect(x1, y1, x2, y2, layer, wd=0.12):
    return f'(fp_rect (start {x1} {y1}) (end {x2} {y2}) (stroke (width {wd}) (type solid)) (fill no) (layer "{layer}"))'

# Mini-Circuits Micro-X (VV105) – approximate land pattern, VERIFY against case drawing
fp('MiniCircuits_MicroX', '\n'.join([
    smd(1, -1.75, 0, 1.3, 0.75), smd(3, 1.75, 0, 1.3, 0.75), smd(2, 0, -1.75, 0.75, 1.3), smd(4, 0, 1.75, 0.75, 1.3),
    '(fp_circle (center 0 0) (end 1.1 0) (stroke (width 0.12) (type solid)) (fill no) (layer "F.SilkS"))',
    '(fp_text user "1" (at -2.9 0 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))',
    line_rect(-2.7, -2.7, 2.7, 2.7, 'F.CrtYd', 0.05)]), 'Mini-Circuits Micro-X VV105 (approximate – verify)')

# Mitsubishi SLP (RD07MUS2B) per AN-GEN-034: 1 Drain, 2 Source, 3 Gate
vias = []
for dx in (-1.0, 0, 1.0):
    for dy in (-1.4, 0, 1.4):
        vias.append(f'(pad "2" thru_hole circle (at {dx} {dy}) (size 0.7 0.7) (drill 0.4) (layers "*.Cu" "*.Mask") (zone_connect 2))')
fp('Mitsubishi_SLP_RD07', '\n'.join([
    smd(3, -2.6, 0, 0.8, 2.0), smd(2, 0, 0, 3.4, 4.7), smd(1, 2.6, 0, 0.8, 2.0)] + vias + [
    line_rect(-3.0, -2.45, 3.0, 2.45, 'F.Fab', 0.1),
    '(fp_line (start -3.4 -2.7) (end -3.4 2.7) (stroke (width 0.2) (type solid)) (layer "F.SilkS"))',
    '(fp_text user "G" (at -3.9 -2.0 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))',
    line_rect(-3.6, -2.9, 3.6, 2.9, 'F.CrtYd', 0.05)]), 'Mitsubishi SLP 6.0x4.9 (RD07MUS2B) with source thermal vias')

fp('AirCoil_Pads_P4.0mm', '\n'.join([smd(1, -2.0, 0, 1.6, 2.0), smd(2, 2.0, 0, 1.6, 2.0),
    '(fp_line (start -1.0 -1.4) (end 1.0 -1.4) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))',
    '(fp_line (start -1.0 1.4) (end 1.0 1.4) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))',
    line_rect(-3.0, -1.5, 3.0, 1.5, 'F.CrtYd', 0.05)]), 'Pads for a hand-wound air coil or 1008/1515 SMD inductor')

fp('Mic_Electret_9.7mm_Pads', '\n'.join([
    '(pad "1" thru_hole circle (at -1.27 0) (size 1.6 1.6) (drill 0.9) (layers "*.Cu" "*.Mask"))',
    '(pad "2" thru_hole rect (at 1.27 0) (size 1.6 1.6) (drill 0.9) (layers "*.Cu" "*.Mask"))',
    '(fp_circle (center 0 0) (end 4.85 0) (stroke (width 0.12) (type solid)) (fill no) (layer "F.SilkS"))',
    line_rect(-5.1, -5.1, 5.1, 5.1, 'F.CrtYd', 0.05)]), 'Electret capsule 9.7 mm, wire leads to pads', attr='through_hole')

for f in ('sym-lib-table', 'fp-lib-table'):
    pass
open(OUT + '/sym-lib-table', 'w').write('(sym_lib_table (version 7)\n  (lib (name "trx")(type "KiCad")(uri "${KIPRJMOD}/trx.kicad_sym")(options "")(descr "Project symbols"))\n)\n')
open(OUT + '/fp-lib-table', 'w').write('(fp_lib_table (version 7)\n  (lib (name "trx")(type "KiCad")(uri "${KIPRJMOD}/trx.pretty")(options "")(descr "Project footprints"))\n)\n')
print('ok')
