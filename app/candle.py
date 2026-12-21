"""Mode 1: terrain candle holder cast in concrete - one-piece inverted print mold."""
import os, json
import numpy as np
import manifold3d as m3
from scipy import signal, ndimage, sparse
from scipy.sparse.linalg import spsolve
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource

from i18n import tr, num, weight
from common import save_settings
from common import (outline_mm, half_extent, cross_section, drafted_prism, Terrain, quarter_drop,
                    heightfield, coarse, save_stl, on_bed, hole_solid, SEG)

DEFAULTS = dict(
    lon=7.996, lat=46.565, shape='circle', n=6, rot=0.0, size_w=160.0, size_h=120.0,
    scale_den=56250.0, exag_mode='fixed', exag=1.25, total_h=70.0, base=10.0,
    candles=[], fillet=2.0, draft=1.5, wall=3.0, floor=2.0, grid=0.2, source='auto',
    pad_rim=5.0, blend=8.0, min_bottom=8.0,
    core=False, core_wall=5.0, core_sink=3.0,  # plaster saver: printed insert that stays in the cast
    body='silikon', sil=6.0, shell=3.0, shell_poly=3.0, lowpoly=0.0,  # body: 'silikon' (printed master and cup, silicone mold between them), 'cross' (hollow print with ribs) or 'full' (solid block); sil: silicone wall, rim and rib thickness; hollow print: wall thickness (0 = solid block), low poly of its outside; low poly of the terrain (mm, 0 = original)
)
# wax candle: same one-piece mold, wick hole under the summit, catch ring around the mountain
WAX_DEFAULTS = dict(
    DEFAULTS, kind='wachs', lon=8.00527, lat=46.57758, size_w=90.0, scale_den=50000.0, base=12.0, floor=3.0,  # Eiger summit in the middle
    groove_w=10.0, groove_y=5.0, lip=3.0, wick_d=2.0, ring=True, wicks=[],  # ring: width x, wax under it y, flat rim outside it; wick hole; wide foot; wicks: [{lon, lat}], none = one in the middle
)
WAX_DENSITY = 0.9  # g/cm³, paraffin and soy wax


def _setup(p, grid, log):
    poly = outline_mm(p['shape'], p['size_w'], p['size_h'], int(p['n']), p['rot'])
    hx, hy = half_extent(poly)
    ext = max(hx, hy) + p['wall'] + 4
    grid = max(grid, 2 * ext / 1400)  # shortcut: caps the mesh at ~2M triangles; raise for huge prints
    T = Terrain(p['lon'], p['lat'], p['scale_den'], ext, ext, grid, p['source'], log)
    inside = T.mask(poly)
    return poly, T, inside


def _surface(p, T, inside):
    el = T.elev
    lo, hi = float(el[inside].min()), float(el[inside].max())
    if p['exag_mode'] == 'auto':
        sv = (p['total_h'] - p['base']) / max(hi - lo, 1.0)
    else:
        sv = T.s * p['exag']
    return p['base'] + (el - lo) * sv, lo, hi, sv


def _level_foot(p, d, H, g):
    """Takes the surrounding terrain away: the smooth surface (harmonic) spanned by the heights on the foot line is
    subtracted, so the mountain stands level in the ring instead of dropping steeply into it. The shapes keep the
    exaggeration, only what rises above the surroundings stays. g = grid spacing in mm."""
    foot = p['lip'] + p['groove_w']
    k = max(1, int(round(1.0 / g)))  # the surface is smooth: a grid of about 1 mm is enough
    h, m = H[::k, ::k], d[::k, ::k] > foot
    n = int(m.sum()); idx = np.zeros(h.shape, int); idx[m] = np.arange(n)
    r, c = np.nonzero(m)
    A, rhs = sparse.identity(n, format='csr') * 4, np.zeros(n)
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):  # the outline lies inside the grid, so neighbours exist
        inner = m[r + dr, c + dc]
        A = A - sparse.csr_matrix((np.ones(inner.sum()), (np.nonzero(inner)[0], idx[r + dr, c + dc][inner])), (n, n))
        rhs[~inner] += h[r + dr, c + dc][~inner]
    F = h.astype(float); F[m] = spsolve(A.tocsc(), rhs)
    F = ndimage.map_coordinates(F, np.indices(H.shape) / k, order=1, mode='nearest')
    return np.where(d > foot, p['base'] + np.maximum(H - F, 0), H)


def _groove(p, d, H):
    """Catch ring for melted wax: flat rim, a rounded groove (width x) whose floor lies y above the candle base,
    then the terrain rises from the rim height. d = distance to the outline in mm (negative outside)."""
    rim, x, lip = p['base'], p['groove_w'], p['lip']
    y = min(p['groove_y'], rim)
    t = np.clip((d - lip) / x, 0, 1)
    trough = rim - (rim - y) * (0.5 - 0.5 * np.cos(2 * np.pi * t))  # rim at both edges, y in the middle
    s = np.clip((d - lip - x) / max(p['blend'], 0.1), 0, 1); s = s * s * (3 - 2 * s)
    return np.where(d <= lip + x, trough, rim + (H - rim) * s)


def auto_place(p, log=print):
    """Best spots for all candles: flat, low, inside the outline and apart from each other."""
    p = {**DEFAULTS, **p}
    poly, T, inside = _setup(p, 1.0, log)
    H, *_ = _surface(p, T, inside)
    dist = T.edge_dist(inside)
    placed, out = [], []
    for c in p['candles']:
        pr = c['d'] / 2 + p['pad_rim']
        k = int(np.ceil(pr / T.g))
        yy, xx = np.mgrid[-k:k + 1, -k:k + 1]
        ker = (xx ** 2 + yy ** 2 <= k * k).astype(float); ker /= ker.sum()
        m = signal.fftconvolve(H, ker, 'same'); m2 = signal.fftconvolve(H * H, ker, 'same')
        sd = np.sqrt(np.maximum(m2 - m * m, 0))
        score = sd + 0.15 * (m - H[inside].min())
        ok = dist >= pr + p['blend'] * 0.5 + 2
        for (px, py, r) in placed:
            ok &= np.hypot(T.X - px, T.Y - py) >= r + pr + 4
        if not ok.any():
            raise ValueError(tr('Kein Platz mehr für eine weitere Kerze. Kleinere Kerzen oder grössere Form wählen.'))
        i = np.argmin(np.where(ok, score, np.inf))
        px, py = T.X.flat[i], T.Y.flat[i]
        placed.append((px, py, pr))
        lon, lat = T.mm_to_ll(px, py)
        out.append({**c, 'lon': lon, 'lat': lat})
    return out


PIN_D, PIN_HOLE, PIN_DEPTH, COLLAR_D = 5.0, 5.3, 6.0, 8.0  # holder pins: loose enough to pull out after setting


def _is_hollow(p):
    return p.get('body') != 'full' and p.get('shell', 0) > 0


def _hollow(p, T, H, outer, inv, mold, L):
    """Hollow mold: the wall follows the terrain at `shell` mm (outside in low poly) and stays open underneath,
    plus a cross of two ribs (`wall` thick) that stiffens it and lets it stand. Saves material, bends easily."""
    t, step = float(p['shell']), max(float(p['shell_poly']), T.g)
    X, Y, Hc = coarse(T.X, T.Y, H, step, ndimage.maximum_filter)  # keeps every peak
    r = t + step  # a ball of this radius rolled over the terrain: the wall is never thinner than t
    n = int(np.ceil(r / step))
    dx = np.arange(-n, n + 1) * step
    d2 = dx[:, None] ** 2 + dx[None, :] ** 2
    ball = np.where(d2 <= r * r, np.sqrt(np.maximum(r * r - d2, 0)) - r + t + 0.4 * step, 0.0)  # +0.4 step: the flat faces between nodes dip below the ball
    Ho = ndimage.grey_dilation(Hc, footprint=d2 <= r * r, structure=ball, mode='nearest')
    shell = heightfield(X, Y, Ho, -1.0).rotate((180, 0, 0)).translate((0, 0, L))
    w, big = float(p['wall']), 1000.0
    cross = m3.Manifold.cube((big, w, L + 2)).translate((-big / 2, -w / 2, -1)) + m3.Manifold.cube((w, big, L + 2)).translate((-w / 2, -big / 2, -1))
    return (mold ^ shell) + ((cross ^ outer) - inv)


def _silicone(p, cs, inv, mold, outer, L, tan):
    """Master (the cast, hung on a flange) and cup (negative of the hollow mold). The flange drops into a pocket
    in the cup rim: it centres the master all round and stops it at the fill level. A tab and notch stop turning."""
    w, qw, qf, fl, pk, g = float(p['wall']), 5.0, 3.0, 4.0, 5.0, 0.3  # cup wall, cup floor, flange, pocket depth, play
    csm = cs.mirror((0, 1))
    rnd = lambda r: csm.offset(r, m3.JoinType.Round, circular_segments=SEG)
    pocket_o = w + (L + 1) * tan + 2.0  # outline of the mold at the fill level plus a 2 mm shelf
    bx = rnd(pocket_o).bounds()[2]
    cav = (mold + (inv ^ outer)) ^ m3.Manifold.cube((4000, 4000, L + 1)).translate((-2000, -2000, -1))
    cup = drafted_prism(csm, -qf, L + pk, w + qw, w + qw + (L + pk + qf) * tan) - cav
    cup = cup - m3.Manifold.extrude(rnd(pocket_o), pk + 1).translate((0, 0, L))
    cup = cup - m3.Manifold.cube((4.5 + g, 6 + 2 * g, pk + 1)).translate((bx - 3, -3 - g, L))
    flange = m3.Manifold.extrude(rnd(pocket_o - g), fl + 0.01).translate((0, 0, L - 0.01))
    flange = flange + m3.Manifold.cube((4.5, 6, fl + 0.01)).translate((bx - 3, -3, L - 0.01))
    mid = np.asarray(rnd(w / 2 + 1.5).to_polygons()[0])
    for pt in (mid[np.argmax(mid[:, 1])], mid[np.argmin(mid[:, 1])]):  # pour and vent holes over the silicone rim
        flange = flange - m3.Manifold.cylinder(fl + 2, 2.5, circular_segments=24).translate((pt[0], pt[1], L - 1))
    master = (inv.trim_by_plane((0, 0, -1), -L) + flange).rotate((180, 0, 0))  # printed flange down
    return master, cup


def _core(p, T, inside, H, cs, holes, Hmax, L, tan):
    """Plaster saver: a rough printed insert that stays in the cast, at least `core_wall` inside every surface, and a
    removable holder that keeps it `core_sink` below the fill level.  Returns (insert, holder) in cast coordinates
    (z=0 is the fill level, the underside of the holder; positive z goes into the mold)."""
    w, sink, coarse = max(1.0, float(p['core_wall'])), max(1.0, float(p['core_sink'])), 3.0
    S = np.where(inside, H, 0.0)
    for px, py, h_pad, d, depth, rp in holes:  # stay clear of the candle: PLA softens at about 60 °C
        far = max(w, 10.0)
        S = np.where(rp <= (d + 0.6) / 2 + p['fillet'] + far - w, np.minimum(S, h_pad - depth - (far - w)), S)
    # each node is the lowest value around its whole cell, so the straight faces between nodes never come closer than w
    k = max(1, int(round(coarse / T.g)))
    Z = ndimage.minimum_filter(S, size=2 * int(np.ceil((w + coarse) / T.g)) + 1, mode='constant') - w
    Z, X, Y = Z[::k, ::k], T.X[::k, ::k], T.Y[::k, ::k]
    Z = np.where(Z < sink + 2.5, -1.0, Z)  # thinner than 2.5 mm saves nothing
    prism = m3.Manifold.extrude(cs.offset(-w, m3.JoinType.Round, circular_segments=64), Hmax + 2).translate((0, 0, sink))
    core = heightfield(X, Y, Z, -2.0) ^ prism
    flat = tr('Für einen Spareinsatz ist die Form zu flach oder zu klein. Wandstärke verringern oder Sockel erhöhen.')
    if core.is_empty():
        raise ValueError(flat)
    # vertical holes let the air out; the plaster in them ties the shell to the base
    x0, y0, _, x1, y1, _ = core.bounding_box()
    vent = [m3.Manifold.cylinder(Hmax + 4, 2.75, 2.75, 16).translate((x, y, -2))
            for x in np.arange(x0 + 12, x1 - 6, 25) for y in np.arange(y0 + 12, y1 - 6, 25)]
    if vent:
        core = core - m3.Manifold.batch_boolean(vent, m3.OpType.Add)
    parts = [m for m in core.decompose() if m.volume() > 500]
    if not parts:
        raise ValueError(flat)
    core = max(parts, key=lambda m: m.volume())  # shortcut: only the largest piece; add more pins if several are ever needed

    # three pin holes where the insert is thick enough, as far apart as possible
    probe = m3.Manifold.cylinder(PIN_DEPTH + 1.5, PIN_HOLE / 2 + 1.2, PIN_HOLE / 2 + 1.2, 24).translate((0, 0, sink))
    x0, y0, _, x1, y1, _ = core.bounding_box()
    spots = [(x, y) for x in np.arange(x0 + 3, x1 - 2, 3.0) for y in np.arange(y0 + 3, y1 - 2, 3.0)
             if (probe.translate((x, y, 0)) - core).volume() < 0.5]
    if len(spots) < 3:
        raise ValueError(flat)
    spots = np.array(spots)
    pins = [spots[np.argmax(((spots - spots.mean(0)) ** 2).sum(1))]]
    while len(pins) < 3:
        pins.append(spots[np.argmax(np.min([((spots - q) ** 2).sum(1) for q in pins], axis=0))])
    for x, y in pins:
        core = core - m3.Manifold.cylinder(PIN_DEPTH + 0.5, PIN_HOLE / 2, PIN_HOLE / 2, 32).translate((x, y, sink - 0.01))

    # holder: bars resting on the mold rim, lifted 1.5 mm off the plaster; a collar on each pin stops the floating insert
    cx, cy = np.mean(pins, axis=0)
    rim = (Hmax + 2) * tan
    outer = m3.Manifold.extrude(cs.offset(p['wall'] + (L + 1) * tan, m3.JoinType.Round, circular_segments=SEG), 4.5).translate((0, 0, -4.5))
    angles = [90, 210, 330] + [np.degrees(np.arctan2(y - cy, x - cx)) for x, y in pins]
    bars = m3.Manifold.batch_boolean([m3.Manifold.cube((600, 8, 4.5)).translate((-4, -4, -4.5)).rotate((0, 0, a))
                                      .translate((cx, cy, 0)) for a in angles], m3.OpType.Add) ^ outer
    holder = bars - m3.Manifold.extrude(cs.offset(rim + 0.5, m3.JoinType.Round, circular_segments=SEG), 1.6).translate((0, 0, -1.5))
    for x, y in pins:
        holder = holder + (m3.Manifold.cylinder(1.6 + sink, COLLAR_D / 2, COLLAR_D / 2, 32).translate((x, y, -1.6))
                           + m3.Manifold.cylinder(PIN_DEPTH + 0.5, PIN_D / 2, PIN_D / 2 - 0.2, 32).translate((x, y, sink - 0.5)))
    return core, holder


def generate(p, out_dir, log=print):
    p = {**DEFAULTS, **p}
    if p['body'] == 'silikon':  # one thickness for shell, rim and ribs
        p['wall'] = p['shell'] = float(p['sil'])
    os.makedirs(out_dir, exist_ok=True)
    rho = p['fillet']; tan = np.tan(np.radians(p['draft']))
    log(tr('Höhendaten laden ...'))
    poly, T, inside = _setup(p, p['grid'], log)
    H, lo, hi, sv = _surface(p, T, inside)
    wax = p.get('kind') == 'wachs'
    if wax and p['ring']:  # without the ring the foot just follows the terrain, valleys included
        d = T.edge_dist(inside)
        if p['lip'] + p['groove_w'] + 1 >= d.max():
            raise ValueError(tr('Die Rinne ist zu breit für diese Form.'))
        H = _groove(dict(p, blend=4.0), d, _level_foot(p, d, H, T.g))  # the foot is level already: a fixed short blend, not a saved setting

    # candle pads: flatten, blend, keep enough concrete under each hole
    # where the terrain is lower than hole depth + concrete below it, raise the whole surface instead of building a collar
    lift = 0.0
    for c in p['candles']:
        px, py = T.ll_to_mm(c['lon'], c['lat'])
        pad = np.hypot(T.X - px, T.Y - py) <= c['d'] / 2 + p['pad_rim']
        if (pad & inside).any():  # a candle outside the outline is reported below
            lift = max(lift, c['depth'] + p['min_bottom'] - float(np.median(H[pad])))
    if lift > 0:
        H = H + lift
        log(tr('Gelände um {d} mm angehoben, damit unter jedem Kerzenloch {b} mm Beton bleiben.', d=f'{lift:.1f}', b=f"{p['min_bottom']:g}"))
    holes = []
    for c in p['candles']:
        px, py = T.ll_to_mm(c['lon'], c['lat'])
        rp = np.hypot(T.X - px, T.Y - py)
        pr = c['d'] / 2 + p['pad_rim']
        pad = rp <= pr
        if not (pad & inside).any():
            raise ValueError(tr('Eine Kerze liegt ausserhalb der Form.'))
        h_pad = max(float(np.median(H[pad])), c['depth'] + p['min_bottom'])
        t = np.clip((rp - pr) / max(p['blend'], 0.1), 0, 1); t = t * t * (3 - 2 * t)
        H = h_pad * (1 - t) + H * t
        holes.append((px, py, h_pad, c['d'], c['depth'], rp))
    Hmax = float(H[inside].max())

    # R fillets: outer rim (outline offset by the draft at the local height) and every hole rim
    d_edge = T.edge_dist(inside) + (Hmax + 1 - H) * tan
    drop = quarter_drop(d_edge, rho)
    for px, py, h_pad, d, depth, rp in holes:
        drop = np.maximum(drop, quarter_drop(rp - (d + 0.6) / 2, rho))
    H = H - drop
    Hmax = float(H[inside].max())
    log(tr('Gelände: {lo}–{hi} m, Überhöhung {ex}x, Höhe {h} mm', lo=f'{lo:.0f}', hi=f'{hi:.0f}', ex=f'{sv / T.s:.2f}', h=f'{Hmax:.1f}'))
    if wax:
        wicks = []  # (x, y, terrain height) of every wick; none given = one wick in the middle
        for w in p.get('wicks') or [dict(lon=p['lon'], lat=p['lat'])]:
            x, y = T.ll_to_mm(w['lon'], w['lat'])
            j = np.unravel_index(np.argmin(np.hypot(T.X - x, T.Y - y)), H.shape)
            if not inside[j]:
                raise ValueError(tr('Ein Docht liegt ausserhalb der Form.'))
            wicks.append((x, y, float(H[j])))
        j = np.unravel_index(np.argmax(np.where(inside, H, -np.inf)), H.shape)
        offset = float(np.hypot(T.X[j] - wicks[0][0], T.Y[j] - wicks[0][1]))
        if len(wicks) == 1 and offset > 0.15 * T.edge_dist(inside).max():
            log(tr('Der Gipfel liegt {o} mm neben dem Docht. Den Docht auf den Gipfel setzen, sonst brennt die Kerze schief ab.', o=f'{offset:.0f}'))

    log(tr('Volumenmodell rechnen ...'))
    cs = cross_section(poly, rho)
    hf = heightfield(T.X, T.Y, H, -1.0, p['lowpoly'])
    outline = drafted_prism(cs, -1, Hmax + 2, (Hmax + 2) * tan, 0)
    concrete = hf ^ outline
    for px, py, h_pad, d, depth, rp in holes:
        concrete = concrete - hole_solid(d, d + 0.6, depth, rho).translate((px, py, h_pad - depth))

    # mold: concrete upside down (rotation about x keeps it readable after demolding), wall top = fill level
    L = p['floor'] + Hmax
    inv = concrete.rotate((180, 0, 0)).translate((0, 0, L))
    # the cast is turned over about x, which mirrors its outline in y: the wall must be mirrored too (odd n-gons, rotation)
    outer = drafted_prism(cs.mirror((0, 1)), 0, L, p['wall'], p['wall'] + (L + 1) * tan)
    mold = outer - inv
    if _is_hollow(p):
        mold = _hollow(p, T, H, outer, inv, mold, L)
    for x, y, h in wicks if wax else []:  # wick hole through the floor under each summit (y is mirrored when turned over)
        mold = mold - m3.Manifold.cylinder(L - h + 1.5, p['wick_d'] / 2, circular_segments=32).translate((x, -y, -1))
    core = None
    if p['core']:
        core, holder = _core(p, T, inside, H, cs, holes, Hmax, L, tan)
    if mold.status() != m3.Error.NoError or mold.volume() <= 0:
        raise RuntimeError(tr('Geometriefehler: {s}', s=mold.status()))

    files = {}
    log(tr('STL schreiben ...'))
    fn_mold, fn_cast, fn_prev = tr('Form.stl'), tr('Vorschau_Giessling.stl'), tr('Vorschau.png')
    sil = p['body'] == 'silikon'
    save_stl(mold, f'{out_dir}/{fn_mold}'); files[tr('Silikonform (Vorschau)') if sil else tr('Form (drucken)')] = fn_mold
    if sil:
        master, cup = _silicone(p, cs, inv, mold, outer, L, tan)
        save_stl(on_bed(master), f"{out_dir}/{tr('Master.stl')}"); files[tr('Master (drucken)')] = tr('Master.stl')
        save_stl(on_bed(cup), f"{out_dir}/{tr('Becher.stl')}"); files[tr('Becher (drucken)')] = tr('Becher.stl')
    save_stl(on_bed(concrete), f'{out_dir}/{fn_cast}'); files[tr('Giessling (Vorschau)')] = fn_cast

    cast = concrete.trim_by_plane((0, 0, 1), 0)  # below z=0 is above the fill level, it only opens the mold
    full = cast.volume() / 1000
    vol = full if core is None else (cast - core).volume() / 1000
    if core is not None:
        fn_core = tr('Einsatz.stl')
        save_stl(on_bed(core), f'{out_dir}/{fn_core}'); files[tr('Spareinsatz (drucken)')] = fn_core
        fn_holder = tr('Halter.stl')
        save_stl(on_bed(holder), f'{out_dir}/{fn_holder}'); files[tr('Halter für den Einsatz (drucken)')] = fn_holder
    info = dict(Massstab=f"1:{p['scale_den']:.0f}", Ueberhoehung=round(sv / T.s, 2), Hoehe_mm=round(Hmax, 1),
                Formhoehe_mm=round(L, 1), Form_cm3=round(mold.volume() / 1000), Gelaende_m=f'{lo:.0f}–{hi:.0f}', Volumen_cm3=round(vol),
                Gewicht_Beton_kg=round(vol * CONCRETE_DENSITY / 1000, 2), Kerzen=len(holes),
                Material=material('Beton', vol, CONCRETE_DENSITY))
    if wax:
        for k in ('Gewicht_Beton_kg', 'Kerzen'):
            del info[k]
        info.update(Material=material('Wachs', vol, WAX_DENSITY), Docht_mm=int(np.ceil((L + 30) / 10) * 10), Dochte=len(wicks))
        if len(wicks) == 1:
            info['Gipfelversatz_mm'] = round(offset)
    if sil:
        info['Silikon_cm3'] = round(mold.volume() / 1000)
    if core is not None:  # shown next to the amount with the insert
        info['Material'].update(Ohne_cm3=round(full), Ohne_g=round(full * CONCRETE_DENSITY))
    if lift > 0:
        info['Angehoben_mm'] = round(lift, 1)
    if core is not None:
        # buoyancy in wet plaster (about 1.8 g/cm³) minus the weight of the hollow print
        info.update(Gespart_cm3=round(full - vol), Beschweren_g=int(round(core.volume() / 1000 * 1.6, -1)) + 50)
    _preview(T, H, inside, poly, holes, info, out_dir, fn_prev, wick=[w[:2] for w in wicks] if wax else [])
    files[tr('Vorschau')] = fn_prev
    files[tr('Anleitung (PDF)')] = _guide_wax(p, info, out_dir, fn_mold, fn_prev) if wax else _guide(p, info, holes, out_dir, fn_mold, fn_prev)
    files[tr('Einstellungen (zum Wiederladen)')] = save_settings(out_dir, 'wachs' if wax else 'kerze', p, info)
    return dict(files=files, info=info, preview=fn_prev)


def generate_wax(p, out_dir, log=print):
    return generate({**WAX_DEFAULTS, **p, 'kind': 'wachs', 'candles': []}, out_dir, log)


CONCRETE_DENSITY = 2.3  # g/cm³, mixed concrete or cement mortar
RESERVE = 1.1            # mix 10 % more than the mold holds


def material(kind, cm3, density):
    """How much casting material to mix: volume, weight, and both with 10 % reserve."""
    return dict(Art=kind, cm3=round(cm3), g=round(cm3 * density), Reserve_cm3=round(cm3 * RESERVE),
                Reserve_g=round(cm3 * density * RESERVE), Dichte=density)


def _silicone_guide(p, info):
    """Parts and steps that replace the printed mold when the mold is cast in silicone."""
    parts = [(tr('Master.stl'), tr('drucken: PLA oder PETG, flache Seite unten, 4 Wände, 10 % Füllung. Oberfläche glätten und mit Lack versiegeln, sonst zeichnen sich die Druckschichten im Silikon ab.')),
             (tr('Becher.stl'), tr('drucken: PLA oder PETG, Öffnung nach oben, ohne Stützen, 3 Wände, 10 % Füllung.'))]
    steps = [tr('Master und Becher drucken. Den Master schleifen und mit Klarlack oder Grundierung versiegeln, dann dünn Trennmittel auftragen. Auch den Becher innen mit Trennmittel einstreichen.'),
             tr('Zweikomponenten-Silikon ({v} cm³, mit Reserve etwa {r} cm³) nach Packungsangabe anmischen und möglichst entgasen.', v=info['Silikon_cm3'], r=round(info['Silikon_cm3'] * 1.1)),
             tr('Etwa drei Viertel des Silikons in den Becher giessen. Den Master mit dem Dorn an der Kerbe im Becherrand ausrichten und langsam eindrücken, bis der Flansch in der Tasche aufliegt. Das Silikon steigt durch die beiden Löcher im Flansch. Mit dem Rest bis zum Rand nachfüllen.'),
             tr('Das Silikon nach Packungsangabe aushärten lassen. Dann den Master am Flansch senkrecht abziehen und die Silikonform aus dem Becher heben. Sie sieht aus wie die Form in der Vorschau und steht auf ihren Rippen.')]
    return parts, steps


def _guide(p, info, holes, out_dir, fn_mold, fn_prev):
    ns = tr('mit Stützen (Baumstützen reichen)') if _is_hollow(p) else tr('ohne Stützen')  # the hollow mold needs them under the rim
    import guide
    size = f"{p['size_w']:g} × {p['size_h']:g} mm" if p['shape'] == 'rect' else f"Ø {p['size_w']:g} mm"
    fn = tr('Anleitung.pdf')
    w = info['Material']['Reserve_g']
    saver = 'Beschweren_g' in info
    sp = _silicone_guide(p, info) if p['body'] == 'silikon' else None
    guide.write(
        f'{out_dir}/{fn}', f"{tr('Kerzenhalter')} – {tr('Anleitung')}",
        tr('Einteilige Giessform für einen Kerzenhalter aus Beton oder Zement. Das Gelände liegt kopfüber am Formboden.'),
        f'{out_dir}/{fn_prev}',
        facts=[(tr('Grösse'), size), (tr('Massstab'), info['Massstab']), (tr('Überhöhung'), f"{num(info['Ueberhoehung'], 2)}×"),
               (tr('Gelände'), f"{info['Gelaende_m']} m"), (tr('Höhe Giessling'), f"{num(info['Hoehe_mm'])} mm"),
               (tr('Formhöhe'), f"{num(info['Formhoehe_mm'])} mm")]
              + [(tr('Kerze {n}', n=i + 1), tr('Loch Ø {d} mm, {t} mm tief', d=num(h[3]), t=num(h[4]))) for i, h in enumerate(holes)],
        parts=(sp[0] if sp else [(fn_mold, tr('drucken: PETG oder PLA, Öffnung nach oben, {s}. Oder TPU (95A): Die biegsame Form lässt sich leichter vom Beton lösen.', s=ns))])
              + ([(tr('Einsatz.stl'), tr('drucken: PETG (hitzefester) oder PLA, flache Seite unten, ohne Stützen, 2 Wände, 5 % Füllung. Er bleibt im Giessling.')),
                 (tr('Halter.stl'), tr('drucken: Stifte nach oben, ohne Stützen. Er wird nach dem Abbinden wieder abgezogen.'))] if saver else []),
        material=info['Material'],
        steps=[*(sp[1] if sp else [tr('Die Form ({f}) drucken: PETG oder PLA, mit der Öffnung nach oben, {s}. 3–4 Wände und 15–20 % Füllung '
                  'reichen; eine Schichthöhe von 0,12–0,16 mm zeigt das Gelände feiner.', f=fn_mold, s=ns),
               tr('Feine Fäden vom Druck (vor allem bei TPU) kurz mit einem Sturmfeuerzeug abflammen, sonst zeichnen sie sich im '
                  'Giessling ab. Nur kurz darüberfahren, damit die Form nicht schmilzt.')]),
               tr('Die Form innen dünn mit Trennmittel einreiben, zum Beispiel Formentrennmittel (bewährt: Glorex), Trennspray oder '
                  'Vaseline. Überschuss abwischen, sonst gibt es Flecken.'),
               tr('Beton oder Giesszement nach Packungsangabe anrühren, etwa {g} mit Reserve. Zuerst das Wasser, dann das '
                  'Pulver, und klumpenfrei rühren. Die Masse soll etwa so flüssig wie Joghurt sein.',
                  g=weight(w)),
               tr('Die Form auf eine ebene Unterlage stellen und langsam bis zum Rand füllen. Dann ein bis zwei Minuten ein '
                  'Massagegerät seitlich an die Form halten (oder kräftig an die Form klopfen), damit die Luftblasen aufsteigen.'),
               *([tr('Gipssparmodus: Den Einsatz mit der flachen Seite auf die drei Stifte des Halters stecken. Die Form etwa zur Hälfte füllen, den Einsatz eintauchen und den Halter auf den Formrand legen. '
                     'Bis zum Rand nachfüllen. Den Halter mit etwa {g} beschweren, sonst schwimmt der Einsatz auf. Nach dem Abbinden den Halter gerade abziehen und die drei Löcher zuspachteln.',
                     g=weight(info['Beschweren_g']))] if saver else []),
               tr('Abgedeckt mindestens 24 Stunden aushärten lassen, oder so lange, wie es auf der Packung steht.'),
               tr('Entformen: Die Wände der Form leicht nach aussen biegen und den Giessling herausdrücken. Die Entformschräge '
                  'hilft dabei.'),
               tr('Den Giessling noch einige Tage trocknen lassen. Dann die Teelichter in die Löcher setzen, immer mit ihrer '
                  'Alu- oder Kunststoffhülle.')],
        tips=[tr('Zement ist ätzend: Handschuhe und Schutzbrille tragen, beim Anrühren des Pulvers eine Staubmaske.'),
              tr('Eine Form aus TPU (95A) lässt sich zum Entformen biegen und vom Beton abziehen. Mit 3–4 Wänden drucken, damit sie '
                 'beim Füllen nicht ausbeult, und langsam drucken (etwa 20–30 mm/s).'),
              tr('Für feine Details eignet sich eine feinkörnige Giessmasse (zum Beispiel Raysin oder Kreativbeton) besser als Baubeton.'),
              tr('Bewährt beim ersten Guss: Form aus TPU 95A, Glorex Formentrennmittel, Raysin 200, Fäden mit dem Sturmfeuerzeug '
                 'abgeflammt und die Blasen mit einem Massagegerät herausvibriert.'),
              tr('Brennende Kerzen nie unbeaufsichtigt lassen und den Halter auf eine hitzefeste Unterlage stellen.')])
    return fn


def _guide_wax(p, info, out_dir, fn_mold, fn_prev):
    ns = tr('mit Stützen (Baumstützen reichen)') if _is_hollow(p) else tr('ohne Stützen')  # the hollow mold needs them under the rim
    import guide
    size = f"{p['size_w']:g} × {p['size_h']:g} mm" if p['shape'] == 'rect' else f"Ø {p['size_w']:g} mm"
    fn = tr('Anleitung.pdf')
    sp = _silicone_guide(p, info) if p['body'] == 'silikon' else None
    guide.write(
        f'{out_dir}/{fn}', f"{tr('Wachskerze')} – {tr('Anleitung')}",
        tr('Einteilige Giessform für eine Kerze aus Wachs. Das Gelände liegt kopfüber am Formboden, der Docht läuft durch ein Loch unter dem Gipfel. Eine Rinne rund um den Berg fängt flüssiges Wachs auf.'),
        f'{out_dir}/{fn_prev}',
        facts=[(tr('Grösse'), size), (tr('Massstab'), info['Massstab']), (tr('Überhöhung'), f"{num(info['Ueberhoehung'], 2)}×"),
               (tr('Gelände'), f"{info['Gelaende_m']} m"), (tr('Höhe Kerze'), f"{num(info['Hoehe_mm'])} mm"),
               (tr('Formhöhe'), f"{num(info['Formhoehe_mm'])} mm"),
               (tr('Rinne'), tr('Breite {x} mm, Wachs darunter {y} mm dick', x=num(p['groove_w']), y=num(min(p['groove_y'], p['base'])))),
               (tr('Docht'), tr('Loch Ø {d} mm, Länge mindestens {l} mm', d=num(p['wick_d']), l=info['Docht_mm']))],
        parts=sp[0] if sp else [(fn_mold, tr('drucken: TPU (95A), Öffnung nach oben, {s}. Die biegsame Form lässt sich leichter von der Kerze lösen.', s=ns))],
        material=info['Material'],
        steps=[*(sp[1] if sp else [tr('Die Form ({f}) drucken: TPU (95A), mit der Öffnung nach oben, {s}. 3–4 Wände und 15–20 % Füllung reichen. '
                  'Eine Schichthöhe von 0,12–0,16 mm zeigt das Gelände feiner. Das Dochtloch bei Bedarf mit einem {d}-mm-Bohrer säubern.',
                  f=fn_mold, d=num(p['wick_d']), s=ns)]),
               tr('Den Docht von innen nach unten durch das Loch unter dem Gipfel fädeln. Unten sollte etwa ein Zentimeter herausragen. '
                  'Das Loch von aussen mit Knetmasse, Heissleim oder Dichtmasse verschliessen, sonst läuft Wachs aus.'),
               tr('Den Docht oben straff über die Formöffnung spannen: an einem Holzstäbchen oder Bleistift festklemmen, das quer über der Form liegt. '
                  'Jeder Docht muss senkrecht stehen.'),
               tr('Die Form innen hauchdünn mit Silikonspray als Trennmittel einsprühen. Überschuss abwischen, sonst gibt es Flecken im Wachs.'),
               tr('Das Wachs ({g} mit Reserve) im Wasserbad schmelzen und Farbe oder Duft nach Packungsangabe zugeben. Nur so heiss giessen, wie die Packung es verlangt. '
                  'Sojawachs braucht meist etwa 55–60 °C, Paraffin etwa 65–70 °C. Zu heisses Wachs verformt die Form.',
                  g=weight(info['Material']['Reserve_g'])),
               tr('Das Wachs langsam in die Form giessen, am besten in einem dünnen Strahl an der Wand entlang. Etwa ein Zehntel des Wachses warm zurückbehalten. '
                  'Luftblasen mit einem Zahnstocher oder durch leichtes Klopfen an die Form lösen.'),
               tr('Das Wachs auf einer ebenen Unterlage mehrere Stunden abkühlen lassen, nicht im Kühlschrank. Beim Erkalten sinkt das Wachs um den Docht ein. '
                  'Nach ein bis zwei Stunden das zurückbehaltene Wachs nachgiessen und glatt streichen.'),
               tr('Entformen: Das Holzstäbchen entfernen, die Dichtmasse vom Loch abziehen und die Wände der Form leicht nach aussen biegen. Dann die Kerze herausdrücken.'),
               tr('Den Docht unten bündig abschneiden und am Gipfel auf etwa 6 mm kürzen. Die Kerze steht auf ihrer flachen Unterseite.')],
        tips=[tr('Die Rinne rund um den Berg fängt Wachs auf, das beim Brennen die Hänge hinunterläuft. Die Kerze gehört trotzdem auf eine hitzefeste Unterlage.'),
              tr('Flache, breite Berge brennen oft nur in einem Tunnel um den Docht herunter. Steile Gipfel in der Mitte brennen gleichmässiger. '
                 'Liegt der Gipfel nicht in der Mitte, brennt die Kerze schief ab.'),
              tr('Wachs ist brennbar. Wasserbad statt direkter Flamme verwenden und nie Wasser auf heisses Wachs geben.'),
              tr('Brennende Kerzen nie unbeaufsichtigt lassen.'),
              tr('Die Form besteht aus Silikon und hält warmes Wachs gut aus.') if sp else
              tr('Die Form besteht aus TPU und hält warmes Wachs nur kurz aus. Nicht heisser giessen als nötig und den ersten Guss mit wenig Wachs probieren.')])
    return fn


def _preview(T, H, inside, poly, holes, info, out_dir, fn_prev, wick=()):
    Hc = H.copy()
    for px, py, h_pad, d, depth, rp in holes:
        Hc[rp <= d / 2] = h_pad - depth
    Hn = np.where(inside, Hc, np.nan)
    fig = plt.figure(figsize=(16, 8), dpi=80)
    ax = fig.add_subplot(1, 2, 1)
    hs = LightSource(315, 40).hillshade(np.nan_to_num(Hn, nan=0), vert_exag=1, dx=T.g, dy=T.g); hs[np.isnan(Hn)] = 1
    ext = [T.X[0, 0], T.X[0, -1], T.Y[-1, 0], T.Y[0, 0]]
    ax.imshow(hs, cmap='gray', vmin=0, vmax=1, extent=ext)
    pp = np.vstack([poly, poly[:1]]); ax.plot(pp[:, 0], pp[:, 1], color='#d0d', lw=2)
    a = np.linspace(0, 2 * np.pi, 100)
    for px, py, h_pad, d, depth, rp in holes:
        ax.plot(px + d / 2 * np.cos(a), py + d / 2 * np.sin(a), color='#0bd', lw=2)
    for x, y in wick:
        ax.plot(x, y, 'o', color='#0bd', ms=7)
    ax.set_title(tr('Draufsicht Giessling (Norden oben, mm)')); ax.set_aspect('equal')
    ax2 = fig.add_subplot(1, 2, 2, projection='3d')
    st = max(1, int(Hn.shape[0] / 220))
    Xs, Ys, Zs = T.X[::st, ::st], T.Y[::st, ::st], Hn[::st, ::st]
    ls = LightSource(315, 45)
    rgb = ls.shade(np.nan_to_num(Zs, nan=0), plt.cm.gray, vert_exag=1, blend_mode='soft', vmin=-60, vmax=float(np.nanmax(Zs)) + 20)
    ax2.plot_surface(Xs, Ys, Zs, facecolors=rgb, rstride=1, cstride=1, linewidth=0, antialiased=False, shade=False)
    r = max(abs(e) for e in ext)
    ax2.set_xlim(-r, r); ax2.set_ylim(-r, r); ax2.set_zlim(0, r); ax2.set_box_aspect((1, 1, .5)); ax2.view_init(35, -60); ax2.set_axis_off()
    mat = info['Material']
    ax2.set_title(tr('Massstab {s}   Überhöhung {e}×   Höhe {h} mm   Wachs {v} cm³ ≈ {g} g', s=info['Massstab'], e=info['Ueberhoehung'],
                     h=info['Hoehe_mm'], v=mat['cm3'], g=mat['g']) if wick else
                 tr('Massstab {s}   Überhöhung {e}×   Höhe {h} mm   Beton {v} cm³ ≈ {kg} kg', s=info['Massstab'],
                    e=info['Ueberhoehung'], h=info['Hoehe_mm'], v=mat['cm3'], kg=round(mat['g'] / 1000, 2)), fontsize=10)
    plt.tight_layout(); plt.savefig(f'{out_dir}/{fn_prev}'); plt.close(fig)


if __name__ == '__main__':
    # wax candle: the ring profile, no network needed
    wp = dict(WAX_DEFAULTS, base=12.0, groove_y=5.0, groove_w=10.0, lip=3.0, blend=8.0)
    dd = np.array([-2.0, 1.0, 8.0, 13.0, 30.0]); prof = _groove(wp, dd, np.full(5, 32.0))
    assert np.allclose(prof, [12, 12, 5, 12, 32]), prof   # rim, rim, ring floor, rim level at the foot, full mountain
    # level foot: a tilted slope with a 20 mm hill on it becomes a level base with the same hill
    gx, gy = np.meshgrid(np.arange(-50, 50.1, 0.5), np.arange(50, -50.1, -0.5))
    hill = 20 * np.exp(-(gx ** 2 + gy ** 2) / 80)
    lv = _level_foot(wp, 45 - np.hypot(gx, gy), 40 + 0.4 * gx + hill, 0.5)
    ins = np.hypot(gx, gy) < 30
    assert np.abs(lv[ins] - (wp['base'] + hill[ins])).max() < 0.5, np.abs(lv[ins] - (wp['base'] + hill[ins])).max()
    # self-check: reproduce the Eiger/Mönch/Jungfrau holder (coarse) with one auto-placed candle
    p = dict(lon=7.9963, lat=46.5655, grid=0.8, candles=[dict(d=40, depth=15)])
    _, T, inside = _setup({**DEFAULTS, **p}, 1.0, print)
    assert T.edge_dist(inside)[~inside].max() < 0   # the rim fillet needs the distance outside the outline too
    p['candles'] = auto_place(p)
    print(p['candles'])
    r = generate(p, '../ausgabe/_test_kerze')
    print(r['info'])
    assert r['info']['Hoehe_mm'] > 40
    assert r['info']['Silikon_cm3'] > 100 and os.path.exists('../ausgabe/_test_kerze/Becher.stl') and os.path.exists('../ausgabe/_test_kerze/Master.stl')
    # an outline without mirror symmetry keeps its wall: the cavity (mirrored cast) lies inside the outer prism
    cs = cross_section(outline_mm('ngon', 90, None, 7, 0), 2.0)
    cast_top = drafted_prism(cs, 0, 10, 0, 0).rotate((180, 0, 0)).translate((0, 0, 10))
    assert (cast_top - drafted_prism(cs.mirror((0, 1)), 0, 10, 2, 2)).volume() < 1
    # plaster saver: the insert lies inside the cast and saves material
    saved = generate(dict(p, core=True), '../ausgabe/_test_kerze')
    assert saved['info']['Gespart_cm3'] > 50 and saved['info']['Volumen_cm3'] < r['info']['Volumen_cm3']
    box = cross_section(outline_mm('ngon', 90, None, 7, 0), 2.0)
    T = Terrain(DEFAULTS['lon'], DEFAULTS['lat'], 162800.0, 50, 50, 0.5, 'auto', print)
    inside = T.mask(outline_mm('ngon', 90, None, 7, 0))
    core, holder = _core(DEFAULTS, T, inside, np.full(T.X.shape, 30.0), box, [], 30.0, 32.0, np.tan(np.radians(2.5)))
    assert len(holder.decompose()) == 1 and (core ^ holder).volume() < 0.5 and core.bounding_box()[2] >= DEFAULTS['core_sink'] - 0.01
    # a hole deeper than the terrain is high raises everything by the same amount
    deep = generate(dict(p, candles=[dict(p['candles'][0], depth=40)]), '../ausgabe/_test_kerze')
    assert deep['info']['Angehoben_mm'] > 0 and deep['info']['Hoehe_mm'] > r['info']['Hoehe_mm']
    # hollow mold: saves material, keeps the candle posts, and low poly makes the terrain coarser
    solid = generate(dict(p, body='full'), '../ausgabe/_test_kerze')
    assert r['info']['Form_cm3'] < 0.8 * solid['info']['Form_cm3'] and 'Silikon_cm3' not in solid['info']
    lp = generate(dict(p, lowpoly='4'), '../ausgabe/_test_kerze')
    assert lp['info']['Hoehe_mm'] > 40
    wx = generate_wax(dict(grid=0.8), '../ausgabe/_test_wachs')
    assert generate_wax(dict(grid=0.8, ring=False), '../ausgabe/_test_wachs')['info']['Dochte'] == 1  # no ring: terrain only
    print(wx['info'])
    assert wx['info']['Material']['Art'] == 'Wachs' and wx['info']['Docht_mm'] > 40 and wx['info']['Gipfelversatz_mm'] < 15
    two = generate_wax(dict(grid=0.8, wicks=[dict(lon=8.00527, lat=46.57758), dict(lon=7.9973, lat=46.5585)]), '../ausgabe/_test_wachs')
    assert two['info']['Dochte'] == 2 and 'Gipfelversatz_mm' not in two['info']
    try:
        generate_wax(dict(grid=0.8, wicks=[dict(lon=9.0, lat=47.0)]), '../ausgabe/_test_wachs'); raise SystemExit('wick outside accepted')
    except ValueError:
        pass
