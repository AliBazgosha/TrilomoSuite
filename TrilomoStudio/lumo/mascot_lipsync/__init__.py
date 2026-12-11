"""Lumo lip-sync engine (part of Trilomo Studio).

Code lives in <TrilomoStudio>/lumo. The drawings and models (assets/, assets_photo/, ui/, nltk_data/, models/torch/) are
resources: Trilomo copies / links them once and writes <lumo>/paths.json at every start ({res, models, nltk, data, cache,
python}). Without paths.json (a plain copy of the lumo folder) everything is looked up next to the code, as before."""
import os, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _paths():
    try:
        with open(os.path.join(ROOT, 'paths.json'), encoding='utf-8') as f:
            return json.load(f) or {}
    except Exception:
        return {}


PATHS = _paths()


def _first(*c):
    for d in c:
        if d and os.path.isdir(d):
            return d
    return c[-1]


RES = _first(PATHS.get('res'), ROOT)                       # assets/, assets_photo/, ui/
NLTK_DIR = _first(PATHS.get('nltk'), os.path.join(RES, 'nltk_data'), os.path.join(ROOT, 'nltk_data'))
TORCH_DIR = _first(PATHS.get('models'), os.path.join(RES, 'models', 'torch'), os.path.join(ROOT, 'models', 'torch'))
CACHE = PATHS.get('cache') or os.path.join(os.path.expanduser('~'), '.mascot_cache')
if os.path.isdir(NLTK_DIR):
    os.environ['NLTK_DATA'] = NLTK_DIR + (os.pathsep + os.environ['NLTK_DATA'] if os.environ.get('NLTK_DATA') else '')
os.environ.setdefault('TORCH_HOME', TORCH_DIR)
