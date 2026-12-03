import json, os, sys, numpy as np, subprocess
from master import master
# level.py <take> [T] [device]  -> schreibt <take>/master.wav
# 1) Segmente (Presets) auf gleiche Lautheit, 2) Hall/Delay und Mastering (master.py), 3) Ausblenden
ROOT = os.path.dirname(os.path.abspath(__file__))
TAKE = sys.argv[1]
m = json.load(open(f'{TAKE}/meta.json'))
sr = m['sr']
a = np.fromfile(f'{TAKE}/audio.f32', np.float32).reshape(-1, 2).astype(np.float64)
T = float(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else len(a) / sr
DEV = sys.argv[3] if len(sys.argv) > 3 else None
a = a[:int(T * sr)]
b = [0.0] + list(m.get('changes', [])) + [m['dur']]
if len(b) > 2:
    lv = []
    for i in range(len(b) - 1):
        s = a[int(b[i] * sr):int(b[i + 1] * sr)]
        lv.append(20 * np.log10(np.sqrt((s ** 2).mean()) + 1e-9))
    ref = np.median(lv)
    gains = [min(9, max(-6, ref - l)) for l in lv]
    g = np.ones(len(a))
    # Pegelsprung genau in der Audio-Blende von rec4 (30 ms, endet 4 ms vor dem Taktwechsel), damit der neue Downbeat schon den neuen Pegel hat
    xf = int(0.03 * sr)
    sh = lambda t: max(0, int((t - 0.004 - 0.015) * sr)) if t > 0 else 0
    for i in range(len(b) - 1):
        i0, i1 = sh(b[i]), sh(b[i + 1]) if i < len(b) - 2 else len(a)
        g[i0:i1] = 10 ** (gains[i] / 20)
    g = np.convolve(g, np.ones(xf) / xf, 'same')
    a *= g[:, None]
    print('segment dB', [round(x, 1) for x in lv], 'gains', [round(x, 1) for x in gains])

# Raum je nach Device: Instrumente voll, Effekte halb, Drums ohne; Hall-/Delay-Devices ohne den eigenen Effekt
bpm, rev, dly = 144, 0.30, 0.22
if DEV:
    C = json.load(open(os.path.join(ROOT, 'devices.json'))).get(DEV, {})
    typ = json.load(open(os.path.join(ROOT, 'info.json'))).get(DEV, {}).get('type', '').lower()
    if 'loop' in C:
        bpm, rev, dly = (126 if str(C['loop']).startswith(('vp', 'own')) else 119.15), 0.15, 0.11
    if C.get('midi') in ('drums', 'kick') or any(w in typ for w in ('drum', 'beat', 'kick', 'rhythm box', 'percussion')):
        rev = dly = 0
    if 'reverb' in typ: rev = 0
    if C.get('space') is False: rev = dly = 0          # in der Review-Seite abgeschaltet
    if C.get('space') is True and rev == 0 and dly == 0: rev, dly = 0.15, 0.11
    if 'delay' in typ or 'echo' in typ: dly = 0
y, L = master(a, sr, bpm, rev, dly)
fo = int(0.8 * sr); y[-fo:] *= np.linspace(1, 0, fo)[:, None]
print('master LUFS', round(L, 1), 'Raum', rev, dly)
y.astype(np.float32).tofile(f'{TAKE}/mastered.f32')
subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'f32le', '-ar', str(sr), '-ac', '2', '-i', f'{TAKE}/mastered.f32',
                '-c:a', 'pcm_s24le', f'{TAKE}/master.wav'], check=True)
