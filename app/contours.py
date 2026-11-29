"""Mode 3: contour lines as laser SVG (LightBurn layers by colour) + 16-bit height map."""
import os, json
import numpy as np
import contourpy
from scipy import ndimage
from shapely.geometry import LineString, Polygon, Point, box
from shapely.ops import unary_union
from shapely import affinity
from matplotlib.textpath import TextPath
from matplotlib.font_manager import FontProperties
from PIL import Image
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt

from i18n import tr
from common import save_settings, outline_mm, half_extent, Terrain

FT = 0.3048
DEFAULTS = dict(
    lon=7.996, lat=46.565, shape='rect', n=6, rot=0.0, size_w=355.0, size_h=240.0, scale_den=80000.0,
    interval=50.0, unit='m', major_every=5, labels='m', style='open', line_w=0.4, major_w=0.8,
    smooth=1.5, font_mm=3.0, show_peaks=True, show_ele=True, peaks=[], source='auto', res_mm=0.25,
)
FONT = FontProperties(family='DejaVu Sans')
LAYER = dict(Linien='#000000', Hauptlinien='#0000ff', Beschriftung='#ff00ff', Gipfel='#ff0000', Umriss='#00b000')


def text_polys(txt, size):
    """Text as shapely geometry (mm), baseline at y=0, left at x=0, y up."""
    tp = TextPath((0, 0), txt, size=size, prop=FONT)
    polys = []
    for path in tp.to_polygons():
        if len(path) > 2:
            polys.append(Polygon(path))
    # even-odd: letters with holes (o, e, a) -> symmetric difference
    g = Polygon()
    for p in polys:
        g = g.symmetric_difference(p.buffer(0))
    return g


def fmt_h(m, unit):
    return f'{m / FT:.0f}' if unit == 'ft' else f'{m:.0f}'


def generate(p, out_dir, log=print):
    p = {**DEFAULTS, **p}
    os.makedirs(out_dir, exist_ok=True)
    poly = outline_mm(p['shape'], p['size_w'], p['size_h'], int(p['n']), p['rot'])
    hx, hy = half_extent(poly)
    log(tr('Höhendaten laden ...'))
    T = Terrain(p['lon'], p['lat'], p['scale_den'], hx + 2, hy + 2, p['res_mm'], p['source'], log, smooth=0)
    Z = ndimage.gaussian_filter(T.elev.astype(float), p['smooth']) if p['smooth'] > 0 else T.elev.astype(float)
    shape = Polygon(poly)
    inside = T.mask(poly)
    lo, hi = float(Z[inside].min()), float(Z[inside].max())

    step = p['interval'] * (FT if p['unit'] == 'ft' else 1.0)  # metres
    first = np.ceil(lo / step) * step
    levels = np.arange(first, hi + step, step)
    k_major = int(p['major_every'])
    log(tr('{n} Höhenlinien ({lo}–{hi} m) ...', n=len(levels), lo=f'{lo:.0f}', hi=f'{hi:.0f}'))

    gen = contourpy.contour_generator(T.X[0], T.Y[:, 0], Z, line_type=contourpy.LineType.Separate)
    minor, major = [], []  # (level, LineString) in mm, y north
    for lv in levels:
        idx = int(round(lv / step))
        is_major = k_major > 0 and idx % k_major == 0
        for seg in gen.lines(lv):
            if len(seg) < 2:
                continue
            g = LineString(seg).intersection(shape)
            for gg in getattr(g, 'geoms', [g]):
                if gg.geom_type == 'LineString' and gg.length > 0.5:
                    (major if is_major else minor).append((lv, gg))

    # labels on main lines: upright text along the line, with a gap cut out of the line
    label_geoms, gaps, placed = [], [], []
    if p['labels'] != 'none' and major:
        fs = p['font_mm'] * 0.8
        for lv, ln in major:
            n_lab = int(ln.length // 120) + 1 if ln.length > 40 else 0
            for i in range(n_lab):
                d = ln.length * (i + 0.5) / n_lab
                c = ln.interpolate(d); a = ln.interpolate(max(d - 2, 0)); b = ln.interpolate(min(d + 2, ln.length))
                ang = np.degrees(np.arctan2(b.y - a.y, b.x - a.x))
                if ang > 90: ang -= 180
                if ang < -90: ang += 180
                txt = fmt_h(lv, p['labels'])
                t = text_polys(txt, fs)
                if t.is_empty:
                    continue
                minx, miny, maxx, maxy = t.bounds
                t = affinity.translate(t, -(minx + maxx) / 2, -(miny + maxy) / 2)
                t = affinity.rotate(affinity.translate(t, c.x, c.y), ang, origin=(c.x, c.y))
                if not shape.buffer(-1).contains(t) or any(t.distance(q) < fs * 2 for q in placed):
                    continue
                placed.append(t); label_geoms.append(t)
                gaps.append(affinity.rotate(box(c.x - (maxx - minx) / 2 - 1, c.y - fs * 0.7, c.x + (maxx - minx) / 2 + 1, c.y + fs * 0.7), ang, origin=(c.x, c.y)))
    gap = unary_union(gaps) if gaps else None

    # peaks: triangle + name (+ height)
    peak_geoms = []
    if p['show_peaks']:
        fs = p['font_mm']
        for pk in p['peaks']:
            x, y = T.ll_to_mm(pk['lon'], pk['lat'])
            if not shape.contains(Point(x, y)):
                continue
            ele = pk.get('ele')
            if ele is None:
                i = np.argmin(np.hypot(T.X[0] - x, 0)); j = np.argmin(np.abs(T.Y[:, 0] - y)); ele = float(T.elev[j, i])
            name = pk['name'] + (f" {fmt_h(ele, 'ft' if p['labels'] == 'ft' else 'm')}" if p['show_ele'] else '')
            tri = Polygon([(x - fs * 0.35, y - fs * 0.3), (x + fs * 0.35, y - fs * 0.3), (x, y + fs * 0.32)])
            t = affinity.translate(text_polys(name, fs), x + fs * 0.55, y - fs * 0.35)
            peak_geoms.append(tri.union(t))
        if peak_geoms:  # lines must not run through names
            pk_gap = unary_union([g.envelope.buffer(0.6) for g in peak_geoms])
            gap = pk_gap if gap is None else gap.union(pk_gap)

    def cut(lines):
        out = []
        for lv, ln in lines:
            g = ln.difference(gap) if gap is not None else ln
            out += [gg for gg in getattr(g, 'geoms', [g]) if gg.geom_type == 'LineString' and gg.length > 0.5]
        return out
    minor_l, major_l = cut(minor), cut(major)

    # ---------------- SVG (mm, y down)
    W, H = 2 * hx, 2 * hy

    def P(x, y):
        return x + hx, hy - y

    def d_line(ls):
        return 'M' + ' L'.join('%.2f,%.2f' % P(x, y) for x, y in ls.coords)

    def d_poly(g):
        out = []
        for pg in getattr(g, 'geoms', [g]):
            if pg.geom_type != 'Polygon' or pg.is_empty:
                continue
            for ring in [pg.exterior] + list(pg.interiors):
                out.append('M' + ' L'.join('%.2f,%.2f' % P(x, y) for x, y in ring.coords[:-1]) + ' Z')
        return ' '.join(out)

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.2f}mm" height="{H:.2f}mm" viewBox="0 0 {W:.2f} {H:.2f}">']
    if p['style'] == 'closed':
        # each line becomes a closed outline of the chosen width (cut or fill in LightBurn)
        for name, lines, w in (('Linien', minor_l, p['line_w']), ('Hauptlinien', major_l, p['major_w'])):
            if lines:
                g = unary_union([l.buffer(w / 2, cap_style='round', join_style='round', quad_segs=4) for l in lines]).intersection(shape)
                svg.append(f'<g id="{tr(name)}" fill="none" stroke="{LAYER[name]}" stroke-width="0.05"><path fill-rule="evenodd" d="{d_poly(g)}"/></g>')
    else:
        for name, lines, w in (('Linien', minor_l, 0.1), ('Hauptlinien', major_l, 0.2)):
            if lines:
                svg.append(f'<g id="{tr(name)}" fill="none" stroke="{LAYER[name]}" stroke-width="{w}">' + ''.join(f'<path d="{d_line(l)}"/>' for l in lines) + '</g>')
    if label_geoms:
        svg.append(f'<g id="{tr("Beschriftung")}" fill="{LAYER["Beschriftung"]}" stroke="none"><path fill-rule="evenodd" d="{" ".join(d_poly(g) for g in label_geoms)}"/></g>')
    if peak_geoms:
        svg.append(f'<g id="{tr("Gipfel")}" fill="{LAYER["Gipfel"]}" stroke="none"><path fill-rule="evenodd" d="{" ".join(d_poly(g) for g in peak_geoms)}"/></g>')
    svg.append(f'<g id="{tr("Umriss")}" fill="none" stroke="{LAYER["Umriss"]}" stroke-width="0.2"><path d="{d_poly(shape)}"/></g>')
    svg.append('</svg>')
    fn_svg, fn_png, fn_prev = tr('Hoehenlinien.svg'), tr('Hoehenkarte_16bit.png'), tr('Vorschau.png')
    with open(f'{out_dir}/{fn_svg}', 'w', encoding='utf-8') as f:
        f.write('\n'.join(svg))

    # ---------------- 16-bit height map (black = lowest, white = highest, outside = 0)
    hm = np.zeros(Z.shape, np.uint16)
    hm[inside] = (1 + (Z[inside] - lo) / max(hi - lo, 1) * 65534).astype(np.uint16)
    Image.fromarray(hm).save(f'{out_dir}/{fn_png}')

    # ---------------- preview
    fig, ax = plt.subplots(figsize=(12, 12 * H / W), dpi=90)
    if p['style'] == 'closed':
        for name, lines, w in (('Linien', minor_l, p['line_w']), ('Hauptlinien', major_l, p['major_w'])):
            if lines:
                g = unary_union([l.buffer(w / 2, quad_segs=4) for l in lines]).intersection(shape)
                for pg in getattr(g, 'geoms', [g]):
                    if pg.geom_type == 'Polygon':
                        ax.fill(*pg.exterior.xy, color=LAYER[name], lw=0)
                        for r in pg.interiors: ax.fill(*r.xy, color='w', lw=0)
    else:
        for name, lines, w in (('Linien', minor_l, .5), ('Hauptlinien', major_l, 1.0)):
            for l in lines: ax.plot(*l.xy, color=LAYER[name], lw=w)
    for g, col in [(g, LAYER['Beschriftung']) for g in label_geoms] + [(g, LAYER['Gipfel']) for g in peak_geoms]:
        for pg in getattr(g, 'geoms', [g]):
            if pg.geom_type == 'Polygon':
                ax.fill(*pg.exterior.xy, color=col, lw=0)
                for r in pg.interiors: ax.fill(*r.xy, color='w', lw=0)
    ax.plot(*shape.exterior.xy, color=LAYER['Umriss'], lw=1.5)
    ax.set_aspect('equal'); ax.set_axis_off(); plt.tight_layout(); plt.savefig(f'{out_dir}/{fn_prev}'); plt.close(fig)

    info = dict(Massstab=f"1:{p['scale_den']:.0f}", Groesse_mm=f'{W:.0f} x {H:.0f}', Linien=len(levels),
                Gelaende_m=f'{lo:.0f}–{hi:.0f}', Gipfel=len(peak_geoms))
    fn_set = save_settings(out_dir, 'linien', p, info)
    fn_pdf = _guide(p, info, out_dir, fn_svg, fn_png, fn_prev)
    return dict(files={tr('SVG für Laser'): fn_svg, tr('Höhenkarte 16 bit'): fn_png, tr('Vorschau'): fn_prev,
                       tr('Anleitung (PDF)'): fn_pdf, tr('Einstellungen (zum Wiederladen)'): fn_set}, info=info, preview=fn_prev)


def _guide(p, info, out_dir, fn_svg, fn_png, fn_prev):
    import guide
    fn = tr('Anleitung.pdf')
    guide.write(
        f'{out_dir}/{fn}', f"{tr('Höhenlinien')} – {tr('Anleitung')}",
        tr('Höhenlinien als SVG zum Lasern: gravieren, ritzen oder schneiden.'),
        f'{out_dir}/{fn_prev}',
        facts=[(tr('Grösse (mm)'), info['Groesse_mm']), (tr('Massstab'), info['Massstab']), (tr('Linien'), info['Linien']),
               (tr('Gelände (m)'), info['Gelaende_m']), (tr('Gipfel'), info['Gipfel'])],
        parts=[(fn_svg, tr('Vektordatei in Millimetern, Ebenen nach Farbe')),
               (fn_png, tr('16-bit-Höhenkarte für Graustufen-Gravuren oder andere Programme'))],
        steps=[tr('Die SVG-Datei ({f}) in LightBurn oder einer anderen Lasersoftware öffnen. Sie ist in Millimetern angelegt, die '
                  'Grösse stimmt also schon.', f=fn_svg),
               tr('Die Ebenen sind nach Farbe getrennt: Linien schwarz, Hauptlinien blau, Beschriftung magenta, Gipfel rot, Umriss grün. '
                  'Jeder Farbe eigene Leistung und Geschwindigkeit geben.'),
               tr('Offene Linien gravieren oder ritzen (als Linie). Geschlossene Konturen füllen oder als Linie schneiden.'),
               tr('Für Füllungen die Offset-Füllung (Offset Fill) wählen: Der Laser fährt entlang der Kontur statt Zeile für Zeile '
                  'nach links und rechts. Das gibt bei Höhenlinien das schönste Ergebnis, ohne sichtbare Zeilen.'),
               tr('Zuerst einen Probeschnitt auf einem Reststück machen und die Werte anpassen.'),
               tr('Den Umriss zuletzt schneiden, damit das Werkstück bis zum Schluss fest liegt.')],
        tips=[tr('Beim Lasern gut lüften und das Gerät nie unbeaufsichtigt lassen.')])
    return fn


if __name__ == '__main__':
    pk = [dict(name='Eiger', ele=3967, lon=8.00527, lat=46.57758), dict(name='Mönch', ele=4107, lon=7.99725, lat=46.55848),
          dict(name='Jungfrau', ele=4158, lon=7.96262, lat=46.53675)]
    r = generate(dict(peaks=pk, scale_den=60000, size_w=200, size_h=140), '../ausgabe/_test_linien')
    print(r['info']); assert r['info']['Gipfel'] == 3
    r = generate(dict(peaks=pk, style='closed', labels='ft', unit='ft', interval=200, shape='ngon', n=6, size_w=150, scale_den=80000), '../ausgabe/_test_linien2')
    print(r['info'])
