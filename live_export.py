"""live_export.py <device> [<device> ...]

Dateien fuer die Live-Vorschau der Seite nach out/live/ schreiben (danach in den Drive-Ordner "Live" laden):
  play__player.js, play__player.css, play__fmx-processor.js          Player aus a-plugins (einmal)
  live__notes.json                                                   MIDI-Noten und Tempo (wie rec4)
  live__<id>.json                                                    Player-Attribute, Presetnamen, Preset-Zustaende und Device-Dateien
Preset-Zustaende kommen aus T/<id>/snaps.json (schreibt rec4 beim Rendern).
"""
import base64, glob, html, json, os, re, shutil, sys
import mido

ROOT = os.path.dirname(os.path.abspath(__file__))
APLUGINS = os.path.abspath(os.environ.get('APLUGINS', os.path.join(ROOT, '..', 'a-plugins')))
SITE = os.path.join(APLUGINS, 'site')
OUT = os.path.join(ROOT, 'out', 'live')
import sounds


def notes(kind):
    ns, lb = sounds.load(kind)
    return [[s, n, d, v] for s, d, n, v in ns], lb


def player_attrs(dev):
    h = open(os.path.join(SITE, dev, 'index.html'), encoding='utf-8').read()
    m = re.search(r'<section class="player"([^>]*)>', h)
    attrs = dict(re.findall(r'(data-[a-z-]+)="([^"]*)"', m.group(1)))
    return {k: html.unescape(v) for k, v in attrs.items() if k not in ('data-base', 'data-loop-base', 'data-loops', 'data-login-origins', 'data-plugin')}


def main(devs):
    os.makedirs(OUT, exist_ok=True)
    for f in ('player.js', 'player.css', 'fmx-processor.js'):
        shutil.copy(os.path.join(SITE, 'play', f), os.path.join(OUT, 'play__' + f))
    kinds = {k: dict(zip(('notes', 'beats'), notes(k))) for k in sounds.all_kinds()}
    json.dump({'bpm': 144, 'bars': 8, 'every': 2, 'loopLen': 7.619048, 'kinds': kinds}, open(os.path.join(OUT, 'live__notes.json'), 'w'))
    D = json.load(open(os.path.join(ROOT, 'devices.json')))
    for dev in devs:
        man = json.load(open(os.path.join(SITE, 'play', 'devices', dev + '.json')))
        files = {}
        for f in (dev + '.json', man['dsp'], man['ui']):   # Device-Dateien stecken mit in live__<id>.json (eine Datei pro Device)
            files['play/devices/' + f] = base64.b64encode(open(os.path.join(SITE, 'play', 'devices', f), 'rb').read()).decode()
        sp = os.path.join(ROOT, 'T', dev, 'snaps.json')
        snaps = json.load(open(sp)) if os.path.exists(sp) else {'names': [], 'snaps': {}}
        C = D.get(dev, {})
        json.dump({'id': dev, 'attrs': player_attrs(dev), 'names': snaps['names'], 'snaps': snaps['snaps'],
                   'loop': bool(C.get('loop')), 'drums': sounds.is_drum(C.get('midi')), 'files': files},
                  open(os.path.join(OUT, f'live__{dev}.json'), 'w'))
        print(dev, len(snaps['names']), 'Presets')
    print(sorted(os.listdir(OUT)))


if __name__ == '__main__':
    main(sys.argv[1:])
