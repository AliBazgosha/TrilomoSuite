"""Mascot lip-sync engine.  Everything it needs offline lives inside the tool folder:
nltk_data/  (pronunciation dictionary + tagger)   models/torch/  (wav2vec2 speech model)"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NLTK_DIR = os.path.join(ROOT, 'nltk_data')
TORCH_DIR = os.path.join(ROOT, 'models', 'torch')
if os.path.isdir(NLTK_DIR):
    os.environ['NLTK_DATA'] = NLTK_DIR + (os.pathsep + os.environ['NLTK_DATA'] if os.environ.get('NLTK_DATA') else '')
os.environ.setdefault('TORCH_HOME', TORCH_DIR)
