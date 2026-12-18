"""thumb2.py <device> <name> <by> <out.jpg> [x=0.0] [shot.png]
Thumbnail 1080x1920 im neuen Stil (ab 16.12.): Device-UI vollflaechig, nur ein kleiner
Block unten links in der Akzentfarbe des Devices (ACCENT=r,g,b, Standard Rot 215,24,31):
Name schwarz, "by <Bauer>" weiss darunter, "NXS DEVICES" schwarz unten rechts im Block.
Macht einen scharfen Screenshot der Device-Seite (a-plugins lokal auf APLUGINS_PORT, Standard 8095)
und schneidet daraus einen 9:16-Ausschnitt ueber die volle Device-Hoehe.
x = Lage des Ausschnitts von 0 (ganz links) bis 1 (ganz rechts), "auto" (Standard): die farbigste Stelle,
"fit": ganzes Device in voller Breite auf Device-Hintergrund (auto nimmt das bei fast quadratischen Devices).
ACCENT nicht gesetzt: haeufigste kraeftige Farbe des Devices, sonst Rot.
shot.png (optional): vorhandenen Screenshot nehmen statt neu aufzunehmen."""
import asyncio, os, sys
from PIL import Image, ImageDraw, ImageFont

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts')
EB, SM = os.path.join(R, 'ESBuild-Bold.otf'), os.path.join(R, 'sometype-mono-latin-400-normal.woff')
BLK, CY, W, G = (18, 19, 22), (40, 229, 255), (255, 255, 255), (170, 170, 175)
PORT = os.environ.get('APLUGINS_PORT', '8095')


async def shoot(dev, path):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={'width': 1440, 'height': 1300}, device_scale_factor=4)
        await pg.goto(f'http://127.0.0.1:{PORT}/{dev}/')
        await pg.wait_for_timeout(6000)
        box = await pg.locator('.player-box').first.bounding_box()
        await pg.screenshot(path=path, clip=box)
        await b.close()


def colorful(im):
    import numpy as np
    hsv = np.asarray(im.convert('HSV')).astype(int)
    return (hsv[..., 1] > 55) & (hsv[..., 2] > 150), hsv


def auto_x(im, cw):
    import numpy as np
    sm = im.resize((im.width // 8, im.height // 8))
    m, _ = colorful(sm)
    g = np.asarray(sm.convert('L')).astype(int)
    edge = (abs(np.diff(g, axis=1, prepend=g[:, :1])) > 25) | (abs(np.diff(g, axis=0, prepend=g[:1])) > 25)
    col = m.sum(0) + 0.5 * edge.sum(0); w = max(1, cw // 8); n = len(col) - w
    if n <= 0:
        return 0
    sc = [col[i:i + w].sum() for i in range(n + 1)]
    return round(int(np.argmax(sc)) * 8)


def auto_accent(im):
    import numpy as np
    sm = im.resize((im.width // 8, im.height // 8))
    m, hsv = colorful(sm)
    if m.sum() < 50:
        return (215, 24, 31)
    h = hsv[..., 0][m] // 8
    wgt = (hsv[..., 1][m] * hsv[..., 2][m]).astype(float)
    top = np.bincount(h, weights=wgt, minlength=32).argmax()
    rgb = np.asarray(sm.convert('RGB'))[m][h == top]
    return tuple(int(v) for v in np.median(rgb, 0))


def uniform_bg(im):
    import numpy as np
    a = np.asarray(im.resize((64, 64))).astype(int)
    edge = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    return np.abs(edge - edge.mean(0)).max() < 20


def main(dev, name, by, out, x='auto', shot=None):
    if not shot:
        shot = out + '.shot.png'
        asyncio.run(shoot(dev, shot))
    im = Image.open(shot).convert('RGB')
    cw = round(im.height * 1080 / 1920)
    if x == 'auto' and cw < 0.7 * im.width and uniform_bg(im):
        x = 'fit'  # fast quadratisches Device mit glattem Hintergrund: ganz zeigen statt anschneiden
    if x == 'fit':
        # Device ganz in voller Breite (Rand auf den Inhalt gekuerzt), Hintergrund in Device-Farbe auffuellen,
        # oberhalb des Textfelds senkrecht mittig
        import numpy as np
        g = np.asarray(im.convert('L')).astype(int)
        m = abs(g - g[2, 2]) > 18
        ys, xs = np.where(m)
        x0, x1, y0, y1 = max(0, xs.min() - 40), min(im.width, xs.max() + 40), max(0, ys.min() - 40), min(im.height, ys.max() + 40)
        dev_im = im.crop((x0, y0, x1, y1))
        sc = min(1080 / dev_im.width, 1240 / dev_im.height)
        dev_im = dev_im.resize((round(dev_im.width * sc), round(dev_im.height * sc)), Image.LANCZOS)
        bg = Image.new('RGB', (1080, 1920), im.getpixel((2, 2)))
        bg.paste(dev_im, ((1080 - dev_im.width) // 2, max(40, (1300 - dev_im.height) // 2)))
    elif cw <= im.width:
        x0 = auto_x(im, cw) if x == 'auto' else round((im.width - cw) * float(x))
        crop = im.crop((x0, 0, x0 + cw, im.height))
    else:  # schmales Device: volle Breite, Hoehe passend
        ch = round(im.width * 1920 / 1080)
        y0 = max(0, (im.height - ch) // 2)
        crop = im.crop((0, y0, im.width, y0 + ch))
    if x != 'fit':
        bg = crop.resize((1080, 1920), Image.LANCZOS)
    d = ImageDraw.Draw(bg)
    pad, x = 44, 60
    fs = 150
    while d.textlength(name, font=ImageFont.truetype(EB, fs)) > 1080 - 2 * x - 2 * pad + 40:
        fs -= 5
    fT, fL, fB = ImageFont.truetype(EB, fs), ImageFont.truetype(SM, 28), ImageFont.truetype(SM, 44)
    tw = d.textlength(name, font=fT)
    lw = d.textlength('NXS DEVICES', font=fL)
    bw = max(tw, d.textlength('by ' + by, font=fB) + lw + 40) + 2 * pad
    # Block in der Akzentfarbe des Devices (ACCENT=r,g,b), Name schwarz, "by" weiss direkt darunter,
    # "NXS DEVICES" schwarz unten rechts in der Ecke des Blocks
    acc = tuple(int(v) for v in os.environ['ACCENT'].split(',')) if os.environ.get('ACCENT') else auto_accent(im)
    lum = 0.299 * acc[0] + 0.587 * acc[1] + 0.114 * acc[2]
    # kraeftige Farbe (Rot): Name schwarz, "by" weiss. Helle Farbe: beides schwarz. Dunkle Farbe: beides weiss
    ink = (0, 0, 0) if lum > 55 else W
    by_ink = W if lum <= 170 else (0, 0, 0)
    y_top = 1320
    y_name = y_top + pad
    y_by = y_name + round(fs * 0.74)
    y_bot = y_by + 44 + pad
    d.rectangle((x - pad, y_top, x - pad + bw, y_bot), fill=acc)
    d.text((x, y_name - round(fs * 0.12)), name, font=fT, fill=ink)
    d.text((x, y_by), 'by ' + by, font=fB, fill=by_ink)
    bb = d.textbbox((0, 0), 'NXS DEVICES', font=fL)
    d.text((x - pad + bw - 14 - bb[2], y_bot - 10 - bb[3]), 'NXS DEVICES', font=fL, fill=ink)
    bg.save(out, quality=92)
    print(out, f'Block y {y_top}-{y_bot}', 'Farbe', acc)


if __name__ == '__main__':
    main(*sys.argv[1:])
