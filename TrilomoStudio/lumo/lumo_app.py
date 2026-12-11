"""Lumo lip-sync (part of Trilomo Studio) — simple Windows GUI (Tkinter) + command line.

GUI:      python lumo_app.py   (normally Trilomo and the After Effects panel run it for you)
Command:  python lumo_app.py --audio voice.wav --script script.txt --timeline cues.txt --out out_folder
"""
import os, sys, json, threading, argparse, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _configure_console():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='backslashreplace')
        except (AttributeError, OSError, ValueError):
            pass


def _console_print(message, *, end='\n'):
    try:
        print(message, end=end, flush=True)
    except (OSError, ValueError):
        pass


def run_cli(a):
    _configure_console()
    from mascot_lipsync import pipeline as P
    opt = dict(fps=a.fps, anim_fps=a.anim_fps, lip_fps=a.lip_fps, hand_fps=a.hand_fps, size=a.size, transition=a.transition,
               blink_rate=a.blink_rate, exaggeration=a.exaggeration, lip_offset=a.lip_offset,
               emph_auto=not a.no_auto_emph, emph_min=a.emph_min, png=not a.no_png, preview=not a.no_preview, ae=a.ae,
               ae2=a.ae2, workers=a.workers, breath=0.0 if a.ae2 else 1.0, style=a.style,
               voices=getattr(a, 'voices', None), presence=getattr(a, 'presence', 'always'), lumo_spk=getattr(a, 'lumo_spk', None))
    script = open(a.script, encoding='utf-8').read() if a.script else None
    tl = open(a.timeline, encoding='utf-8').read() if a.timeline else None
    mk = json.load(open(a.markers, encoding='utf-8')) if a.markers else None
    ov = json.load(open(a.overrides, encoding='utf-8')) if a.overrides else None
    if a.ae2:                      # AE panel: console + log file + error file the panel can show
        import time
        os.makedirs(a.out, exist_ok=True)
        for f in ('error.txt', 'done.txt', 'status.txt', 'cancel.txt'):
            if os.path.exists(os.path.join(a.out, f)):
                os.remove(os.path.join(a.out, f))
        lf = open(os.path.join(a.out, 'log.txt'), 'w', encoding='utf-8')
        cancel_p = os.path.join(a.out, 'cancel.txt')
        opt['cancel_file'] = cancel_p
        st = {'msg': 'starting', 'p': 0.0, 'w': 0.0}
        status_lock = threading.Lock()
        stop_heartbeat = threading.Event()

        def status(force=False):    # the After Effects panel reads this (progress bar + text)
            with status_lock:
                now = time.time()
                if not force and now - st['w'] < 0.4:
                    return
                st['w'] = now
                try:
                    tmp = os.path.join(a.out, 'status.%d.tmp' % os.getpid())
                    with open(tmp, 'w', encoding='utf-8') as status_file:
                        status_file.write('%.3f|%.1f|%s' % (now, st['p'] * 100, st['msg']))
                    os.replace(tmp, os.path.join(a.out, 'status.txt'))
                except OSError:
                    pass

        def alive():                # heartbeat: the panel knows the tool is still running
            while not stop_heartbeat.wait(2):
                status(force=True)
        status(force=True)
        heartbeat = threading.Thread(target=alive, daemon=True)
        heartbeat.start()

        def check_cancel():
            if os.path.exists(cancel_p):
                raise RuntimeError('Stopped (you pressed Stop).')

        def log(m):
            message = str(m)
            lf.write(message + '\n'); lf.flush()
            _console_print(message)
            line = message.strip().splitlines()[-1] if message.strip() else ''
            if line:
                st['msg'] = line[:120]
            status(); check_cancel()

        def prog(p):
            _console_print(f'\r  {p * 100:5.1f} %', end='')
            st['p'] = max(0.0, min(1.0, p)); status(); check_cancel()
        try:
            P.run(a.audio, a.out, script=script, timeline_text=tl, markers=mk, opt=opt, overrides=ov, log=log, progress=prog)
            st['p'] = 1.0; st['msg'] = 'done'; status(force=True)
            open(os.path.join(a.out, 'done.txt'), 'w').write('ok')
        except BaseException as e:
            open(os.path.join(a.out, 'error.txt'), 'w', encoding='utf-8').write(str(e) + '\n\n' + traceback.format_exc())
            raise
        finally:
            stop_heartbeat.set()
            heartbeat.join()
            lf.close()
        return
    P.run(a.audio, a.out, script=script, timeline_text=tl, markers=mk, opt=opt, overrides=ov, log=_console_print)


def gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    root = tk.Tk()
    root.title('Trilomo Lumo - lip-sync')
    root.geometry('720x640')
    cfg_path = os.path.join(os.path.expanduser('~'), '.trilomo_lumo_lipsync.json')
    _old = os.path.join(os.path.expanduser('~'), '.mascot_lipsync.json')   # settings of the older tool are read once (copy, never moved)
    _src = cfg_path if os.path.exists(cfg_path) else (_old if os.path.exists(_old) else '')
    cfg = json.load(open(_src)) if _src else {}
    V = {}

    def row(r, label, key, kind='file', default=''):
        ttk.Label(frm, text=label).grid(row=r, column=0, sticky='w', pady=3)
        V[key] = tk.StringVar(value=cfg.get(key, default))
        ttk.Entry(frm, textvariable=V[key], width=62).grid(row=r, column=1, sticky='we')
        if kind:
            def pick():
                if kind == 'dir':
                    p = filedialog.askdirectory()
                else:
                    p = filedialog.askopenfilename()
                if p:
                    V[key].set(p)
            ttk.Button(frm, text='...', width=3, command=pick).grid(row=r, column=2)

    frm = ttk.Frame(root, padding=10); frm.pack(fill='both', expand=True)
    row(0, 'Audio (wav/mp3)', 'audio')
    row(1, 'Script text (.txt, optional)', 'script')
    row(2, 'Timeline (.txt, optional)', 'timeline')
    row(3, 'AE markers (.json, optional)', 'markers')
    row(4, 'Output folder', 'out', 'dir')

    sl = ttk.LabelFrame(frm, text='Settings', padding=8); sl.grid(row=5, column=0, columnspan=3, sticky='we', pady=8)
    S = {}

    def slider(r, c, label, key, lo, hi, default, res=0.01):
        ttk.Label(sl, text=label).grid(row=r, column=c * 2, sticky='w')
        S[key] = tk.DoubleVar(value=cfg.get(key, default))
        tk.Scale(sl, variable=S[key], from_=lo, to=hi, resolution=res, orient='horizontal', length=200).grid(row=r, column=c * 2 + 1)

    slider(0, 0, 'Transition (s)', 'transition', 0, 1, 0.25)
    slider(0, 1, 'Blink rate', 'blink_rate', 0, 3, 1.0)
    slider(1, 0, 'Mouth exaggeration', 'exaggeration', 0, 2, 1.0)
    slider(1, 1, 'Lip-sync offset (s)', 'lip_offset', -0.2, 0.2, 0.0)
    slider(2, 0, 'Long-vowel emphasis min (s)', 'emph_min', 0.15, 0.6, 0.28)
    slider(2, 1, 'Breathing', 'breath', 0, 2, 1.0)
    slider(3, 0, 'Tremble (scared)', 'tremble', 0, 2, 1.0)
    slider(3, 1, 'Emotion intensity', 'intensity', 0.3, 1, 1.0)
    ttk.Label(sl, text='Video fps').grid(row=4, column=0, sticky='w')
    S['fps'] = tk.StringVar(value=str(cfg.get('fps', 30)))
    ttk.Combobox(sl, textvariable=S['fps'], values=['24', '25', '30', '50', '60'], width=6).grid(row=4, column=1, sticky='w')
    ttk.Label(sl, text='Animation timing').grid(row=4, column=2, sticky='w')
    S['timing'] = tk.StringVar(value=cfg.get('timing', 'mixed 12/18'))
    ttk.Combobox(sl, textvariable=S['timing'], values=['6', '12', '18', 'mixed 12/18'], width=12).grid(row=4, column=3, sticky='w')
    ttk.Label(sl, text='Output size').grid(row=5, column=0, sticky='w')
    S['size'] = tk.StringVar(value=str(cfg.get('size', 1024)))
    ttk.Combobox(sl, textvariable=S['size'], values=['512', '720', '1024'], width=6).grid(row=5, column=1, sticky='w')
    S['png'] = tk.BooleanVar(value=cfg.get('png', True))
    ttk.Checkbutton(sl, text='PNG sequence (alpha)', variable=S['png']).grid(row=5, column=2, sticky='w')
    S['auto'] = tk.BooleanVar(value=cfg.get('auto', True))
    ttk.Checkbutton(sl, text='Auto long O / long I', variable=S['auto']).grid(row=5, column=3, sticky='w')

    bar = ttk.Progressbar(frm, length=600); bar.grid(row=6, column=0, columnspan=3, pady=6)
    logw = tk.Text(frm, height=12, width=86); logw.grid(row=7, column=0, columnspan=3)

    def log(m):
        root.after(0, lambda: (logw.insert('end', str(m) + '\n'), logw.see('end')))

    def go():
        c = {k: v.get() for k, v in V.items()}
        c.update({k: v.get() for k, v in S.items()})
        json.dump(c, open(cfg_path, 'w'))
        if not os.path.exists(c['audio']):
            messagebox.showerror('Trilomo Lumo', 'Choose an audio file'); return
        timing = c['timing']
        af, lf = (12, 18) if timing.startswith('mixed') else (int(timing), int(timing))
        opt = dict(fps=int(c['fps']), anim_fps=af, lip_fps=lf, hand_fps=max(18, lf), size=int(c['size']), png=c['png'], emph_auto=c['auto'],
                   **{k: float(c[k]) for k in ('transition', 'blink_rate', 'exaggeration', 'lip_offset', 'emph_min', 'breath', 'tremble', 'intensity')})
        out = c['out'] or os.path.splitext(c['audio'])[0] + '_mascot'

        def work():
            try:
                from mascot_lipsync import pipeline as P
                rd = lambda p: open(p, encoding='utf-8').read() if p and os.path.exists(p) else None
                mk = json.load(open(c['markers'], encoding='utf-8')) if c['markers'] and os.path.exists(c['markers']) else None
                P.run(c['audio'], out, script=rd(c['script']), timeline_text=rd(c['timeline']), markers=mk, opt=opt,
                      log=log, progress=lambda p: root.after(0, lambda: bar.configure(value=p * 100)))
                log('OK -> ' + out)
                os.startfile(out) if hasattr(os, 'startfile') else None
            except Exception as e:
                log('ERROR: ' + str(e)); log(traceback.format_exc())
        threading.Thread(target=work, daemon=True).start()

    ttk.Button(frm, text='Make lip-sync', command=go).grid(row=8, column=0, columnspan=3, pady=8)
    root.mainloop()


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--audio'); ap.add_argument('--script'); ap.add_argument('--timeline'); ap.add_argument('--markers')
    ap.add_argument('--out', default='mascot_out')
    ap.add_argument('--fps', type=float, default=30); ap.add_argument('--anim_fps', type=int, default=12)
    ap.add_argument('--lip_fps', type=int, default=18); ap.add_argument('--hand_fps', type=int, default=18); ap.add_argument('--size', type=int, default=1024)
    ap.add_argument('--transition', type=float, default=0.25); ap.add_argument('--blink_rate', type=float, default=1.0)
    ap.add_argument('--exaggeration', type=float, default=1.0); ap.add_argument('--lip_offset', type=float, default=0.0)
    ap.add_argument('--emph_min', type=float, default=0.28); ap.add_argument('--no_auto_emph', action='store_true')
    ap.add_argument('--ae2', action='store_true'); ap.add_argument('--overrides'); ap.add_argument('--workers', type=int, default=0)
    ap.add_argument('--ae', action='store_true'); ap.add_argument('--no_png', action='store_true'); ap.add_argument('--no_preview', action='store_true')
    ap.add_argument('--style', default='photo', choices=['classic', 'photo'], help='art style (1.6.3: Photo is the default)')
    ap.add_argument('--voices', help='1.9: folder with one sub-folder of voice chunks per speaker (lumo, narrator, ...)')
    ap.add_argument('--presence', default='always', choices=['always', 'auto'],
                    help='1.9: always = Lumo is on screen the whole time; auto = only around his own lines (+ show markers)')
    ap.add_argument('--lumo_spk', help="1.9: name of Lumo's speaker folder / script label (default: the one called *lumo*)")
    a = ap.parse_args()
    os.environ['MASCOT_STYLE'] = a.style
    if a.audio:
        run_cli(a)
    else:
        gui()
