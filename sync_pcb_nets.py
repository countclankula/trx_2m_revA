"""Rename PCB nets to the names the wired schematic produces (connectivity is identical),
and update the net-class patterns in the project file. Run after gen_sch.py / the PCB scripts.

Usage: python3 sync_pcb_nets.py kicad/trx.kicad_pcb [more.kicad_pcb ...]"""
import sys, os, re, json, subprocess, tempfile, collections
import xml.etree.ElementTree as ET
HERE = os.path.dirname(os.path.abspath(__file__))
KDIR = HERE + '/kicad'

def sch_netlist():
    tmp = tempfile.mktemp(suffix='.xml')
    subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', tmp, KDIR + '/trx.kicad_sch'],
                   check=True, capture_output=True)
    pin2net = {}
    for n in ET.parse(tmp).getroot().iter('net'):
        for x in n.iter('node'):
            pin2net[(x.get('ref'), x.get('pin'))] = n.get('name')
    os.remove(tmp)
    return pin2net

def pcb_pads(txt):
    """(ref, pad) -> net name, by scanning footprints."""
    out = {}
    for fp in re.finditer(r'\(footprint "[^"]*"(.*?)\n\t\)', txt, re.S):
        body = fp.group(1)
        m = re.search(r'\(property "Reference" "([^"]+)"', body)
        if not m:
            continue
        ref = m.group(1)
        chunks = re.split(r'(?=\(pad ")', body)
        for ch in chunks[1:]:
            num = re.match(r'\(pad "([^"]*)"', ch).group(1)
            nm = re.search(r'\(net \d+ "([^"]*)"\)', ch)
            out[(ref, num)] = nm.group(1) if nm else ''
    return out

def main(pcbs):
    pin2net = sch_netlist()
    rename = {}
    for path in pcbs:
        txt = open(path).read()
        pads = pcb_pads(txt)
        old2new = {}
        for k, old in pads.items():
            if not old or k not in pin2net:
                continue
            new = pin2net[k]
            if old2new.setdefault(old, new) != new:
                raise SystemExit(f'{path}: net {old} maps to {old2new[old]} and {new} — connectivity differs')
        old2new = {o: n for o, n in old2new.items() if o != n}
        news = list(old2new.values())
        assert len(news) == len(set(news)), 'two PCB nets map to one schematic net'
        def sub(m):
            return f'(net {m.group(1)} "{old2new.get(m.group(2), m.group(2))}")'
        txt = re.sub(r'\(net (\d+) "([^"]*)"\)', sub, txt)
        txt = re.sub(r'\(net_name "([^"]*)"\)', lambda m: f'(net_name "{old2new.get(m.group(1), m.group(1))}")', txt)
        open(path, 'w').write(txt)
        rename.update(old2new)
        print(f'{os.path.basename(path)}: renamed {len(old2new)} nets')
    # net-class patterns: exact-name patterns follow the rename
    for pro in [KDIR + '/trx.kicad_pro', KDIR + '/trx_placed.kicad_pro']:
        if not os.path.exists(pro):
            continue
        d = json.load(open(pro))
        n = 0
        for pat in d.get('net_settings', {}).get('netclass_patterns', []):
            if pat['pattern'] in rename:
                pat['pattern'] = rename[pat['pattern']]; n += 1
        json.dump(d, open(pro, 'w'), indent=2)
        print(f'{os.path.basename(pro)}: {n} net-class patterns updated')

if __name__ == '__main__':
    main(sys.argv[1:] or [KDIR + '/trx.kicad_pcb'])
