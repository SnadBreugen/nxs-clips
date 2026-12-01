import json, numpy as np, subprocess, sys
# level.py <take>  -> schreibt <take>/master.wav, Segmente (Presets) auf gleiche Lautheit gebracht
TAKE = sys.argv[1]
m = json.load(open(f'{TAKE}/meta.json'))
sr = m['sr']
a = np.fromfile(f'{TAKE}/audio.f32', np.float32).reshape(-1, 2).astype(np.float64)
T = float(sys.argv[2]) if len(sys.argv) > 2 else len(a) / sr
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
    xf = int(0.04 * sr)
    for i in range(len(b) - 1):
        i0, i1 = int(b[i] * sr), int(b[i + 1] * sr) if i < len(b) - 2 else len(a)
        g[i0:i1] = 10 ** (gains[i] / 20)
    g = np.convolve(g, np.ones(xf) / xf, 'same')
    a *= g[:, None]
    print('segment dB', [round(x, 1) for x in lv], 'gains', [round(x, 1) for x in gains])
a.astype(np.float32).tofile(f'{TAKE}/leveled.f32')
src = ['-f', 'f32le', '-ar', str(sr), '-ac', '2', '-i', f'{TAKE}/leveled.f32']
r = subprocess.run(['ffmpeg', '-hide_banner'] + src + ['-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True).stderr
I = float([l for l in r.split('Summary:')[1].splitlines() if ' I:' in l][0].split()[1])
subprocess.run(['ffmpeg', '-loglevel', 'error', '-y'] + src + ['-af', f'highpass=f=25,volume={-13.6 - I}dB,aresample=192000,alimiter=limit=0.84:level=disabled:attack=5:release=80,aresample=48000,afade=t=out:st={T-0.8}:d=0.8',
                '-c:a', 'pcm_s24le', f'{TAKE}/master.wav'], check=True)
