"""make_previews.py: kurze Vorhoer-Dateien fuer die Sound-Einstellungen der Seite (out/previews/*.m4a).

Stems: die Valley-Pilgrim-Stems trocken. MIDI: die MIDI-Files bzw. Drum-Pattern mit einem einfachen Klavier- und Drumklang.
"""
import os, subprocess, numpy as np, mido

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'out', 'previews')
SR = 44100
BPM = 120
BEAT = 60 / BPM
import sounds

APL = os.path.abspath(os.environ.get('APLUGINS', os.path.join(ROOT, '..', 'a-plugins')))


def notes_of(kind):
    return [n for n in sounds.load(kind)[0] if n[0] < 16]


def piano(n, d, v):
    f = 440 * 2 ** ((n - 69) / 12)
    L = int((d * BEAT + 0.6) * SR); t = np.arange(L) / SR
    env = np.exp(-t * (2.5 + f / 400)) * np.minimum(1, t / 0.004)
    rel = np.clip(1 - (t - d * BEAT) / 0.25, 0, 1)
    x = sum(a * np.sin(2 * np.pi * f * k * t) * np.exp(-t * k * 0.8) for k, a in ((1, 1), (2, .45), (3, .22), (4, .1)))
    return x * env * rel * (v / 127)


def drum(n, v):
    L = int(0.5 * SR); t = np.arange(L) / SR; rng = np.random.default_rng(n)
    if n == 36: x = np.sin(2 * np.pi * (45 + 120 * np.exp(-t * 30)) * t) * np.exp(-t * 9)
    elif n in (38, 39): x = rng.uniform(-1, 1, L) * np.exp(-t * 18) * .7 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25) * .5
    elif n == 37: x = np.sin(2 * np.pi * 420 * t) * np.exp(-t * 60) * .6
    elif n in (45, 48): x = np.sin(2 * np.pi * (110 if n == 45 else 150) * (1 + .3 * np.exp(-t * 20)) * t) * np.exp(-t * 10) * .8
    elif n == 46: x = np.diff(rng.uniform(-1, 1, L + 1)) * np.exp(-t * 9) * .35
    elif n == 49: x = np.diff(rng.uniform(-1, 1, L + 1)) * np.exp(-t * 4) * .4
    else: x = np.diff(rng.uniform(-1, 1, L + 1)) * np.exp(-t * 60) * .4
    return x * (v / 127)


def render(kind):
    ns = notes_of(kind)
    y = np.zeros(int(16 * BEAT * SR + SR))
    for s, d, n, v in ns:
        x = drum(n, v) if sounds.is_drum(kind) else piano(n, d, v)
        i = int(s * BEAT * SR); y[i:i + len(x)] += x[:len(y) - i]
    y = y / (np.abs(y).max() + 1e-9) * 0.8
    return y


def enc(src_args, dst):
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error'] + src_args + ['-c:a', 'aac', '-b:a', '128k', dst], check=True)


def main(only=None):
    os.makedirs(OUT, exist_ok=True)
    for k in sounds.all_kinds():
        if only and k not in only: continue
        y = (render(k) * 32767).astype(np.int16)
        raw = os.path.join(OUT, k + '.raw'); y.tofile(raw)
        enc(['-f', 's16le', '-ar', str(SR), '-ac', '1', '-i', raw], os.path.join(OUT, 'midi_' + k + '.m4a')); os.remove(raw)
    for k, _ in sounds.LOOPS:   # Vorhoeren (m4a, Seite) und Live-Vorschau (flac)
        if only and 'loop_' + k not in only: continue
        src = os.path.join(ROOT, 'loops', k + '.wav') if k.startswith('vp') else os.path.join(APL, 'site', 'media', 'loops', k + '.m4a')
        L = sounds.loop_len(k)
        enc(['-i', src, '-af', f'afade=t=out:st={L - 0.3:.3f}:d=0.3'], os.path.join(OUT, f'loop_{k}.m4a'))
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', src, '-c:a', 'flac', os.path.join(OUT, f'loop_{k}.flac')], check=True)
    print(sorted(os.listdir(OUT)))


if __name__ == '__main__':
    import sys
    main(set(sys.argv[1:]) or None)
