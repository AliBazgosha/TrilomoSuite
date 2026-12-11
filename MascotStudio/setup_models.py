"""Step 4 of INSTALL.bat: make the speech model + dictionaries available OFFLINE inside the tool folder.

Speech model (378 MB), first source that works:
  1. already installed in  models/torch/hub/checkpoints/
  2. the 4 files  MascotStudio_model.part1 .. part4  (from Google Drive) in  models/  or in Downloads
  3. an earlier download in the default PyTorch cache
  4. download: Windows curl.exe (resumes, works with most VPN / proxies), then Python
Dictionaries (nltk_data) ship inside the zip - nothing is downloaded for them.
"""
import os, sys, glob, shutil, hashlib, subprocess, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mascot_lipsync  # noqa: F401  (sets NLTK_DATA / TORCH_HOME to the tool folder)
from mascot_lipsync import NLTK_DIR, TORCH_DIR

NAME = 'wav2vec2_fairseq_base_ls960_asr_ls960.pth'
URL = 'https://download.pytorch.org/torchaudio/models/' + NAME
SHA = '488fd4f16de84438ffc945334278c1b9fb9b7159a806c1080b16111a958c945d'
SIZE = 377664473
DST = os.path.join(TORCH_DIR, 'hub', 'checkpoints', NAME)
PARTS = 'MascotStudio_model.part'


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return h.hexdigest()


def ok(p):
    return os.path.exists(p) and os.path.getsize(p) == SIZE and sha(p) == SHA


def from_parts():
    places = [os.path.join(HERE, 'models'), HERE, os.path.join(os.path.expanduser('~'), 'Downloads')]
    for d in places:
        parts = sorted(glob.glob(os.path.join(d, PARTS + '*')), key=lambda s: s[-1])
        parts = [p for p in parts if p[-1].isdigit()]
        if len(parts) >= 4:
            print('  joining', len(parts), 'parts from', d)
            tmp = DST + '.tmp'
            with open(tmp, 'wb') as o:
                for p in parts[:4]:
                    with open(p, 'rb') as i:
                        shutil.copyfileobj(i, o, 1 << 22)
            if ok(tmp):
                os.replace(tmp, DST)
                return True
            os.remove(tmp)
            print('  the parts are incomplete or damaged - download them again from Google Drive')
    return False


def from_cache():
    for d in (os.path.join(os.path.expanduser('~'), '.cache', 'torch', 'hub', 'checkpoints'),):
        p = os.path.join(d, NAME)
        if ok(p):
            print('  copying the model from', d)
            shutil.copyfile(p, DST)
            return True
    return False


def download():
    tmp = DST + '.part'
    curl = shutil.which('curl.exe') or shutil.which('curl')
    for attempt in range(1, 6):
        print(f'  download attempt {attempt}/5 ...')
        try:
            if curl:      # Windows curl uses the system TLS stack: works with most VPN / proxy setups, resumes
                subprocess.run([curl, '-L', '--fail', '--retry', '3', '--retry-delay', '3', '-C', '-',
                                '-o', tmp, URL], check=True)
            else:
                import urllib.request
                urllib.request.urlretrieve(URL, tmp)
            if ok(tmp):
                os.replace(tmp, DST)
                return True
            if os.path.exists(tmp) and os.path.getsize(tmp) > SIZE:
                os.remove(tmp)
        except Exception as e:
            print('   ', type(e).__name__, str(e)[:200])
        time.sleep(3)
    return False


def main():
    os.makedirs(os.path.dirname(DST), exist_ok=True)
    os.makedirs(os.path.join(HERE, 'models'), exist_ok=True)
    print('speech model ...')
    if ok(DST):
        print('  already installed')
    elif not (from_parts() or from_cache() or download()):
        print()
        print('=' * 70)
        print(' The speech model could not be downloaded (internet / VPN / proxy).')
        print(' Download the 4 files  MascotStudio_model.part1 ... part4  from the')
        print(' Google Drive folder, put them in:')
        print('    ' + os.path.join(HERE, 'models'))
        print(' (or just leave them in Downloads) and run INSTALL.bat again.')
        print('=' * 70)
        sys.exit(2)
    print('  OK')

    print('dictionaries ...')
    import nltk
    nltk.data.path.insert(0, NLTK_DIR)
    for r in ('corpora/cmudict.zip', 'taggers/averaged_perceptron_tagger_eng', 'taggers/averaged_perceptron_tagger.zip'):
        nltk.data.find(r)
    print('  OK')

    print('loading test ...')
    import torchaudio
    torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H.get_model()
    from g2p_en import G2p
    print('  ', G2p()('hello mascot'))
    print('models ready')


if __name__ == '__main__':
    main()
