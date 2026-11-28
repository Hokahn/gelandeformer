"""Mode 2: silicone ice-cube tray with terrain cubes. Prints: outer form, PETG frame, core.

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

from common import Terrain, heightfield, save_stl, on_bed, SEG

LAYOUT = {4: (2, 2), 6: (3, 2), 8: (4, 2)}

DEFAULTS = dict(
    count=4, cubes=[], cube_d=50.0, cube_h=50.0, base=20.0, exag_mode='auto', exag=1.5, max_auto_exag=2.0,
    draft=3.0, fillet=2.0, wall=4.0, floor=5.0, gap=14.0, plate_t=7.0, label='', grid=0.15, source='auto',
)


def ice_cube(c, p, log):
    R = p['cube_d'] / 2; rho = p['fillet']; tan = np.tan(np.radians(p['draft']))
    scale_den = 2 * c['radius_m'] * 1000 / p['cube_d']
    T = Terrain(c['lon'], c['lat'], scale_den, R + 1.5, R + 1.5, p['grid'], p['source'], log)
    rr = np.hypot(T.X, T.Y)
    ins = rr <= R
    lo, hi = float(T.elev[ins].min()), float(T.elev[ins].max())
    relief = p['cube_h'] - p['base']
    if p['exag_mode'] == 'auto':
        sv = min(relief / max(hi - lo, 1.0), T.s * p['max_auto_exag'])
    else:
        sv = T.s * p['exag']
    h = p['base'] + (T.elev - lo) * sv
    # fillet between draft cone and terrain: quarter circle tangent to the wall
    d = (R - 0.05 - (h - rho) * tan) - rr
    dd = np.clip(d, 0, rho)
    h2 = h - rho + np.sqrt(np.maximum(rho ** 2 - (rho - dd) ** 2, 0))
    h2 = np.where(d < 0, h - rho, h2)
    hmax = float(h2[rr <= R - h2 * tan].max())
    hf = heightfield(T.X, T.Y, h2, -1.0)
    cone = m3.Manifold.cylinder(hmax + 3, R + tan, R - (hmax + 2) * tan, SEG).translate((0, 0, -1))
    info = dict(name=c.get('name', ''), Massstab=f'1:{scale_den:.0f}', Ueberhoehung=round(sv / T.s, 2),
                Hoehe_mm=round(hmax, 1), Gelaende_m=f'{lo:.0f}–{hi:.0f}')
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
    p = {**DEFAULTS, **p}
    os.makedirs(out_dir, exist_ok=True)
    count = int(p['count']); cols, rows = LAYOUT[count]
    if not p['cubes']:
        raise ValueError('Bitte mindestens einen Berg auf der Karte auswählen.')
    sel = [p['cubes'][i % len(p['cubes'])] for i in range(count)]  # fewer selections: repeat them
    R_TOP = p['cube_d'] / 2; TAN = np.tan(np.radians(p['draft'])); R_EDGE = p['fillet']
    WALL, FLOOR, PLATE_T = p['wall'], p['floor'], p['plate_t']
    PITCH = 2 * R_TOP + p['gap']
    FR_Z0, FR_Z1 = -PLATE_T * 0.68, -PLATE_T * 0.32       # frame inside the plate
    PL_HX = (cols - 1) * PITCH / 2 + R_TOP + WALL + 5
    PL_HY = (rows - 1) * PITCH / 2 + R_TOP + WALL + 5
    PL_RC = R_TOP + WALL + 5
    FR_HX, FR_HY, FR_RC = PL_HX + 12, PL_HY + 12, 10.0
    PIN_D, PIN_CLR = 5.0, 0.3
    pins = [(sx * (FR_HX - 6), sy * (FR_HY - 6)) for sx in (-1, 1) for sy in (-1, 1)]
    CORE_T, FORM_FLOOR = 4.0, 2.0
    centres = [((i - (cols - 1) / 2) * PITCH, ((rows - 1) / 2 - j) * PITCH) for j in range(rows) for i in range(cols)]

    cubes, infos, hmaps = [], [], []
    for k, (c, pos) in enumerate(zip(sel, centres)):
        log(f'Würfel {k + 1}/{count}: {c.get("name") or "Berg"} ...')
        ice, info, hm = ice_cube(c, p, log)
        infos.append(info); hmaps.append(hm)
        cubes.append(ice.rotate((180, 0, 0)).translate((pos[0], pos[1], 0)))  # hangs upside down in the tray
    CUP_D = max(i['Hoehe_mm'] for i in infos)
    TRAY_D = CUP_D + FLOOR
    cubes_all = m3.Manifold.batch_boolean(cubes, m3.OpType.Add)
    log('Form, Rahmen und Kern rechnen ...')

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
    foot = m3.Manifold.revolve(m3.CrossSection([np.array(pts)], m3.FillRule.NonZero), SEG)
    cavity = m3.Manifold.batch_boolean([plate] + [foot.translate((x, y, 0)) for x, y in centres], m3.OpType.Add)

    # PETG frame: rounded rectangle with cup openings, anchor holes for the silicone, pin holes
    fr_cs = rrect(FR_HX, FR_HY, FR_RC)
    cut = [m3.CrossSection.circle(R_TOP + 3.0, SEG).translate(c) for c in centres]
    anchors = []
    for i, (x1, y1) in enumerate(centres):
        for x2, y2 in centres[i + 1:]:
            if abs(np.hypot(x2 - x1, y2 - y1) - PITCH) < 1e-6:
                anchors.append(((x1 + x2) / 2, (y1 + y2) / 2))
    for j in range(rows - 1):
        for i in range(cols - 1):
            cx = (centres[j * cols + i][0] + centres[j * cols + i + 1][0]) / 2
            cy = (centres[j * cols + i][1] + centres[(j + 1) * cols + i][1]) / 2
            anchors += [(cx, cy), (cx + 9, cy), (cx - 9, cy), (cx, cy + 9), (cx, cy - 9)]
    for x, y in centres:  # outward anchors on the outer band
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = (x + dx * (R_TOP + 8), y + dy * (R_TOP + 8))
            if abs(q[0]) < PL_HX - 2 and abs(q[1]) < PL_HY - 2:
                anchors.append(q)
    anchors = [q for q in anchors if min(np.hypot(q[0] - x, q[1] - y) for x, y in centres) > R_TOP + 3 + 3]
    cut += [m3.CrossSection.circle(2.0, 32).translate(q) for q in anchors]
    cut += [m3.CrossSection.circle((PIN_D + 2 * PIN_CLR) / 2, 48).translate(q) for q in pins]
    for c in cut:
        fr_cs = fr_cs - c
    frame = slab(fr_cs, FR_Z0, FR_Z1)
    if p['label'].strip():
        engr = text_cs(p['label'].strip(), 7.0).translate((0, -(PL_HY + FR_HY) / 2))
        frame = frame - slab(engr, FR_Z1 - 0.8, FR_Z1 + 1)

    # core: plate + hanging cubes + rounded cup rims, vents for air, pin sockets
    core_plate = slab(rrect(FR_HX, FR_HY, FR_RC), 0, CORE_T)
    skirt = slab(rrect(FR_HX, FR_HY, FR_RC), FR_Z1, 0.01) - cavity
    zz = np.linspace(-R_EDGE, -0.03, 16)
    rc = lambda z: R_TOP - (-z) * TAN
    prof = [(rc(0) - 0.5, -R_EDGE)] + [(rc(z) - 0.05 + R_EDGE - np.sqrt(max(R_EDGE ** 2 - (z + R_EDGE) ** 2, 0)), z) for z in zz] \
        + [(rc(0) + R_EDGE + 0.3, 0.5), (rc(0) - 0.5, 0.5)]
    rim = m3.Manifold.revolve(m3.CrossSection([np.array(prof)], m3.FillRule.NonZero), SEG)
    core = m3.Manifold.batch_boolean([core_plate, skirt, cubes_all] + [rim.translate((x, y, 0)) for x, y in centres], m3.OpType.Add)
    vents = [(x, y, 1.5) for x, y in anchors[:]]
    for cx, cy in centres:
        for ang in (45, 135, 225, 315):
            q = (cx + (R_TOP + WALL - 1) * np.cos(np.radians(ang)), cy + (R_TOP + WALL - 1) * np.sin(np.radians(ang)))
            if abs(q[0]) < PL_HX - 2 and abs(q[1]) < PL_HY - 2:
                vents.append((q[0], q[1], 1.5))
    for x, y, r in vents:
        core = core - m3.Manifold.cylinder(20, r, r, 32).translate((x, y, -5))
    rp = (PIN_D + 2 * PIN_CLR) / 2
    for x, y in pins:
        core = core - m3.Manifold.cylinder(-FR_Z1 + 2.6, rp, rp, 48).translate((x, y, FR_Z1 - 0.01))
        core = core - m3.Manifold.cylinder(1.0, rp + 1.0, rp, 48).translate((x, y, FR_Z1 - 0.01))

    # outer form with alignment pins
    form = slab(rrect(FR_HX, FR_HY, FR_RC), -TRAY_D - FORM_FLOOR, FR_Z0) - cavity
    pin_h = (2.6 - FR_Z0) - 0.4
    for x, y in pins:
        body = m3.Manifold.cylinder(pin_h - 1.2, PIN_D / 2, PIN_D / 2, 48)
        tip = m3.Manifold.cylinder(1.2, PIN_D / 2, PIN_D / 2 - 1.0, 48).translate((0, 0, pin_h - 1.2))
        form = form + (body + tip).translate((x, y, FR_Z0 - 0.01))
    silicone = (cavity - core) - frame

    for nm, mm in [('Silikon', silicone), ('Kern', core), ('Aussenform', form), ('Rahmen', frame)]:
        if mm.status() != m3.Error.NoError or mm.volume() <= 0:
            raise RuntimeError(f'Geometriefehler im Teil {nm}: {mm.status()}')

    log('STL schreiben ...')
    files = {}
    save_stl(on_bed(form), f'{out_dir}/1_Aussenform.stl'); files['1 Aussenform (drucken)'] = '1_Aussenform.stl'
    save_stl(on_bed(frame), f'{out_dir}/2_Rahmen_PETG.stl'); files['2 Rahmen PETG (drucken)'] = '2_Rahmen_PETG.stl'
    save_stl(on_bed(core.rotate((180, 0, 0))), f'{out_dir}/3_Kern.stl'); files['3 Kern (drucken)'] = '3_Kern.stl'
    save_stl(on_bed(silicone), f'{out_dir}/Vorschau_Silikon.stl'); files['Silikonform (Vorschau)'] = 'Vorschau_Silikon.stl'
    info = dict(Wuerfel=infos, Becher_tiefe_mm=round(CUP_D, 1), Wand_unten_mm=round(WALL, 1),
                Silikon_cm3=round(silicone.volume() / 1000), Eis_cm3=round(cubes_all.volume() / 1000),
                Rahmen_mm=f'{2 * FR_HX:.0f} x {2 * FR_HY:.0f}')
    _preview(hmaps, infos, p['grid'], [('Aussenform', form, (.55, .7, .9)), ('Rahmen PETG', frame, (.95, .6, .3)),
                                       ('Kern', core.rotate((180, 0, 0)), (.7, .85, .6)), ('Silikon', silicone, (.9, .5, .5))], out_dir)
    files['Vorschau'] = 'Vorschau.png'
    json.dump(dict(params=p, info=info), open(f'{out_dir}/einstellungen.json', 'w'), indent=1, ensure_ascii=False)
    return dict(files=files, info=info, preview='Vorschau.png')


def _preview(hmaps, infos, g, parts, out_dir):
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    n = len(hmaps)
    fig = plt.figure(figsize=(4 * max(n, 4), 9), dpi=70)
    for k, (hm, inf) in enumerate(zip(hmaps, infos)):
        ax = fig.add_subplot(2, max(n, 4), k + 1)
        hs = LightSource(315, 40).hillshade(np.nan_to_num(hm), vert_exag=1, dx=g, dy=g); hs[np.isnan(hm)] = 1
        ax.imshow(hs, cmap='gray', vmin=0, vmax=1); ax.set_axis_off()
        ax.set_title(f"{inf['name'] or 'Würfel ' + str(k + 1)}\n{inf['Massstab']}  {inf['Ueberhoehung']}x", fontsize=11)
    for k, (title, man, col) in enumerate(parts):
        ax = fig.add_subplot(2, 4, 5 + k, projection='3d')
        mm = on_bed(man).simplify(0.3).to_mesh()
        V = np.asarray(mm.vert_properties)[:, :3]; tri = V[np.asarray(mm.tri_verts)]
        nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12
        L = np.array([-.4, -.5, .8]); L /= np.linalg.norm(L); sh = np.clip(nrm @ L, 0, 1) * .7 + .3
        ax.add_collection3d(Poly3DCollection(tri, facecolors=np.c_[sh[:, None] * np.array(col)[None], np.ones_like(sh)], linewidths=0))
        lim = np.abs(V[:, :2]).max()
        ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim); ax.set_zlim(0, lim); ax.set_box_aspect((1, 1, .5))
        ax.view_init(35, -60); ax.set_axis_off(); ax.set_title(title, fontsize=12)
    plt.tight_layout(); plt.savefig(f'{out_dir}/Vorschau.png'); plt.close(fig)


if __name__ == '__main__':
    # self-check: 6 cubes from 3 selections (coarse)
    cubes = [dict(name='Jungfrau', lon=7.9625, lat=46.5367, radius_m=1200), dict(name='Mönch', lon=7.9973, lat=46.5585, radius_m=1200),
             dict(name='Eiger', lon=8.0053, lat=46.5776, radius_m=1200)]
    r = generate(dict(count=6, cubes=cubes, grid=0.5, label='Test'), '../ausgabe/_test_eis')
    print(r['info'])
    assert len(r['info']['Wuerfel']) == 6
