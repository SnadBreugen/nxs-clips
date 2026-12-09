"""thumb.py <video.mp4> <name> <type> <by> <out.jpg> [t=1]: Thumbnail 1080x1920 im Clip-Stil.
Nimmt das Bild bei Sekunde t (ganzes Device), schneidet das Device aus und setzt
oben "NXS DEVICES / New on Audiotool", darunter Name, Typ und Bauer."""
import subprocess, sys, tempfile, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts')
EB, ER, SM = (os.path.join(R, f) for f in ('ESBuild-Bold.otf', 'ESBuild-Regular.otf', 'sometype-mono-latin-400-normal.woff'))
BG, CY, W, G = (18, 17, 22), (40, 229, 255), (240, 240, 240), (150, 150, 150)

def main(src, name, typ, by, out, t='1'):
    tmp = tempfile.mktemp(suffix='.png')
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-ss', t, '-i', src, '-frames:v', '1', tmp], check=True)
    fr = Image.open(tmp).convert('RGB'); a = np.asarray(fr.convert('L')).astype(int)
    diff = abs(a - a[0, 0]) > 12
    rows = np.where(diff.sum(1) > 50)[0]
    # Bloecke mit Luecken > 30 px; die letzten zwei sind Name und "by ...", alles davor ist das Device
    # (dunkle Devices haben innen Luecken, darum nicht beim ersten Block aufhoeren)
    g = []; s0 = p = rows[0]
    for y in rows[1:]:
        if y - p > 30: g.append((s0, p)); s0 = y
        p = y
    g.append((s0, p))
    top, bot = g[0][0], (g[-3][1] if len(g) >= 3 else g[0][1])
    cols = np.where(diff[top:bot + 1].sum(0) > 20)[0]
    dev = fr.crop((cols[0], top, cols[-1] + 1, bot + 1))
    im = Image.new('RGB', (1080, 1920), BG); d = ImageDraw.Draw(im)
    x = 60
    fs = 170
    while d.textlength(name, font=ImageFont.truetype(EB, fs)) > 1080 - 2 * x: fs -= 5
    text_h = fs + 30 + 60 + 25 + 48
    # Platz fuer das Device: zwischen Kopf (bis 480) und Textblock, unten 220 frei
    avail_h = 1920 - 220 - text_h - 70 - 540
    sc = min(1080 / dev.width, avail_h / dev.height)
    dev = dev.resize((round(dev.width * sc), round(dev.height * sc)), Image.LANCZOS)
    y0 = 540
    d.text((x, 330), 'NXS DEVICES', font=ImageFont.truetype(EB, 64), fill=CY)
    d.text((x + 2, 410), 'New on Audiotool', font=ImageFont.truetype(ER, 44), fill=W)
    im.paste(dev, ((1080 - dev.width) // 2, y0))
    y = y0 + dev.height + 70
    d.text((x, y), name, font=ImageFont.truetype(EB, fs), fill=W)
    y += fs + 30
    d.text((x + 4, y), typ, font=ImageFont.truetype(ER, 60), fill=W)
    d.text((x + 6, y + 85), 'by ' + by, font=ImageFont.truetype(SM, 48), fill=G)
    im.save(out, quality=92); os.remove(tmp)

if __name__ == '__main__':
    main(*sys.argv[1:])
