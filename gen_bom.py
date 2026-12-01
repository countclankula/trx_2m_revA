"""Grouped BOM (CSV) from design.PARTS, in the column layout DigiKey/Mouser BOM tools accept."""
import csv, os, sys, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from design import PARTS

OUT = os.path.dirname(os.path.abspath(__file__)) + '/out'
os.makedirs(OUT, exist_ok=True)

SOURCE_NOTE = {
    'Mitsubishi Electric': 'Not stocked by DigiKey/Mouser/element14 – buy from RFMW, RF Parts Co, or Anglia (authorised Mitsubishi RF distributors)',
    'Mini-Circuits': 'DigiKey stocks some Mini-Circuits; otherwise minicircuits.com direct',
    'Coilcraft': 'DigiKey/Mouser, or free samples from coilcraft.com',
}

def natkey(r):
    m = re.match(r'([A-Z#]+)(\d+)', r)
    return (m.group(1), int(m.group(2))) if m else (r, 0)

groups = {}
for p in PARTS:
    if p.ref.startswith(('#', 'H')) or not p.mpn or p.mpn == 'hand-wound':
        continue
    key = (p.mpn, p.mfr, p.value, p.fp.split(':')[-1] if p.fp else '')
    g = groups.setdefault(key, {'refs': [], 'desc': p.desc, 'dnp': p.dnp})
    g['refs'].append(p.ref)

hand = [p for p in PARTS if p.mpn == 'hand-wound']
rows = []
for (mpn, mfr, val, fp), g in groups.items():
    refs = sorted(g['refs'], key=natkey)
    rows.append({'Qty': len(refs), 'References': ' '.join(refs), 'Value': val, 'Manufacturer': mfr, 'MPN': mpn,
                 'Description': g['desc'], 'Footprint': fp, 'Sourcing note': SOURCE_NOTE.get(mfr, '')})
rows.append({'Qty': 1, 'References': 'ENC', 'Value': '', 'Manufacturer': 'Hammond', 'MPN': '1555J2GY',
             'Description': 'Polycarbonate enclosure 160×90×61 mm, IP68 as supplied (holes reduce it)', 'Footprint': '', 'Sourcing note': 'DigiKey / Mouser / element14'})
rows.append({'Qty': 3, 'References': 'BT', 'Value': '18650', 'Manufacturer': 'Molicel', 'MPN': 'INR18650-P28A',
             'Description': 'Li-ion 18650 2800 mAh 35 A, flat top (buy from a reputable cell vendor)', 'Footprint': '', 'Sourcing note': 'Not DigiKey – local battery specialist'})
rows.append({'Qty': 3, 'References': 'BT', 'Value': '18650 holder', 'Manufacturer': 'Keystone', 'MPN': '1042P',
             'Description': '3 × single 18650 holders (Keystone 1042P) wired in series, balance leads to J1', 'Footprint': '', 'Sourcing note': 'DigiKey / Mouser'})
rows.append({'Qty': 2, 'References': 'NTC', 'Value': '10k 3435', 'Manufacturer': 'Murata', 'MPN': 'NXRT15XH103FA1B040',
             'Description': '10 kΩ NTC on flex leads, taped to cells (J1 pins 5/6)', 'Footprint': '', 'Sourcing note': 'DigiKey / Mouser'})
rows.append({'Qty': 1, 'References': 'LS', 'Value': '4 Ω 3 W', 'Manufacturer': 'Same Sky (CUI)', 'MPN': 'CDS-40118',
             'Description': 'Speaker 40 mm 4 Ω (choose an IP-rated one if sealing), to J8', 'Footprint': '', 'Sourcing note': 'DigiKey / Mouser'})
rows.append({'Qty': 1, 'References': 'KNOB', 'Value': '6 mm D-shaft knob', 'Manufacturer': 'Kilo', 'MPN': 'OEDNI-90-4-7',
             'Description': 'Knob for PEC11R encoder', 'Footprint': '', 'Sourcing note': 'DigiKey'})
rows.append({'Qty': 1, 'References': 'WIRE', 'Value': '0.4/0.5 mm enamelled Cu', 'Manufacturer': '', 'MPN': '',
             'Description': 'For hand-wound PA coils ' + ', '.join(f'{p.ref} ({p.note or p.desc})' for p in hand), 'Footprint': '', 'Sourcing note': 'Any'})
rows.sort(key=lambda r: natkey(r['References'].split()[0]))
with open(OUT + '/trx_BOM.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)
print('lines', len(rows), 'parts', sum(int(r['Qty']) for r in rows))
