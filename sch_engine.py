"""Wired schematic engine: place symbols, attach power symbols, route nets with
orthogonal wires (A* on a 1.27 mm grid), fall back to net labels for long nets,
and write KiCad 9 .kicad_sch files.

Net names are preserved for power nets (power symbols) and inter-sheet nets
(global labels). Purely local nets are drawn as wires."""
import math, heapq, uuid, re
import os
import kilib as K

GRID = 1.27
LIBDIR = os.path.dirname(os.path.abspath(__file__)) + '/kicad'
_trx = None


def getsym(lib, name):
    global _trx
    if lib == 'trx':
        if _trx is None:
            t = K.parse(open(LIBDIR + '/trx.kicad_sym').read())
            _trx = {e[1][1]: e for e in t[1:] if isinstance(e, list) and e[0] == 'symbol'}
        return _trx[name]
    return K.get_symbol(lib, name)


def lib_symbol_text(lib, name):
    s = list(getsym(lib, name))
    s[1] = ('S', f'{lib}:{name}')
    return K.dump(s)
U = lambda: str(uuid.uuid4())


def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def gi(v):
    return int(round(v / GRID))


# ---------------------------------------------------------------- power nets
SUPPLY_SYM = {'+3V3': '+3V3', '+5V': '+5V', '+1V8': '+1V8', 'VBUS': 'VBUS'}
GROUND_NETS = {'GND': 'GND', 'BAT0': 'GNDREF'}
POWER_NETS = {'GND', 'BAT0', 'BATP', 'VSYS', 'VRAD', 'VBUS', '+5V', '+3V3', '+1V8', 'A8V', 'A5V', 'A3V3', 'VPA',
              'TX12V', 'RX5V', 'AVDD_COD', 'VDDA'}


def power_lib_name(net):
    if net in GROUND_NETS:
        return GROUND_NETS[net]
    return SUPPLY_SYM.get(net, 'VCC')


def is_ground(net):
    return net in GROUND_NETS


# ---------------------------------------------------------------- symbol geometry
def sym_graphics_bbox(s):
    xs, ys = [], []

    def walk(e):
        if not isinstance(e, list):
            return
        t = e[0]
        if t == 'rectangle':
            for sub in e[1:]:
                if isinstance(sub, list) and sub[0] in ('start', 'end'):
                    xs.append(float(sub[1])); ys.append(float(sub[2]))
        elif t == 'polyline':
            for sub in e[1:]:
                if isinstance(sub, list) and sub[0] == 'pts':
                    for xy in sub[1:]:
                        xs.append(float(xy[1])); ys.append(float(xy[2]))
        elif t == 'circle':
            c = r = None
            for sub in e[1:]:
                if isinstance(sub, list) and sub[0] == 'center':
                    c = (float(sub[1]), float(sub[2]))
                if isinstance(sub, list) and sub[0] == 'radius':
                    r = float(sub[1])
            if c:
                xs.extend([c[0] - r, c[0] + r]); ys.extend([c[1] - r, c[1] + r])
        elif t == 'arc':
            for sub in e[1:]:
                if isinstance(sub, list) and sub[0] in ('start', 'mid', 'end'):
                    xs.append(float(sub[1])); ys.append(float(sub[2]))
        elif t == 'symbol':
            for sub in e[2:]:
                walk(sub)

    for e in s[2:]:
        walk(e)
    return xs, ys


def rot_pt(x, y, rot):
    r = math.radians(rot)
    return x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r)


class Inst:
    def __init__(self, ref, lib, name, sym, x, y, rot, part=None, nets=None, power=False, value=None, mirror=None):
        self.ref, self.lib, self.name, self.sym = ref, lib, name, sym
        self.x, self.y, self.rot, self.mirror = x, y, rot, mirror
        mx = -1 if mirror == 'y' else 1
        my = -1 if mirror == 'x' else 1
        self.part, self.nets, self.power = part, nets or {}, power
        self.value = value
        self.pins = []          # (num, name, gx, gy, odx, ody)
        pl = K.pins(sym)
        for p in pl:
            rx, ry = rot_pt(p['x'] * mx, p['y'] * my, rot)
            ox, oy = rot_pt(math.cos(math.radians(p['angle'] + 180)) * mx, math.sin(math.radians(p['angle'] + 180)) * my, rot)
            self.pins.append(dict(num=p['num'], name=p.get('name', ''), gx=gi(x + rx), gy=gi(y - ry),
                                  odx=int(round(ox)), ody=-int(round(oy)), len=p.get('len', 2.54), angle=p['angle']))
        xs, ys = sym_graphics_bbox(sym)
        for p in pl:
            a = math.radians(p['angle'])
            xs += [p['x'], p['x'] + p.get('len', 0) * math.cos(a)]
            ys += [p['y'], p['y'] + p.get('len', 0) * math.sin(a)]
        if not xs:
            xs, ys = [-1, 1], [-1, 1]
        pts = [rot_pt(a * mx, b * my, rot) for a in (min(xs), max(xs)) for b in (min(ys), max(ys))]
        self.bx0 = gi(x + min(p[0] for p in pts) - 0.3)
        self.bx1 = gi(x + max(p[0] for p in pts) + 0.3)
        self.by0 = gi(y - max(p[1] for p in pts) - 0.3)
        self.by1 = gi(y - min(p[1] for p in pts) + 0.3)
        # the body must not stick out past the pin endpoints of a side
        lx = [p['gx'] for p in self.pins if p['odx'] == -1]
        rx = [p['gx'] for p in self.pins if p['odx'] == 1]
        ty = [p['gy'] for p in self.pins if p['ody'] == -1]
        byy = [p['gy'] for p in self.pins if p['ody'] == 1]
        if lx: self.bx0 = max(self.bx0, min(lx))
        if rx: self.bx1 = min(self.bx1, max(rx))
        if ty: self.by0 = max(self.by0, min(ty))
        if byy: self.by1 = min(self.by1, max(byy))
        # never let the bbox swallow a pin endpoint beyond the edge
        for p in self.pins:
            self.bx0 = min(self.bx0, p['gx']); self.bx1 = max(self.bx1, p['gx'])
            self.by0 = min(self.by0, p['gy']); self.by1 = max(self.by1, p['gy'])

    def pin(self, key):
        key = str(key)
        for p in self.pins:
            if p['num'] == key:
                return p
        for p in self.pins:
            if p['name'] == key:
                return p
        raise KeyError(f'{self.ref}: no pin {key}')


# ---------------------------------------------------------------- the sheet
class Sheet:
    def __init__(self, name, title, design_parts, paper='A2', all_sheet_nets=None):
        self.name, self.title, self.paper = name, title, paper
        self.W, self.H = {'A4': (297, 210), 'A3': (420, 297), 'A2': (594, 420), 'A1': (841, 594), 'A0': (1189, 841)}[paper]
        self.parts = {p.ref: p for p in design_parts}
        self.global_nets = all_sheet_nets or set()
        self.insts = {}
        self.order = []
        self.pwr = []           # power symbol instances
        self.blocked = set()
        self.soft = {}
        self.node = {}          # cell -> net
        self.hown = {}
        self.vown = {}
        self.wires = []         # (x1,y1,x2,y2) grid
        self.junctions = set()
        self.labels = []        # (kind, net, gx, gy, angle)
        self.nc = []
        self.texts = []
        self.boxes = []
        self.fail = []
        self.force_label = set()
        self.label_len = {}
        self.max_span = 90      # mm; longer local nets are drawn with labels
        self.link = 30          # mm; label clusters: terminals closer than this share one label
        self.pwr_n = 0
        self.notes = []
        self.sym_uuid = {}
        self.groups = {}
        self.ports = {}
        self.near = {}

    # -------------------------------------------------------- placement
    def resolve(self, part, sym):
        pl = K.pins(sym)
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

    def getsym(self, lib, name):
        return getsym(lib, name)

    def place(self, ref, x, y, rot=0, text=None, mirror=None):
        p = self.parts[ref]
        s = self.getsym(*p.sym)
        x, y = round(x / GRID) * GRID, round(y / GRID) * GRID
        inst = Inst(ref, p.sym[0], p.sym[1], s, x, y, rot, part=p, nets=self.resolve(p, s), mirror=mirror)
        inst.text = text
        assert ref not in self.insts, ref
        self.insts[ref] = inst
        self.order.append(ref)
        return inst

    def place_pin_at(self, ref, pin, x, y, rot=0, text=None, mirror=None):
        """place so that the given pin (num/name/net) lands at (x, y) mm."""
        p = self.parts[ref]
        s = self.getsym(*p.sym)
        tmp = Inst(ref, p.sym[0], p.sym[1], s, 0, 0, rot, part=p, nets=self.resolve(p, s), mirror=mirror)
        pp = self._find_pin(tmp, pin)
        return self.place(ref, x - pp['gx'] * GRID, y - pp['gy'] * GRID, rot, text, mirror)

    def _find_pin(self, inst, key):
        key = str(key)
        for pp in inst.pins:
            if pp['num'] == key:
                return pp
        for pp in inst.pins:
            if pp['name'] == key and pp['name'] not in ('~', ''):
                return pp
        for pp in inst.pins:
            if inst.nets.get(pp['num']) == key:
                return pp
        raise KeyError(f'{inst.ref}: {key}')

    def pinxy(self, ref, key):
        inst = self.insts[ref]
        pp = self._find_pin(inst, key)
        return pp['gx'] * GRID, pp['gy'] * GRID

    def two_pin_rot(self, ref, first_net, vertical=True):
        """rotation so the pin on first_net is on top (vertical) or left (horizontal)."""
        p = self.parts[ref]
        s = self.getsym(*p.sym)
        nets = self.resolve(p, s)
        for rot in ((0, 180, 90, 270) if vertical else (90, 270, 0, 180)):
            t = Inst(ref, p.sym[0], p.sym[1], s, 0, 0, rot, part=p, nets=nets)
            pa, pb = t.pins[0], t.pins[1]
            for a, b in ((pa, pb), (pb, pa)):
                if nets.get(a['num']) == first_net:
                    if vertical and a['gx'] == b['gx'] and a['gy'] < b['gy']:
                        return rot
                    if not vertical and a['gy'] == b['gy'] and a['gx'] < b['gx']:
                        return rot
        return 0 if vertical else 90

    def vert(self, ref, x, y, top=None, text=None):
        """2-pin part vertical, centre at (x, y). top = net for top pin (default: non-ground pin on top)."""
        p = self.parts[ref]
        nets = list(p.pins.values())
        if top is None:
            top = nets[0]
            if is_ground(nets[0]) or (nets[1] in POWER_NETS and not is_ground(nets[1])):
                top = nets[1]
        return self.place(ref, x, y, self.two_pin_rot(ref, top, True), text)

    def horiz(self, ref, x, y, left=None, text=None):
        p = self.parts[ref]
        left = left or list(p.pins.values())[0]
        return self.place(ref, x, y, self.two_pin_rot(ref, left, False), text)

    def vert_pin_at(self, ref, top_net, x, y, text=None):
        """vertical 2-pin part whose top pin (on top_net) is at (x, y)."""
        rot = self.two_pin_rot(ref, top_net, True)
        return self.place_pin_at(ref, top_net, x, y, rot, text)

    def horiz_pin_at(self, ref, left_net, x, y, text=None):
        rot = self.two_pin_rot(ref, left_net, False)
        return self.place_pin_at(ref, left_net, x, y, rot, text)

    def port(self, net, x, y, side='right'):
        """fixed position for the (global/local) label of a net: anchor at (x, y), text pointing to `side`."""
        d = {'right': (1, 0), 'left': (-1, 0), 'up': (0, -1), 'down': (0, 1)}[side]
        self.ports.setdefault(net, []).append(dict(gx=gi(x), gy=gi(y), odx=d[0], ody=d[1], num='port', port=True))

    def note(self, x, y, s, size=2.0, bold=True):
        self.notes.append((x, y, s, size, bold))

    def box(self, x0, y0, x1, y1, title=None):
        self.boxes.append((x0, y0, x1, y1, title))

    # -------------------------------------------------------- occupancy
    def _block_inst(self, inst, margin=0):
        pinc = {(p['gx'], p['gy']) for p in inst.pins}
        for gx in range(inst.bx0 - margin, inst.bx1 + 1 + margin):
            for gy in range(inst.by0 - margin, inst.by1 + 1 + margin):
                if (gx, gy) not in pinc:
                    self.blocked.add((gx, gy))

    def _text_cells(self, x, y, s, size, just, angle=0, hard=False):
        w = max(1, gi(len(s) * size * 0.75))
        h = max(1, gi(size * 1.1))
        if angle in (90, 270):
            # vertical text
            cells = [(x + dx, y + dy) for dx in range(-h // 2, h // 2 + 1)
                     for dy in (range(-w, 1) if just == 'left' else range(0, w + 1) if just == 'right' else range(-w // 2, w // 2 + 1))]
        else:
            if just == 'left':
                xr = range(x, x + w + 1)
            elif just == 'right':
                xr = range(x - w, x + 1)
            else:
                xr = range(x - w // 2, x + w // 2 + 1)
            cells = [(cx, y + dy) for cx in xr for dy in range(-h // 2, h // 2 + 1)]
        for c in cells:
            if hard:
                self.blocked.add(c)
            else:
                self.soft[c] = self.soft.get(c, 0) + 6
        return cells

    def text_layout(self, inst):
        """positions for Reference and Value (mm) + justification."""
        p = inst.part
        ncount = len(inst.pins)
        cx, cy = inst.x, inst.y
        mode = inst.text
        xs0, xs1, ys0, ys1 = inst.bx0 * GRID, inst.bx1 * GRID, inst.by0 * GRID, inst.by1 * GRID
        if ncount <= 3 and inst.lib == 'Device' and mode is None:
            # 2-pin passives: vertical → text at right; horizontal → above/below
            vertical = abs(inst.pins[0]['gx'] - inst.pins[1]['gx']) == 0
            mode = 'right' if vertical else 'above'
        mode = mode or 'ic'
        if mode == 'right':
            return [(xs1 + 0.6, cy - 1.27, 'left'), (xs1 + 0.6, cy + 1.27, 'left')]
        if mode == 'left':
            return [(xs0 - 0.6, cy - 1.27, 'right'), (xs0 - 0.6, cy + 1.27, 'right')]
        if mode == 'above':
            return [(cx, ys0 + 0.2 - 1.6, 'center'), (cx, ys1 - 0.2 + 1.6, 'center')]
        if mode == 'above2':
            return [(cx, ys0 - 3.4, 'center'), (cx, ys0 - 1.4, 'center')]
        if mode == 'below2':
            return [(cx, ys1 + 1.4, 'center'), (cx, ys1 + 3.4, 'center')]
        sides = {(p_['odx'], p_['ody']) for p_ in inst.pins}
        if (0, -1) not in sides:
            return [(cx, ys0 - 3.4, 'center'), (cx, ys0 - 1.4, 'center')]
        if (0, 1) not in sides:
            return [(cx, ys1 + 1.6, 'center'), (cx, ys1 + 3.6, 'center')]
        if (1, 0) not in sides:
            return [(xs1 + 0.6, ys0 + 1.6, 'left'), (xs1 + 0.6, ys0 + 3.6, 'left')]
        if (-1, 0) not in sides:
            return [(xs0 - 0.6, ys0 + 1.6, 'right'), (xs0 - 0.6, ys0 + 3.6, 'right')]
        return [(xs0, ys0 - 1.4, 'left'), (xs0, ys1 + 1.6, 'left')]

    # -------------------------------------------------------- power symbols
    def add_power(self, net, gx, gy, odx, ody):
        """power symbol whose pin sits at grid (gx, gy) pointing outward (odx, ody)."""
        lib = power_lib_name(net)
        s = K.get_symbol('power', lib)
        gnd = is_ground(net)
        # graphic direction for rot 0: ground down (0,1 screen), supply up (0,-1 screen)
        want = (odx, ody)
        table = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270} if gnd else {(0, -1): 0, (0, 1): 180, (1, 0): 270, (-1, 0): 90}
        rot = table[want]
        self.pwr_n += 1
        inst = Inst(f'#PWR{self.pwr_n:03d}', 'power', lib, s, gx * GRID, gy * GRID, rot, power=True, value=net)
        self.pwr.append(inst)
        # body cells
        for cx in range(inst.bx0, inst.bx1 + 1):
            for cy in range(inst.by0, inst.by1 + 1):
                if (cx, cy) != (gx, gy):
                    self.blocked.add((cx, cy))
        tx = gx + odx * 3; ty = gy + ody * 3
        self.node[(gx, gy)] = net
        return inst

    def free(self, c, net):
        return c not in self.blocked and self.node.get(c, net) == net and self.hown.get(c, net) == net and self.vown.get(c, net) == net

    def reserved_for(self, net):
        return {c for c, ns in getattr(self, 'reserved', {}).items() if ns - {net}}

    def attach_power(self, inst, pp, net):
        gx, gy, dx, dy = pp['gx'], pp['gy'], pp['odx'], pp['ody']
        gnd = is_ground(net)
        nat = (0, 1) if gnd else (0, -1)
        if (dx, dy) == nat:
            self.add_power(net, gx, gy, dx, dy)
            return
        # try an L: out 2 cells, then natural direction 2 cells
        for out in (2, 3, 4):
            path = [(gx + dx * k, gy + dy * k) for k in range(1, out + 1)]
            ex, ey = path[-1]
            if (dx, dy) == (-nat[0], -nat[1]):
                break
            path2 = [(ex + nat[0] * k, ey + nat[1] * k) for k in range(1, 3)]
            cells = path + path2
            sym_cells = [(path2[-1][0] + a, path2[-1][1] + nat[1] * b) for a in (-1, 0, 1) for b in (1, 2)]
            res = self.reserved_for(net)
            if all(self.free(c, net) and c not in res for c in cells) and all(c not in self.blocked and c not in self.node and c not in res for c in sym_cells):
                self._commit_path(net, [(gx, gy)] + cells)
                self.add_power(net, cells[-1][0], cells[-1][1], nat[0], nat[1])
                return
        # straight stub + rotated symbol
        res = self.reserved_for(net)
        for out in (2, 1):
            cells = [(gx + dx * k, gy + dy * k) for k in range(1, out + 1)]
            if all(self.free(c, net) and c not in res for c in cells):
                self._commit_path(net, [(gx, gy)] + cells)
                self.add_power(net, cells[-1][0], cells[-1][1], dx, dy)
                return
        self.add_power(net, gx, gy, dx, dy)

    def attach_power_group(self, inst, g, net, dx, dy):
        out = 2
        cells = [(p['gx'] + dx * k, p['gy'] + dy * k) for p in g for k in range(1, out + 1)]
        a0 = (g[0]['gx'] + dx * out, g[0]['gy'] + dy * out); a1 = (g[-1]['gx'] + dx * out, g[-1]['gy'] + dy * out)
        cells += [(x, y) for x in range(min(a0[0], a1[0]), max(a0[0], a1[0]) + 1) for y in range(min(a0[1], a1[1]), max(a0[1], a1[1]) + 1)]
        res = self.reserved_for(net)
        if not all(self.free(c, net) and c not in res for c in cells):
            for p in g:
                self.attach_power(inst, p, net)
            return
        ends = []
        for p in g:
            path = [(p['gx'] + dx * k, p['gy'] + dy * k) for k in range(0, out + 1)]
            self._commit_path(net, path)
            ends.append(path[-1])
        # bus joining the stub ends
        bus = []
        a, b = ends[0], ends[-1]
        if a[0] == b[0]:
            bus = [(a[0], y) for y in range(a[1], b[1] + 1)]
        else:
            bus = [(x, a[1]) for x in range(a[0], b[0] + 1)]
        self._commit_path(net, bus)
        gnd = is_ground(net)
        nat = (0, 1) if gnd else (0, -1)
        if (dx, dy) == nat:
            mid = ends[len(ends) // 2]
            self.add_power(net, mid[0], mid[1], dx, dy)
        elif dx != 0:
            # vertical bus beside the part: extend towards the natural direction
            last = ends[-1] if nat[1] > 0 else ends[0]
            ext = [(last[0], last[1] + nat[1] * k) for k in range(0, 3)]
            sym_cells = [(ext[-1][0] + a, ext[-1][1] + nat[1] * b) for a in (-1, 0, 1) for b in (1, 2)]
            res = self.reserved_for(net)
            if all(self.free(c, net) and c not in res for c in ext[1:]) and all(c not in self.blocked and c not in self.node and c not in res for c in sym_cells):
                self._commit_path(net, ext)
                self.add_power(net, ext[-1][0], ext[-1][1], nat[0], nat[1])
            else:
                mid = ends[len(ends) // 2]
                out2 = [(mid[0] + dx * k, mid[1]) for k in range(0, 3)]
                self._commit_path(net, out2)
                self.add_power(net, out2[-1][0], out2[-1][1], dx, dy)
        else:
            mid = ends[len(ends) // 2]
            self.add_power(net, mid[0], mid[1], dx, dy)

    # -------------------------------------------------------- wires
    def _commit_path(self, net, path):
        for c in path:
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (c[0] + d[0], c[1] + d[1])
                self.near.setdefault(n, set()).add(net)
        for (a, b) in zip(path, path[1:]):
            self.wires.append((a[0], a[1], b[0], b[1], net))
        for i, c in enumerate(path):
            if 0 < i < len(path) - 1:
                pa, pb = path[i - 1], path[i + 1]
                if pa[1] == c[1] == pb[1]:
                    self.hown[c] = net
                    continue
                if pa[0] == c[0] == pb[0]:
                    self.vown[c] = net
                    continue
            self.node[c] = net

    # -------------------------------------------------------- labels
    def _text_free(self, cells, net):
        for c in cells:
            if c in self.blocked:
                return False
            o = self.node.get(c)
            if o is not None and o != net:
                return False
            if self.hown.get(c, net) != net or self.vown.get(c, net) != net:
                return False
        return True

    def add_label(self, kind, net, pp, stub=2):
        gx, gy, dx, dy = pp['gx'], pp['gy'], pp['odx'], pp['ody']
        w = gi(len(net) * 0.95 + (3 if kind == 'global' else 1)) + 1
        is_port = pp.get('port')
        best = None
        for n in ([0] if is_port else range(stub, stub + 7)):
            path = [(gx + dx * k, gy + dy * k) for k in range(0, n + 1)]
            if n and not all(self.free(c, net) for c in path[1:]):
                break
            ex, ey = path[-1]
            dirs = [(dx, dy)] if (dy == 0 or is_port) else [(1, 0), (-1, 0)]
            for tdx, tdy in dirs:
                cells = [(ex + tdx * k + (s_ if tdy else 0), ey + tdy * k + (s_ if tdx else 0)) for k in range(1, w + 1) for s_ in (-1, 0, 1)]
                if self._text_free(cells, net):
                    best = (path, tdx, tdy, cells)
                    break
            if best:
                break
        if best is None:
            n = stub
            while n > 0 and not all(self.free((gx + dx * k, gy + dy * k), net) for k in range(1, n + 1)):
                n -= 1
            path = [(gx + dx * k, gy + dy * k) for k in range(0, n + 1)]
            tdx, tdy = (dx, dy) if dy == 0 else (1, 0)
            ex, ey = path[-1]
            cells = [(ex + tdx * k + (s_ if tdy else 0), ey + tdy * k + (s_ if tdx else 0)) for k in range(1, w + 1) for s_ in (-1, 0, 1)]
            best = (path, tdx, tdy, cells)
        path, tdx, tdy, cells = best
        if len(path) > 1:
            self._commit_path(net, path)
        ex, ey = path[-1]
        ang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(tdx, tdy)]
        self.labels.append((kind, net, ex, ey, ang))
        self.node[(ex, ey)] = net
        for c in cells:
            self.blocked.add(c)
        return ex, ey

    # -------------------------------------------------------- router
    def astar(self, net, start, targets, area):
        x0, y0, x1, y1 = area
        tset = targets
        tx0 = min(t[0] for t in tset); tx1 = max(t[0] for t in tset)
        ty0 = min(t[1] for t in tset); ty1 = max(t[1] for t in tset)

        def h(c):
            dx = 0 if tx0 <= c[0] <= tx1 else min(abs(c[0] - tx0), abs(c[0] - tx1))
            dy = 0 if ty0 <= c[1] <= ty1 else min(abs(c[1] - ty0), abs(c[1] - ty1))
            return dx + dy

        sx, sy, sdx, sdy = start
        s0 = (sx, sy, sdx, sdy)
        openq = [(h((sx, sy)), 0, s0)]
        best = {s0: 0}
        prev = {}
        dirs = ((1, 0), (-1, 0), (0, 1), (0, -1))
        n_exp = 0
        while openq:
            f, g, st = heapq.heappop(openq)
            if best.get(st, 1e18) < g:
                continue
            cx, cy, ddx, ddy = st
            c = (cx, cy)
            if c in tset and st != s0:
                path = [c]
                k = st
                while k in prev:
                    k = prev[k]
                    path.append((k[0], k[1]))
                return path[::-1]
            n_exp += 1
            if n_exp > 60000:
                return None
            crossing = (ddx != 0 and self.vown.get(c, net) != net) or (ddy != 0 and self.hown.get(c, net) != net)
            for d in dirs:
                if (d[0], d[1]) == (-ddx, -ddy):
                    continue
                if st == s0 and (sdx or sdy) and d != (sdx, sdy):
                    continue
                if crossing and d != (ddx, ddy):
                    continue
                n = (cx + d[0], cy + d[1])
                if not (x0 <= n[0] <= x1 and y0 <= n[1] <= y1):
                    continue
                if n in self.blocked:
                    continue
                on = self.node.get(n)
                if on is not None and on != net:
                    continue
                if d[0] and self.hown.get(n, net) != net:
                    continue
                if d[1] and self.vown.get(n, net) != net:
                    continue
                cost = 1
                if (ddx, ddy) != d and st != s0:
                    cost += 4
                if (d[0] and self.vown.get(n, net) != net) or (d[1] and self.hown.get(n, net) != net):
                    cost += 5
                    if n in tset:
                        continue      # can't land on a crossing
                cost += self.soft.get(n, 0)
                nr = self.near.get(n)
                if nr and (len(nr) > 1 or net not in nr):
                    cost += 3
                ns = (n[0], n[1], d[0], d[1])
                ng = g + cost
                if ng < best.get(ns, 1e18):
                    best[ns] = ng
                    prev[ns] = st
                    heapq.heappush(openq, (ng + h(n), ng, ns))
        return None

    def _snapshot(self):
        return (set(self.blocked), dict(self.node), dict(self.hown), dict(self.vown), len(self.wires), len(self.labels), dict(self.soft),
                {k: set(v) for k, v in self.near.items()})

    def _restore(self, saved):
        self.blocked, self.node, self.hown, self.vown = saved[0], saved[1], saved[2], saved[3]
        del self.wires[saved[4]:]
        del self.labels[saved[5]:]
        self.soft = saved[6]
        self.near = saved[7]

    def _label_terminal(self, terms, net):
        """pick the terminal with the most free room outward for a label stub."""
        best, bestn = None, -1
        for t in terms:
            n = 0
            for k in range(1, 9):
                c = (t['gx'] + t['odx'] * k, t['gy'] + t['ody'] * k)
                if c in self.blocked or self.node.get(c, net) != net or self.hown.get(c, net) != net or self.vown.get(c, net) != net:
                    break
                n = k
            score = n * 10 + (5 if t['ody'] == 0 else 0)
            if score > bestn:
                best, bestn = t, score
        return best

    def route_net(self, net, terms, label=None):
        """Connect terms with wires (optionally hanging one label of kind `label` on the tree).
        Returns True on success; on failure nothing is committed."""
        saved = self._snapshot()
        tree = set()
        terms = list(terms)
        if label and net in self.ports:
            pt = min(self.ports[net], key=lambda p: min(abs(p['gx'] - t['gx']) + abs(p['gy'] - t['gy']) for t in terms))
            self.add_label(label, net, pt, stub=0)
            # the wire reaches the label from the side opposite to its text
            terms = terms + [dict(gx=pt['gx'], gy=pt['gy'], odx=-pt['odx'], ody=-pt['ody'], num='port')]
            label = None
        if label:
            first = self._label_terminal(terms, net)
            terms.remove(first)
            ex, ey = self.add_label(label, net, first, stub=self.label_len.get(net, 2))
            for k in range(0, abs(ex - first['gx']) + abs(ey - first['gy']) + 1):
                tree.add((first['gx'] + first['odx'] * k, first['gy'] + first['ody'] * k))
            rest = terms
        else:
            # start with the widest pair of terminals that face each other on one row/column
            pair = None
            for a in terms:
                for b in terms:
                    if a is b:
                        continue
                    if a['gy'] == b['gy'] and a['gx'] < b['gx'] and a['odx'] == 1 and b['odx'] == -1:
                        d = b['gx'] - a['gx']
                    elif a['gx'] == b['gx'] and a['gy'] < b['gy'] and a['ody'] == 1 and b['ody'] == -1:
                        d = b['gy'] - a['gy']
                    else:
                        continue
                    if pair is None or d > pair[0]:
                        pair = (d, a, b)
            if pair:
                first = pair[1]
                rest = [pair[2]] + [t for t in terms if t is not pair[1] and t is not pair[2]]
            else:
                terms.sort(key=lambda p: (p['gx'], p['gy']))
                first, rest = terms[0], terms[1:]
            tree.add((first['gx'], first['gy']))
        forced_next = bool(pair) if not label else False
        while rest:
            if forced_next:
                p = rest.pop(0)
                forced_next = False
            else:
                rest.sort(key=lambda p: min(abs(p['gx'] - t[0]) + abs(p['gy'] - t[1]) for t in tree))
                p = rest.pop(0)
            if (p['gx'], p['gy']) in tree:
                continue
            xs = [t[0] for t in tree] + [p['gx']]
            ys = [t[1] for t in tree] + [p['gy']]
            area = (max(0, min(xs) - 25), max(0, min(ys) - 25), min(gi(self.W), max(xs) + 25), min(gi(self.H), max(ys) + 25))
            path = self.astar(net, (p['gx'], p['gy'], p['odx'], p['ody']), tree, area)
            manh = min(abs(p['gx'] - t[0]) + abs(p['gy'] - t[1]) for t in tree)
            if path is None or len(path) > 2 * manh + 30:
                self._restore(saved)
                return False
            self._commit_path(net, path)
            tree.update(path)
        self._last_tree = tree
        return True

    def label_on_tree(self, net, tree):
        """put a local label on a horizontal run of the routed tree, text above the wire."""
        w = gi(len(net) * 0.95) + 2
        cands = sorted(c for c in tree if self.hown.get(c) == net and c not in self.junctions)
        for (x, y) in cands:
            run = all(self.hown.get((x + k, y)) == net or (x + k, y) in tree for k in range(0, 2))
            cells = [(x + k, y - j) for k in range(0, w + 1) for j in (1, 2)]
            if run and all(c not in self.blocked and self.node.get(c) is None and self.hown.get(c) is None and self.vown.get(c) is None
                           for c in cells):
                self.labels.append(('local', net, x, y, 0))
                for c in cells:
                    self.blocked.add(c)
                return True
        return False

    def _manual_clusters(self, terms, groups):
        out = [[] for _ in groups]
        rest = []
        for t in terms:
            for i, g in enumerate(groups):
                if (t['ref'], t['num']) in g:
                    out[i].append(t)
                    break
            else:
                rest.append(t)
        return [c for c in out if c] + self.clusters(rest, self.link) if rest else [c for c in out if c]

    def group(self, net, *groups):
        self.groups[net] = [set(g) for g in groups]

    def clusters(self, terms, link):
        link = gi(link)
        groups = [[t] for t in terms]
        merged = True
        while merged:
            merged = False
            for i in range(len(groups)):
                for j in range(i + 1, len(groups)):
                    if min(abs(a['gx'] - b['gx']) + abs(a['gy'] - b['gy']) for a in groups[i] for b in groups[j]) <= link:
                        groups[i] += groups.pop(j)
                        merged = True
                        break
                if merged:
                    break
        return groups

    # -------------------------------------------------------- build
    def build(self, sheet_of_net):
        # 1. block all symbol bodies and their text
        for ref in self.order:
            inst = self.insts[ref]
            self._block_inst(inst)
        for ref in self.order:
            inst = self.insts[ref]
            for (tx, ty, just), s in zip(self.text_layout(inst), (inst.ref, inst.part.value)):
                self._text_cells(gi(tx), gi(ty), s, 1.27, just, hard=True)
            for p in inst.pins:
                self.node[(p['gx'], p['gy'])] = inst.nets.get(p['num']) or f'__nc_{ref}_{p["num"]}'
        # cells right outside signal pins are kept clear of power-symbol stubs
        self.reserved = {}
        for ref in self.order:
            inst = self.insts[ref]
            for p in inst.pins:
                n = inst.nets.get(p['num'])
                if n:
                    for k in range(1, 4):
                        self.reserved.setdefault((p['gx'] + p['odx'] * k, p['gy'] + p['ody'] * k), set()).add(n)
        # 2. power symbols (adjacent pins of one part on the same net share a symbol)
        for ref in self.order:
            inst = self.insts[ref]
            byside = {}
            seen = set()
            for p in inst.pins:
                net = inst.nets.get(p['num'])
                if net in POWER_NETS and (p['gx'], p['gy']) not in seen:
                    seen.add((p['gx'], p['gy']))
                    byside.setdefault((net, p['odx'], p['ody']), []).append(p)
            allpins = {(p['gx'], p['gy']): inst.nets.get(p['num']) for p in inst.pins}
            for (net, dx, dy), pl in byside.items():
                horiz_side = dx == 0       # pins along a horizontal edge (top/bottom)
                key = (lambda p: p['gx']) if horiz_side else (lambda p: p['gy'])
                pl.sort(key=key)
                groups = [[pl[0]]]
                for p in pl[1:]:
                    a = groups[-1][-1]
                    between = [c for c, n in allpins.items()
                               if n != net and ((horiz_side and c[1] == p['gy'] and key(a) < c[0] < key(p)) or
                                                (not horiz_side and c[0] == p['gx'] and key(a) < c[1] < key(p)))]
                    if key(p) - key(a) <= 6 and not between:
                        groups[-1].append(p)
                    else:
                        groups.append([p])
                for g in groups:
                    if len(g) == 1:
                        self.attach_power(inst, g[0], net)
                    else:
                        self.attach_power_group(inst, g, net, dx, dy)
        # 3. signal nets
        nets = {}
        for ref in self.order:
            inst = self.insts[ref]
            seenpt = set()
            for p in inst.pins:
                net = inst.nets.get(p['num'])
                if (p['gx'], p['gy']) in seenpt:
                    continue
                seenpt.add((p['gx'], p['gy']))
                if net is None:
                    if inst.part.sym[0] != 'power':
                        self.nc.append((p['gx'], p['gy']))
                    continue
                if net in POWER_NETS:
                    continue
                p['ref'] = ref
                nets.setdefault(net, []).append(p)
        order = sorted(nets, key=lambda n: (max(t['gx'] for t in nets[n]) - min(t['gx'] for t in nets[n]) +
                                             max(t['gy'] for t in nets[n]) - min(t['gy'] for t in nets[n])))
        for net in order:
            terms = nets[net]
            glob = len(sheet_of_net.get(net, ())) > 1
            kind = 'global' if glob else 'local'
            if len(terms) == 1 and net not in self.ports:
                if glob:
                    self.add_label('global', net, terms[0], stub=self.label_len.get(net, 2))
                continue
            span = (max(t['gx'] for t in terms) - min(t['gx'] for t in terms) + max(t['gy'] for t in terms) - min(t['gy'] for t in terms)) * GRID
            if net not in self.force_label and span <= self.max_span:
                lab = kind if (glob or net in self.ports) else None
                if self.route_net(net, terms, label=lab):
                    continue
                self.fail.append(net)
            groups = self.groups.get(net)
            cls = self._manual_clusters(terms, groups) if groups else self.clusters(terms, self.link)
            for cl in cls:
                if len(cl) == 1:
                    self.add_label(kind, net, cl[0], stub=self.label_len.get(net, 2))
                    continue
                if kind == 'local' and net not in self.ports:
                    if self.route_net(net, cl, label=None):
                        if not self.label_on_tree(net, self._last_tree):
                            self.add_label('local', net, max(cl, key=lambda t: t['gx']), stub=2)
                        continue
                elif self.route_net(net, cl, label=kind):
                    continue
                for t in cl:
                    self.add_label(kind, net, t, stub=self.label_len.get(net, 2))
        self._finish_wires()

    def _finish_wires(self):
        """merge unit segments into straight runs per net; junctions only where one net branches."""
        from collections import defaultdict
        pinpts = set()
        for inst in list(self.insts.values()) + self.pwr:
            for p in inst.pins:
                pinpts.add((p['gx'], p['gy']))
        lblpts = {(l[2], l[3]) for l in self.labels}
        bynet = defaultdict(lambda: defaultdict(set))
        for (x1, y1, x2, y2, net) in self.wires:
            a, b = (x1, y1), (x2, y2)
            bynet[net][a].add(b); bynet[net][b].add(a)
        segs = []
        for net, adj in bynet.items():
            seen = set()
            stop = lambda c: len(adj[c]) != 2 or c in pinpts or c in lblpts
            for a in list(adj):
                for b in adj[a]:
                    if (a, b) in seen:
                        continue
                    d = (b[0] - a[0], b[1] - a[1])
                    s_ = a
                    while not stop(s_) and (s_[0] - d[0], s_[1] - d[1]) in adj[s_]:
                        s_ = (s_[0] - d[0], s_[1] - d[1])
                    e = s_
                    while True:
                        n = (e[0] + d[0], e[1] + d[1])
                        if n not in adj[e]:
                            break
                        seen.add((e, n)); seen.add((n, e))
                        e = n
                        if stop(e) or (e[0] + d[0], e[1] + d[1]) not in adj[e]:
                            break
                    segs.append((s_, e))
            for c, nb in adj.items():
                if len(nb) >= 3 or (len(nb) >= 2 and c in pinpts):
                    self.junctions.add(c)
        self.segs = segs

    # -------------------------------------------------------- output
    def write(self, path, root_uuid, sheet_uuid, project, page):
        libs = {}
        for inst in list(self.insts.values()):
            if inst.lib == 'power' and inst.name == 'PWR_FLAG':
                pass
            libs[f'{inst.lib}:{inst.name}'] = (inst.lib, inst.name)
        for inst in self.pwr:
            libs[f'power:{inst.name}'] = ('power', inst.name)
        L = [f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "{sheet_uuid}") (paper "{self.paper}")',
             f'(title_block (title {q("2 m CW/SSB transceiver — " + self.title)}) (rev "A") (company "trx_2m_revA") (comment 1 "Generated by gen_sch.py from design.py"))',
             '(lib_symbols']
        for k, (lib, name) in sorted(libs.items()):
            L.append(lib_symbol_text(lib, name))
        L.append(')')
        spath = f'/{root_uuid}/{sheet_uuid}'
        for ref in self.order:
            inst = self.insts[ref]
            p = inst.part
            su = U()
            lay = self.text_layout(inst)
            props = [('Reference', p.ref, lay[0], False), ('Value', p.value, lay[1], False)]
            hidden = [('Footprint', p.fp), ('Datasheet', ''), ('Description', p.desc), ('MPN', p.mpn), ('Manufacturer', p.mfr)]
            onb = 'yes' if p.fp else 'no'
            if p.sym[0] == 'power':
                onb = 'no'
            mir = f' (mirror {inst.mirror})' if inst.mirror else ''
            su = self.sym_uuid.get(ref, su)
            out = [f'(symbol (lib_id {q(p.sym[0] + ":" + p.sym[1])}) (at {inst.x:.3f} {inst.y:.3f} {inst.rot}){mir} (unit 1) (exclude_from_sim no) '
                   f'(in_bom {"no" if p.sym[0] == "power" else "yes"}) (on_board {onb}) (dnp {"yes" if p.dnp else "no"}) (uuid "{su}")']
            for name, val, (tx, ty, just), hide in props:
                j = '' if just == 'center' else f' (justify {just})'
                hid = ' (hide yes)' if (p.sym[0] == 'power' and name == 'Reference') else ''
                fa = 90 if inst.rot in (90, 270) else 0
                if (fa + inst.rot) % 360 == 180 and just in ('left', 'right'):
                    j = ' (justify right)' if just == 'left' else ' (justify left)'
                out.append(f'(property {q(name)} {q(val)} (at {tx:.2f} {ty:.2f} {fa}) (effects (font (size 1.27 1.27)){j}{hid}))')
            for name, val in hidden:
                out.append(f'(property {q(name)} {q(val)} (at {inst.x:.2f} {inst.y:.2f} 0) (effects (font (size 1.27 1.27)) (hide yes)))')
            for pp in inst.pins:
                out.append(f'(pin {q(pp["num"])} (uuid "{U()}"))')
            out.append(f'(instances (project "{project}" (path "{spath}" (reference {q(p.ref)}) (unit 1))))')
            out.append(')')
            L.append(' '.join(out))
        for inst in self.pwr:
            su = U()
            ref = f'#PWR_{self.name}_{inst.ref[4:]}'
            # value text placed beyond the symbol along its direction
            p0 = inst.pins[0]
            dx, dy = p0['odx'], p0['ody']
            gnd = is_ground(inst.value)
            dirv = rot_pt(0, -1 if gnd else 1, inst.rot)
            vx = inst.x + dirv[0] * (4.6 if gnd else 3.6)
            vy = inst.y - dirv[1] * (4.6 if gnd else 3.6)
            just = ''
            if abs(dirv[0]) > 0.5:
                just = ' (justify left)' if dirv[0] > 0 else ' (justify right)'
                vx = inst.x + dirv[0] * 3.0
            hide_val = ' (hide yes)' if inst.value == 'GND' and inst.name == 'GND' else ''
            pa = 90 if inst.rot in (90, 270) else 0
            if (pa + inst.rot) % 360 == 180 and just:
                just = ' (justify right)' if 'left' in just else ' (justify left)'
            out = [f'(symbol (lib_id "power:{inst.name}") (at {inst.x:.3f} {inst.y:.3f} {inst.rot}) (unit 1) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (uuid "{su}")',
                   f'(property "Reference" "{ref}" (at {inst.x:.2f} {inst.y:.2f} 0) (effects (font (size 1.27 1.27)) (hide yes)))',
                   f'(property "Value" {q(inst.value)} (at {vx:.2f} {vy:.2f} {pa}) (effects (font (size 1.27 1.27)){just}{hide_val}))',
                   f'(property "Footprint" "" (at {inst.x:.2f} {inst.y:.2f} 0) (effects (font (size 1.27 1.27)) (hide yes)))',
                   f'(property "Datasheet" "" (at {inst.x:.2f} {inst.y:.2f} 0) (effects (font (size 1.27 1.27)) (hide yes)))',
                   f'(pin "1" (uuid "{U()}"))',
                   f'(instances (project "{project}" (path "{spath}" (reference "{ref}") (unit 1))))', ')']
            L.append(' '.join(out))
        for (a, b) in self.segs:
            L.append(f'(wire (pts (xy {a[0] * GRID:.3f} {a[1] * GRID:.3f}) (xy {b[0] * GRID:.3f} {b[1] * GRID:.3f})) (stroke (width 0) (type default)) (uuid "{U()}"))')
        for c in sorted(self.junctions):
            L.append(f'(junction (at {c[0] * GRID:.3f} {c[1] * GRID:.3f}) (diameter 0) (color 0 0 0 0) (uuid "{U()}"))')
        for c in self.nc:
            L.append(f'(no_connect (at {c[0] * GRID:.3f} {c[1] * GRID:.3f}) (uuid "{U()}"))')
        for kind, net, gx, gy, ang in self.labels:
            X, Y = gx * GRID, gy * GRID
            just = 'left' if ang in (0, 270) else 'right'
            if kind == 'global':
                L.append(f'(global_label {q(net)} (shape bidirectional) (at {X:.3f} {Y:.3f} {ang}) (fields_autoplaced yes) '
                         f'(effects (font (size 1.27 1.27)) (justify {just})) (uuid "{U()}") '
                         f'(property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {X:.3f} {Y:.3f} 0) (effects (font (size 1.27 1.27)) (hide yes))))')
            else:
                L.append(f'(label {q(net)} (at {X:.3f} {Y:.3f} {ang}) (fields_autoplaced yes) (effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid "{U()}"))')
        for (x, y, s, size, bold) in self.notes:
            b = ' bold' if bold else ''
            L.append(f'(text {q(s)} (exclude_from_sim no) (at {x:.2f} {y:.2f} 0) (effects (font (size {size} {size}){b}) (justify left bottom)) (uuid "{U()}"))')
        for (x0, y0, x1, y1, title) in self.boxes:
            L.append(f'(rectangle (start {x0:.2f} {y0:.2f}) (end {x1:.2f} {y1:.2f}) (stroke (width 0.2) (type dash) (color 120 120 120 1)) (fill (type none)) (uuid "{U()}"))')
            if title:
                L.append(f'(text {q(title)} (exclude_from_sim no) (at {x0 + 1.5:.2f} {y0 + 3.2:.2f} 0) (effects (font (size 2 2) bold) (justify left bottom)) (uuid "{U()}"))')
        L.append(')')
        open(path, 'w').write('\n'.join(L) + '\n')
