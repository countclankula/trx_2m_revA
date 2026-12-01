"""GND fan-out vias for every GND SMD pad, stitching via grid, zone fill."""
import os, sys, math
import pcbnew
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netclasses import RF, PA
RFS, PAS = set(RF), set(PA)
HERE = os.path.dirname(os.path.abspath(__file__))
PCB = HERE + '/kicad/trx.kicad_pcb'
MM = pcbnew.FromMM
CELL = 2.0

class Index:
    def __init__(self):
        self.g = {}
    def add(self, it):
        kind = it[0]
        if kind == 'seg':
            x1, y1, x2, y2 = min(it[1], it[3]), min(it[2], it[4]), max(it[1], it[3]), max(it[2], it[4])
            m = it[5]
        elif kind == 'pt':
            x1 = x2 = it[1]; y1 = y2 = it[2]; m = it[5]
        else:
            x1, y1, x2, y2 = it[1:5]; m = 0
        for gx in range(int((x1 - m) // CELL) - 1, int((x2 + m) // CELL) + 2):
            for gy in range(int((y1 - m) // CELL) - 1, int((y2 + m) // CELL) + 2):
                self.g.setdefault((gx, gy), []).append(it)
    def near(self, x, y):
        return self.g.get((int(x // CELL), int(y // CELL)), [])

def dist_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))

def build_index(b):
    idx = Index()
    for t in b.GetTracks():
        lay = 'both' if t.GetClass() == 'PCB_VIA' else t.GetLayer()
        if t.GetClass() == 'PCB_VIA':
            idx.add(('pt', pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y), 0, 0, pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2, lay, t.GetNetname(), None))
        else:
            idx.add(('seg', pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y), pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y),
                     pcbnew.ToMM(t.GetWidth()) / 2, lay, t.GetNetname(), None))
    for f in b.GetFootprints():
        for p in f.Pads():
            bb = p.GetBoundingBox()
            th = p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
            lay = 'both' if th else (pcbnew.B_Cu if p.IsOnLayer(pcbnew.B_Cu) else pcbnew.F_Cu)
            lc = pcbnew.ToMM(p.GetLocalClearance() or 0)
            idx.add(('box', pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()),
                     lc, lay, p.GetNetname(), f'{f.GetReference()}:{p.GetNumber()}:{bb.GetLeft()}:{bb.GetTop()}'))
    for fp_ in b.GetFootprints():
        if len(fp_.Pads()) > 8:     # no vias under fine-pitch packages
            cy = fp_.GetCourtyard(pcbnew.B_CrtYd if fp_.IsFlipped() else pcbnew.F_CrtYd)
            if cy.OutlineCount():
                bb = cy.BBox()
                idx.add(('box', pcbnew.ToMM(bb.GetLeft()) + 0.3, pcbnew.ToMM(bb.GetTop()) + 0.3, pcbnew.ToMM(bb.GetRight()) - 0.3,
                         pcbnew.ToMM(bb.GetBottom()) - 0.3, 0, 'both', '#body', None))
    return idx

def clear_point(idx, x, y, r, layer, ignore=None, net=None):
    for it in idx.near(x, y):
        if ignore is not None and it[8] == ignore:
            continue
        lay = it[6]
        if layer != 'both' and lay != 'both' and lay != layer:
            continue
        same = net is not None and it[7] == net
        clr = 0.12 if same else (0.34 if it[7] in PAS else 0.29 if it[7] in RFS else 0.2)
        if it[0] == 'seg':
            if dist_seg(x, y, *it[1:5]) < r + it[5] + clr:
                return False
        elif it[0] == 'pt':
            if math.hypot(x - it[1], y - it[2]) < r + it[5] + clr:
                return False
        else:
            m = r + clr + max(0, it[5] - 0.2)
            if it[1] - m < x < it[3] + m and it[2] - m < y < it[4] + m:
                return False
    return True

def clear_seg(idx, x1, y1, x2, y2, hw, layer, ignore, net):
    n = max(2, int(math.hypot(x2 - x1, y2 - y1) / 0.1))
    for k in range(n + 1):
        t = k / n
        if not clear_point(idx, x1 + t * (x2 - x1), y1 + t * (y2 - y1), hw, layer, ignore, net):
            return False
    return True

def fanout(b, idx):
    gnd = b.FindNet('GND')
    added = 0; failed = []
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() != 'GND' or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            if f.GetReference().startswith(('U19', 'U20', 'U2')) and p.GetNumber() in ('33', '29'):
                continue
            layer = pcbnew.B_Cu if p.IsOnLayer(pcbnew.B_Cu) else pcbnew.F_Cu
            cx, cy = pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)
            bb = p.GetBoundingBox()
            hw_, hh_ = pcbnew.ToMM(bb.GetWidth()) / 2, pcbnew.ToMM(bb.GetHeight()) / 2
            # direction preference: away from footprint centre
            fx, fy = pcbnew.ToMM(f.GetPosition().x), pcbnew.ToMM(f.GetPosition().y)
            ang0 = math.atan2(cy - fy, cx - fx) if (abs(cx - fx) + abs(cy - fy)) > 0.05 else 0
            done = False
            for extra in (0.55, 0.75, 1.0, 1.3, 1.7):
                for k in range(16):
                    a = ang0 + (k // 2 + (k % 2)) * (math.pi / 8) * (1 if k % 2 else -1)
                    d = (abs(math.cos(a)) * hw_ + abs(math.sin(a)) * hh_) + extra
                    vx, vy = round((cx + d * math.cos(a)) * 40) / 40, round((cy + d * math.sin(a)) * 40) / 40
                    key = f'{f.GetReference()}:{p.GetNumber()}:{bb.GetLeft()}:{bb.GetTop()}'
                    if not clear_point(idx, vx, vy, 0.3, 'both', key, 'GND'):
                        continue
                    if not clear_seg(idx, cx, cy, vx, vy, 0.15, layer, key, 'GND'):
                        continue
                    v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(MM(vx), MM(vy))); v.SetWidth(MM(0.6)); v.SetDrill(MM(0.3)); v.SetNet(gnd); b.Add(v)
                    t = pcbnew.PCB_TRACK(b); t.SetStart(p.GetPosition()); t.SetEnd(pcbnew.VECTOR2I(MM(vx), MM(vy)))
                    t.SetWidth(MM(0.3)); t.SetLayer(layer); t.SetNet(gnd); b.Add(t)
                    idx.add(('pt', vx, vy, 0, 0, 0.3, 'both', 'GND', None))
                    idx.add(('seg', cx, cy, vx, vy, 0.15, layer, 'GND', None))
                    added += 1; done = True
                    break
                if done:
                    break
            if not done:
                failed.append(f'{f.GetReference()}.{p.GetNumber()}')
    return added, failed

def stitch(b, idx, pitch=2.5):
    gnd = b.FindNet('GND')
    n = 0
    y = 2.5
    while y < 72:
        x = 2.5
        while x < 144:
            if clear_point(idx, x, y, 0.3 + 0.35, 'both'):
                v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y))); v.SetWidth(MM(0.6)); v.SetDrill(MM(0.3)); v.SetNet(gnd); b.Add(v)
                idx.add(('pt', x, y, 0, 0, 0.3, 'both', 'GND', None)); n += 1
            x += pitch
        y += pitch
    return n

if __name__ == '__main__':
    b = pcbnew.LoadBoard(PCB)
    idx = build_index(b)
    a, failed = fanout(b, idx)
    print('GND fan-out vias', a, 'failed', len(failed), failed[:20])
    print('stitching vias', stitch(b, idx))
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
