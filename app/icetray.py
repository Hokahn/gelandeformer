"""Mode 2 and 4: silicone ice-cube tray (outer form, PETG frame, core) and chocolate mold (outer form, core,
no frame; round or n-gon cavities in a free grid), both with terrain on top.

Casting coordinates (mm): tray top surface (water level) at z=0, cups open upward.
The frame sits inside the silicone plate; the outer form and the core are the 3D-printed mold.
"""
import os, json
import numpy as np
import manifold3d as m3
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource
from matplotlib.textpath import TextPath
from matplotlib.font_manager import FontProperties

from i18n import tr, num, weight
from candle import material
from common import save_settings, Terrain, heightfield, save_stl, on_bed, SEG

LAYOUT = {4: (2, 2), 6: (3, 2), 8: (4, 2)}

DEFAULTS = dict(
    count=4, cols=2, rows=2, cubes=[], cube_d=50.0, cube_h=50.0, base=20.0, exag_mode='auto', exag=1.5,
    max_auto_exag=2.0, min_exag=1.0,  # mountains stay at least this steep (1 = natural), low valleys go flat
    draft=3.0, fillet=2.0, wall=4.0, floor=5.0, gap=14.0, plate_t=7.0, label='', grid=0.15, source='auto',
    rim=10.0, corner=15.0,          # silicone around the outer cups and corner radius: room for anchors in the frame
    pin_d=4.0, pin_press=0.1, pin_slip=0.4, pin_depth=10.0,  # steel dowel pins: press fit in the form, loose elsewhere
    label_depth=1.4, lowpoly=0.0,  # lowpoly: terrain grid in mm (0 = original)
    lid=False, lid_clear=0.3, lid_top=2.5, lid_wall=2.5, lid_lip=5.0, lid_round=2.0,  # sliding PETG lid over the open ice
)
# chocolate: small pralines, free grid, round or n-gon, no frame in the silicone
CHOCO_DEFAULTS = dict(DEFAULTS, kind='schoko', frame=False, shape='circle', n=6, cols=4, rows=3, cube_d=30.0, cube_h=14.0,
                      base=4.0, max_auto_exag=4.0, min_exag=1.0, draft=5.0, fillet=1.0, wall=3.0, floor=3.0, gap=6.0, plate_t=5.0,
                      rim=6.0, corner=8.0, grid=0.1)
CHOCOLATE_DENSITY = 1.3  # g/cm³
SILICONE_DENSITY = 1.1  # g/cm³, typical for platinum mould silicone; check the datasheet
ANCHOR_R, ANCHOR_CS, ANCHOR_STEP = 2.0, 0.8, 10.0  # anchor holes in the frame: radius, 45° countersink per side, spacing


def sd_rrect(x, y, hx, hy, rc):
    """Signed distance to a rounded rectangle centred at 0 (negative inside)."""
    qx, qy = abs(x) - (hx - rc), abs(y) - (hy - rc)
    return np.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - rc


def rrect_path(hx, hy, rc, step):
    """Evenly spaced points along a rounded rectangle, starting on the x axis; a multiple of 4,
    so the points are symmetric about both axes."""
    sx, sy, arc = 2 * (hy - rc), 2 * (hx - rc), np.pi / 2 * rc
    total = 2 * (sx + sy) + 4 * arc
    n = max(4, 4 * int(round(total / (4 * step))))
    corners = [(hx - rc, hy - rc), (-(hx - rc), hy - rc), (-(hx - rc), -(hy - rc)), (hx - rc, -(hy - rc))]
    pts = []  # anticlockwise from (hx, 0): right half side, corner, top, corner, left, corner, bottom, corner, right half
    for k, s in enumerate(np.arange(n) * total / n):
        for i, (ln, kind) in enumerate([(sx / 2, 'L0'), (arc, 'A0'), (sy, 'L1'), (arc, 'A1'), (sx, 'L2'), (arc, 'A2'),
                                        (sy, 'L3'), (arc, 'A3'), (sx / 2, 'L4')]):
            if s <= ln + 1e-9:
                t = s
                if kind == 'L0': pts.append((hx, t))
                elif kind == 'L1': pts.append((hx - rc - t, hy))
                elif kind == 'L2': pts.append((-hx, hy - rc - t))
                elif kind == 'L3': pts.append((-(hx - rc) + t, -hy))
                elif kind == 'L4': pts.append((hx, -(hy - rc) + t))
                else:
                    c = corners[int(kind[1])]; a = int(kind[1]) * np.pi / 2 + t / rc
                    pts.append((c[0] + rc * np.cos(a), c[1] + rc * np.sin(a)))
                break
            s -= ln
    return pts


def anchor_points(pl_hx, pl_hy, pl_rc, fr_hx, centres, r_cut):
    """Anchor holes over the whole part of the frame that lies in the silicone: one row along the plate
    edge (so the corners are held too), then a hex grid inside, all clear of the cup openings."""
    edge = ANCHOR_R + ANCHOR_CS + 2.0  # silicone and frame material left around each hole
    ok = lambda x, y: (sd_rrect(x, y, pl_hx, pl_hy, pl_rc) <= -edge + 1e-6 and
                       min(np.hypot(x - cx, y - cy) for cx, cy in centres) >= r_cut + edge)
    ring = [q for q in rrect_path(pl_hx - edge, pl_hy - edge, max(pl_rc - edge, 1.0), ANCHOR_STEP) if ok(*q)]
    pts = list(ring)
    n = int(fr_hx // ANCHOR_STEP) + 2
    dy = ANCHOR_STEP * np.sqrt(3) / 2
    for iy in range(-n, n + 1):
        off = 0.5 if iy % 2 else 0.0
        for ix in range(-n, n + 1):
            x, y = (ix + off) * ANCHOR_STEP, iy * dy
            if (off and ix == n) or not ok(x, y):
                continue
            if all(np.hypot(x - a, y - b) >= ANCHOR_STEP * 0.8 for a, b in ring):
                pts.append((x, y))
    return pts


def segments(p):
    """Number of corners of a cavity: a circle (fine polygon) or a regular n-gon with a corner on the x axis,
    the same way manifold3d places them in cylinder() and revolve()."""
    return SEG if p.get('shape', 'circle') == 'circle' else max(3, int(p['n']))


def shape_r(X, Y, p):
    """'Radius' of points for the cavity shape: the shape's own scale, equal to R exactly on its outline."""
    if p.get('shape', 'circle') == 'circle':
        return np.hypot(X, Y)
    n = segments(p)
    th = (2 * np.arange(n) + 1) * np.pi / n  # edge normals lie between the corners
    return np.max(X[..., None] * np.cos(th) + Y[..., None] * np.sin(th), axis=-1) / np.cos(np.pi / n)


def cube_terrain(c, p, log):
    """Elevation data and vertical scale of one cube (sv: mm of cube per metre of terrain)."""
    R = p['cube_d'] / 2
    scale_den = 2 * c['radius_m'] * 1000 / p['cube_d']
    T = Terrain(c['lon'], c['lat'], scale_den, R + 1.5, R + 1.5, p['grid'], p['source'], log)
    ins = shape_r(T.X, T.Y, p) <= R
    lo, hi = float(T.elev[ins].min()), float(T.elev[ins].max())
    # order of priority: 1. total height, 2. minimum base, 3. exaggeration: automatic fills the rest, between the
    # minimum and the maximum, fixed is exact; 4. the base is raised so every summit ends at the total height.
    # If the terrain is then too high for the room, its lowest parts are cut flat onto the base: the summit
    # stays prominent instead of everything getting flatter.
    room = p['cube_h'] - p['base']
    if p['exag_mode'] == 'auto':
        sv = min(max(room / max(hi - lo, 1.0), T.s * p.get('min_exag', 0)), T.s * p['max_auto_exag'])
    else:
        sv = T.s * p['exag']
    if (hi - lo) * sv > room:
        lo = hi - room / sv  # valleys below this height become flat base
    return dict(T=T, lo=lo, hi=hi, sv=sv, scale_den=scale_den, relief=(hi - lo) * sv)


def ice_cube(c, p, tt, top):
    """One ice cube whose highest point is at `top` mm: a flatter mountain gets a higher base instead of a
    smaller cube, so all summits end at the same height."""
    R = p['cube_d'] / 2; rho = p['fillet']; tan = np.tan(np.radians(p['draft']))
    T, lo, hi, sv, scale_den = tt['T'], tt['lo'], tt['hi'], tt['sv'], tt['scale_den']
    rr = shape_r(T.X, T.Y, p)
    ins = rr <= R
    base = max(p['base'], top - tt['relief'])
    h = base + np.maximum(T.elev - lo, 0) * sv  # cut valleys lie flat on the base
    # fillet between draft cone and terrain: quarter circle tangent to the wall
    d = (R - 0.05 - (h - rho) * tan) - rr
    dd = np.clip(d, 0, rho)
    h2 = h - rho + np.sqrt(np.maximum(rho ** 2 - (rho - dd) ** 2, 0))
    h2 = np.where(d < 0, h - rho, h2)
    hmax = float(h2[rr <= R - h2 * tan].max())
    hf = heightfield(T.X, T.Y, h2, -1.0, p['lowpoly'])
    cone = m3.Manifold.cylinder(hmax + 3, R + tan, R - (hmax + 2) * tan, segments(p)).translate((0, 0, -1))
    info = dict(name=c.get('name', ''), Massstab=f'1:{scale_den:.0f}', Ueberhoehung=round(sv / T.s, 2),
                Hoehe_mm=round(hmax, 1), Sockel_mm=round(base, 1), Gelaende_m=f'{lo:.0f}–{hi:.0f}')
    return hf ^ cone, info, np.where(ins, h2, np.nan)


def rrect(hx, hy, rc):
    rc = min(rc, hx - 0.1, hy - 0.1)
    return m3.CrossSection.square((2 * (hx - rc), 2 * (hy - rc)), True).offset(rc, m3.JoinType.Round, circular_segments=128)


def slab(cs, z0, z1):
    return m3.Manifold.extrude(cs, z1 - z0).translate((0, 0, z0))


def text_cs(txt, size):
    tp = TextPath((0, 0), txt, size=size, prop=FontProperties(family='DejaVu Sans', weight='bold'))
    polys = [q for q in tp.to_polygons() if len(q) > 2]
    cs = m3.CrossSection(polys, m3.FillRule.EvenOdd)
    b = cs.bounds()
    return cs.translate((-(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2))


def generate(p, out_dir, log=print):
    old = 'cols' not in p and int(p.get('count', 0)) in LAYOUT  # settings from before the free grid
    p = {**DEFAULTS, **p}
    os.makedirs(out_dir, exist_ok=True)
    choco = p.get('kind') == 'schoko'
    cols, rows = LAYOUT[int(p['count'])] if old else (max(1, int(p['cols'])), max(1, int(p['rows'])))
    count = cols * rows
    FRAME = bool(p.get('frame', True))
    SG = segments(p)
    if not p['cubes']:
        raise ValueError(tr('Bitte mindestens einen Berg auf der Karte auswählen.'))
    # each mountain as often as asked for ("Anzahl"), in order; too few: repeated from the start, too many: cut off
    order = [i for i, c in enumerate(p['cubes']) for _ in range(max(1, int(c.get('times', 1) or 1)))]
    pick = [order[i % len(order)] for i in range(count)]
    sel = [p['cubes'][i] for i in pick]
    R_TOP = p['cube_d'] / 2; TAN = np.tan(np.radians(p['draft'])); R_EDGE = p['fillet']
    WALL, FLOOR, PLATE_T = p['wall'], p['floor'], p['plate_t']
    PITCH = 2 * R_TOP + p['gap']
    # frame inside the plate; without a frame the outer form and the core meet in the middle of the plate
    FR_Z0, FR_Z1 = (-PLATE_T * 0.68, -PLATE_T * 0.32) if FRAME else (-PLATE_T * 0.5, -PLATE_T * 0.5)
    RIM = p['rim']
    PL_HX = (cols - 1) * PITCH / 2 + R_TOP + WALL + RIM
    PL_HY = (rows - 1) * PITCH / 2 + R_TOP + WALL + RIM
    PL_RC = min(R_TOP + WALL + RIM, p['corner'])  # fairly square corners: silicone over the frame there too
    FR_HX, FR_HY, FR_RC = PL_HX + 12, PL_HY + 12, 10.0
    PIN_D = p['pin_d']
    R_PRESS, R_SLIP = (PIN_D + p['pin_press']) / 2, (PIN_D + p['pin_slip']) / 2
    pins = [(sx * (FR_HX - 6), sy * (FR_HY - 6)) for sx in (-1, 1) for sy in (-1, 1)]
    CORE_T, FORM_FLOOR = 7.0, 2.0  # thick lid plate: stiff enough not to crack when it is levered off
    # pry slots: two per side, between lid and frame and between frame and outer form, for a flat screwdriver
    slots = [(sx * FR_HX / 2, sy * FR_HY, 'y') for sx in (-1, 1) for sy in (-1, 1)] + \
            [(sx * FR_HX, sy * FR_HY / 2, 'x') for sx in (-1, 1) for sy in (-1, 1)]
    SLOT_W, SLOT_D, SLOT_H = 14.0, 6.0, 2.0
    centres = [((i - (cols - 1) / 2) * PITCH, ((rows - 1) / 2 - j) * PITCH) for j in range(rows) for i in range(cols)]

    # first the terrain of every mountain, then one common summit height for all cubes
    terr = {}
    used = sorted(set(pick))
    for k, i in enumerate(used):
        c = p['cubes'][i]
        log(tr('Würfel {k}/{n}: {name} ...', k=k + 1, n=len(used), name=c.get('name') or tr('Berg')))
        terr[i] = cube_terrain(c, p, log)
    top = p['cube_h']  # every relief fits below it (see cube_terrain), flatter ones get a higher base
    cubes, infos, hmaps = [], [], []
    for k, (c, pos) in enumerate(zip(sel, centres)):
        ice, info, hm = ice_cube(c, p, terr[pick[k]], top)
        infos.append(info); hmaps.append(hm)
        cubes.append(ice.rotate((180, 0, 0)).translate((pos[0], pos[1], 0)))  # hangs upside down in the tray
    CUP_D = max(i['Hoehe_mm'] for i in infos)
    TRAY_D = CUP_D + FLOOR
    cubes_all = m3.Manifold.batch_boolean(cubes, m3.OpType.Add)
    log(tr('Form, Rahmen und Kern rechnen ...') if FRAME else tr('Form und Kern rechnen ...'))

    # silicone region: plate with rounded top/bottom edges + one drafted foot per cup
    t = np.linspace(0, R_EDGE, 12); o = R_EDGE - np.sqrt(np.maximum(R_EDGE ** 2 - (R_EDGE - t) ** 2, 0))
    sl = []
    for ti, oi in zip(t, o):
        for z in (-PLATE_T + ti, -ti - 0.01):
            sl.append(slab(rrect(PL_HX - oi, PL_HY - oi, PL_RC - oi), z, z + 0.01))
    plate = m3.Manifold.batch_hull(sl)

    rw = lambda z: (R_TOP + WALL) - (-z) * TAN
    zb, zp = -TRAY_D, -PLATE_T
    pts = [(0, zb)]
    a = np.linspace(-np.pi / 2, 0, 16)
    rc_, zc = rw(zb + R_EDGE) - R_EDGE, zb + R_EDGE
    pts += [(rc_ + R_EDGE * np.cos(x), zc + R_EDGE * np.sin(x)) for x in a]
    zz = np.linspace(zp - R_EDGE, zp - 0.03, 16)
    pts += [(rw(z) + R_EDGE - np.sqrt(max(R_EDGE ** 2 - (z - (zp - R_EDGE)) ** 2, 0)), z) for z in zz]
    pts += [(rw(zp) + R_EDGE + 0.3, zp + 0.5), (0, zp + 0.5)]
    foot = m3.Manifold.revolve(m3.CrossSection([np.array(pts)], m3.FillRule.NonZero), SG)
    cavity = m3.Manifold.batch_boolean([plate] + [foot.translate((x, y, 0)) for x, y in centres], m3.OpType.Add)

    # PETG frame: rounded rectangle with cup openings, pin holes and anchor holes over the whole part that
    # lies in the silicone. Silicone does not stick to PETG; it fills the holes and forms rivets. The holes are
    # countersunk on both sides (hourglass), so the rivet heads lock in both directions.
    R_CUT = R_TOP + 3.0
    frame, anchors = None, []
    if FRAME:
        frame, anchors = _frame(p, centres, pins, R_CUT, R_SLIP, PL_HX, PL_HY, PL_RC, FR_HX, FR_HY, FR_RC, FR_Z0, FR_Z1)

    # core: plate + hanging cubes + rounded cup rims, vents for air, pin sockets
    core_plate = slab(rrect(FR_HX, FR_HY, FR_RC), 0, CORE_T)
    skirt = slab(rrect(FR_HX, FR_HY, FR_RC), FR_Z1, 0.01) - cavity
    zz = np.linspace(-R_EDGE, -0.03, 16)
    rc = lambda z: R_TOP - (-z) * TAN
    prof = [(rc(0) - 0.5, -R_EDGE)] + [(rc(z) - 0.05 + R_EDGE - np.sqrt(max(R_EDGE ** 2 - (z + R_EDGE) ** 2, 0)), z) for z in zz] \
        + [(rc(0) + R_EDGE + 0.3, 0.5), (rc(0) - 0.5, 0.5)]
    rim = m3.Manifold.revolve(m3.CrossSection([np.array(prof)], m3.FillRule.NonZero), SG)
    core = m3.Manifold.batch_boolean([core_plate, skirt, cubes_all] + [rim.translate((x, y, 0)) for x, y in centres], m3.OpType.Add)
    vents = [(x, y, 1.5) for x, y in anchors[:]]
    for cx, cy in centres:
        for ang in (45, 135, 225, 315):
            q = (cx + (R_TOP + WALL - 1) * np.cos(np.radians(ang)), cy + (R_TOP + WALL - 1) * np.sin(np.radians(ang)))
            if abs(q[0]) < PL_HX - 2 and abs(q[1]) < PL_HY - 2:
                vents.append((q[0], q[1], 1.5 if FRAME else 1.0))
    for x, y, r in vents:
        core = core - m3.Manifold.cylinder(20, r, r, 32).translate((x, y, -5))
    for x, y in pins:  # through holes for the steel pins, with a lead-in chamfer
        core = core - m3.Manifold.cylinder(CORE_T - FR_Z1 + 2, R_SLIP, R_SLIP, 48).translate((x, y, FR_Z1 - 1))
        core = core - m3.Manifold.cylinder(1.0, R_SLIP + 1.0, R_SLIP, 48).translate((x, y, FR_Z1 - 0.01))
    lid, lid_size = (None, None)
    if FRAME and p['lid']:
        lid, lid_size = _lid(p, FR_HX, FR_HY, FR_RC, FR_Z0)
        if (lid ^ frame).volume() > 0.5 or (lid ^ cavity).volume() > 0.5:
            raise ValueError(tr('Der Schiebedeckel kollidiert mit Rahmen oder Silikon. Bitte Spiel oder Deckeldicke prüfen.'))
    return _finish(**locals())


def _lid(p, FR_HX, FR_HY, FR_RC, FR_Z0):
    """PETG sliding lid: a plate over the silicone, two rails with lips that hook under the frame margin that sticks out
    of the silicone, a closed end wall as stop. It slides along the longer side. Rounded corners and top edge."""
    cl, top_t, wall, lip_w, rr = p['lid_clear'], p['lid_top'], p['lid_wall'], p['lid_lip'], p['lid_round']
    LIP_T, V_CL = 2.0, 0.2            # lip thickness, vertical play under the frame
    swap = FR_HX > FR_HY              # slide along x if the frame is longer in x
    S, L = (FR_HY, FR_HX) if swap else (FR_HX, FR_HY)
    xi, yi = S + cl, L + cl           # inner half sizes
    xo, yo = xi + wall, yi + wall
    Ri = FR_RC + cl                   # inner corner follows the frame corner, outer corner is rounder still
    Ro = Ri + wall
    z_top, z_bot = cl + top_t, FR_Z0 - V_CL - LIP_T
    rr = max(0.0, min(rr, top_t - 0.3))
    sl = [slab(rrect(xo, yo, Ro), z_bot, z_top - rr)]
    if rr > 0:
        for ti in np.linspace(0, rr, 10):
            oi = rr - np.sqrt(max(rr ** 2 - ti ** 2, 0))
            sl.append(slab(rrect(xo - oi, yo - oi, Ro - oi), z_top - rr + ti, z_top - rr + ti + 0.01))
    body = m3.Manifold.batch_hull(sl)
    # cavity under the plate: open at the -y end so the lid slides on from there
    cav_cs = rrect(xi, yi, Ri) + m3.CrossSection.square((2 * xi, yo + 1), False).translate((-xi, -(yo + 1)))
    lid = body - slab(cav_cs, z_bot - 1, cl)
    lips = m3.Manifold.batch_boolean([slab(m3.CrossSection.square((lip_w + 0.01, yo + yi - Ri), False).translate(
        (sx * (xi - lip_w) if sx > 0 else -xi - 0.01, -yo)), z_bot, FR_Z0 - V_CL) for sx in (-1, 1)], m3.OpType.Add)
    lid = lid + (lips ^ slab(rrect(xo, yo, Ro), z_bot, z_top))
    # thumb notch in the plate at the open end
    lid = lid - m3.Manifold.cylinder(top_t + 2, 12, 12, 64).translate((0, -yo, cl - 0.01))
    if swap:
        lid = lid.rotate((0, 0, 90))
    return lid, (2 * yo, 2 * xo) if swap else (2 * xo, 2 * yo)


def _frame(p, centres, pins, R_CUT, R_SLIP, PL_HX, PL_HY, PL_RC, FR_HX, FR_HY, FR_RC, FR_Z0, FR_Z1):
    """PETG frame of the ice tray, see below."""
    fr_cs = rrect(FR_HX, FR_HY, FR_RC)
    cut = [m3.CrossSection.circle(R_CUT, SEG).translate(c) for c in centres]
    cut += [m3.CrossSection.circle(R_SLIP, 48).translate(q) for q in pins]
    for c in cut:
        fr_cs = fr_cs - c
    frame = slab(fr_cs, FR_Z0, FR_Z1)
    anchors = anchor_points(PL_HX, PL_HY, PL_RC, FR_HX, centres, R_CUT)
    ra, cs = ANCHOR_R, ANCHOR_CS
    hourglass = (m3.Manifold.cylinder(FR_Z1 - FR_Z0 + 0.2, ra, ra, 32).translate((0, 0, FR_Z0 - 0.1))
                 + m3.Manifold.cylinder(cs + 0.01, ra + cs + 0.01, ra, 32).translate((0, 0, FR_Z0 - 0.01))
                 + m3.Manifold.cylinder(cs + 0.01, ra, ra + cs + 0.01, 32).translate((0, 0, FR_Z1 - cs)))
    frame = frame - m3.Manifold.batch_boolean([hourglass.translate((x, y, 0)) for x, y in anchors], m3.OpType.Add)
    if p['label'].strip():
        engr = text_cs(p['label'].strip(), 7.0).translate((0, -(PL_HY + FR_HY) / 2))
        frame = frame - slab(engr, FR_Z1 - p['label_depth'], FR_Z1 + 1)
    return frame, anchors


def _finish(p, out_dir, log, choco, FRAME, frame, anchors, core, cavity, cubes_all, infos, hmaps, centres, pins, slots,
            CORE_T, FORM_FLOOR, TRAY_D, CUP_D, WALL, FR_Z0, FR_Z1, FR_HX, FR_HY, FR_RC, PIN_D, R_PRESS, top,
            SLOT_W, SLOT_D, SLOT_H, lid=None, lid_size=None, **_):
    """Pry slots, outer form, checks, files, info, preview, guide."""
    def slot(x, y, axis, z0):
        """Pocket open to the outside at the edge: a screwdriver fits in and levers against the frame."""
        w, d = (SLOT_W, 2 * SLOT_D + 2) if axis == 'y' else (2 * SLOT_D + 2, SLOT_W)
        return m3.Manifold.cube((w, d, SLOT_H + 0.01), True).translate((x, y, z0 + SLOT_H / 2))
    core = core - m3.Manifold.batch_boolean([slot(x, y, a, FR_Z1 - 0.01) for x, y, a in slots], m3.OpType.Add)

    # outer form: blind press-fit holes for the steel pins, pry slots at the top edge
    form = slab(rrect(FR_HX, FR_HY, FR_RC), -TRAY_D - FORM_FLOOR, FR_Z0) - cavity
    depth = min(p['pin_depth'], TRAY_D + FORM_FLOOR + FR_Z0 - 2)
    for x, y in pins:
        form = form - m3.Manifold.cylinder(depth + 0.01, R_PRESS, R_PRESS, 48).translate((x, y, FR_Z0 - depth))
        form = form - m3.Manifold.cylinder(0.5, R_PRESS, R_PRESS + 0.5, 48).translate((x, y, FR_Z0 - 0.49))
    form = form - m3.Manifold.batch_boolean([slot(x, y, a, FR_Z0 - SLOT_H) for x, y, a in slots], m3.OpType.Add)
    # pin length: through form hole and frame, at least 4 mm into the lid, at most flush with its top
    lo_len, hi_len = depth + (FR_Z1 - FR_Z0) + 4, depth + (FR_Z1 - FR_Z0) + (CORE_T - FR_Z1)
    std = [n for n in (8, 10, 12, 14, 16, 18, 20, 24, 28, 30, 32, 35, 40) if lo_len <= n <= hi_len]
    pin_len = std[-1] if std else int(np.ceil(lo_len))
    silicone = (cavity - core) - frame if FRAME else cavity - core

    for nm, mm in [('Silikon', silicone), ('Kern', core), ('Aussenform', form)] + ([('Rahmen', frame)] if FRAME else []):
        if mm.status() != m3.Error.NoError or mm.volume() <= 0:
            raise RuntimeError(tr('Geometriefehler im Teil {part}: {s}', part=tr(nm), s=mm.status()))

    log(tr('STL schreiben ...'))
    files = {}
    parts = [('1 Aussenform (drucken)', '1_Aussenform.stl', form)]
    parts += [('2 Rahmen PETG (drucken)', '2_Rahmen_PETG.stl', frame), ('3 Kern (drucken)', '3_Kern.stl', core.rotate((180, 0, 0)))] \
        if FRAME else [('2 Kern (drucken)', '2_Kern.stl', core.rotate((180, 0, 0)))]
    if lid is not None:  # printed upside down: plate on the bed, the short lip bridges are no problem
        parts.append(('4 Schiebedeckel PETG (drucken)', '4_Deckel_PETG.stl', lid.rotate((180, 0, 0))))
    for label, fn, mm in parts + [('Silikonform (Vorschau)', 'Vorschau_Silikon.stl', silicone)]:
        save_stl(on_bed(mm), f'{out_dir}/{tr(fn)}'); files[tr(label)] = tr(fn)
    filling = cubes_all.volume() / 1000
    info = dict(Wuerfel=infos, Becher_tiefe_mm=round(CUP_D, 1), Wand_unten_mm=round(WALL, 1),
                Silikon_cm3=round(silicone.volume() / 1000))
    if choco:
        info.update(Mulden=len(centres), Schokolade_g=round(filling * CHOCOLATE_DENSITY), Groesse_mm=f'{2 * FR_HX:.0f} x {2 * FR_HY:.0f}')
    else:
        info.update(Eis_cm3=round(filling), Rahmen_mm=f'{2 * FR_HX:.0f} x {2 * FR_HY:.0f}', Verankerungen=len(anchors))
        if lid is not None:
            info.update(Deckel_mm=f'{lid_size[0]:.0f} x {lid_size[1]:.0f}')
    info.update(
                Stifte=tr('4 Zylinderstifte {d} × {l} mm (ISO 2338 / ISO 8734). Sie sitzen {depth} mm tief in der Aussenform und ragen {lid} mm in den Deckel.',  # noqa: E501
                           d=f'{PIN_D:g}', l=pin_len, depth=f'{depth:g}',
                          lid=num(pin_len - lo_len + 4)),
                Material=material('Silikon', silicone.volume() / 1000, SILICONE_DENSITY))
    view = [(tr('Aussenform'), form, (.55, .7, .9))] + ([(tr('Rahmen PETG'), frame, (.95, .6, .3))] if FRAME else []) \
        + [(tr('Kern'), core.rotate((180, 0, 0)), (.7, .85, .6)), (tr('Silikon'), silicone, (.9, .5, .5))] \
        + ([(tr('Schiebedeckel PETG'), lid, (.3, .5, .95))] if lid is not None else [])
    fn_prev = tr('Vorschau.png')
    _preview(hmaps, infos, p['grid'], view, out_dir, fn_prev)
    files[tr('Vorschau')] = fn_prev
    files[tr('Anleitung (PDF)')] = (_guide_choco if choco else _guide)(p, info, out_dir, fn_prev, top)
    files[tr('Einstellungen (zum Wiederladen)')] = save_settings(out_dir, 'schoko' if choco else 'eis', p, info)
    return dict(files=files, info=info, preview=fn_prev)


def mountain_rows(info):
    """Each mountain once for the guide, with how many cavities it fills."""
    count = {}
    for i, w_ in enumerate(info['Wuerfel']):
        k = (w_['name'] or tr('Würfel {k}', k=i + 1),
             tr('{s}, Überhöhung {e}×, Sockel {b} mm', s=w_['Massstab'], e=num(w_['Ueberhoehung'], 2), b=num(w_['Sockel_mm'])))
        count[k] = count.get(k, 0) + 1
    return [(f'{name} ({n}×)', val) for (name, val), n in count.items()]


def _guide(p, info, out_dir, fn_prev, top):
    import guide
    f1, f2, f3 = tr('1_Aussenform.stl'), tr('2_Rahmen_PETG.stl'), tr('3_Kern.stl')
    lid = 'Deckel_mm' in info
    fn = tr('Anleitung.pdf')
    w = info['Material']['Reserve_g']
    cubes = mountain_rows(info)
    guide.write(
        f'{out_dir}/{fn}', f"{tr('Eiswürfelform')} – {tr('Anleitung')}",
        tr('Silikonform für Eiswürfel mit Gelände. Gedruckt werden Aussenform, Rahmen und Kern; das Silikon wird dazwischen '
           'gegossen und hält am Rahmen.'),
        f'{out_dir}/{fn_prev}',
        facts=[(tr('Würfel'), tr('{n} Stück, Ø {d} mm, {h} mm hoch (alle Gipfel gleich hoch)', n=len(info['Wuerfel']),
                                 d=f"{p['cube_d']:g}", h=f'{top:.0f}')),
               (tr('Rahmen (mm)'), info['Rahmen_mm'])] + cubes,
        parts=[(f1, tr('drucken: PETG oder PLA, ohne Stützen')), (f2, tr('drucken in PETG, flach liegend')),
               (f3, tr('drucken wie in der Datei: Platte unten, Würfel oben, ohne Stützen')),
               ] + ([(tr('4_Deckel_PETG.stl'), tr('drucken in PETG, umgedreht (Platte unten), ohne Stützen'))] if lid else []) + [
               (tr('Metallstifte'), info['Stifte']),
               (tr('Silikon'), tr('lebensmitteltaugliches Platin-Silikon (additionsvernetzt), Shore A 20–30'))],
        material=info['Material'],
        steps=[tr('Die drei Teile drucken (siehe oben).') if not lid else tr('Die vier Teile drucken (siehe oben).'),
               tr('Die 4 Metallstifte in die Löcher der Aussenform drücken, notfalls mit einem Hammer vorsichtig einklopfen. '
                  'Rahmen und Kern zur Probe aufsetzen: Sie müssen leicht über die Stifte gleiten.'),
               tr('Silikon abwiegen, etwa {g} mit Reserve, und nach Anleitung des Herstellers mischen, meist 2–3 Minuten. Dabei '
                  'Rand und Boden des Bechers auskratzen. Wenn möglich entgasen.', g=weight(w)),
               tr('Das Silikon in einem dünnen Strahl in die Aussenform giessen, zuerst in die Becher, bis die Form knapp unter dem '
                  'oberen Rand gefüllt ist.'),
               tr('Den Rahmen über die Stifte legen und langsam ins Silikon drücken. Die Luft entweicht durch die Löcher im Rahmen. '
                  'Den Rahmen mit dem restlichen Silikon dünn bedecken.'),
               tr('Den Kern über die Stifte setzen und gleichmässig nach unten drücken, bis er auf dem Rahmen aufliegt. '
                  'Überschüssiges Silikon tritt durch die kleinen Luftlöcher aus. Den Kern beschweren.'),
               tr('Aushärten lassen, so lange wie der Hersteller angibt (meist 4–24 Stunden).'),
               tr('Entformen: Einen flachen Schraubenzieher in die Hebelschlitze zwischen Kern und Rahmen stecken und reihum ein '
                  'wenig hebeln, bis der Kern frei ist. Dann den Kern gerade nach oben abziehen.'),
               tr('Mit den Schlitzen zwischen Aussenform und Rahmen das Silikonteil samt Rahmen aus der Aussenform heben.'),
               tr('Die kleinen Silikonzapfen der Luftlöcher abschneiden und die Form vor dem ersten Gebrauch gründlich spülen.')]
              + ([tr('Schiebedeckel: Den Deckel an der offenen Seite (mit der Daumenmulde) auf den Rahmenrand schieben, bis er am '
                     'geschlossenen Ende anschlägt. Die Lippen greifen unter den Rahmen. Die Mulden nur zu etwa 90 % füllen, '
                     'denn Wasser dehnt sich beim Gefrieren aus. Der Deckel schützt vor Staub, Gerüchen und Verschütten, er dichtet nicht ab.')] if lid else []),
        tips=[tr('Für Eis nur lebensmitteltaugliches Platin-Silikon verwenden, kein Zinn-Silikon.'),
              tr('Die Aussenform nicht aus TPU drucken: Sie muss steif sein, damit die Metallstifte fest sitzen, Rahmen und Kern '
                 'genau ausgerichtet sind, die Form unter dem Gewicht des Silikons nicht ausbeult und die Hebelschlitze Gegendruck '
                 'geben. Sonst werden die Silikonwände ungleich dick.'),
              tr('Platin-Silikon härtet neben Schwefel, Latex oder frischem Kunstharz schlecht aus. Nitril- statt Latexhandschuhe tragen.'),
              tr('Ein Trennmittel ist bei PETG und PLA meist nicht nötig; ein dünner Film Vaseline auf dem Kern erleichtert das Entformen.')])
    return fn


def generate_choco(p, out_dir, log=print):
    """Chocolate mold: the ice tray without frame, small round or n-gon pralines in a free grid."""
    return generate({**CHOCO_DEFAULTS, **p}, out_dir, log)


def _guide_choco(p, info, out_dir, fn_prev, top):
    import guide
    f1, f2 = tr('1_Aussenform.stl'), tr('2_Kern.stl')
    fn = tr('Anleitung.pdf')
    w = info['Material']['Reserve_g']
    form = tr('rund') if p.get('shape', 'circle') == 'circle' else tr('{n}-Eck', n=segments(p))
    cubes = mountain_rows(info)
    guide.write(
        f'{out_dir}/{fn}', f"{tr('Schokoladenform')} – {tr('Anleitung')}",
        tr('Silikonform für Pralinen mit Gelände. Gedruckt werden Aussenform und Kern; das Silikon wird dazwischen gegossen.'),
        f'{out_dir}/{fn_prev}',
        facts=[(tr('Mulden'), tr('{n} Stück ({c} × {r}), {f}, Ø {d} mm, {h} mm hoch (alle Gipfel gleich hoch)',
                                 n=info['Mulden'], c=int(p['cols']), r=int(p['rows']), f=form, d=num(p['cube_d']), h=num(top))),
               (tr('Grösse (mm)'), info['Groesse_mm']),
               (tr('Schokolade pro Füllung'), tr('etwa {g} g', g=info['Schokolade_g']))] + cubes,
        parts=[(f1, tr('drucken: PETG oder PLA, ohne Stützen')),
               (f2, tr('drucken wie in der Datei: Platte unten, Berge oben, ohne Stützen')),
               (tr('Metallstifte'), info['Stifte']),
               (tr('Silikon'), tr('lebensmitteltaugliches Platin-Silikon (additionsvernetzt), Shore A 20–30'))],
        material=info['Material'],
        steps=[tr('Die zwei Teile drucken (siehe oben). Für feine Gipfel eine kleine Schichthöhe wählen, etwa 0,1 mm.'),
               tr('Die 4 Metallstifte in die Löcher der Aussenform drücken, notfalls mit einem Hammer vorsichtig einklopfen. '
                  'Den Kern zur Probe aufsetzen: Er muss leicht über die Stifte gleiten.'),
               tr('Silikon abwiegen, etwa {g} mit Reserve, und nach Anleitung des Herstellers mischen, meist 2–3 Minuten. Dabei '
                  'Rand und Boden des Bechers auskratzen. Wenn möglich entgasen.', g=weight(w)),
               tr('Das Silikon in einem dünnen Strahl in die Aussenform giessen, zuerst in die Mulden, bis die Form fast voll ist.'),
               tr('Den Kern über die Stifte setzen und langsam gleichmässig nach unten drücken, bis er auf der Aussenform aufliegt. '
                  'Überschüssiges Silikon tritt durch die kleinen Luftlöcher aus. Den Kern beschweren.'),
               tr('Aushärten lassen, so lange wie der Hersteller angibt (meist 4–24 Stunden).'),
               tr('Entformen: Einen flachen Schraubenzieher in die Hebelschlitze stecken und reihum ein wenig hebeln, bis der Kern '
                  'frei ist. Dann den Kern gerade abziehen und die Silikonform aus der Aussenform biegen.'),
               tr('Die kleinen Silikonzapfen der Luftlöcher abschneiden und die Form vor dem ersten Gebrauch gründlich spülen.'),
               tr('Schokolade temperieren, in die Mulden füllen, auf den Tisch klopfen, damit Luft entweicht, und kühl fest werden '
                  'lassen. Dann die Pralinen aus der weichen Form drücken.')],
        tips=[tr('Für Lebensmittel nur lebensmitteltaugliches Platin-Silikon verwenden, kein Zinn-Silikon.'),
              tr('Platin-Silikon härtet neben Schwefel, Latex oder frischem Kunstharz schlecht aus. Nitril- statt Latexhandschuhe tragen.'),
              tr('Temperierte Schokolade glänzt und löst sich leichter. Die Form vorher nicht einfetten.')])
    return fn


def _preview(hmaps, infos, g, parts, out_dir, fn_prev):
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    seen, maps = set(), []  # each mountain once (a chocolate mold can repeat a few mountains many times), at most 8
    for hm, inf in zip(hmaps, infos):
        if (inf['name'], inf['Massstab']) not in seen and len(maps) < 8:
            seen.add((inf['name'], inf['Massstab'])); maps.append((hm, inf))
    n = len(maps)
    nc = max(n, 4, len(parts))  # columns: mountains in the top row, parts below
    fig = plt.figure(figsize=(4 * nc, 9), dpi=70)
    for k, (hm, inf) in enumerate(maps):
        ax = fig.add_subplot(2, nc, k + 1)
        hs = LightSource(315, 40).hillshade(np.nan_to_num(hm), vert_exag=1, dx=g, dy=g); hs[np.isnan(hm)] = 1
        ax.imshow(hs, cmap='gray', vmin=0, vmax=1); ax.set_axis_off()
        ax.set_title(f"{inf['name'] or tr('Würfel {k}', k=k + 1)}\n{inf['Massstab']}  {inf['Ueberhoehung']}x", fontsize=11)
    for k, (title, man, col) in enumerate(parts):
        ax = fig.add_subplot(2, nc, nc + 1 + k, projection='3d')
        mm = on_bed(man).simplify(0.3).to_mesh()
        V = np.asarray(mm.vert_properties)[:, :3]; tri = V[np.asarray(mm.tri_verts)]
        nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12
        L = np.array([-.4, -.5, .8]); L /= np.linalg.norm(L); sh = np.clip(nrm @ L, 0, 1) * .7 + .3
        ax.add_collection3d(Poly3DCollection(tri, facecolors=np.c_[sh[:, None] * np.array(col)[None], np.ones_like(sh)], linewidths=0))
        lim = np.abs(V[:, :2]).max()
        ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim); ax.set_zlim(0, lim); ax.set_box_aspect((1, 1, .5))
        ax.view_init(35, -60); ax.set_axis_off(); ax.set_title(title, fontsize=12)
    plt.tight_layout(); plt.savefig(f'{out_dir}/{fn_prev}'); plt.close(fig)


if __name__ == '__main__':
    # self-check: 6 cubes from 3 selections (coarse)
    cubes = [dict(name='Jungfrau', lon=7.9625, lat=46.5367, radius_m=1200), dict(name='Mönch', lon=7.9973, lat=46.5585, radius_m=1200),
             dict(name='Eiger', lon=8.0053, lat=46.5776, radius_m=1200)]
    r = generate(dict(count=6, cubes=cubes, grid=0.5, label='Test'), '../ausgabe/_test_eis')
    print(r['info'])
    assert len(r['info']['Wuerfel']) == 6
    assert len(generate(dict(count=6, cubes=cubes, grid=0.5, lowpoly=3), '../ausgabe/_test_eis')['info']['Wuerfel']) == 6  # low poly runs
    lid, size = _lid(dict(DEFAULTS), 88.0, 88.0, 10.0, -4.76)   # sliding lid: fits around the frame, never touches it
    assert size == (181.6, 181.6) and (lid ^ slab(rrect(88.0, 88.0, 10.0), -4.76, -2.24)).volume() < 0.01
