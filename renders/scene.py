"""Render of the rev A 2 m transceiver in a Hammond 1555J2GY (160 x 90 x 61 mm).
Control positions come from trx_2m_revA/design.py (PCB 146 x 74 centred in the box).
All dimensions in mm, scaled to metres."""
import bpy, bmesh, math, sys
from mathutils import Vector

S = 0.001
OUT = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else 'hero'
SAMPLES = int(sys.argv[sys.argv.index('--') + 2]) if '--' in sys.argv and len(sys.argv) > sys.argv.index('--') + 2 else 96
PCT = int(sys.argv[sys.argv.index('--') + 3]) if '--' in sys.argv and len(sys.argv) > sys.argv.index('--') + 3 else 100

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

L, W, H = 160.0, 90.0, 61.0
LID_T = 14.0                       # lid height; base = H - LID_T
BASE_H = H - LID_T
R_CORNER = 7.0
TOP = H                            # z of lid top surface


def lid(px, py):                    # PCB coords (KiCad, y down) -> box coords
    return (px + 7.0 - 80.0, 37.0 - py)


# ------------------------------------------------------------------ materials
def mat(name, color, rough=0.5, metal=0.0, coat=0.0, emis=None, sss=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Coat Weight'].default_value = coat
    return m

M_BOX = mat('polycarb_grey', (0.36, 0.37, 0.38), rough=0.42)
M_LID = mat('polycarb_lid', (0.36, 0.37, 0.38), rough=0.38)
M_ALU = mat('alu', (0.80, 0.80, 0.82), rough=0.28, metal=1.0)
M_ALU_DARK = mat('alu_black', (0.03, 0.03, 0.035), rough=0.35, metal=0.6)
M_GOLD = mat('gold', (1.0, 0.78, 0.40), rough=0.2, metal=1.0)
M_NICKEL = mat('nickel', (0.75, 0.74, 0.72), rough=0.25, metal=1.0)
M_RUBBER = mat('rubber', (0.025, 0.025, 0.028), rough=0.75)
M_CAP_RED = mat('cap_red', (0.55, 0.04, 0.03), rough=0.45)
M_CAP_GREY = mat('cap_grey', (0.08, 0.08, 0.09), rough=0.5)
M_HOLE = mat('hole_dark', (0.01, 0.01, 0.01), rough=0.9)
M_INK = mat('ink', (0.025, 0.025, 0.03), rough=0.55)
M_GLASS = mat('glass', (1, 1, 1), rough=0.02)
g = M_GLASS.node_tree.nodes['Principled BSDF']
g.inputs['Transmission Weight'].default_value = 1.0
g.inputs['IOR'].default_value = 1.5
M_BLACKPLASTIC = mat('black_plastic', (0.02, 0.02, 0.022), rough=0.4)
M_FLOOR = mat('floor', (0.10, 0.105, 0.11), rough=0.55)

# LCD: reflective memory LCD with the firmware screen
M_LCD = bpy.data.materials.new('lcd')
M_LCD.use_nodes = True
nt = M_LCD.node_tree
bsdf = nt.nodes['Principled BSDF']
tex = nt.nodes.new('ShaderNodeTexImage')
tex.image = bpy.data.images.load('/home/claude/render/lcd.png')
tex.interpolation = 'Closest'
nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
bsdf.inputs['Roughness'].default_value = 0.25
bsdf.inputs['Coat Weight'].default_value = 0.6
bsdf.inputs['Coat Roughness'].default_value = 0.03


# ------------------------------------------------------------------ helpers
def link(o):
    bpy.context.collection.objects.link(o)
    return o


def rounded_box(name, sx, sy, sz, r, z0, edge=1.2, m=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx * S; v.co.y *= sy * S; v.co.z = (v.co.z + 0.5) * sz * S + z0 * S
    vert_edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-6]
    bmesh.ops.bevel(bm, geom=vert_edges, offset=r * S, segments=10, affect='EDGES', profile=0.5)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    o = link(bpy.data.objects.new(name, me))
    if edge:
        b = o.modifiers.new('bev', 'BEVEL')
        b.width = edge * S; b.segments = 4; b.limit_method = 'ANGLE'; b.angle_limit = math.radians(40)
    for p in me.polygons:
        p.use_smooth = True
    if m:
        me.materials.append(m)
    return o


def cyl(name, r, h, loc, rot=(0, 0, 0), m=None, verts=64, bevel=0.0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r * S, depth=h * S,
                                        location=[c * S for c in loc], rotation=rot)
    o = bpy.context.active_object
    o.name = name
    if bevel:
        b = o.modifiers.new('bev', 'BEVEL'); b.width = bevel * S; b.segments = 3
        b.limit_method = 'ANGLE'
    bpy.ops.object.shade_smooth()
    if m:
        o.data.materials.append(m)
    return o


def cube(name, size, loc, m=None, bevel=0.0, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=[c * S for c in loc], rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = [c * S for c in size]
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        b = o.modifiers.new('bev', 'BEVEL'); b.width = bevel * S; b.segments = 3
    if m:
        o.data.materials.append(m)
    return o


def cut(target, cutter):
    b = target.modifiers.new('cut_' + cutter.name, 'BOOLEAN')
    b.operation = 'DIFFERENCE'; b.object = cutter; b.solver = 'EXACT'
    cutter.hide_render = True; cutter.hide_viewport = True
    # boolean before bevel so the hole edges stay crisp
    target.modifiers.move(len(target.modifiers) - 1, 0)


def joined(name, objs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = name
    return o


def label(txt, loc, size, rot=(0, 0, 0), align='CENTER', m=M_INK, bold=False):
    cu = bpy.data.curves.new('t_' + txt, 'FONT')
    cu.body = txt
    cu.size = size * S
    cu.align_x = align
    cu.align_y = 'CENTER'
    cu.extrude = 0.03 * S
    o = link(bpy.data.objects.new('t_' + txt, cu))
    o.location = [c * S for c in loc]
    o.rotation_euler = rot
    o.data.materials.append(m)
    if bold:
        o.data.offset = 0.04 * S
    return o


# ------------------------------------------------------------------ enclosure
base = rounded_box('base', L, W, BASE_H - 0.6, R_CORNER, 0.0, m=M_BOX)
lidb = rounded_box('lid', L, W, LID_T, R_CORNER, BASE_H, m=M_LID)
# parting line: dark gasket band
gasket = rounded_box('gasket', L - 0.8, W - 0.8, 0.8, R_CORNER - 0.4, BASE_H - 0.7, edge=0, m=M_RUBBER)

# lid corner screw recesses + screws
for sx in (-1, 1):
    for sy in (-1, 1):
        x, y = sx * (L / 2 - 6.5), sy * (W / 2 - 6.5)
        c = cyl('screw_recess', 3.6, 6, (x, y, TOP), verts=48)
        cut(lidb, c)
        cyl('screw', 2.8, 1.2, (x, y, TOP - 2.6), m=M_NICKEL, bevel=0.5)
        cube('screw_slot', (4.2, 0.7, 0.8), (x, y, TOP - 2.0), m=M_HOLE, rot=(0, 0, math.radians(30 * sx * sy)))

# ---- LCD window (24 x 24 cut, display 1 mm under the lid surface)
lcx, lcy = lid(110, 22)
win = cube('lcd_win', (26.0, 26.0, 10), (lcx, lcy, TOP), bevel=0)
cut(lidb, win)
cube('lcd_bezel', (27.5, 27.5, 3.0), (lcx, lcy, TOP - 2.5), m=M_BLACKPLASTIC)
bpy.ops.mesh.primitive_plane_add(size=1, location=(lcx * S, lcy * S, (TOP - 0.95) * S))
scr = bpy.context.active_object
scr.name = 'lcd_screen'
scr.scale = (23.0 * S, 23.0 * S, 1)
scr.data.materials.append(M_LCD)
cube('lcd_glass', (25.8, 25.8, 0.7), (lcx, lcy, TOP - 0.5), m=M_GLASS)

# ---- tuning knob (encoder SW2)
kx, ky = lid(104, 49)
cut(lidb, cyl('knob_hole', 4.0, 10, (kx, ky, TOP)))
cyl('enc_nut', 5.2, 1.6, (kx, ky, TOP + 0.8), m=M_NICKEL, verts=6, bevel=0.3)
knob = cyl('knob', 10.0, 14.0, (kx, ky, TOP + 1.8 + 7.0), m=M_ALU, verts=96, bevel=0.8)
# knurl: 48 fine ribs around the skirt
for i in range(48):
    a = 2 * math.pi * i / 48
    cube(f'kn{i}', (0.7, 0.9, 8.5), (kx + 10.05 * math.cos(a), ky + 10.05 * math.sin(a), TOP + 1.8 + 5.6),
         m=M_ALU, rot=(0, 0, a), bevel=0.2)
dimple = cyl('knob_dimple', 6.5, 2.0, (kx, ky, TOP + 1.8 + 14.4))
cut(knob, dimple)
cube('knob_mark', (0.9, 4.0, 0.4), (kx, ky + 7.6, TOP + 1.8 + 14.05), m=M_INK)
label('TUNE', (kx - 16.0, ky + 4.0, TOP + 0.02), 3.0)

# ---- buttons MODE / FILTER / PTT with silicone boots
for (px, name, m) in ((96, 'MODE', M_CAP_GREY), (107, 'FILTER', M_CAP_GREY), (118, 'PTT', M_CAP_RED)):
    bx, by = lid(px, 66)
    cut(lidb, cyl('btn_hole', 4.8, 10, (bx, by, TOP)))
    cyl('boot_' + name, 4.6, 1.8, (bx, by, TOP + 0.9), m=M_RUBBER, bevel=0.6)
    cyl('cap_' + name, 3.7, 3.2, (bx, by, TOP + 3.0), m=m, bevel=0.9)
    label(name, (bx, by - 8.2, TOP + 0.02), 2.3)

# ---- microphone port
mx, my = lid(88, 58)
cut(lidb, cyl('mic_hole', 1.3, 10, (mx, my, TOP)))
label('MIC', (mx - 5.0, my, TOP + 0.02), 2.0)

# ---- speaker grille, upper left
gx, gy, gr = -42.0, 8.0, 22.0
holes = []
pitch = 3.6
for j in range(-8, 9):
    for i in range(-8, 9):
        x = i * pitch + (pitch / 2 if j % 2 else 0)
        y = j * pitch * 0.866
        if x * x + y * y < (gr - 1.5) ** 2:
            holes.append(cyl('sh', 1.05, 10, (gx + x, gy + y, TOP), verts=12))
cut(lidb, joined('speaker_holes', holes))
# dark speaker cone visible through the holes
cyl('speaker', 23.0, 1.0, (gx, gy, TOP - 4.0), m=M_HOLE)

# ---- panel graphics
label('2 m  CW / SSB', (-42.0, -26.0, TOP + 0.02), 5.2, bold=True)
label('144 - 148 MHz   5 W', (-42.0, -33.5, TOP + 0.02), 2.8)
# thin rule framing the control area
cube('rule', (0.35, 70.0, 0.04), (7.0, 0.0, TOP + 0.02), m=M_INK)

# ------------------------------------------------------------------ end walls (jack height ~ board top + 4 mm)
JZ = 33.0
# left end: SMA bulkhead (PCB edge-mount at y=37)
_, sy_ = lid(4.6, 37)
ex = -L / 2
cut(base, cyl('sma_hole', 3.3, 10, (ex, sy_, JZ), rot=(0, math.pi / 2, 0)))
cyl('sma_nut', 4.6, 2.2, (ex - 1.1, sy_, JZ), rot=(0, math.pi / 2, 0), m=M_GOLD, verts=6, bevel=0.3)
cyl('sma_body', 3.1, 7.0, (ex - 5.6, sy_, JZ), rot=(0, math.pi / 2, 0), m=M_GOLD, bevel=0.3)
# stubby whip on the SMA: black hinge + 150 mm whip angled up
cyl('ant_base', 4.6, 14.0, (ex - 16.0, sy_, JZ), rot=(0, math.pi / 2, 0), m=M_RUBBER, bevel=1.0)
hinge = Vector((ex - 24.0, sy_, JZ))
cyl('ant_hinge', 4.8, 9.0, hinge, rot=(math.pi / 2, 0, 0), m=M_RUBBER, bevel=1.2)
ang = math.radians(78)
d = Vector((-math.cos(ang), 0, math.sin(ang)))
mid = hinge + d * 80.0
cyl('ant_whip', 4.2, 150.0, mid, rot=(0, -(math.pi / 2 - ang), 0), m=M_RUBBER, bevel=0)
tip = hinge + d * 156.0
bpy.ops.mesh.primitive_uv_sphere_add(radius=4.2 * S, location=tip * S)
bpy.ops.object.shade_smooth()
bpy.context.active_object.data.materials.append(M_RUBBER)

# right end: USB-C, PHONES, MIC/PTT, KEY
rx = L / 2
_, uy = lid(142.2, 15.5)
usb = cube('usb_cut', (10, 9.6, 3.8), (rx, uy, JZ - 2.0), bevel=0)
cut(base, usb)
cube('usb_shell', (2.0, 8.9, 3.2), (rx - 1.4, uy, JZ - 2.0), m=M_NICKEL, bevel=0.4)
cube('usb_tongue', (1.0, 6.0, 0.7), (rx - 0.6, uy, JZ - 2.0), m=M_HOLE)
label('USB-C', (rx + 0.03, uy, JZ + 4.5), 2.2, rot=(math.pi / 2, 0, math.pi / 2))
for py, name in ((30, 'PHONES'), (44, 'MIC/PTT'), (58, 'KEY')):
    _, jy = lid(137.5, py)
    cut(base, cyl('jack_hole', 3.2, 10, (rx, jy, JZ), rot=(0, math.pi / 2, 0)))
    cyl('jack_nut', 4.2, 1.6, (rx + 0.8, jy, JZ), rot=(0, math.pi / 2, 0), m=M_NICKEL, bevel=0.3)
    j = cyl('jack_bore', 1.8, 1.0, (rx + 1.2, jy, JZ), rot=(0, math.pi / 2, 0), m=M_HOLE)
    label(name, (rx + 0.03, jy, JZ + 7.0), 2.0, rot=(math.pi / 2, 0, math.pi / 2))
# front wall: power slide switch
px_, _ = lid(86, 71.5)
fy = -W / 2
cut(base, cube('sw_cut', (9.5, 10, 4.0), (px_, fy, JZ - 4.0)))
cube('sw_body', (9.0, 1.0, 3.6), (px_, fy + 0.8, JZ - 4.0), m=M_HOLE)
cube('sw_lever', (3.0, 3.0, 2.4), (px_ + 1.8, fy - 0.6, JZ - 4.0), m=M_BLACKPLASTIC, bevel=0.4)
label('OFF    ON', (px_, fy - 0.03, JZ + 0.6), 2.0, rot=(math.pi / 2, 0, 0))
label('POWER', (px_, fy - 0.03, JZ - 9.0), 2.0, rot=(math.pi / 2, 0, 0))
# rubber feet
for sx in (-1, 1):
    for sy in (-1, 1):
        cyl('foot', 5.0, 2.0, (sx * (L / 2 - 14), sy * (W / 2 - 12), -1.0), m=M_RUBBER, bevel=0.6)

# ------------------------------------------------------------------ floor, lights, camera
bpy.ops.mesh.primitive_plane_add(size=3.0, location=(0, 0, -2.0 * S))
floor = bpy.context.active_object
floor.data.materials.append(M_FLOOR)

world = bpy.data.worlds.new('w')
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes['Background']
bg.inputs['Color'].default_value = (0.55, 0.58, 0.62, 1)
bg.inputs['Strength'].default_value = 0.12


def area(name, loc, size, power, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.shape = 'RECTANGLE'
    ld.size, ld.size_y = size
    ld.energy = power
    ld.color = color
    o = link(bpy.data.objects.new(name, ld))
    o.location = loc
    o.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return o

area('key', (0.25, -0.30, 0.45), (0.35, 0.25), 9, (1.0, 0.97, 0.92))
area('fill', (-0.40, -0.10, 0.30), (0.40, 0.40), 3, (0.9, 0.95, 1.0))
area('rim', (0.10, 0.45, 0.30), (0.40, 0.10), 6)

cam_d = bpy.data.cameras.new('cam')
cam = link(bpy.data.objects.new('cam', cam_d))
sc.camera = cam
target = Vector((0.004, 0.0, 0.045))
if OUT == 'hero':
    cam.location = (0.255, -0.310, 0.235)
    target = Vector((0.012, -0.012, 0.040))
    cam_d.lens = 50
    cam_d.dof.use_dof = True
    cam_d.dof.focus_distance = (Vector(cam.location) - target).length
    cam_d.dof.aperture_fstop = 8.0
    res = (1800, 1200)
elif OUT == 'top':
    cam.location = (-0.004, 0.0, 0.60)
    target = Vector((-0.004, 0.0, 0.0))
    cam_d.type = 'ORTHO'
    cam_d.ortho_scale = 0.205
    res = (1600, 1000)
else:  # 'side' : left/back view showing SMA + antenna
    cam.location = (-0.33, -0.24, 0.16)
    target = Vector((-0.06, 0.0, 0.07))
    cam_d.lens = 45
    res = (1600, 1200)
cam_d.clip_start = 0.005
cam.rotation_euler = (target - Vector(cam.location)).to_track_quat('-Z', 'Y').to_euler()

r = sc.render
r.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 8
r.resolution_x, r.resolution_y = res
r.resolution_percentage = PCT
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium High Contrast'
sc.view_settings.exposure = -0.3
r.filepath = f'/home/claude/render/trx_{OUT}.png'
bpy.ops.render.render(write_still=True)
print('WROTE', r.filepath)
