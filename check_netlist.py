"""Compare the schematic netlist (kicad-cli export) against design.py connectivity."""
import sys, collections, xml.etree.ElementTree as ET
sys.path.insert(0, '.')
from design import PARTS
import sch_engine as E

def expected():
    nets = collections.defaultdict(set)
    for p in PARTS:
        if p.sym[0] == 'power' or not p.pins:
            continue
        s = E.getsym(*p.sym)
        import kilib as K
        pl = K.pins(s)
        nums = {x['num'] for x in pl}
        names = collections.defaultdict(list)
        for x in pl:
            names[x['name']].append(x['num'])
        for k, v in p.pins.items():
            if not v:
                continue
            k = str(k)
            for n in ([k] if k in nums else names[k]):
                nets[v].add((p.ref, n))
    return nets

def actual(path):
    t = ET.parse(path)
    nets = {}
    for n in t.getroot().iter('net'):
        nodes = {(x.get('ref'), x.get('pin')) for x in n.iter('node') if not x.get('ref').startswith('#')}
        if nodes:
            nets[n.get('name')] = nodes
    return nets

exp = expected()
act = actual(sys.argv[1])
pin2act = {}
for name, nodes in act.items():
    for nd in nodes:
        pin2act[nd] = name
bad = 0
rename = {}
for name, nodes in exp.items():
    anames = {pin2act.get(nd) for nd in nodes}
    if len(anames) != 1 or None in anames:
        print('SPLIT/MISSING', name, sorted(anames, key=str)); bad += 1; continue
    an = anames.pop()
    if act[an] != nodes:
        print('MERGED', name, '->', an, sorted(act[an] - nodes)); bad += 1
    rename[name] = an
extra = [n for n in act if n not in rename.values() and len(act[n]) > 1]
print('extra multi-pin nets:', extra[:10])
print('nets expected', len(exp), 'actual', len(act), 'errors', bad)
same = sum(1 for k, v in rename.items() if k == v)
print('names kept', same, 'renamed', len(rename) - same)
import json; json.dump(rename, open('/tmp/schtest/rename.json', 'w'), indent=0)
