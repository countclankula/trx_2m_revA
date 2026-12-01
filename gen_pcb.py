"""Build trx.kicad_pcb from design.PARTS: outline, footprints, nets, placement, zones."""
import os, sys, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
import kilib as K
import gen_sch as GS
from design import PARTS

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = HERE + '/kicad'
FPROOT = '/usr/share/kicad/footprints'
BW, BH, RAD = 146.0, 74.0, 6.0
MM = pcbnew.FromMM
uu = json.load(open(OUT + '/uuids.json'))

board = pcbnew.BOARD()
board.SetCopperLayerCount(4)
board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
ds = board.GetDesignSettings()
ds.SetCopperLayerCount(4)
ds.m_TrackMinWidth = MM(0.15)
ds.m_ViasMinSize = MM(0.5)
ds.m_MinThroughDrill = MM(0.2)
ds.m_MinClearance = MM(0.127)
ds.m_CopperEdgeClearance = MM(0.3)

# net classes
ns = ds.m_NetSettings
dflt = ns.GetDefaultNetclass()
dflt.SetTrackWidth(MM(0.25)); dflt.SetClearance(MM(0.15)); dflt.SetViaDiameter(MM(0.6)); dflt.SetViaDrill(MM(0.3))
def mk_nc(name, w, clr, via=0.8, drill=0.4):
    nc = pcbnew.NETCLASS(name)
    nc.SetTrackWidth(MM(w)); nc.SetClearance(MM(clr)); nc.SetViaDiameter(MM(via)); nc.SetViaDrill(MM(drill))
    ns.SetNetclass(name, nc)
mk_nc('POWER', 0.6, 0.2)
mk_nc('RF', 0.36, 0.25)          # ≈50 Ω microstrip on JLC 4-layer (0.2 mm prepreg to In1)
mk_nc('PA', 1.0, 0.3, 1.0, 0.5)
from netclasses import POWER, RF, PA

# outline (rounded rectangle)
def seg(x1, y1, x2, y2):
    s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(pcbnew.VECTOR2I(MM(x1), MM(y1))); s.SetEnd(pcbnew.VECTOR2I(MM(x2), MM(y2)))
    s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.1)); board.Add(s)
def arc(cx, cy, sx, sy, ang):
    s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_ARC)
    s.SetCenter(pcbnew.VECTOR2I(MM(cx), MM(cy))); s.SetStart(pcbnew.VECTOR2I(MM(sx), MM(sy)))
    s.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(ang, pcbnew.DEGREES_T), True)
    s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.1)); board.Add(s)
r = RAD
seg(r, 0, BW - r, 0); seg(BW, r, BW, BH - r); seg(BW - r, BH, r, BH); seg(0, BH - r, 0, r)
arc(BW - r, r, BW - r, 0, 90); arc(BW - r, BH - r, BW, BH - r, 90); arc(r, BH - r, r, BH, 90); arc(r, r, 0, r, 90)

# nets
netinfo = {}
def net(n):
    if n not in netinfo:
        ni = pcbnew.NETINFO_ITEM(board, n); board.Add(ni); netinfo[n] = ni
    return netinfo[n]
for n in POWER:
    ns.SetNetclassPatternAssignment(n, 'POWER')
for n in RF:
    ns.SetNetclassPatternAssignment(n, 'RF')
for n in PA:
    ns.SetNetclassPatternAssignment(n, 'PA')

def load_fp(spec):
    lib, name = spec.split(':', 1)
    path = OUT + '/trx.pretty' if lib == 'trx' else f'{FPROOT}/{lib}.pretty'
    f = pcbnew.FootprintLoad(path, name)
    if f is None:
        raise RuntimeError('missing footprint ' + spec)
    f.SetFPID(pcbnew.LIB_ID(lib, name))
    return f

placed = []   # (x1,y1,x2,y2)
fps = {}
def bbox_mm(f, margin=0.25):
    bb = f.GetCourtyard(pcbnew.F_CrtYd).BBox() if f.GetCourtyard(pcbnew.F_CrtYd).OutlineCount() else f.GetBoundingBox(False)
    return (pcbnew.ToMM(bb.GetLeft()) - margin, pcbnew.ToMM(bb.GetTop()) - margin, pcbnew.ToMM(bb.GetRight()) + margin, pcbnew.ToMM(bb.GetBottom()) + margin)
def overlaps(a):
    for b in placed:
        if a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]:
            return True
    return False
def inside(a, edge=1.8):
    if a[0] < edge or a[1] < edge or a[2] > BW - edge or a[3] > BH - edge:
        return False
    # rounded corners
    for cx, cy in ((RAD, RAD), (BW - RAD, RAD), (RAD, BH - RAD), (BW - RAD, BH - RAD)):
        for px, py in ((a[0], a[1]), (a[2], a[1]), (a[0], a[3]), (a[2], a[3])):
            if ((px < RAD and cx == RAD) or (px > BW - RAD and cx == BW - RAD)) and ((py < RAD and cy == RAD) or (py > BH - RAD and cy == BH - RAD)):
                if math.hypot(px - cx, py - cy) > RAD - edge:
                    return False
    return True
def setpos(f, x, y, rot):
    f.SetOrientationDegrees(rot)
    f.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))

placed_b = []
def overlaps_b(a):
    for b in placed_b:
        if a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]:
            return True
    return False
TOP_ONLY_SHEETS = ('antenna', 'receive', 'transmit')
def bbox_any(f, margin):
    layer = pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd
    cy = f.GetCourtyard(layer)
    bb = cy.BBox() if cy.OutlineCount() else f.GetBoundingBox(False)
    return (pcbnew.ToMM(bb.GetLeft()) - margin, pcbnew.ToMM(bb.GetTop()) - margin, pcbnew.ToMM(bb.GetRight()) + margin, pcbnew.ToMM(bb.GetBottom()) + margin)
def spiral(f, ax, ay, rmax, side):
    lst = placed if side == 'F' else placed_b
    ov = overlaps if side == 'F' else overlaps_b
    for rad in [i * 0.5 for i in range(0, int(rmax / 0.5))]:
        nstep = max(1, int(2 * math.pi * rad / 0.7))
        for k in range(nstep):
            a = 2 * math.pi * k / nstep
            x, y = ax + rad * math.cos(a), ay + rad * math.sin(a)
            for rot in (0, 90):
                setpos(f, round(x * 4) / 4, round(y * 4) / 4, rot)
                b = bbox_any(f, 0.15)
                if inside(b) and not ov(b):
                    lst.append(b)
                    return True
    return False
def back_obstacles(f):
    for pad in f.Pads():
        if pad.IsOnLayer(pcbnew.B_Cu):
            bb = pad.GetBoundingBox()
            placed_b.append((pcbnew.ToMM(bb.GetLeft()) - 0.4, pcbnew.ToMM(bb.GetTop()) - 0.4, pcbnew.ToMM(bb.GetRight()) + 0.4, pcbnew.ToMM(bb.GetBottom()) + 0.4))
def place(p, f):
    r = _place(p, f)
    if r and not f.IsFlipped():
        back_obstacles(f)
    return r
def _place(p, f):
    if p.pos:
        x, y, rot = p.pos
        setpos(f, x, y, rot)
        placed.append(bbox_mm(f, 0.2))
        return True
    anc = fps.get(p.near)
    if anc is not None:
        ax, ay = pcbnew.ToMM(anc.GetPosition().x), pcbnew.ToMM(anc.GetPosition().y)
    else:
        ax, ay = BW / 2, BH / 2
    small = len(f.Pads()) <= 3 and p.sheet not in TOP_ONLY_SHEETS and not p.ref.startswith(('J', 'SW', 'U', 'Y', 'Q', 'MK', 'H', 'RV'))
    if spiral(f, ax, ay, 10, 'F'):
        return True
    if small:
        f.Flip(f.GetPosition(), False)
        if spiral(f, ax, ay, 14, 'B'):
            return True
        f.Flip(f.GetPosition(), False)
    if spiral(f, ax, ay, 80, 'F'):
        return True
    if small:
        f.Flip(f.GetPosition(), False)
        if spiral(f, ax, ay, 80, 'B'):
            return True
    print('could not place', p.ref)
    return False

# explicit-position parts first, then by design order
order = [p for p in PARTS if p.fp and p.pos] + [p for p in PARTS if p.fp and not p.pos]
for p in order:
    f = load_fp(p.fp)
    f.SetReference(p.ref); f.SetValue(p.value)
    sname, su = uu['symbols'][p.ref]
    f.SetPath(pcbnew.KIID_PATH(f"/{uu['sheets'][sname]}/{su}"))
    f.SetProperty('MPN', p.mpn) if hasattr(f, 'SetProperty') else None
    s = GS.getsym(*p.sym); pl = K.pins(s); pm = GS.resolve(p, pl)
    board.Add(f)
    for pad in f.Pads():
        n = pad.GetNumber()
        if n in pm and pm[n]:
            pad.SetNet(net(pm[n]))
        elif n == '' or n == 'MP':
            if p.ref.startswith('J') or p.ref.startswith('SW'):
                pad.SetNet(net('GND')) if pad.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH else None
    if p.ref in ('U12', 'U17'):
        for pad in f.Pads():
            pad.SetLocalClearance(None)   # library default 0.635 mm is impractical
    fps[p.ref] = f
    place(p, f)
    f.Reference().SetTextSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8))); f.Reference().SetTextThickness(MM(0.12))
    f.Value().SetVisible(False)

# zones: GND on all four layers
def zone(layer, netname, prio=0):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer); z.SetNet(net(netname)); z.SetAssignedPriority(prio)
    ol = z.Outline(); ol.NewOutline()
    for x, y in ((0.4, 0.4), (BW - 0.4, 0.4), (BW - 0.4, BH - 0.4), (0.4, BH - 0.4)):
        ol.Append(MM(x), MM(y))
    z.SetLocalClearance(MM(0.25)); z.SetMinThickness(MM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(MM(0.3)); z.SetThermalReliefSpokeWidth(MM(0.4))
    board.Add(z)
for L in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
    zone(L, 'GND')

# silkscreen title
t = pcbnew.PCB_TEXT(board); t.SetText('2m CW/SSB TRX rev A'); t.SetLayer(pcbnew.F_SilkS)
t.SetPosition(pcbnew.VECTOR2I(MM(30), MM(71.5))); t.SetTextSize(pcbnew.VECTOR2I(MM(1.5), MM(1.5))); t.SetTextThickness(MM(0.2)); board.Add(t)

board.BuildConnectivity()
pcbnew.SaveBoard(OUT + '/trx.kicad_pcb', board)
print('footprints', len(fps), 'nets', len(netinfo))
