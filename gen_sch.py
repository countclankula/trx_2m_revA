"""Generate the wired, hierarchical KiCad 9 schematic from design.py.

Layout is described per sheet below; sch_engine places symbols, attaches power
symbols, routes wires and writes the files. UUIDs of the root, sheets and
symbols are kept from kicad/uuids.json so the existing PCB stays linked."""
import os, sys, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from design import PARTS
from sch_engine import Sheet, GRID, q, U
import sch_layouts as LAY

OUT = os.path.dirname(os.path.abspath(__file__)) + '/kicad'
PROJECT = 'trx'
SHORT = {'power': 'Power', 'antenna': 'Antenna', 'receive': 'Receive', 'lo_iq': 'LO_IQ', 'transmit': 'Transmit', 'mcu': 'MCU'}
SHEETS = [('power', 'Power, charger, protection, rails', 'A1'),
          ('antenna', 'Antenna, low-pass filter, T/R switch', 'A3'),
          ('receive', 'Receive front end and IF', 'A3'),
          ('lo_iq', 'LO, Tayloe QSD/QSE, TX IF', 'A3'),
          ('transmit', 'Transmit chain and PA', 'A2'),
          ('mcu', 'MCU, codec, audio, display, controls', 'A1')]


# --- helpers kept for gen_pcb.py (it imports gen_sch for these) ---
from sch_engine import getsym, lib_symbol_text  # noqa: E402


def resolve(part, pl):
    nums = {x['num'] for x in pl}
    names = {}
    for x in pl:
        names.setdefault(x['name'], []).append(x['num'])
    out = {}
    for k, v in part.pins.items():
        k = str(k)
        if k in nums:
            out[k] = v
        else:
            for n in names[k]:
                out[n] = v
    return out


def main(only=None):
    ids = json.load(open(OUT + '/uuids.json'))
    sheet_of_net = collections.defaultdict(set)
    for p in PARTS:
        for n in p.pins.values():
            if n:
                sheet_of_net[n].add(p.sheet)
    results = {}
    for name, title, paper in SHEETS:
        if only and name not in only:
            continue
        parts = [p for p in PARTS if p.sheet == name]
        S = Sheet(name, title, parts, paper)
        S.sym_uuid = {r: u for r, (sh, u) in ids['symbols'].items()}
        getattr(LAY, 'layout_' + name)(S)
        missing = [p.ref for p in parts if p.ref not in S.insts]
        assert not missing, f'{name}: unplaced {missing}'
        S.build(sheet_of_net)
        S.write(f'{OUT}/{name}.kicad_sch', ids['root'], ids['sheets'][name], PROJECT, 0)
        results[name] = S
        print(f'{name}: {len(S.insts)} parts, {len(S.segs)} wires, {sum(1 for l in S.labels if l[0] == "local")} local labels, '
              f'{sum(1 for l in S.labels if l[0] == "global")} global labels, unrouted short nets: {S.fail}')
    write_root(ids)
    return results


def write_root(ids):
    root = ids['root']
    L = [f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "{root}") (paper "A3")',
         '(title_block (title "2 m CW/SSB portable transceiver") (rev "A") (company "trx_2m_revA") (comment 1 "Top level: one sheet per functional block"))',
         '(lib_symbols)']
    pos = {'power': (30, 60), 'antenna': (150, 60), 'receive': (270, 60), 'lo_iq': (270, 150), 'transmit': (150, 150), 'mcu': (30, 150)}
    for i, (s, title, paper) in enumerate(SHEETS):
        x, y = pos[s]
        L.append(f'(sheet (at {x} {y}) (size 100 50) (fields_autoplaced yes) (stroke (width 0.1524) (type solid)) (fill (color 255 255 225 1.0000)) (uuid "{ids["sheets"][s]}") '
                 f'(property "Sheetname" {q(SHORT[s])} (at {x} {y - 0.7} 0) (effects (font (size 1.8 1.8) bold) (justify left bottom))) '
                 f'(property "Sheetfile" "{s}.kicad_sch" (at {x} {y + 50.6} 0) (effects (font (size 1.27 1.27)) (justify left top))) '
                 f'(instances (project "{PROJECT}" (path "/{root}" (page "{i + 2}")))))')
    for s, title, paper in SHEETS:
        x, y = pos[s]
        L.append(f'(text {q(title)} (exclude_from_sim no) (at {x + 4} {y + 25} 0) (effects (font (size 2 2)) (justify left)) (uuid "{U()}"))')
    notes = [
        (30, 30, '2 m CW/SSB portable transceiver — rev A', 4),
        (30, 38, 'RX: ANT → LPF → T/R → 2 m BPF → LNA → mixer (LO 172 MHz) → 24–28 MHz IF → Tayloe QSD → codec → STM32H7 DSP → audio', 1.8),
        (30, 43, 'TX: codec I/Q → Tayloe QSE → IF BPF → mixer → 2 m BPF → ERA-5 → RD01 driver → RD07 PA (~5 W) → T/R → LPF → ANT', 1.8),
        (30, 48, 'Power symbols carry the supply nets; signals that cross sheets use global labels of the same name.', 1.8),
    ]
    for x, y, s, sz in notes:
        L.append(f'(text {q(s)} (exclude_from_sim no) (at {x} {y} 0) (effects (font (size {sz} {sz}){" bold" if sz > 3 else ""}) (justify left bottom)) (uuid "{U()}"))')
    L.append('(sheet_instances (path "/" (page "1")))')
    L.append(')')
    open(f'{OUT}/{PROJECT}.kicad_sch', 'w').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main(sys.argv[1:] or None)
