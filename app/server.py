"""Local web GUI: python server.py  ->  opens http://127.0.0.1:8765 in the browser."""
import os, sys, time, threading, traceback, uuid, webbrowser, subprocess
from flask import Flask, jsonify, request, send_from_directory

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candle, icetray, contours
from dem import SOURCES, ROOT
from peaks import fetch_peaks
from i18n import tr, set_lang, languages, table

OUT = os.path.join(ROOT, 'ausgabe')
os.makedirs(OUT, exist_ok=True)
HERE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))  # bundled files inside the .exe
app = Flask(__name__, static_folder=os.path.join(HERE, 'static'), static_url_path='/static')
app.json.sort_keys = False  # keep result values in the order the generators give them
JOBS = {}
MODES = {'kerze': candle.generate, 'wachs': candle.generate_wax, 'eis': icetray.generate, 'schoko': icetray.generate_choco, 'linien': contours.generate}


@app.get('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')


@app.get('/api/defaults')
def defaults():
    return jsonify(sources=SOURCES, kerze=candle.DEFAULTS, wachs=candle.WAX_DEFAULTS, eis=icetray.DEFAULTS, schoko=icetray.CHOCO_DEFAULTS, linien=contours.DEFAULTS)


@app.get('/api/langs')
def langs():
    return jsonify(languages())


@app.get('/api/lang/<code>')
def lang(code):
    return jsonify(table(code))


@app.post('/api/peaks')
def peaks():
    b = request.json
    set_lang(b.get('lang', 'de'))
    try:
        return jsonify(peaks=fetch_peaks(b['w'], b['s'], b['e'], b['n']))
    except Exception as ex:
        return jsonify(error=str(ex)), 500


def _run(job, fn, *args):
    set_lang(args[0].get('lang', 'de') if args and isinstance(args[0], dict) else 'de')

    def log(msg):
        job['log'].append(str(msg))
    try:
        job['result'] = fn(*args, log=log)
        job['state'] = 'done'
    except Exception as ex:
        traceback.print_exc()
        job['error'] = str(ex); job['state'] = 'error'


def _start(fn, *args):
    jid = uuid.uuid4().hex[:8]
    job = JOBS[jid] = dict(state='running', log=[], started=time.time())
    threading.Thread(target=_run, args=(job, fn, *args), daemon=True).start()
    return jid


@app.post('/api/auto')
def auto():
    return jsonify(job=_start(candle.auto_place, request.json))


@app.post('/api/generate/<mode>')
def generate(mode):
    name = f"{mode}_{time.strftime('%Y%m%d_%H%M%S')}"
    folder = os.path.join(OUT, name)
    jid = _start(MODES[mode], request.json, folder)
    JOBS[jid]['folder'] = name
    return jsonify(job=jid)


@app.get('/api/job/<jid>')
def job(jid):
    j = JOBS.get(jid)
    if not j:
        return jsonify(error=tr('unbekannter Auftrag')), 404
    return jsonify({k: v for k, v in j.items() if k != 'started'})


@app.get('/ausgabe/<path:p>')
def files(p):
    return send_from_directory(OUT, p)


@app.post('/api/open')
def open_folder():
    set_lang(request.json.get('lang', 'de'))
    folder = os.path.realpath(os.path.join(OUT, request.json.get('folder', '')))
    if not folder.startswith(os.path.realpath(OUT)) or not os.path.isdir(folder):
        return jsonify(error=tr('Ordner nicht gefunden')), 404
    if sys.platform == 'win32':
        os.startfile(folder)
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', folder])
    return jsonify(ok=True)


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8765))
    if not os.environ.get('NO_BROWSER'):
        threading.Timer(1.0, lambda: webbrowser.open(f'http://127.0.0.1:{port}')).start()
    app.run('127.0.0.1', port, threaded=True)
