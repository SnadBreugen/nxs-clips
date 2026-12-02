"""fixcard.py <in.mp4> <out.mp4>: tauscht auf der Abschlusskarte die alte Adresse gegen audiotool.com/a-plugins.
Die Karte wird in cut4.py mit Alpha a(t) ueberblendet, daher gilt: neu = alt + a(t) * (Karte_neu - Karte_alt)."""
import sys, subprocess, numpy as np
from PIL import Image, ImageDraw, ImageFont
import os
ROOT = os.path.dirname(os.path.abspath(__file__))
EB = os.path.join(ROOT, 'fonts', 'ESBuild-Bold.otf'); ER = os.path.join(ROOT, 'fonts', 'ESBuild-Regular.otf')
SM = os.path.join(ROOT, 'fonts', 'sometype-mono-latin-400-normal.woff')
BG, CY = (18, 17, 22), (40, 229, 255)
def card(url):
    w, h = 1080, 1920; im = Image.new('RGB', (w, h), BG); d = ImageDraw.Draw(im); s = 1
    x = 80; y = int(h * 0.36)
    d.text((x, y), 'NXS DEVICES', font=ImageFont.truetype(EB, 150), fill=(240, 240, 240))
    d.text((x + 4, y + 185), 'New on Audiotool', font=ImageFont.truetype(ER, 64), fill=(240, 240, 240))
    d.text((x + 4, y + 300), url, font=ImageFont.truetype(SM, 44), fill=CY)
    return np.asarray(im).astype(np.float32)
NEW = card('audiotool.com/a-plugins'); DIFF = NEW - card('audiotool.github.io/a-plugins')
NEWB = NEW.astype(np.uint8).tobytes()
src, dst = sys.argv[1], sys.argv[2]
n = int(subprocess.check_output(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', src]).decode().strip())
FPS = 30; T = n / FPS; CARD_T = 2.6
R = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-i', src, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
W = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '1080x1920', '-r', str(FPS), '-i', '-',
                      '-i', src, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '16', '-pix_fmt', 'yuv420p',
                      '-c:a', 'copy', '-movflags', '+faststart', dst], stdin=subprocess.PIPE)
for i in range(n):
    b = R.stdout.read(1080 * 1920 * 3)
    if not b: break
    t = i / FPS; a = min(1, max(0, (t - (T - CARD_T)) / 0.3))
    if a >= 1:
        b = NEWB          # volle Karte: exakt die neue Karte, keine Reste der alten Schrift
    elif a > 0:
        f = np.frombuffer(b, np.uint8).reshape(1920, 1080, 3).astype(np.float32) + a * DIFF
        b = np.clip(f + 0.5, 0, 255).astype(np.uint8).tobytes()
    W.stdin.write(b)
W.stdin.close(); W.wait(); R.wait()
print('ok', dst, n)
