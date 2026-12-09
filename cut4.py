import subprocess, sys, json, glob, os
ROOT = os.path.dirname(os.path.abspath(__file__))
from PIL import Image, ImageDraw, ImageFont

# cut4.py <device> <take> <out>
DEV, TAKE, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
C = json.load(open(os.path.join(ROOT,'devices.json')))[DEV]
import authors
INFO = json.load(open(os.path.join(ROOT,'info.json')))[DEV]   # name, type, by
FPS = 30
BG = (18, 17, 22)
CY = (40, 229, 255)
EB = os.path.join(ROOT,'fonts','ESBuild-Bold.otf')
SM = os.path.join(ROOT,'fonts','sometype-mono-latin-400-normal.woff')
frames = sorted(glob.glob(f'{TAKE}/f*.png'))
m = json.load(open(f'{TAKE}/meta.json'))
T = len(frames) / FPS

subprocess.run(['python3', os.path.join(ROOT,'level.py'), TAKE, str(T), DEV], check=True)

# Einblendungen: Presetnamen bzw. Reglerfahrt, am Ende "Free in Audiotool"
segs = []
ch = [0.15] + m['changes'] + [m['dur']]
names = m.get('names') or []
for i in range(len(ch) - 1):
    nm = names[i] if i < len(names) else None
    if nm: segs.append((ch[i], ch[i + 1], nm))
if m.get('sweep') and INFO.get('knob'):
    segs.append((m['sweep']['t0'], m['sweep']['t1'] + 0.6, INFO['knob']))
segs.append((m['dur'], T + 1, 'Free in Audiotool'))

f_hb = ImageFont.truetype(EB, 44)


def chip(img, x, y, t, right=False, size=44):
    for a, b, txt in segs:
        if a <= t < b:
            al = min(1, (t - a) / 0.2, (b - t) / 0.2)
            lay = Image.new('RGBA', img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
            f = ImageFont.truetype(EB, size); w = d.textlength(txt, font=f)
            xx = x - w - 44 if right else x
            d.rectangle((xx, y, xx + w + 44, y + size + 30), fill=CY + (int(255 * al),))
            d.text((xx + 22, y + 13), txt, font=f, fill=(14, 14, 16, int(255 * al)))
            img.paste(lay, (0, 0), lay)
            return


def label(img, x, y, hs=58, ss=30):
    d = ImageDraw.Draw(img)
    d.text((x, y), INFO['name'], font=ImageFont.truetype(EB, hs), fill=(240, 240, 240))
    d.text((x + 2, y + hs + 14), f"by {authors.display(INFO['by'])}", font=ImageFont.truetype(SM, ss), fill=(150, 150, 150))


def enc(path, w, h):
    return subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}', '-r', str(FPS),
                             '-i', '-', '-i', f'{TAKE}/master.wav', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '16',
                             '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '320k', '-shortest', '-movflags', '+faststart', path],
                            stdin=subprocess.PIPE)


# Zoom fuer Hochkant: um die Aktionsstelle (Presetpfeil oder Regler)
fw, fh = Image.open(frames[0]).size
st = C['stage']
ax, ay = C.get('next') or C.get('knob') or (C.get('pads') or [[st[0] + st[2] / 2, st[1] + st[3] / 2]])[0]
ax, ay = (ax - st[0]) * 2, (ay - st[1]) * 2
narrow = fw / fh < 1.15
zw = int(fw * 0.6); zh = int(zw * 0.62)
zx = int(min(max(ax - zw / 2, 0), fw - zw)); zy = int(min(max(ay - zh * 0.35, 0), fh - zh))
ZOOM = (zx, zy, zx + zw, zy + zh)

ER = os.path.join(ROOT,'fonts','ESBuild-Regular.otf')
def card(w, h):
    im = Image.new('RGB', (w, h), BG); d = ImageDraw.Draw(im)
    s = w / 1080 if w < h else h / 1080
    x = int(80 * s) if w < h else 160
    y = int(h * 0.36)
    d.text((x, y), 'NXS DEVICES', font=ImageFont.truetype(EB, int(150 * s)), fill=(240, 240, 240))
    d.text((x + 4, y + int(185 * s)), 'New on Audiotool', font=ImageFont.truetype(ER, int(64 * s)), fill=(240, 240, 240))
    d.text((x + 4, y + int(300 * s)), 'audiotool.com/a-plugins', font=ImageFont.truetype(SM, int(44 * s)), fill=CY)
    return im
CARD_V, CARD_Q = card(1080, 1920), card(1920, 1080)
CARD_T = 2.6

V = enc(f'{OUT}_hochkant.mp4', 1080, 1920)
Q = None
hdr = f"NXS PLUGIN  ·  {INFO['type'].upper()}"
for i, fp in enumerate(frames):
    t = i / FPS
    fr = Image.open(fp).convert('RGB')
    v = Image.new('RGB', (1080, 1920), BG)
    # Anfang: ganzes Device gross, dann Zoom-Layout (Ueberblendung)
    full0 = fr.resize((1080, int(fr.height * 1080 / fr.width)), Image.LANCZOS)
    if full0.height > 1400:
        full0 = fr.resize((int(fr.width * 1400 / fr.height), 1400), Image.LANCZOS)
    v0 = Image.new('RGB', (1080, 1920), BG)
    top0 = (1920 - full0.height - 190) // 2
    v0.paste(full0, ((1080 - full0.width) // 2, top0))
    label(v0, 60, top0 + full0.height + 60)
    if narrow:
        full = fr.resize((1000, int(fr.height * 1000 / fr.width)), Image.LANCZOS)
        if full.height > 1400:
            full = fr.resize((int(fr.width * 1400 / fr.height), 1400), Image.LANCZOS)
        top = (1920 - full.height - 190) // 2
        v.paste(full, ((1080 - full.width) // 2, top))
        yb = top + full.height
    else:
        z = fr.crop(ZOOM).resize((1080, int(zh * 1080 / zw)), Image.LANCZOS)
        full = fr.resize((1080, int(fr.height * 1080 / fr.width)), Image.LANCZOS)
        top = max(60, (1920 - z.height - 40 - full.height - 190) // 2)
        v.paste(z, (0, top))
        v.paste(full, (0, top + z.height + 40))
        yb = top + z.height + 40 + full.height
    yb = min(yb, 1920 - 200)
    label(v, 60, yb + 60)
    ws = (m['changes'][0] if m.get('changes') else 3.0) - 0.3
    k = min(1, max(0, (t - ws) / 0.4))
    v = v0 if k == 0 else (v if k >= 1 else Image.blend(v0, v, k))
    a = min(1, max(0, (t - (T - CARD_T)) / 0.3))
    if a > 0: v = Image.blend(v, CARD_V, a)
    V.stdin.write(v.tobytes())

    if i == int(len(frames) * 0.6) or i == len(frames) - 5:
        v.save(f'{OUT}_v_prev{i}.png')
for p in (V,):
    p.stdin.close(); p.wait()
print('ok', DEV, segs)
