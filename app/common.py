"""Shared geometry: outlines, terrain sampling, heightfield meshes, fillets, STL export."""
import os
import numpy as np
import manifold3d as m3
from matplotlib.path import Path
from scipy import ndimage

from dem import get_dem, to_local

SEG = 256


def outline_mm(shape, size_w, size_h=None, n=6, rot=0.0, segs=256):
    """Outline polygon in mm, centred at 0. circle/ngon: size_w = diameter (corners on the circle); rect: size_w x size_h."""
    r = np.radians(rot)
    if shape == 'circle':
        a = np.linspace(0, 2 * np.pi, segs, endpoint=False)
        p = np.c_[np.cos(a), np.sin(a)] * size_w / 2
    elif shape == 'ngon':
        a = np.pi / 2 + np.arange(n) * 2 * np.pi / n  # first corner points north
        p = np.c_[np.cos(a), np.sin(a)] * size_w / 2
    else:
        w, h = size_w / 2, (size_h or size_w) / 2
        p = np.array([[-w, -h], [w, -h], [w, h], [-w, h]], float)
    c, s = np.cos(r), np.sin(r)
    # rotation clockwise like a map bearing
    return p @ np.array([[c, -s], [s, c]])


def half_extent(poly):
    return np.abs(poly).max(axis=0)


def cross_section(poly, corner_r=0.0):
    cs = m3.CrossSection([np.asarray(poly, float)], m3.FillRule.NonZero)
    if corner_r > 0:
        cs = cs.offset(-corner_r, m3.JoinType.Round, circular_segments=SEG).offset(corner_r, m3.JoinType.Round, circular_segments=SEG)
    return cs


def drafted_prism(cs, z0, z1, grow0, grow1):
    """Convex prism from z0 to z1; outline offset by grow0 at z0 and grow1 at z1 (draft)."""
    a = m3.Manifold.extrude(cs.offset(grow0, m3.JoinType.Round, circular_segments=SEG), 0.01).translate((0, 0, z0))
    b = m3.Manifold.extrude(cs.offset(grow1, m3.JoinType.Round, circular_segments=SEG), 0.01).translate((0, 0, z1 - 0.01))
    return m3.Manifold.batch_hull([a, b])


class Terrain:
    """Terrain sampled on a mm grid around a centre; X east, Y north (mm), row 0 = north."""

    def __init__(self, lon, lat, scale_den, ext_x_mm, ext_y_mm, grid, source, log=print, smooth=2.5):
        self.s = 1000.0 / scale_den  # mm per metre
        self.g = grid
        res = grid / self.s
        Z = get_dem(lon, lat, ext_x_mm / self.s, ext_y_mm / self.s, res, source, log)
        if smooth:
            Z = ndimage.gaussian_filter(Z, 1.0 / smooth * 1.2)
        self.elev = Z
        ny, nx = Z.shape
        xs = -ext_x_mm + np.arange(nx) * grid
        ys = ext_y_mm - np.arange(ny) * grid
        self.X, self.Y = np.meshgrid(xs, ys)
        self.fwd, self.inv = to_local(lon, lat)
        self.lon, self.lat = lon, lat

    def ll_to_mm(self, lon, lat):
        x, y = self.fwd.transform(lon, lat)
        return x * self.s, y * self.s

    def mm_to_ll(self, x, y):
        return self.inv.transform(x / self.s, y / self.s)

    def mask(self, poly):
        return Path(poly).contains_points(np.c_[self.X.ravel(), self.Y.ravel()]).reshape(self.X.shape)

    def edge_dist(self, inside):
        """Signed distance (mm) to the outline, negative outside: the drafted walls reach beyond the outline."""
        return (ndimage.distance_transform_edt(inside) - ndimage.distance_transform_edt(~inside)) * self.g


def quarter_drop(d, rho):
    """How far to lower a surface at distance d from an edge to get a fillet of radius rho (0 at d>=rho, rho at d=0)."""
    if rho <= 0:
        return np.zeros_like(d)
    d = np.clip(d, 0, rho)
    return rho - np.sqrt(rho * rho - (rho - d) ** 2)


def coarse(X, Y, Z, step, pool=ndimage.uniform_filter):
    """Resample a grid to about `step` mm (low poly). pool=maximum_filter keeps every peak."""
    k = int(round(float(step) / abs(X[0, 1] - X[0, 0])))  # float: settings saved by 2.0.x hold text
    if k < 2:
        return X, Y, Z
    Z = pool(Z, size=k, mode='nearest')
    ix, jx = (np.unique(np.r_[0:n:k, n - 1]) for n in Z.shape)  # always keep the last row and column
    return X[np.ix_(ix, jx)], Y[np.ix_(ix, jx)], Z[np.ix_(ix, jx)]


def heightfield(X, Y, Z, zbot, step=0):
    """Watertight solid between z=zbot and the surface Z on a regular grid (row 0 = north). step > 0: low poly."""
    X, Y, Z = coarse(X, Y, Z, step)
    ny, nx = Z.shape
    top = np.c_[X.ravel(), Y.ravel(), Z.ravel()]
    bot = np.c_[X.ravel(), Y.ravel(), np.full(Z.size, zbot)]
    V = np.vstack([top, bot]).astype(np.float32)
    idx = np.arange(ny * nx).reshape(ny, nx); off = ny * nx
    a, b, c, d = idx[:-1, :-1], idx[:-1, 1:], idx[1:, :-1], idx[1:, 1:]
    T = [np.c_[a.ravel(), c.ravel(), b.ravel()], np.c_[b.ravel(), c.ravel(), d.ravel()],
         np.c_[a.ravel() + off, b.ravel() + off, c.ravel() + off], np.c_[b.ravel() + off, d.ravel() + off, c.ravel() + off]]
    ring = np.r_[idx[0, ::-1], idx[1:, 0], idx[-1, 1:], idx[-2::-1, -1]]
    p, q = ring[:-1], ring[1:]
    T.append(np.c_[p, p + off, q]); T.append(np.c_[q, p + off, q + off])
    return m3.Manifold(m3.Mesh(vert_properties=V, tri_verts=np.vstack(T).astype(np.uint32)))


def save_stl(man, fn):
    mm = man.to_mesh(); V = np.asarray(mm.vert_properties)[:, :3]; T = np.asarray(mm.tri_verts)
    tri = V[T]; nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12
    rec = np.zeros(len(T), dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    rec['n'] = nrm; rec['v'] = tri
    with open(fn, 'wb') as f:
        f.write(os.path.basename(fn).encode()[:80].ljust(80, b' ')); f.write(np.uint32(len(T)).tobytes()); f.write(rec.tobytes())
    return len(T)


def on_bed(m):
    b = m.bounding_box(); return m.translate((0, 0, -b[2]))


def hole_solid(d_bot, d_top, depth, rho, extra=10.0):
    """Tapered blind hole, bottom at z=0, open above; bottom edge rounded with radius rho."""
    rb = d_bot / 2; hz = depth + extra
    rt = rb + (d_top - d_bot) / 2 * hz / depth
    pts = [(0, 0)]
    if rho > 0:
        a = np.linspace(-np.pi / 2, 0, 24)
        pts += [(rb - rho + rho * np.cos(t), rho + rho * np.sin(t)) for t in a]
    else:
        pts += [(rb, 0)]
    pts += [(rt, hz), (0, hz)]
    return m3.Manifold.revolve(m3.CrossSection([np.array(pts)]), SEG)

def save_settings(out_dir, mode, p, info):
    """einstellungen.json: all settings of this run, so the app can load them again ("Einstellungen laden")."""
    import json
    with open(f'{out_dir}/einstellungen.json', 'w', encoding='utf-8') as f:
        json.dump(dict(Programm='Gelaendeformer', Modus=mode, params=p, info=info), f, indent=1, ensure_ascii=False)
    return 'einstellungen.json'
