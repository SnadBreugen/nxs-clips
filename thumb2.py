"""thumb2.py <device> <name> <by> <out.jpg> [x=0.0] [shot.png]
Thumbnail 1080x1920 im neuen Stil (ab 16.12.): Device-UI vollflaechig, nur ein kleiner
Block unten links in der Akzentfarbe des Devices (ACCENT=r,g,b, Standard Rot 215,24,31):
Name schwarz, "by <Bauer>" weiss darunter, "NXS DEVICES" schwarz unten rechts im Block.
Macht einen scharfen Screenshot der Device-Seite (a-plugins lokal auf APLUGINS_PORT, Standard 8095)
und schneidet daraus einen 9:16-Ausschnitt ueber die volle Device-Hoehe.
x = Lage des Ausschnitts von 0 (ganz links) bis 1 (ganz rechts).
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


def main(dev, name, by, out, x='0', shot=None):
    if not shot:
        shot = out + '.shot.png'
        asyncio.run(shoot(dev, shot))
    im = Image.open(shot).convert('RGB')
    cw = round(im.height * 1080 / 1920)
    if cw <= im.width:
        x0 = round((im.width - cw) * float(x))
        crop = im.crop((x0, 0, x0 + cw, im.height))
    else:  # schmales Device: volle Breite, Hoehe passend
        ch = round(im.width * 1920 / 1080)
        y0 = max(0, (im.height - ch) // 2)
        crop = im.crop((0, y0, im.width, y0 + ch))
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
    acc = tuple(int(v) for v in os.environ.get('ACCENT', '215,24,31').split(','))
    y_top = 1320
    y_name = y_top + pad
    y_by = y_name + round(fs * 0.74)
    y_bot = y_by + 44 + pad
    d.rectangle((x - pad, y_top, x - pad + bw, y_bot), fill=acc)
    d.text((x, y_name - round(fs * 0.12)), name, font=fT, fill=(0, 0, 0))
    d.text((x, y_by), 'by ' + by, font=fB, fill=W)
    bb = d.textbbox((0, 0), 'NXS DEVICES', font=fL)
    d.text((x - pad + bw - 14 - bb[2], y_bot - 10 - bb[3]), 'NXS DEVICES', font=fL, fill=(0, 0, 0))
    bg.save(out, quality=92)
    print(out, f'Block y {y_top}-{y_bot}')


if __name__ == '__main__':
    main(*sys.argv[1:])
