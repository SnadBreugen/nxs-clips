"""live_export.py <device> [<device> ...]

Dateien fuer die Live-Vorschau der Seite nach out/live/ schreiben (danach in den Drive-Ordner "Live" laden):
  play__player.js, play__player.css, play__fmx-processor.js          Player aus a-plugins (einmal)
  play__devices__<id>.json, play__devices__<id>-*.dsp.bin / .ui.bin  Device-Dateien
  live__notes.json                                                   MIDI-Noten und Tempo (wie rec4)
  live__<id>.json                                                    Player-Attribute, Presetnamen und Preset-Zustaende
Preset-Zustaende kommen aus T/<id>/snaps.json (schreibt rec4 beim Rendern).
"""
import glob, html, json, os, re, shutil, sys
import mido

ROOT = os.path.dirname(os.path.abspath(__file__))
APLUGINS = os.path.abspath(os.environ.get('APLUGINS', os.path.join(ROOT, '..', 'a-plugins')))
SITE = os.path.join(APLUGINS, 'site')
OUT = os.path.join(ROOT, 'out', 'live')
MIDIS = {
    'bass': ('bass_renegade_Fmin.mid', -24), 'keys': ('keys_synthetic_tremolo_Cmin.mid', 0),
    'organ': ('organ_lofi_vinyl_Cmin.mid', 0), 'lead': ('lead_eighty_vibes_Gmin.mid', 0),
    'arp': ('arp_cased_Am.mid', 0), 'calling': ('synth_calling_Gmin.mid', 0),
    'salvation': ('pluck_salvation_Dbmin.mid', 0), 'within': ('synth_within_Bbmin.mid', 0),
}


def notes(kind):
    if kind == 'drums':
        pat = []
        for b in range(4):
            for s in range(16):
                t = b * 4 + s / 4
                if s in (0, 6, 8, 11): pat.append([t, 36, 0.2, 110])
                if s in (4, 12): pat.append([t, 38, 0.2, 105])
                if s == 12 and b % 2: pat.append([t, 39, 0.2, 90])
                if s % 2 == 0: pat.append([t, 42, 0.1, 70 + (s % 4 == 2) * 20])
        return pat, 16
    if kind == 'kick':
        pat = []
        for b in range(4):
            for q in range(4): pat.append([b * 4 + q, 36, 0.4, 115])
            if b % 2: pat.append([b * 4 + 3.5, 36, 0.3, 90])
        return pat, 16
    f, tr = MIDIS[kind]
    m = mido.MidiFile(os.path.join(ROOT, 'midi', f))
    ns, op = [], {}
    for track in m.tracks:
        t = 0
        for msg in track:
            t += msg.time
            if msg.type == 'note_on' and msg.velocity > 0:
                op[msg.note] = (t, msg.velocity)
            elif msg.type in ('note_off', 'note_on') and msg.note in op:
                s, v = op.pop(msg.note)
                ns.append([s / m.ticks_per_beat, msg.note + tr, (t - s) / m.ticks_per_beat, v])
    off = int(min(n[0] for n in ns) // 4) * 4
    ns = [[s - off, n, d, v] for s, n, d, v in ns]
    lb = max(4, int(-(-max(s + d for s, _, d, _ in ns) // 4)) * 4)
    return ns, lb


def player_attrs(dev):
    h = open(os.path.join(SITE, dev, 'index.html'), encoding='utf-8').read()
    m = re.search(r'<section class="player"([^>]*)>', h)
    attrs = dict(re.findall(r'(data-[a-z-]+)="([^"]*)"', m.group(1)))
    return {k: html.unescape(v) for k, v in attrs.items() if k not in ('data-base', 'data-loop-base', 'data-loops', 'data-login-origins', 'data-plugin')}


def main(devs):
    os.makedirs(OUT, exist_ok=True)
    for f in ('player.js', 'player.css', 'fmx-processor.js'):
        shutil.copy(os.path.join(SITE, 'play', f), os.path.join(OUT, 'play__' + f))
    kinds = {k: dict(zip(('notes', 'beats'), notes(k))) for k in list(MIDIS) + ['drums', 'kick']}
    json.dump({'bpm': 144, 'bars': 8, 'every': 2, 'loopLen': 7.619048, 'kinds': kinds}, open(os.path.join(OUT, 'live__notes.json'), 'w'))
    D = json.load(open(os.path.join(ROOT, 'devices.json')))
    for dev in devs:
        man = json.load(open(os.path.join(SITE, 'play', 'devices', dev + '.json')))
        shutil.copy(os.path.join(SITE, 'play', 'devices', dev + '.json'), os.path.join(OUT, f'play__devices__{dev}.json'))
        for k in ('dsp', 'ui'):
            shutil.copy(os.path.join(SITE, 'play', 'devices', man[k]), os.path.join(OUT, 'play__devices__' + man[k]))
        sp = os.path.join(ROOT, 'T', dev, 'snaps.json')
        snaps = json.load(open(sp)) if os.path.exists(sp) else {'names': [], 'snaps': {}}
        C = D.get(dev, {})
        json.dump({'id': dev, 'attrs': player_attrs(dev), 'names': snaps['names'], 'snaps': snaps['snaps'],
                   'loop': bool(C.get('loop')), 'drums': C.get('midi') in ('drums', 'kick')},
                  open(os.path.join(OUT, f'live__{dev}.json'), 'w'))
        print(dev, len(snaps['names']), 'Presets')
    print(sorted(os.listdir(OUT)))


if __name__ == '__main__':
    main(sys.argv[1:])
