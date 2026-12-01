"""Per-sheet placement for the wired schematic. Coordinates in mm (y down).
Signal flows left to right; shunt parts hang below their node with ground at the bottom."""
G = 2.54


class Chain:
    """Horizontal signal chain helper: series parts on one row, shunts hanging below."""

    def __init__(self, S, x, y):
        self.S, self.x, self.y = S, x, y

    def wire(self, n=1):
        self.x += n * G
        return self

    def series(self, ref, left_net, gap=3):
        S = self.S
        S.horiz_pin_at(ref, left_net, self.x + gap * G, self.y)
        other = [n for n in S.parts[ref].pins.values() if n != left_net][0]
        self.x = S.pinxy(ref, other)[0]
        return self

    def block(self, ref, in_pin, out_pin, gap=2, rot=0, text=None, mirror=None):
        S = self.S
        S.place_pin_at(ref, in_pin, self.x + gap * G, self.y, rot, text=text, mirror=mirror)
        self.x = S.pinxy(ref, out_pin)[0]
        return self

    def shunt(self, ref, top_net, drop=2, step=5):
        """vertical part hanging below the current node."""
        S = self.S
        x = self.x + 2 * G
        S.vert_pin_at(ref, top_net, x, self.y + drop * G)
        self.x = x + (step - 2) * G
        return self

    def up(self, ref, bottom_net, rise=2, step=5):
        """vertical part standing above the current node (bottom pin on the node net)."""
        S = self.S
        x = self.x + 2 * G
        p = S.parts[ref]
        top = [n for n in p.pins.values() if n != bottom_net][0]
        rot = S.two_pin_rot(ref, top, True)
        S.place_pin_at(ref, bottom_net, x, self.y - rise * G, rot)
        self.x = x + (step - 2) * G
        return self


# =================================================================== antenna
def layout_antenna(S):
    S.max_span = 200
    y = 149.86
    c = Chain(S, 60, y)
    S.place_pin_at('J3', 'In', 60, y, mirror='y', text='above2')
    c.x = S.pinxy('J3', 'In')[0]
    c.shunt('C51', 'ANT').series('L4', 'ANT', gap=1)
    c.shunt('C52', 'LPF1').series('L5', 'LPF1', gap=1)
    c.shunt('C53', 'LPF2').series('L6', 'LPF2', gap=1)
    c.shunt('C54', 'LPF3').series('C55', 'LPF3', gap=1)
    # T/R node
    c.shunt('C58', 'TR_NODE')
    xn = c.x + 2 * G
    # TX branch goes up through the series PIN diode
    S.place_pin_at('D2', 'TR_NODE', xn, y - 3 * G, rot=S.two_pin_rot('D2', 'TR_PA'))
    xpa, ypa = S.pinxy('D2', 'TR_PA')
    # TR_PA node: C56 to the left (from PA), L7 to the right (bias)
    S.horiz_pin_at('C56', 'PA_OUT', xpa - 12 * G, ypa - 2 * G)
    S.horiz_pin_at('L7', 'TR_PA', xpa + 4 * G, ypa - 2 * G)
    xb = S.pinxy('L7', 'TR_BIAS')[0]
    S.vert_pin_at('C57', 'TR_BIAS', xb + 3 * G, ypa)
    S.vert_pin_at('R43', 'TX12V', xb + 8 * G, ypa - 8 * G)
    # RX branch continues right through the λ/4 section
    c.x = xn
    c.series('L8', 'TR_NODE', gap=4)
    c.shunt('C59', 'TR_RX')
    x_d3 = c.x + 2 * G
    S.vert_pin_at('D3', 'TR_RX', x_d3, y + 2 * G)
    c.x = x_d3 + G
    c.series('C60', 'TR_RX', gap=2)
    S.note(55, 95, 'ANTENNA, 7-POLE LOW-PASS FILTER AND PIN-DIODE T/R SWITCH', 2.5)
    S.note(55, 101, 'TX: TX12V forward-biases D2 (series) and D3 (shunt); L8 + C58/C59 form a lumped λ/4 line, so the shorted RX port looks open at the T/R node.', 1.5, False)
    S.note(55, 105, 'RX: no bias, D2 off, D3 off, L8 passes the antenna to the receive BPF.', 1.5, False)


def bpf_nodes(c, series, nodes):
    """series: list of series refs (len n+1); nodes: list of (node_net, [shunt refs])."""
    S = c.S
    left = S.parts[series[0]].pins
    first_net = [n for n in left.values() if n not in [nodes[0][0]]][0]
    c.series(series[0], first_net)
    for i, (net, shunts) in enumerate(nodes):
        for r in shunts:
            c.shunt(r, net)
        c.series(series[i + 1], net)


# =================================================================== receive
def choke_up(S, c, ref_l, node, vnet, ref_c, ref_r, rail, rise=4):
    """RF choke standing on the chain node, decoupled at the top and fed through a resistor from `rail`."""
    xo = c.x + 2 * G
    S.place_pin_at(ref_l, node, xo, c.y - rise * G, rot=S.two_pin_rot(ref_l, vnet))
    xt, yt = S.pinxy(ref_l, vnet)
    caps = ref_c if isinstance(ref_c, (list, tuple)) else [ref_c]
    for i, rc in enumerate(caps):
        S.vert_pin_at(rc, vnet, xt + (4 + 5 * i) * G, yt)
    S.place_pin_at(ref_r, vnet, xt, yt - 2 * G, rot=S.two_pin_rot(ref_r, rail))
    c.x = xo + 2 * G


def layout_receive(S):
    S.max_span = 120
    S.link = 40
    y1, y2 = 99.06, 200.66
    S.note(25, 45, 'RECEIVE FRONT END: 2 m BAND-PASS FILTER, LNA, 6 dB PAD, FIRST MIXER', 2.5)
    S.note(25, 51, 'Three-pole top-C coupled BPF, VC1–VC3 align it to 146 MHz. LO_RX = 172 MHz from the LO sheet (high-side LO, IF = 172 MHz − RF).', 1.5, False)
    c = Chain(S, 25, y1)
    bpf_nodes(c, ['C61', 'C62', 'C63', 'C64'],
              [('RXBPF1', ['L9', 'C65', 'VC1']), ('RXBPF2', ['L10', 'C66', 'VC2']), ('RXBPF3', ['L11', 'C67', 'VC3'])])
    c.series('C68', 'LNA_IN')
    c.block('U11', '1', '3', gap=3)
    choke_up(S, c, 'L12', 'LNA_OUT', 'LNA_V', 'C69', 'R44', 'RX5V')
    c.series('C70', 'LNA_OUT', gap=2)
    c.shunt('R45', 'LNA_ATT')
    c.series('R46', 'LNA_ATT')
    c.shunt('R47', 'MIXR_RF')
    c.block('U12', 'RF', 'IF', gap=7)
    S.vert_pin_at('C71', 'MIXR_IF', c.x + 3 * G, y1 + 2 * G)
    S.vert_pin_at('R48', 'DPX_T', c.x + 3 * G, S.pinxy('C71', 'DPX_T')[1] + 2 * G)
    S.label_len['MIXR_IF'] = 6
    S.note(25, 150, 'IF CHAIN: DIPLEXER, ERA-5 IF AMPLIFIER, TWO-POLE 24–28 MHz BAND-PASS (VC4/VC5)', 2.5)
    S.note(25, 156, 'C71/R48 terminate the mixer IF port above the IF band; L13 passes the IF to the amplifier.', 1.5, False)
    c = Chain(S, 25, y2)
    c.series('L13', 'MIXR_IF', gap=4)
    c.series('C72', 'DPX_S')
    c.block('U13', 'IN', 'OUT', gap=3)
    choke_up(S, c, 'L14', 'IFA_OUT', 'IFA_V', 'C73', 'R49', 'A8V')
    c.series('C74', 'IFA_OUT', gap=2)
    for r in ('L15', 'C75', 'VC4'):
        c.shunt(r, 'IFF1')
    c.series('C76', 'IFF1')
    for r in ('L16', 'C77', 'VC5'):
        c.shunt(r, 'IF_RX')
    S.port('IF_RX', c.x + 3 * G, y2, 'right')


# =================================================================== LO / QSD / QSE
def layout_lo_iq(S):
    S.max_span = 110
    S.link = 30
    yc = 142.24                      # U14 and U16 centre row (CLK1 → S0 straight)
    S.note(20, 24, 'LOCAL OSCILLATOR: 25 MHz TCXO → Si5351A', 2.5)
    S.note(20, 30, 'CLK0 = 172 MHz first LO → pads → ERA-5 buffer → resistive splitter (LO_RX, LO_TX). CLK1/CLK2 = 4 × IF quadrature clock for the Tayloe switch.', 1.5, False)
    S.place('U14', 81.28, yc)
    xa, ya = S.pinxy('U14', 'XA')
    S.place_pin_at('C79', 'SI_XA', xa - 3 * G, ya, rot=S.two_pin_rot('C79', 'TCXO_OUT', False))
    S.place_pin_at('Y1', 'OUT', S.pinxy('C79', 'TCXO_OUT')[0] - 3 * G, ya)
    S.vert('C78', S.insts['Y1'].x - 10 * G, ya)
    S.vert('C80', 81.28 - 9 * G, yc - 9 * G)
    S.vert('C81', 81.28 + 9 * G, yc - 9 * G)
    # CLK0 chain on its own row above
    x0, _ = S.pinxy('U14', 'CLK0')
    yl = 60.96
    c = Chain(S, x0 + 2 * G, yl)
    c.series('R50', 'SI_CLK0', gap=2)
    c.shunt('R51', 'LOB_A')
    c.series('R52', 'LOB_A')
    c.shunt('R53', 'LOB_B')
    c.series('C82', 'LOB_B')
    c.block('U15', 'IN', 'OUT', gap=3)
    choke_up(S, c, 'L17', 'LOB_OUT', 'LOB_V', 'C83', 'R54', 'A8V', rise=3)
    c.series('C84', 'LOB_OUT', gap=2)
    xs = c.x + 4 * G
    S.horiz_pin_at('R55', 'LOS', xs, yl - 3 * G)
    S.horiz_pin_at('R56', 'LOS', xs, yl + 3 * G)
    S.port('LO_RX', S.pinxy('R55', 'LO_RX')[0] + 3 * G, yl - 3 * G, 'right')
    # ---- QSD / QSE
    xq = 218.44
    S.place('U16', xq, yc)
    S.note(130, yc - 52, 'TAYLOE QSD (RX) / QSE (TX) — SN74CBT3253', 2.5)
    xc1, yc1 = S.pinxy('U14', 'CLK1')
    xc2, yc2 = S.pinxy('U14', 'CLK2')
    S.place_pin_at('R58', 'SI_CLK1', xc1 + 6 * G, yc1, rot=S.two_pin_rot('R58', 'SI_CLK1', False), text='above2')
    S.place_pin_at('R59', 'SI_CLK2', xc2 + 6 * G, yc2, rot=S.two_pin_rot('R59', 'SI_CLK2', False), text='below2')
    # OE controls: RX goes left, TX goes right below the switch; pull-ups stand on each run
    xo1, yo1 = S.pinxy('U16', '1~{OE}')
    S.place_pin_at('R60', 'RX_OE', xo1 - 14 * G, yc + 10 * G, rot=S.two_pin_rot('R60', '+3V3'))
    S.port('RX_OE', xo1 - 26 * G, yc + 12 * G, 'left')
    S.place_pin_at('R61', 'TX_OE', xq + 8 * G, yc + 14 * G, rot=S.two_pin_rot('R61', '+3V3'))
    S.port('TX_OE', xq + 18 * G, yc + 16 * G, 'right')
    # RX input and mid-rail bias above the 1A row
    xa1, ya1 = S.pinxy('U16', '1A')
    xn = xa1 - 12 * G
    S.horiz_pin_at('C86', 'IF_RX', xn - 10 * G, ya1)
    S.port('IF_RX', xn - 13 * G, ya1, 'left')
    S.place_pin_at('R62', 'QSD_IN', xn, ya1 - 2 * G, rot=S.two_pin_rot('R62', 'QSD_BIAS'))
    xb, yb = S.pinxy('R62', 'QSD_BIAS')
    S.place_pin_at('R63', 'QSD_BIAS', xb - 4 * G, yb - 2 * G, rot=S.two_pin_rot('R63', 'A5V'))
    S.vert_pin_at('R64', 'QSD_BIAS', xb + 4 * G, yb + 2 * G)
    S.vert_pin_at('C87', 'QSD_BIAS', xb + 8 * G, yb + 2 * G)
    S.vert('C85', xq + 5 * G, yc - 16 * G)
    # QSD outputs / QSE inputs: joined by net labels to a tidy block on the right
    for n in ['QSD0', 'QSD90', 'QSD180', 'QSD270', 'QSE_IP', 'QSE_QP', 'QSE_IN', 'QSE_QN']:
        S.force_label.add(n)
    bx, by = xq + 22 * G, yc - 22 * G
    qsd = [('QSD0', 'C88', 'C92', 'COD_IN1LP'), ('QSD90', 'C89', 'C94', 'COD_IN1RP'),
           ('QSD180', 'C90', 'C93', 'COD_IN1LM'), ('QSD270', 'C91', 'C95', 'COD_IN1RM')]
    for i, (n, cs, cc, out) in enumerate(qsd):
        yy = by + i * 6 * G
        S.vert_pin_at(cs, n, bx + 4 * G, yy + 2 * G)
        S.horiz_pin_at(cc, n, bx + 9 * G, yy)
        S.port(out, S.pinxy(cc, out)[0] + 3 * G, yy, 'right')
    qse = [('COD_LOP', 'R65', 'QSE_IP'), ('COD_ROP', 'R66', 'QSE_QP'), ('COD_LOM', 'R67', 'QSE_IN'), ('COD_ROM', 'R68', 'QSE_QN')]
    for i, (inn, r, n) in enumerate(qse):
        yy = by + (26 + i * 4) * G
        S.horiz_pin_at(r, inn, bx + 9 * G, yy)
        S.port(inn, bx + 6 * G, yy, 'left')
    S.note(bx, by - 3 * G, 'QSD sampling caps / codec coupling, QSE series R', 1.5, False)
    # ---- TX IF
    yt = 248.92
    S.note(20, yt - 22, 'TRANSMIT IF: QSE output → 24–28 MHz band-pass (VC6/VC7) → up-mixer → MIXT_RF', 2.5)
    c = Chain(S, 20, yt)
    c.series('C96', 'QSE_OUT', gap=4)
    for r in ('L18', 'C97', 'VC6'):
        c.shunt(r, 'TXIF_IN')
    c.series('C98', 'TXIF_IN')
    for r in ('L19', 'C99', 'VC7'):
        c.shunt(r, 'TXIF_OUT')
    c.block('U17', 'IF', 'RF', gap=3, mirror='y')
    S.port('MIXT_RF', c.x + 5 * G, yt, 'right')


# =================================================================== transmit
def gate_feed(S, c, ref_r, gnet, vnet, ref_cs):
    """gate bias resistor standing on the gate node, decoupled at its top; vnet continues to the bias trimmers by label."""
    xo = c.x + 2 * G
    S.place_pin_at(ref_r, gnet, xo, c.y - 3 * G, rot=S.two_pin_rot(ref_r, vnet))
    xt, yt = S.pinxy(ref_r, vnet)
    for i, rc in enumerate(ref_cs):
        S.vert_pin_at(rc, vnet, xt + (4 + 5 * i) * G, yt)
    S.port(vnet, xt - 3 * G, yt, 'left')
    c.x = xo + 2 * G


def layout_transmit(S):
    S.max_span = 120
    S.link = 40
    y1, y2 = 106.68, 238.76
    S.note(25, 45, 'TRANSMIT: 2 m BAND-PASS FILTER, ERA-5 PRE-DRIVER, 6 dB PAD, RD01MUS2B DRIVER', 2.5)
    S.note(25, 51, 'VPA (7.5 V) exists only while transmitting, so the pre-driver, driver and PA and their gate bias are unpowered on receive.', 1.5, False)
    c = Chain(S, 25, y1)
    bpf_nodes(c, ['C100', 'C101', 'C102', 'C103'],
              [('TXBPF1', ['L20', 'C104', 'VC8']), ('TXBPF2', ['L21', 'C105', 'VC9']), ('TXBPF3', ['L22', 'C106', 'VC10'])])
    c.series('C107', 'DRV1_IN')
    c.block('U18', 'IN', 'OUT', gap=3)
    choke_up(S, c, 'L23', 'DRV1_OUT', 'DRV1_V', 'C108', 'R69', 'VPA')
    c.series('C109', 'DRV1_OUT', gap=2)
    c.shunt('R70', 'DRV_ATT')
    c.series('R71', 'DRV_ATT')
    c.shunt('R72', 'DRV2_IN')
    c.series('C110', 'DRV2_IN')
    c.shunt('C111', 'Q8_M1')
    c.series('L24', 'Q8_M1')
    c.series('R73', 'Q8_GR')
    gate_feed(S, c, 'R74', 'Q8_G', 'VGG1', ['C112'])
    c.block('Q8', 'G', 'D', gap=2)
    choke_up(S, c, 'L25', 'Q8_D', 'VPA_D1', ['C113', 'C114'], 'R75', 'VPA')
    c.shunt('C115', 'Q8_D')
    c.series('L26', 'Q8_D')
    c.shunt('C116', 'Q8_M2')
    c.series('C117', 'Q8_M2')
    S.label_len['PA_IN'] = 3
    S.note(25, 180, 'PA: RD07MUS2B (~5 W), INPUT AND OUTPUT MATCHING, GATE BIAS', 2.5)
    S.note(25, 186, 'Starting values from the Mitsubishi 135–175 MHz evaluation board. L27–L30 are hand-wound air coils (see README). R75/R78 are 0 Ω links for drain-current measurement.', 1.5, False)
    c = Chain(S, 25, y2)
    c.series('C118', 'PA_IN', gap=4)
    c.shunt('C119', 'Q9_M1')
    c.series('L27', 'Q9_M1')
    c.shunt('C120', 'Q9_M2')
    c.series('R76', 'Q9_M2')
    gate_feed(S, c, 'R77', 'Q9_G', 'VGG2', ['C121', 'C122'])
    c.block('Q9', 'G', 'D', gap=2)
    choke_up(S, c, 'L28', 'Q9_D', 'VPA_D2', ['C123', 'C124', 'C125'], 'R78', 'VPA', rise=5)
    c.series('L29', 'Q9_D', gap=8)
    c.shunt('C126', 'Q9_O1')
    c.series('L30', 'Q9_O1')
    c.shunt('C127', 'Q9_O2')
    c.shunt('C128', 'Q9_O2')
    c.series('C129', 'Q9_O2')
    S.port('PA_OUT', c.x + 4 * G, y2, 'right')
    # gate bias trimmers
    xb, yb = 330.2, 320.04
    S.note(xb - 20, yb - 22 * G, 'GATE BIAS (set Idq: RV1 ≈ 40 mA driver, RV2 ≈ 250 mA PA)', 2.0)
    S.vert_pin_at('R79', 'VPA', xb, yb - 12 * G)
    vx, vy = S.pinxy('R79', 'VGG_TOP')
    S.vert_pin_at('C130', 'VGG_TOP', vx - 6 * G, vy + 2 * G)
    S.place_pin_at('RV1', '1', vx + 8 * G, vy + 3 * G, text='left')
    S.place_pin_at('RV2', '1', vx + 22 * G, vy + 3 * G, text='left')
    S.port('VGG1', S.pinxy('RV1', '2')[0] + 4 * G, S.pinxy('RV1', '2')[1], 'right')
    S.port('VGG2', S.pinxy('RV2', '2')[0] + 4 * G, S.pinxy('RV2', '2')[1], 'right')


# =================================================================== power
def decaps(S, refs, x, y, step=5):
    for i, r in enumerate(refs):
        S.vert(r, x + i * step * G, y)


def layout_power(S):
    S.max_span = 100
    S.link = 30
    # ---------------------------------------------------------- battery protection
    S.note(20, 30, 'BATTERY PROTECTION — BQ77915, 3S Li-ion, low-side FETs', 2.5)
    S.note(20, 36, 'Pack- (BAT0) is the cell stack bottom; system ground GND is on the far side of the DSG/CHG FETs. R2–R5/C3–C6 filter the cell taps (internal balancing).', 1.5, False)
    xu, yu = 205.74, 134.62
    S.place('U1', xu, yu)
    S.place_pin_at('J1', '1', 86.36, 137.16, rot=180, text='above2')
    rows = [('R2', 'BATP', 'C3', 'BMS_VC3'), ('R3', 'BAT2', 'C4', 'BMS_VC2'), ('R4', 'BAT1', 'C5', 'BMS_VC1'), ('R5', 'BAT0', 'C6', 'BMS_VC0')]
    for i, (r, tap, cc, vc) in enumerate(rows):
        y = 104.14 + i * 9 * G
        c = Chain(S, 116.84, y)
        c.series(r, tap, gap=2)
        c.shunt(cc, vc)
    # VDD (R1/C1) and AVDD (C2) filters above the IC
    xv, yv = S.pinxy('U1', 'VDD')
    S.place_pin_at('R1', 'BMS_VDD', xv - 2 * G, yv - 10 * G, rot=S.two_pin_rot('R1', 'BATP'))
    S.vert_pin_at('C1', 'BMS_VDD', xv + 3 * G, yv - 8 * G)
    S.vert_pin_at('C2', 'BMS_AVDD', xv - 7 * G, yv - 8 * G)
    # current sense below-left
    xs, ys = S.pinxy('U1', 'SRP')
    S.vert_pin_at('R7', 'BMS_SRP', xs - 6 * G, ys + 10 * G)
    S.vert_pin_at('R8', 'BMS_SRN', xs + 6 * G, ys + 10 * G)
    S.horiz_pin_at('C7', 'BMS_SRP', xs - 2 * G, ys + 6 * G)
    S.vert_pin_at('R6', 'BMS_SNS', xs + 14 * G, ys + 10 * G)
    S.force_label.update(['BMS_SNS', 'BMS_VDD', 'NTC_BMS', 'NTC_CHG', 'BMS_LD', 'BMS_OCDP', 'BMS_VTB', 'BMS_PRES'])
    # protection FETs side by side, drains bridged (BMS_MID)
    xq, yq = 289.56, 86.36
    S.place('Q1', xq, yq, text='right')
    S.place('Q2', xq + 22 * G, yq, text='right')
    gx1, gy1 = S.pinxy('Q1', 'G')
    S.place_pin_at('R9', 'BMS_DSG_G', gx1 - 3 * G, gy1, rot=S.two_pin_rot('R9', 'BMS_DSG', False))
    S.vert_pin_at('R10', 'BMS_DSG_G', S.pinxy('R9', 'BMS_DSG_G')[0] + 1 * G, gy1 + 4 * G)
    gx2, gy2 = S.pinxy('Q2', 'G')
    S.place_pin_at('R11', 'BMS_CHG_G', gx2 - 3 * G, gy2, rot=S.two_pin_rot('R11', 'BMS_CHG', False))
    S.vert_pin_at('R12', 'BMS_CHG_G', S.pinxy('R11', 'BMS_CHG_G')[0] + 1 * G, gy2 + 4 * G)
    # right-side pin resistors in a column (net labels at the IC pins)
    xr, yr = xu + 34 * G, yu + 8 * G
    S.vert_pin_at('R13', 'BMS_LD', xr, yr)
    S.vert_pin_at('R14', 'BMS_OCDP', xr + 8 * G, yr)
    S.place_pin_at('R15', 'NTC_BMS', xr + 16 * G, yr + 6 * G, rot=S.two_pin_rot('R15', 'BMS_VTB'))
    S.place_pin_at('R16', 'BMS_PRES', xr + 24 * G, yr + 6 * G, rot=S.two_pin_rot('R16', 'BMS_VDD'))
    # ---------------------------------------------------------- USB-C input
    S.note(20, 262, 'USB-C INPUT (5 V sink, 5.1 k CC pull-downs) AND ESD', 2.5)
    S.place('J2', 50.8, 312.42, text='above2')
    xc1, yc1 = S.pinxy('J2', 'CC1')
    S.vert_pin_at('R17', 'USB_CC1', xc1 + 6 * G, yc1 + 3 * G)
    xc2, yc2 = S.pinxy('J2', 'CC2')
    S.vert_pin_at('R18', 'USB_CC2', xc2 + 11 * G, yc2 + 3 * G)
    xdm, ydm = S.pinxy('J2', 'A7')
    S.place_pin_at('U3', '1', xdm + 14 * G, ydm + 10 * G)
    S.link = 25
    # ---------------------------------------------------------- charger
    S.note(180, 262, 'CHARGER — BQ25798 buck-boost, USB-C 5 V → 3S (12.6 V), 1.5 MHz; SYS = VSYS main rail', 2.5)
    S.note(180, 268, 'PROG (R20) sets 3S / 1.5 MHz at power-up, ILIM ≈ 3 A, TS uses the pack NTC through R25. Firmware only reads status over I2C.', 1.5, False)
    xc, yc = 254.0, 355.6
    S.place('U2', xc, yc)
    decaps(S, ['C8', 'C9', 'C10'], 180.34, 292.1)
    S.force_label.update(['CHG_PMID', 'CHG_PROG', 'CHG_ILIM', 'CHG_TS', 'CHG_REGN', 'CHG_INT', 'USB_DP', 'USB_DM'])
    S.group('USB_DP', [('J2', 'A6'), ('J2', 'B6'), ('U3', '1')], [('U3', '6')])
    S.group('USB_DM', [('J2', 'A7'), ('J2', 'B7'), ('U3', '3')], [('U3', '4')])
    decaps(S, ['C11', 'C12', 'C13', 'C14'], 304.8, 292.1)
    decaps(S, ['C15', 'C16', 'C17', 'C18', 'C19'], 304.8, 436.88)
    decaps(S, ['C20', 'C21'], 370.84, 436.88)
    xb1, yb1 = S.pinxy('U2', 'BTST1')
    xs1, ys1 = S.pinxy('U2', 'SW1')
    xs2, ys2 = S.pinxy('U2', 'SW2')
    xb2, yb2 = S.pinxy('U2', 'BTST2')
    S.vert_pin_at('C22', 'CHG_BT1', xb1 + 6 * G, yb1 - 3 * G)
    S.vert_pin_at('C23', 'CHG_SW2', xb2 + 3 * G, ys2 - 2 * G)
    S.place_pin_at('L1', 'CHG_SW1', xs1 + 12 * G, ys1 - 1 * G, rot=S.two_pin_rot('L1', 'CHG_SW1'))
    xr_, yr_ = S.pinxy('U2', 'REGN')
    S.vert_pin_at('C24', 'CHG_REGN', xr_ + 24 * G, yr_ + 2 * G)
    xsd, ysd = S.pinxy('U2', 'SDRV')
    S.vert_pin_at('C25', 'CHG_SDRV', xsd + 14 * G, ysd + 2 * G)
    xbp, ybp = S.pinxy('U2', 'BATP')
    S.place_pin_at('R19', 'CHG_BATP', xbp + 4 * G, ybp, rot=S.two_pin_rot('R19', 'CHG_BATP', False))
    xst, yst = S.pinxy('U2', 'STAT')
    S.place_pin_at('R26', 'CHG_STAT', xst + 30 * G, yst, rot=S.two_pin_rot('R26', 'CHG_STAT', False))
    S.place_pin_at('D1', 'LED_CHG_K', S.pinxy('R26', 'LED_CHG_K')[0] + 5 * G, yst, rot=0)
    bx = 160.02
    S.vert_pin_at('R20', 'CHG_PROG', bx, 416.56)
    S.vert_pin_at('R22', 'CHG_ILIM', bx + 8 * G, 426.72)
    S.place_pin_at('R21', 'CHG_ILIM', bx + 8 * G, 421.64, rot=S.two_pin_rot('R21', 'CHG_REGN'))
    S.vert_pin_at('R24', 'CHG_TS', bx + 18 * G, 426.72)
    S.place_pin_at('R23', 'CHG_TS', bx + 18 * G, 421.64, rot=S.two_pin_rot('R23', 'CHG_REGN'))
    S.horiz_pin_at('R25', 'CHG_TS', bx + 22 * G, 424.18)
    S.place_pin_at('R27', 'CHG_INT', bx - 10 * G, 416.56, rot=S.two_pin_rot('R27', '+3V3'))
    # ---------------------------------------------------------- power switch + VRAD sense
    S.note(470, 30, 'MAIN SWITCH: VSYS → VRAD (P-FET, slide switch pulls the gate low)', 2.5)
    S.place('Q3', 520.7, 96.52, rot=270, text='below2')
    gx, gy = S.pinxy('Q3', 'G')
    S.place_pin_at('R28', 'PWR_G', gx - 8 * G, gy - 3 * G, rot=S.two_pin_rot('R28', 'VSYS'))
    S.place_pin_at('R29', 'PWR_G', gx + 6 * G, gy - 3 * G, rot=S.two_pin_rot('R29', 'PWR_SW'))
    sx, sy = S.pinxy('R29', 'PWR_SW')
    S.place_pin_at('SW1', '2', sx - 6 * G, sy - 3 * G)
    xd, yd = S.pinxy('Q3', 'D')
    S.vert_pin_at('C26', 'VRAD', xd + 4 * G, yd + 3 * G)
    S.place_pin_at('R30', 'VRAD', xd + 10 * G, yd + 3 * G, rot=S.two_pin_rot('R30', 'VRAD'))
    vx, vy = S.pinxy('R30', 'VRAD_SENSE')
    S.vert_pin_at('R31', 'VRAD_SENSE', vx, vy + 2 * G)
    S.vert_pin_at('C27', 'VRAD_SENSE', vx + 5 * G, vy + 2 * G)
    S.port('VRAD_SENSE', vx + 10 * G, vy, 'right')
    # ---------------------------------------------------------- 5 V buck and digital LDOs
    S.note(470, 150, '5 V BUCK (AP63205) AND DIGITAL LDOs: +3V3 (MCU, codec I/O), +1V8 (codec core)', 2.5)
    S.place('U4', 520.7, 195.58)
    S.vert('C28', 495.3, 200.66)
    xsw, ysw = S.pinxy('U4', 'SW')
    S.place_pin_at('C29', 'BUCK5_SW', xsw + 4 * G, ysw - 2 * G, rot=S.two_pin_rot('C29', 'BUCK5_BST'))
    S.horiz_pin_at('L2', 'BUCK5_SW', xsw + 9 * G, ysw)
    lx, ly = S.pinxy('L2', '+5V')
    decaps(S, ['C30', 'C31'], lx + 4 * G, ly + 5 * G)
    S.place('U5', 619.76, 195.58)
    S.vert('C32', 594.36, 200.66)
    S.vert('C33', 645.16, 200.66)
    S.place('U6', 711.2, 195.58)
    S.vert('C34', 736.6, 200.66)
    # ---------------------------------------------------------- analog LDOs
    S.note(470, 245, 'LOW-NOISE ANALOG RAILS: A8V (ERA-5 bias), A5V (LNA switch, QSD), A3V3 (TCXO + Si5351)', 2.5)
    S.place('U7', 520.7, 284.48)
    S.vert('C36', 495.3, 289.56)
    xadj, yadj = S.pinxy('U7', 'SENSE/ADJ')
    xo7, yo7 = S.pinxy('U7', 'VOUT')
    S.place_pin_at('R32', 'A8V_ADJ', xo7 + 6 * G, yadj + 3 * G, rot=S.two_pin_rot('R32', 'A8V'))
    S.vert_pin_at('R33', 'A8V_ADJ', xo7 + 6 * G, yadj + 5 * G)
    xss, yss = S.pinxy('U7', 'SS')
    S.vert_pin_at('C35', 'A8V_SS', xss + 2 * G, yss + 6 * G)
    S.vert('C37', xo7 + 12 * G, yo7 + 5 * G)
    S.place('U8', 520.7, 340.36)
    xss8, yss8 = S.pinxy('U8', 'SS')
    S.vert_pin_at('C38', 'A5V_SS', xss8 + 2 * G, yss8 + 6 * G)
    S.vert('C39', S.pinxy('U8', 'VOUT')[0] + 12 * G, S.pinxy('U8', 'VOUT')[1] + 5 * G)
    S.place('U9', 645.16, 340.36)
    S.vert('C40', 619.76, 345.44)
    S.vert('C41', 670.56, 345.44)
    # ---------------------------------------------------------- PA buck
    S.note(470, 385, 'PA SUPPLY: LMR33630 buck, VRAD → VPA 7.5 V, enabled by PA_EN only on transmit', 2.5)
    S.place('U10', 535.94, 431.8)
    decaps(S, ['C42', 'C43', 'C44'], 472.44, 444.5)
    xvc, yvc = S.pinxy('U10', 'VCC')
    S.vert_pin_at('C45', 'PAB_VCC', xvc - 3 * G, yvc + 2 * G)
    xen, yen = S.pinxy('U10', 'EN')
    S.vert_pin_at('R36', 'PA_EN', xen - 8 * G, yen + 2 * G)
    S.port('PA_EN', xen - 14 * G, yen, 'left')
    xsw, ysw = S.pinxy('U10', 'SW')
    S.place_pin_at('C46', 'PAB_SW', xsw + 4 * G, ysw - 3 * G, rot=S.two_pin_rot('C46', 'PAB_BOOT'))
    S.horiz_pin_at('L3', 'PAB_SW', xsw + 9 * G, ysw)
    lx, ly = S.pinxy('L3', 'VPA')
    xfb, yfb = S.pinxy('U10', 'FB')
    S.place_pin_at('R34', 'VPA', lx + 4 * G, ly + 3 * G, rot=S.two_pin_rot('R34', 'VPA'))
    fx, fy = S.pinxy('R34', 'PAB_FB')
    S.vert_pin_at('R35', 'PAB_FB', fx, fy + 2 * G)
    decaps(S, ['C47', 'C48', 'C49'], lx + 10 * G, ly + 5 * G)
    # ---------------------------------------------------------- T/R supply switches
    S.note(470, 480, 'T/R SUPPLY SWITCHES: TX12V (PIN-diode bias) from VRAD, RX5V (LNA) from A5V', 2.5)
    for (qp, qn, rpu, rg, rpd, gnet, nnet, en, x0) in [('Q4', 'Q5', 'R37', 'R38', 'R39', 'TXSW_G', 'TXSW_N', 'TX_EN', 508.0),
                                                       ('Q6', 'Q7', 'R40', 'R41', 'R42', 'RXSW_G', 'RXSW_N', 'RX_EN', 650.24)]:
        S.place(qp, x0, 510.54, rot=270, text='below2')
        gx, gy = S.pinxy(qp, 'G')
        rail = [n for n in S.parts[rpu].pins.values() if n != gnet][0]
        S.place_pin_at(rpu, gnet, gx - 8 * G, gy - 3 * G, rot=S.two_pin_rot(rpu, rail))
        # gate divider: rg from the gate node down to the N-FET drain
        S.place(qn, gx + 12 * G, gy + 16 * G)
        dx_, dy_ = S.pinxy(qn, 'D')
        S.place_pin_at(rg, nnet, dx_, dy_ - 3 * G, rot=S.two_pin_rot(rg, gnet))
        ngx, ngy = S.pinxy(qn, 'G')
        S.vert_pin_at(rpd, en, ngx - 4 * G, ngy + 2 * G)
        S.port(en, ngx - 10 * G, ngy, 'left')
    dx_, dy_ = S.pinxy('Q6', 'D')
    S.vert('C50', dx_ + 5 * G, dy_ + 5 * G)
    # ---------------------------------------------------------- power flags
    S.note(20, 480, 'POWER FLAGS (ERC)', 2.0)
    for i in list(range(1, 8)) + [10, 11]:
        r = f'#FLG{i:02d}'
        net = S.parts[r].pins[1]
        S.place(r, 30 + (i if i < 10 else i - 2) * 18, 510, rot=0 if net in ('GND', 'BAT0') else 180)


# =================================================================== MCU, codec, audio, UI
def input_rc(S, net, rpu, cap, x, y, label_side='left'):
    """input conditioning: pull-up standing above the node, filter cap below, net label on the run."""
    S.place_pin_at(rpu, net, x, y - 2 * G, rot=S.two_pin_rot(rpu, '+3V3'))
    if cap:
        S.vert_pin_at(cap, net, x + 4 * G, y + 2 * G)


def layout_mcu(S):
    S.max_span = 70
    S.link = 40
    for n in ['SAI_MCK', 'SAI_SCK', 'SAI_FS', 'SAI_SDA', 'SAI_SDB', 'LCD_SCK', 'LCD_SI', 'LCD_CS', 'ENC_A', 'ENC_B', 'ENC_SW',
              'BTN_MODE', 'BTN_FILT', 'PTT', 'KEY_DIT', 'KEY_DAH', 'SWDIO', 'SWCLK', 'SWO', 'NRST', 'COD_RST', 'PH_DET',
              'SIDETONE', 'MIC_SIG', 'HP_L', 'HP_R', 'SPK_AUDIO', 'MIC_INT', 'LED_STAT']:
        S.force_label.add(n)
    # ---------------------------------------------------------- MCU
    S.note(20, 28, 'MCU — STM32H743VIT6 (DSP, UI, control). Net labels at the MCU pins connect to the blocks around it.', 2.5)
    xm, ym = 154.94, 236.22
    S.place('U19', xm, ym)
    decaps(S, ['C131', 'C132', 'C133', 'C134', 'C135', 'C136', 'C137'], xm - 30 * G, ym - 40 * G, step=5)
    S.place('FB1', xm + 12 * G, ym - 42 * G, rot=S.two_pin_rot('FB1', '+3V3', False))
    decaps(S, ['C140', 'C141'], xm + 18 * G, ym - 40 * G, step=5)
    # VCAP caps at the bottom-left pins
    xc1, yc1 = S.pinxy('U19', '48')
    xc2, yc2 = S.pinxy('U19', '73')
    S.vert_pin_at('C138', 'VCAP1', xc1 - 8 * G, yc2 + 3 * G)
    S.vert_pin_at('C139', 'VCAP2', xc1 - 4 * G, yc2 + 3 * G)
    # NRST cap, BOOT0 pull-down, crystal
    xn, yn = S.pinxy('U19', 'NRST')
    xb, yb = S.pinxy('U19', 'BOOT0')
    xh0, yh0 = S.pinxy('U19', 'PH0')
    S.vert_pin_at('C142', 'NRST', xn - 20 * G, yn + 2 * G)
    S.vert_pin_at('R80', 'BOOT0', xb - 12 * G, yb + 2 * G)
    S.force_label.update(['HSE_IN', 'HSE_OUT'])
    xy, yy = 50.8, yh0 + 6 * G
    S.place_pin_at('Y2', '1', xy, yy, text='above2')
    S.vert_pin_at('C143', 'HSE_IN', xy - 3 * G, yy + 2 * G)
    S.vert_pin_at('C144', 'HSE_OUT', S.pinxy('Y2', '3')[0] + 3 * G, yy + 2 * G)
    S.note(xy - 10, yy - 12, '25 MHz HSE crystal', 1.5, False)
    # status LED on PE14
    xe, ye = S.pinxy('U19', 'PE14')
    S.force_label.discard('LED_STAT')
    S.place_pin_at('R83', 'LED_STAT', xe - 6 * G, ye, rot=S.two_pin_rot('R83', 'LED_STAT_A', False))
    xa_, ya_ = S.pinxy('R83', 'LED_STAT_A')
    S.vert_pin_at('D4', 'LED_STAT_A', xa_ - 3 * G, ya_ + 2 * G)
    # I2C pull-ups beside PB6/PB7
    xs, ys = S.pinxy('U19', 'PB6')
    xd, yd = S.pinxy('U19', 'PB7')
    S.place_pin_at('R81', 'I2C_SCL', xs + 14 * G, ys - 2 * G, rot=S.two_pin_rot('R81', '+3V3'))
    S.place_pin_at('R82', 'I2C_SDA', xs + 18 * G, yd - 3 * G, rot=S.two_pin_rot('R82', '+3V3'))
    S.port('I2C_SCL', xs + 24 * G, ys, 'right')
    S.port('I2C_SDA', xs + 24 * G, yd, 'right')
    # SWD (Tag-Connect footprint)
    S.note(20, 46, 'SWD — Tag-Connect TC2030-NL', 2.0)
    S.place('J4', 45.72, 68.58, mirror='y', text='above2')
    # ---------------------------------------------------------- codec
    S.note(290, 28, 'AUDIO CODEC — TLV320AIC3104: RX I/Q in (MIC1 diff), TX I/Q out (line outs), phones, mic, speaker feed', 2.5)
    xk, yk = 383.54, 142.24
    S.place('U20', xk, yk)
    S.place('FB2', xk + 22 * G, yk - 22 * G, rot=S.two_pin_rot('FB2', '+3V3', False))
    decaps(S, ['C145', 'C146', 'C147'], xk + 28 * G, yk - 20 * G, step=5)
    decaps(S, ['C148', 'C149'], xk - 22 * G, yk - 18 * G, step=5)
    xr, yr = S.pinxy('U20', 'RESET')
    S.vert_pin_at('C150', 'COD_RST', xr - 22 * G, yr + 2 * G)
    xm2, ym2 = S.pinxy('U20', 'MIC2L')
    xmb, ymb = S.pinxy('U20', 'MICBIAS')
    S.place_pin_at('C153', 'COD_MIC', xm2 - 4 * G, ymb + 8 * G, rot=S.two_pin_rot('C153', 'MIC_SIG', False))
    mx, my = S.pinxy('C153', 'MIC_SIG')
    S.place_pin_at('R86', 'MIC_SIG', mx - 3 * G, my + 2 * G, rot=S.two_pin_rot('R86', 'MIC_SIG'))
    xl, yl = S.pinxy('U20', 'HPLOUT')
    S.place_pin_at('C151', 'HP_L_DC', xl + 5 * G, yl - 14 * G, rot=S.two_pin_rot('C151', 'HP_L_DC', False))
    S.vert_pin_at('R84', 'HP_L', S.pinxy('C151', 'HP_L')[0] + 3 * G, yl - 12 * G)
    S.place_pin_at('C152', 'HP_R_DC', xl + 5 * G, yl - 6 * G, rot=S.two_pin_rot('C152', 'HP_R_DC', False))
    S.vert_pin_at('R85', 'HP_R', S.pinxy('C152', 'HP_R')[0] + 3 * G, yl - 4 * G)
    # ---------------------------------------------------------- speaker amp
    S.note(290, 262, 'SPEAKER AMPLIFIER — PAM8302 (2.5 W): codec HPRCOM + MCU sidetone summed at IN+', 2.5)
    xa, ya = 421.64, 320.04
    S.place('U21', xa, ya)
    xp, yp = S.pinxy('U21', 'IN+')
    xn_, yn_ = S.pinxy('U21', 'IN-')
    S.place_pin_at('R90', 'AMP_INP', xp - 4 * G, yp - 6 * G, rot=S.two_pin_rot('R90', 'AMP_A', False))
    S.place_pin_at('C156', 'AMP_A', S.pinxy('R90', 'AMP_A')[0] - 3 * G, yp - 6 * G, rot=S.two_pin_rot('C156', 'SPK_AUDIO', False))
    S.place_pin_at('R91', 'AMP_INP', xp - 4 * G, yp - 14 * G, rot=S.two_pin_rot('R91', 'AMP_B', False))
    S.place_pin_at('C157', 'AMP_B', S.pinxy('R91', 'AMP_B')[0] - 3 * G, yp - 14 * G, rot=S.two_pin_rot('C157', 'SIDETONE', False))
    S.place_pin_at('R92', 'AMP_INN', xn_ - 4 * G, yn_ + 6 * G, rot=S.two_pin_rot('R92', 'AMP_C', False))
    S.place_pin_at('C158', 'AMP_C', S.pinxy('R92', 'AMP_C')[0] - 3 * G, yn_ + 6 * G, rot=S.two_pin_rot('C158', 'GND', False))
    xsd, ysd = S.pinxy('U21', '~{SD}')
    S.vert_pin_at('R93', 'AMP_EN', xsd - 6 * G, ysd + 6 * G)
    decaps(S, ['C159', 'C160'], xa + 10 * G, ya - 14 * G, step=5)
    xo, yo = S.pinxy('U21', 'OUT+')
    S.place_pin_at('J8', '1', xo + 10 * G, yo, text='above2')
    # ---------------------------------------------------------- jacks and mic
    S.note(570, 28, 'FRONT-PANEL JACKS, MIC, PADDLE INPUT FILTERS', 2.5)
    S.place('J5', 650.24, 68.58, mirror='y', text='above2')
    S.place('J6', 650.24, 106.68, mirror='y', text='above2')
    S.place('J7', 650.24, 144.78, mirror='y', text='above2')
    S.place_pin_at('R87', 'PH_DET', S.pinxy('J5', 'TN')[0] - 8 * G, S.pinxy('J5', 'TN')[1] - 2 * G, rot=S.two_pin_rot('R87', '+3V3'))
    S.place('MK1', 609.6, 106.68, text='left')
    for i, (rr, cc, a, b) in enumerate([('R88', 'C154', 'KEY_DIT_J', 'KEY_DIT'), ('R89', 'C155', 'KEY_DAH_J', 'KEY_DAH')]):
        y = 162.56 + i * 10 * G
        S.place_pin_at(rr, a, 619.76, y, rot=S.two_pin_rot(rr, b, False))
        kx, ky = S.pinxy(rr, b)
        S.vert_pin_at(cc, b, kx - 3 * G, ky + 2 * G)
        S.place_pin_at(['R100', 'R101'][i], b, kx - 8 * G, ky - 2 * G, rot=S.two_pin_rot(['R100', 'R101'][i], '+3V3'))
    # ---------------------------------------------------------- LCD
    S.note(570, 250, 'MEMORY LCD — Sharp LS013B7DH03 on FPC J9 (SPI, 3.3 V)', 2.5)
    S.place('J9', 650.24, 289.56, mirror='y', text='above2')
    S.vert('C161', 614.68, 279.4)
    S.place('DS1', 690.88, 289.56)
    # ---------------------------------------------------------- controls
    S.note(570, 340, 'CONTROLS — TUNE encoder with push, MODE / FILTER / PTT buttons (RC-debounced, pulled up)', 2.5)
    S.place('SW2', 650.24, 370.84, mirror='y', text='above2')
    for i, (n, r, c) in enumerate([('ENC_A', 'R94', 'C162'), ('ENC_B', 'R95', 'C163'), ('ENC_SW', 'R96', 'C164')]):
        x = 589.28 - i * 12 * G
        S.place_pin_at(r, n, x, 370.84 - 2 * G, rot=S.two_pin_rot(r, '+3V3'))
        S.vert_pin_at(c, n, x + 4 * G, 370.84 + 2 * G)
    for i, (sw, n, r, c) in enumerate([('SW3', 'BTN_MODE', 'R97', 'C165'), ('SW4', 'BTN_FILT', 'R98', 'C166'), ('SW5', 'PTT', 'R99', 'C167')]):
        y = 421.64
        x = 525.78 + i * 44
        S.place_pin_at(sw, '1', x + 10 * G, y)
        S.place_pin_at(r, n, x + 2 * G, y - 2 * G, rot=S.two_pin_rot(r, '+3V3'))
        S.vert_pin_at(c, n, x + 6 * G, y + 2 * G)
    # ---------------------------------------------------------- mechanical + flags
    S.note(20, 420, 'MOUNTING HOLES, POWER FLAGS', 2.0)
    for i, h in enumerate(['H1', 'H2', 'H3', 'H4']):
        S.place(h, 30 + i * 15, 440)
    S.place('#FLG08', 110, 440, rot=180)
    S.place('#FLG09', 125, 440, rot=180)

