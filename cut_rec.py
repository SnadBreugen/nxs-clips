"""cut_rec.py: NXS-Clip aus einer Bildschirmaufnahme von Snad (Device im Audiotool-Studio), im Stil von cut4.py.

python3 cut_rec.py <aufnahme.mp4> <device-id> <t0> <t1> <out.mp4> [--box x0,y0,x1,y1] [--zoom x0,y0,x1,y1] [--more a-b,c-d] [--nozoom] [--fadein s] [--new]
Ohne --new: Plugin ist schon laenger auf der Plugin-Seite, Karte sagt 'Free on Audiotool' statt 'New on Audiotool'.

t0..t1: ein durchgehendes Stueck der Aufnahme. --more haengt weitere Stuecke mit hartem Schnitt an
(Ton mit kurzer Ueberblendung). Nur Stellen nehmen, an denen sich im Device etwas bewegt. Danach haengt die
Karte "NXS DEVICES" (2,6 s, Ton laeuft darunter weiter und blendet aus).
box: Device in der Aufnahme (1920x1080). zoom: Ausschnitt fuer die Nahaufnahme oben.
Ablauf im Bild: ganzes Device gross (3 s), dann Nahaufnahme oben plus ganzes Device darunter, Name und "by".
Ton: wie die Pipeline, Stuecke auf gleiche Lautheit (level.py) und master.py, ohne zusaetzlichen Hall/Delay.
"""
import json, os, subprocess, sys, re
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
FPS, BG, CY = 30, (18, 17, 22), (40, 229, 255)
EB, ER = os.path.join(ROOT, 'fonts', 'ESBuild-Bold.otf'), os.path.join(ROOT, 'fonts', 'ESBuild-Regular.otf')
SM = os.path.join(ROOT, 'fonts', 'sometype-mono-latin-400-normal.woff')
CARD_T, INTRO = 2.6, 3.0


def arg(name, default):
    if name in sys.argv:
        return [int(v) for v in sys.argv[sys.argv.index(name) + 1].split(',')]
    return default


src, dev, t0, t1, out = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
BOX = arg('--box', [318, 172, 1447, 918])
ZOOM = arg('--zoom', None)
FADEIN = float(sys.argv[sys.argv.index('--fadein') + 1]) if '--fadein' in sys.argv else 0  # Sekunden, sanfter Einstieg
NEW = '--new' in sys.argv  # nur fuer Plugins, die gerade neu rausgekommen sind
CARD_SUB = 'New on Audiotool' if NEW else 'Free on Audiotool'
NOZOOM = '--nozoom' in sys.argv  # kleine, fast quadratische Devices: die ganze Zeit nur das ganze Device gross
INFO = json.load(open(os.path.join(ROOT, 'info.json')))[dev]
sys.path.insert(0, ROOT)
import authors
BY = authors.display(INFO['by'])
SEGS = [(t0, t1)]
if '--more' in sys.argv:
    SEGS += [tuple(float(v) for v in p.split('-')) for p in sys.argv[sys.argv.index('--more') + 1].split(',')]
SEGS[-1] = (SEGS[-1][0], SEGS[-1][1] + CARD_T)  # Karte laeuft ueber das Ende des letzten Stuecks
body = sum(b - a for a, b in SEGS) - CARD_T
dur = body + CARD_T
tmp = out + '.tmp'
os.makedirs(tmp, exist_ok=True)

# Ton
raw = os.path.join(tmp, 'raw.wav'); wav = os.path.join(tmp, 'master.wav')
XF = 0.12
parts = []
for j, (a, b) in enumerate(SEGS):
    p = os.path.join(tmp, f'seg{j}.wav'); parts.append(p)
    extra = XF if j < len(SEGS) - 1 else 0  # Ueberblendung frisst XF, darum etwas laenger
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-ss', str(a), '-t', str(b - a + extra), '-i', src, '-vn', '-ac', '2', '-ar', '48000', p], check=True)
if len(parts) == 1:
    os.replace(parts[0], raw)
else:
    cmd = ['ffmpeg', '-loglevel', 'error', '-y'] + sum([['-i', p] for p in parts], [])
    fc, last = '', '[0:a]'
    for j in range(1, len(parts)):
        o = f'[x{j}]'; fc += f'{last}[{j}:a]acrossfade=d={XF}:c1=tri:c2=tri{o};'; last = o
    subprocess.run(cmd + ['-filter_complex', fc.rstrip(';'), '-map', last, raw], check=True)
# Mastering wie in der Pipeline (level.py + master.py): Stuecke auf gleiche Lautheit, dann master()
# ohne zusaetzlichen Hall/Delay (die Aufnahme hat schon Snads eigenen Raum), Ceiling -4 dB fuer AAC, Ausblenden.
import numpy as np
from master import master
sr = 48000
def readwav(p):
    return np.frombuffer(subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', p, '-f', 'f32le', '-ac', '2', '-ar', str(sr), '-'],
                                        capture_output=True, check=True).stdout, np.float32).reshape(-1, 2).astype(np.float64)
lv = []
for j, (a, b) in enumerate(SEGS):
    x = readwav(parts[j] if len(parts) > 1 else raw)[:int((min(b, a + (b - a) - (CARD_T if j == len(SEGS) - 1 else 0)) - a) * sr)]
    lv.append(20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9))
ref = float(np.median(lv))
gains = [min(9, max(-6, ref - l)) for l in lv]
y = readwav(raw)
if len(SEGS) > 1:
    g = np.ones(len(y)); pos = 0.0
    for j, (a, b) in enumerate(SEGS):
        i0 = int(max(0, pos - XF / 2) * sr) if j else 0
        g[i0:] = 10 ** (gains[j] / 20)
        pos += b - a
    k = int(XF * sr); g = np.convolve(np.pad(g, (k, k), 'edge'), np.ones(k) / k, 'same')[k:-k]
    y = y * g[:, None]
y, L = master(y, sr, 120, 0, 0)
fo = int(0.8 * sr); y[-fo:] *= np.linspace(1, 0, fo)[:, None]
if FADEIN:
    fi = int(FADEIN * sr); y[:fi] *= np.linspace(0, 1, fi)[:, None]
y.astype(np.float32).tofile(os.path.join(tmp, 'm.f32'))
subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'f32le', '-ar', str(sr), '-ac', '2', '-i', os.path.join(tmp, 'm.f32'), '-c:a', 'pcm_s24le', wav], check=True)
r = subprocess.run(['ffmpeg', '-hide_banner', '-i', wav, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
print('Ton: Stuecke dB', [round(v, 1) for v in lv], 'Ausgleich', [round(v, 1) for v in gains], 'nachher',
      re.findall(r'I:\s+(-?[\d.]+) LUFS', r)[-1], 'LUFS, Peak', re.findall(r'Peak:\s+(-?[\d.]+) dBFS', r)[-1])


def label(img, x, y, hs=58, ss=30):
    d = ImageDraw.Draw(img)
    d.text((x, y), INFO['name'], font=ImageFont.truetype(EB, hs), fill=(240, 240, 240))
    d.text((x + 2, y + hs + 14), f'by {BY}', font=ImageFont.truetype(SM, ss), fill=(150, 150, 150))


def card(w, h):
    im = Image.new('RGB', (w, h), BG); d = ImageDraw.Draw(im)
    s = w / 1080; x = int(80 * s); y = int(h * 0.36)
    d.text((x, y), 'NXS DEVICES', font=ImageFont.truetype(EB, int(150 * s)), fill=(240, 240, 240))
    d.text((x + 4, y + int(185 * s)), CARD_SUB, font=ImageFont.truetype(ER, int(64 * s)), fill=(240, 240, 240))
    d.text((x + 4, y + int(300 * s)), 'audiotool.com/a-plugins', font=ImageFont.truetype(SM, int(44 * s)), fill=CY)
    return im


CARD_V = card(1080, 1920)
bw, bh = BOX[2] - BOX[0], BOX[3] - BOX[1]
if not ZOOM:
    zw = int(bw * 0.6); zh = int(zw * 0.62)
    ZOOM = [BOX[0] + (bw - zw) // 2, BOX[1] + (bh - zh) // 2, BOX[0] + (bw + zw) // 2, BOX[1] + (bh + zh) // 2]

def frames():
    for a, b in SEGS:
        p = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-ss', str(a), '-t', str(b - a), '-i', src, '-vf', f'fps={FPS}',
                              '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
        for _ in range(int(round((b - a) * FPS))):
            yield p.stdout.read(1920 * 1080 * 3)
        p.kill()
    while True:
        yield b''


FR = frames()
wr = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '1080x1920', '-r', str(FPS),
                       '-i', '-', '-i', wav, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17', '-pix_fmt', 'yuv420p',
                       '-c:a', 'aac', '-b:a', '256k', '-shortest', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
n = int(round(dur * FPS)); last = None
for i in range(n):
    buf = next(FR)
    if len(buf) == 1920 * 1080 * 3:
        last = Image.frombuffer('RGB', (1920, 1080), buf)
    fr = last
    t = i / FPS
    dv = fr.crop(BOX)
    # Intro: ganzes Device gross
    full0 = dv.resize((1080, int(bh * 1080 / bw)), Image.LANCZOS)
    v0 = Image.new('RGB', (1080, 1920), BG)
    top0 = (1920 - full0.height - 190) // 2
    v0.paste(full0, (0, top0)); label(v0, 60, top0 + full0.height + 60)
    # Danach: Nahaufnahme oben, ganzes Device darunter
    zw, zh = ZOOM[2] - ZOOM[0], ZOOM[3] - ZOOM[1]
    z = fr.crop(ZOOM).resize((1080, int(zh * 1080 / zw)), Image.LANCZOS)
    v = Image.new('RGB', (1080, 1920), BG)
    top = max(60, (1920 - z.height - 40 - full0.height - 190) // 2)
    v.paste(z, (0, top)); v.paste(full0, (0, top + z.height + 40))
    label(v, 60, min(top + z.height + 40 + full0.height, 1720) + 60)
    k = 0 if NOZOOM else min(1, max(0, (t - INTRO) / 0.4))
    img = v0 if k == 0 else (v if k >= 1 else Image.blend(v0, v, k))
    a = min(1, max(0, (t - body) / 0.3))
    if a > 0:
        img = Image.blend(img, CARD_V, a)
    wr.stdin.write(img.tobytes())
    if i in (int(INTRO * FPS) - 10, int(INTRO * FPS) + 60, int(body * 0.6 * FPS), n - 5):
        img.save(os.path.join(tmp, f'prev_{i:04d}.png'))
wr.stdin.close(); wr.wait()
print('ok', out, round(dur, 2), 's')
