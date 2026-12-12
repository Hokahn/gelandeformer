"""Elevation data: swisstopo swissALTI3D (CH, 2 m), Copernicus GLO-30 (world, 30 m), AWS Terrain Tiles (world).

get_dem() returns a north-up grid in a local azimuthal-equidistant projection centred on (lon, lat):
Z[i, j] is the elevation at x = -half_w + j*res, y = half_h - i*res (metres).
"""
import os, sys, math, io, time, concurrent.futures as cf
import numpy as np, requests
from i18n import tr
import rasterio
from rasterio.crs import CRS
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.transform import from_origin
from rasterio.windows import from_bounds
from scipy import ndimage
from scipy.interpolate import LinearNDInterpolator
from PIL import Image
from pyproj import Transformer

# data folders (cache, ausgabe) live next to the .exe, or next to app/ when run from source
ROOT = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, 'cache')
os.makedirs(CACHE, exist_ok=True)
os.environ.setdefault('GDAL_DISABLE_READDIR_ON_OPEN', 'EMPTY_DIR')
UA = {'User-Agent': 'Gelaendeformer/1.0'}

SOURCES = {
    'auto': 'Automatisch (swisstopo in der Schweiz, sonst Copernicus)',
    'swisstopo': 'swisstopo swissALTI3D (nur Schweiz, 2 m)',
    'copernicus': 'Copernicus GLO-30 (weltweit, 30 m)',
    'terrarium': 'AWS Terrain Tiles (weltweit, schnell)',
}

# rough Swiss bounding box (lon/lat) used by 'auto'
CH_BBOX = (5.95, 45.81, 10.49, 47.81)


def local_crs(lon, lat):
    return CRS.from_proj4(f'+proj=aeqd +lat_0={lat} +lon_0={lon} +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs')


def to_local(lon0, lat0):
    """Transformer lon/lat -> local metres and back."""
    crs = local_crs(lon0, lat0)
    return (Transformer.from_crs(4326, crs, always_xy=True), Transformer.from_crs(crs, 4326, always_xy=True))


def _get(url, path):
    if os.path.exists(path):
        return path
    r = requests.get(url, headers=UA, timeout=120)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    tmp = path + '.part'
    with open(tmp, 'wb') as f:
        f.write(r.content)
    os.replace(tmp, path)
    return path


def _reproject_into(dst, dst_t, dst_crs, src, src_t, src_crs, src_res, dst_res):
    rs = Resampling.average if src_res < dst_res * 0.7 else Resampling.bilinear
    tmp = np.full(dst.shape, np.nan, np.float32)
    reproject(src.astype(np.float32), tmp, src_transform=src_t, src_crs=src_crs, dst_transform=dst_t,
              dst_crs=dst_crs, resampling=rs, src_nodata=np.nan, dst_nodata=np.nan)
    m = ~np.isnan(tmp)
    dst[m] = tmp[m]


# ---------------------------------------------------------------- swisstopo
def _swisstopo(bbox_ll, dst, dst_t, dst_crs, res, log):
    w, s, e, n = bbox_ll
    url = f'https://data.geo.admin.ch/api/stac/v0.9/collections/ch.swisstopo.swissalti3d/items?bbox={w},{s},{e},{n}&limit=100'
    best = {}
    while url:
        j = requests.get(url, headers=UA, timeout=60).json()
        for f in j.get('features', []):
            yr = int(f['id'].split('_')[1]); key = f['id'].split('_')[-1]
            for k, a in f['assets'].items():
                if '_2_2056_' in k and (key not in best or best[key][0] < yr):
                    best[key] = (yr, a['href'])
        url = next((l['href'] for l in j.get('links', []) if l['rel'] == 'next'), None)
    if not best:
        return
    if len(best) > 900:
        raise ValueError(tr('Ausschnitt zu gross für swisstopo ({n} Kacheln). Bitte Copernicus wählen.', n=len(best)))
    log(tr('swisstopo: {n} Kacheln laden …', n=len(best)))
    d = os.path.join(CACHE, 'swisstopo'); os.makedirs(d, exist_ok=True)
    jobs = [(h, os.path.join(d, os.path.basename(h))) for _, h in best.values()]
    with cf.ThreadPoolExecutor(12) as ex:
        paths = list(ex.map(lambda a: _get(*a), jobs))
    # mosaic in LV95 at a resolution close to the target, then reproject once
    # must divide the 1 km tile exactly
    src_res = float(max(r for r in (2, 4, 5, 8, 10, 20, 25, 40, 50, 100, 125, 200, 250) if r <= max(2.0, res / 2)))
    xs = [int(k.split('-')[0]) for k in best]; ys = [int(k.split('-')[1]) for k in best]
    x0, y1 = min(xs) * 1000, (max(ys) + 1) * 1000
    W = int((max(xs) + 1 - min(xs)) * 1000 / src_res); Hh = int((max(ys) + 1 - min(ys)) * 1000 / src_res)
    mos = np.full((Hh, W), np.nan, np.float32)
    tpx = int(round(1000 / src_res))
    for p in paths:
        if not p:
            continue
        with rasterio.open(p) as ds:
            a = ds.read(1, out_shape=(tpx, tpx), resampling=Resampling.average).astype(np.float32)
            if ds.nodata is not None:
                a[a == ds.nodata] = np.nan
            c = int(round((ds.bounds.left - x0) / src_res)); r = int(round((y1 - ds.bounds.top) / src_res))
            mos[r:r + tpx, c:c + tpx] = a
    _reproject_into(dst, dst_t, dst_crs, mos, from_origin(x0, y1, src_res, src_res), CRS.from_epsg(2056), src_res, res)


# ---------------------------------------------------------------- Copernicus GLO-30
def _copernicus(bbox_ll, dst, dst_t, dst_crs, res, log):
    w, s, e, n = bbox_ll
    tiles = [(la, lo) for la in range(math.floor(s), math.floor(n) + 1) for lo in range(math.floor(w), math.floor(e) + 1)]
    log(tr('Copernicus: {n} Kachel(n) lesen …', n=len(tiles)))
    for la, lo in tiles:
        name = f"Copernicus_DSM_COG_10_{'N' if la >= 0 else 'S'}{abs(la):02d}_00_{'E' if lo >= 0 else 'W'}{abs(lo):03d}_00_DEM"
        url = f'/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif'
        for attempt in range(3):  # a network blip looks like a missing tile, so try again before giving up
            try:
                ds = rasterio.open(url)
                break
            except rasterio.errors.RasterioIOError:
                time.sleep(1)
        else:
            continue  # ocean tile: does not exist
        try:
            with ds:
                bw, bs, be, bn = max(w, ds.bounds.left), max(s, ds.bounds.bottom), min(e, ds.bounds.right), min(n, ds.bounds.top)
                if bw >= be or bs >= bn:
                    continue
                win = from_bounds(bw, bs, be, bn, ds.transform).round_offsets().round_lengths()
                win = win.intersection(rasterio.windows.Window(0, 0, ds.width, ds.height))
                a = ds.read(1, window=win, boundless=False).astype(np.float32)
                _reproject_into(dst, dst_t, dst_crs, a, ds.window_transform(win), ds.crs, 30.0, res)
        except rasterio.errors.RasterioIOError:
            continue


# ---------------------------------------------------------------- AWS terrarium tiles
def _terrarium(bbox_ll, dst, dst_t, dst_crs, res, log):
    w, s, e, n = bbox_ll
    lat = (s + n) / 2
    z = 15
    for zz in range(1, 16):
        if 156543.03 * math.cos(math.radians(lat)) / 2 ** zz / 256 * 256 <= res * 0.8:
            z = zz; break

    def tile(lon, la, z):
        x = (lon + 180) / 360 * 2 ** z
        y = (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * 2 ** z
        return int(x), int(y)
    while True:
        x0, y0 = tile(w, n, z); x1, y1 = tile(e, s, z)
        if (x1 - x0 + 1) * (y1 - y0 + 1) <= 400 or z <= 1:
            break
        z -= 1
    log(tr('Terrain Tiles: Zoom {z}, {n} Kacheln …', z=z, n=(x1 - x0 + 1) * (y1 - y0 + 1)))
    d = os.path.join(CACHE, 'terrarium'); os.makedirs(d, exist_ok=True)
    jobs = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]

    def fetch(xy):
        x, y = xy
        return _get(f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png', os.path.join(d, f'{z}_{x}_{y}.png'))
    with cf.ThreadPoolExecutor(12) as ex:
        paths = list(ex.map(fetch, jobs))
    mos = np.full(((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256), np.nan, np.float32)
    for (x, y), p in zip(jobs, paths):
        if not p:
            continue
        a = np.asarray(Image.open(p).convert('RGB')).astype(np.float32)
        mos[(y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
    size = 2 * 20037508.342789244 / 2 ** z / 256
    t = from_origin(-20037508.342789244 + x0 * 256 * size, 20037508.342789244 - y0 * 256 * size, size, size)
    _reproject_into(dst, dst_t, dst_crs, mos, t, CRS.from_epsg(3857), size * math.cos(math.radians(lat)), res)


def in_switzerland(lon, lat):
    return CH_BBOX[0] <= lon <= CH_BBOX[2] and CH_BBOX[1] <= lat <= CH_BBOX[3]


def _close_seams(Z):
    """A thin strip of missing pixels (a tile seam) is interpolated, not filled from another source: a second DEM
    sits tens of metres off and leaves a trench. Large gaps (border, sea) stay for the next source."""
    gap = np.isnan(Z)
    if not gap.any() or gap.mean() > 0.01:
        return Z
    ring = ndimage.binary_dilation(gap, iterations=3) & ~gap
    pts = np.argwhere(ring)
    Z = Z.copy()
    fill = LinearNDInterpolator(pts, Z[ring])(np.argwhere(gap))
    Z[gap] = fill  # outside the hull of the ring it stays missing
    return Z


def get_dem(lon, lat, half_w, half_h, res, source='auto', log=print):
    nx = int(math.ceil(2 * half_w / res)) + 1; ny = int(math.ceil(2 * half_h / res)) + 1
    crs = local_crs(lon, lat)
    t = from_origin(-half_w - res / 2, half_h + res / 2, res, res)
    Z = np.full((ny, nx), np.nan, np.float32)
    bbox = transform_bounds(crs, 'EPSG:4326', -half_w - 2 * res, -half_h - 2 * res, half_w + 2 * res, half_h + 2 * res, densify_pts=41)
    if source == 'auto':
        source = 'swisstopo' if in_switzerland(lon, lat) else 'copernicus'
    chain = {'swisstopo': [_swisstopo, _copernicus], 'copernicus': [_copernicus, _terrarium], 'terrarium': [_terrarium]}[source]
    for fn in chain:
        if not np.isnan(Z).any():
            break
        missing = np.isnan(Z)
        part = np.full_like(Z, np.nan)
        fn(bbox, part, t, crs, res, log)
        Z[missing] = part[missing]
        Z = _close_seams(Z)
    if np.isnan(Z).all():
        raise ValueError(tr('Für diesen Ausschnitt wurden keine Höhendaten gefunden.'))
    if np.isnan(Z).any():  # fill gaps (sea, borders) with the nearest value
        idx = ndimage.distance_transform_edt(np.isnan(Z), return_distances=False, return_indices=True)
        Z = Z[tuple(idx)]
    return Z


if __name__ == '__main__':
    # self-check: Eiger summit (3967 m) from swisstopo and Copernicus
    for src in ('swisstopo', 'copernicus', 'terrarium'):
        Z = get_dem(8.00527, 46.57758, 300, 300, 10, src)
        print(src, Z.shape, round(float(Z.max())))
        assert 3850 < Z.max() < 4050, src
