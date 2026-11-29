"""Translations. German is the source language: every text in the code is German and is looked up in
lang/<code>.json (German text -> translation, "_name" = name of the language). A new language is just a new
JSON file, either in app/lang or in a folder "lang" next to the .exe.
"""
import os, sys, json, threading

_BUNDLE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
_ROOT = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(_BUNDLE)
DIRS = [os.path.join(_BUNDLE, 'lang'), os.path.join(_ROOT, 'lang')]  # built-in, then user-added
_local = threading.local()
_cache = {}


def _files():
    out = {}
    for d in DIRS:
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if f.endswith('.json'):
                    out[f[:-5]] = os.path.join(d, f)
    return out


def table(code):
    """German text -> translation for one language ({} for German or an unknown code)."""
    if code not in _cache:
        path = _files().get(code)
        try:
            with open(path, encoding='utf-8') as f:
                _cache[code] = json.load(f)
        except (TypeError, OSError, ValueError):
            _cache[code] = {}
    return _cache[code]


def languages():
    return {'de': 'Deutsch', **{c: table(c).get('_name', c) for c in _files() if c != 'de'}}


def set_lang(code):
    """Language for texts made in this thread (each job and request runs in its own thread)."""
    _local.lang = code if code in languages() else 'de'


def num(x, d=1):
    """Number for texts: no trailing ',0', decimal comma in German, point otherwise."""
    s = f'{x:.{d}f}'
    if d and set(s.split('.')[1]) == {'0'}:
        s = s.split('.')[0]
    return s.replace('.', ',') if getattr(_local, 'lang', 'de') == 'de' else s


def weight(g):
    return f'{num(g / 1000, 2)} kg' if g >= 1000 else f'{g:.0f} g'


def tr(text, **kw):
    lang = getattr(_local, 'lang', 'de')
    t = table(lang).get(text, text) if lang != 'de' else text
    return t.format(**kw) if kw else t
