"""Simulate KiCad connectivity on a generated Sheet and report short circuits (cells where two nets meet)."""
def check(S):
    from collections import defaultdict
    parent = {}
    def f(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    def u(a, b):
        parent[f(a)] = f(b)
    pts = {}   # point -> list of (kind, netname)
    for inst in list(S.insts.values()):
        for p in inst.pins:
            n = inst.nets.get(p['num'])
            pts.setdefault((p['gx'], p['gy']), []).append(('pin', n, inst.ref + ':' + p['num']))
    for inst in S.pwr:
        p = inst.pins[0]
        pts.setdefault((p['gx'], p['gy']), []).append(('pwr', inst.value, inst.ref))
    for kind, net, x, y, a in S.labels:
        pts.setdefault((x, y), []).append(('lbl', net, kind))
    segs = S.segs
    for (a, b) in segs:
        u(('pt',) + a, ('pt',) + b)
        x0, x1 = sorted((a[0], b[0])); y0, y1 = sorted((a[1], b[1]))
        for c in list(pts):
            if x0 <= c[0] <= x1 and y0 <= c[1] <= y1:
                u(('pt',) + c, ('pt',) + a)
        # wire endpoints of other segments lying on this one
    ends = set()
    for (a, b) in segs:
        ends.add(a); ends.add(b)
    for (a, b) in segs:
        x0, x1 = sorted((a[0], b[0])); y0, y1 = sorted((a[1], b[1]))
        for c in ends:
            if x0 <= c[0] <= x1 and y0 <= c[1] <= y1:
                u(('pt',) + c, ('pt',) + a)
    groups = defaultdict(set)
    where = defaultdict(list)
    for c, items in pts.items():
        r = f(('pt',) + c)
        for kind, n, who in items:
            if n:
                groups[r].add(n)
                where[r].append((n, who, c))
    bad = []
    for r, ns in groups.items():
        if len(ns) > 1:
            bad.append((sorted(ns), where[r][:12]))
    return bad
