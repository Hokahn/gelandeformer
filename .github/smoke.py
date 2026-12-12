"""Start the built program and run real jobs: python smoke.py path/to/Gelaendeformer"""
import os, subprocess, sys, time
import requests

URL = 'http://127.0.0.1:8765'
proc = subprocess.Popen([os.path.abspath(sys.argv[1])], env={**os.environ, 'NO_BROWSER': '1', 'PORT': '8765'})


def wait(check, seconds):
    end = time.time() + seconds
    while time.time() < end:
        assert proc.poll() is None, 'program exited'
        try:
            r = check()
            if r:
                return r
        except (requests.ConnectionError, requests.Timeout):  # a busy job can keep the server from answering for a while
            pass
        time.sleep(2)
    raise TimeoutError


try:
    wait(lambda: requests.get(URL + '/api/defaults', timeout=5).ok, 120)
    assert requests.get(URL + '/', timeout=5).ok
    for mode in ('kerze', 'wachs', 'eis', 'schoko', 'linien'):
        d = requests.get(URL + '/api/defaults', timeout=5).json()[mode]
        if mode == 'linien':  # an area inside one Copernicus tile, so no second source is needed
            d.update(lon=7.5, lat=46.5)
        if mode == 'wachs':
            d['lowpoly'] = '3'  # 2.0.x saved the slider value as text
        if 'cubes' in d:  # ice tray and chocolate need a mountain
            d['cubes'] = [dict(name='Eiger', lon=8.005, lat=46.578, radius_m=1500)]
        jid = requests.post(f'{URL}/api/generate/{mode}', json={**d, 'source': 'copernicus'}, timeout=30).json()['job']
        job = wait(lambda: (j := requests.get(f'{URL}/api/job/{jid}', timeout=30).json())['state'] != 'running' and j, 900)
        print(mode, job['state'], job.get('error', ''), job['log'], flush=True)
        assert job['state'] == 'done', mode
        # a broken HTTPS setup in GDAL falls back to Terrain Tiles without an error
        if mode in ('wachs', 'linien'):  # the wax candle sits on the seam between two tiles (8°E)
            assert not any('Terrain Tiles' in line for line in job['log']), 'Copernicus was not readable'
finally:
    proc.kill()
