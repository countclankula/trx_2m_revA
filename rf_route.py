"""Simple grid A* router for the RF / PA nets ("default RF routing").

RF nets go on F.Cu as microstrip over the solid In1 ground plane. B.Cu + vias are used only if F.Cu is blocked.
All other nets are deliberately left unrouted (ratsnest) for the user to route or autoroute.
"""
import os, sys, math, heapq
import numpy as np
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from netclasses import RF, PA

PCB = HERE + '/kicad/trx.kicad_pcb'
MM = pcbnew.FromMM
RES = 0.125
BW, BH = 146.0, 74.0
NX, NY = int(BW / RES) + 1, int(BH / RES) + 1
CLR = 0.25
WIDTH = {**{n: 0.36 for n in RF}, **{n: 0.8 for n in PA}}
WIDTH.update({'MIXR_IF': 0.25, 'QSD_IN': 0.2, 'QSE_OUT': 0.2, 'Q8_D': 0.6, 'Q9_D': 0.6, 'Q9_G': 0.6})
LAYERS = [pcbnew.F_Cu, pcbnew.B_Cu]

PLACED = HERE + '/kicad/trx_placed.kicad_pcb'
RESULT = []
def run(PRIORITY):
    global b, own, netid, pads_by_net, VB
    b = pcbnew.LoadBoard(PLACED)
    # remove previous routing of these nets (re-runnable)
    for t in list(b.GetTracks()):
        if t.GetNetname() in WIDTH:
            b.Remove(t)

    def c(v):
        return int(round(v / RES))

    # --- obstacle maps: owner net id per cell per layer (-1 free, -2 hard block)
    own = np.full((2, NX, NY), -1, dtype=np.int32)
    netid = {}
    def nid(name):
        return netid.setdefault(name, len(netid))

    def mark_box(layer, x1, y1, x2, y2, val):
        i1, j1, i2, j2 = max(0, c(x1)), max(0, c(y1)), min(NX - 1, c(x2)), min(NY - 1, c(y2))
        sub = own[layer, i1:i2 + 1, j1:j2 + 1]
        if val == -2:
            sub[:] = -2
        else:
            free = sub == -1
            sub[free] = val
            clash = (sub >= 0) & (sub != val)
            sub[clash] = -2

    pads_by_net = {}
    for f in b.GetFootprints():
        for p in f.Pads():
            bb = p.GetBoundingBox()
            x1, y1, x2, y2 = (pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()))
            n = p.GetNetname()
            lay = []
            if p.IsOnLayer(pcbnew.F_Cu): lay.append(0)
            if p.IsOnLayer(pcbnew.B_Cu): lay.append(1)
            lc = max(0.0, pcbnew.ToMM(p.GetLocalClearance() or 0) - CLR) if hasattr(p, 'GetLocalClearance') else 0.0
            for L in lay:
                mark_box(L, x1, y1, x2, y2, nid(n) if n else -2)
                if lc > 0:
                    # extra keep-out ring for pads with a larger local clearance (e.g. Mini-Circuits footprints)
                    for (ax1, ay1, ax2, ay2) in ((x1 - lc, y1 - lc, x1, y2 + lc), (x2, y1 - lc, x2 + lc, y2 + lc), (x1, y1 - lc, x2, y1), (x1, y2, x2, y2 + lc)):
                        mark_box(L, ax1, ay1, ax2, ay2, nid(n) if n else -2)
            if n in WIDTH:
                pads_by_net.setdefault(n, []).append((f.GetReference(), p.GetNumber(), (x1 + x2) / 2, (y1 + y2) / 2, x1, y1, x2, y2, lay))
    # board edge keep-out
    for L in (0, 1):
        m = c(0.6)
        own[L, :m, :] = -2; own[L, -m:, :] = -2; own[L, :, :m] = -2; own[L, :, -m:] = -2
    # existing (non-RF) tracks & vias
    for t in b.GetTracks():
        pass

    def blocked_for(L, net, half):
        """Boolean map of cells that the centre of a track of half-width `half` may NOT occupy."""
        occ = (own[L] != -1) & (own[L] != nid(net))
        r = int(math.ceil((half + CLR) / RES))
        # dilate by r (square approx)
        out = occ.copy()
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                if dx * dx + dy * dy > r * r:
                    continue
                sh = np.zeros_like(occ)
                xs = slice(max(0, dx), NX + min(0, dx)); xd = slice(max(0, -dx), NX + min(0, -dx))
                ys = slice(max(0, dy), NY + min(0, dy)); yd = slice(max(0, -dy), NY + min(0, -dy))
                sh[xd, yd] = occ[xs, ys]
                out |= sh
        return out

    VB = [None]
    DIRS = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]

    def astar(starts, goals, blk, allow_b):
        """starts/goals: sets of (L,i,j)."""
        gi = np.array([[g[1], g[2]] for g in goals])
        def h(i, j):
            d = np.abs(gi - [i, j]).min(axis=0) if False else None
            dx = np.min(np.abs(gi[:, 0] - i)); dy = np.min(np.abs(gi[:, 1] - j))
            return math.hypot(dx, dy)
        openh = []
        g = {}
        prev = {}
        for s in starts:
            g[s] = 0.0
            heapq.heappush(openh, (h(s[1], s[2]), 0.0, s, None))
        seen = set()
        n = 0
        while openh:
            f, gc, cur, d0 = heapq.heappop(openh)
            if cur in seen:
                continue
            seen.add(cur)
            n += 1
            if n > 400000:
                return None
            if cur in goals:
                path = [cur]
                while path[-1] in prev:
                    path.append(prev[path[-1]])
                return path[::-1]
            L, i, j = cur
            for dx, dy, cost in DIRS:
                ni, nj = i + dx, j + dy
                if not (0 <= ni < NX and 0 <= nj < NY):
                    continue
                if blk[L][ni, nj] and (L, ni, nj) not in goals:
                    continue
                step = cost * (1.0 if L == 0 else 4.0)
                # bend penalty
                if d0 is not None and d0 != (dx, dy):
                    step += 0.6
                nxt = (L, ni, nj); ng = gc + step
                if ng < g.get(nxt, 1e18):
                    g[nxt] = ng; prev[nxt] = cur
                    heapq.heappush(openh, (ng + h(ni, nj), ng, nxt, (dx, dy)))
            if allow_b:
                nxt = (1 - L, i, j)
                if not blk[1 - L][i, j] and not VB[0][i, j]:
                    ng = gc + 25
                    if ng < g.get(nxt, 1e18):
                        g[nxt] = ng; prev[nxt] = cur
                        heapq.heappush(openh, (ng + h(i, j), ng, nxt, d0))
        return None

    def pad_cells(pd, L):
        _, _, _, _, x1, y1, x2, y2, lay = pd
        if L not in lay:
            return set()
        cells = set()
        # interior cells (shrunk a little so the track end sits inside the pad)
        for i in range(c(x1 + 0.1), c(x2 - 0.1) + 1):
            for j in range(c(y1 + 0.1), c(y2 - 0.1) + 1):
                cells.add((L, i, j))
        if not cells:
            cells.add((L, c((x1 + x2) / 2), c((y1 + y2) / 2)))
        return cells

    def commit(net, path, w):
        """Create tracks/vias and mark occupancy."""
        ni = b.FindNet(net)
        pts = [(p[0], p[1] * RES, p[2] * RES) for p in path]
        # simplify collinear
        simp = [pts[0]]
        for k in range(1, len(pts) - 1):
            a, m, z = simp[-1], pts[k], pts[k + 1]
            if a[0] == m[0] == z[0]:
                v1 = (m[1] - a[1], m[2] - a[2]); v2 = (z[1] - m[1], z[2] - m[2])
                if abs(v1[0] * v2[1] - v1[1] * v2[0]) < 1e-9:
                    continue
            simp.append(m)
        simp.append(pts[-1])
        for a, z in zip(simp, simp[1:]):
            if a[0] != z[0]:
                v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(MM(a[1]), MM(a[2]))); v.SetWidth(MM(0.7)); v.SetDrill(MM(0.35)); v.SetNet(ni); b.Add(v)
                for L in (0, 1):
                    mark_box(L, a[1] - 0.35, a[2] - 0.35, a[1] + 0.35, a[2] + 0.35, nid(net))
                continue
            if (a[1], a[2]) == (z[1], z[2]):
                continue
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(a[1]), MM(a[2]))); t.SetEnd(pcbnew.VECTOR2I(MM(z[1]), MM(z[2])))
            t.SetWidth(MM(w)); t.SetLayer(LAYERS[a[0]]); t.SetNet(ni); b.Add(t)
        for p in path:
            L, i, j = p
            r = int(math.ceil((w / 2) / RES))
            sub = own[L, max(0, i - r):i + r + 1, max(0, j - r):j + r + 1]
            sub[sub == -1] = nid(net)

    def span(n):
        ps = pads_by_net[n]
        return max(math.hypot(a[2] - z[2], a[3] - z[3]) for a in ps for z in ps)
    nets = sorted([n for n in pads_by_net if len(pads_by_net[n]) >= 2], key=span)
    nets = [n for n in PRIORITY if n in nets] + [n for n in nets if n not in PRIORITY]
    ok, fail = 0, []
    for net in nets:
        w = WIDTH[net]
        blk = [blocked_for(0, net, w / 2), blocked_for(1, net, w / 2)]
        VB[:] = [blocked_for(0, net, 0.35) | blocked_for(1, net, 0.35)]
        pads = pads_by_net[net]
        # tree growth: start from first pad
        tree = set()
        for L in (0, 1):
            tree |= pad_cells(pads[0], L)
        remaining = pads[1:]
        good = True
        while remaining:
            # nearest remaining pad to tree
            tx = np.array([[t[1], t[2]] for t in tree])
            def dist(pd):
                return np.min(np.hypot(tx[:, 0] - pd[2] / RES, tx[:, 1] - pd[3] / RES))
            remaining.sort(key=dist)
            tgt = remaining.pop(0)
            goals = pad_cells(tgt, 0) | pad_cells(tgt, 1)
            path = astar(tree, goals, blk, allow_b=False)
            if path is None:
                path = astar(tree, goals, blk, allow_b=True)
            if path is None:
                good = False
                fail.append(f'{net}->{tgt[0]}.{tgt[1]}')
                continue
            commit(net, path, w)
            tree |= set(path) | goals
        ok += good
    RESULT[:] = [ok, len(nets), fail, b]

prio = []
best = None
for attempt in range(5):
    run(prio)
    ok, n, fail, brd = RESULT
    print(f'attempt {attempt}: routed {ok}/{n}; failures: {fail}')
    if best is None or len(fail) < len(best[2]):
        best = (ok, n, fail, brd)
    if not fail:
        break
    for f in fail:
        net = f.split('->')[0]
        if net in prio:
            prio.remove(net)
        prio.insert(0, net)
ok, n, fail, brd = best
print(f'routed nets: {ok}/{n}; failures: {fail}')
pcbnew.ZONE_FILLER(brd).Fill(brd.Zones())
pcbnew.SaveBoard(PCB, brd)
