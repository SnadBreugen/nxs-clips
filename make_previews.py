"""make_previews.py: kurze Vorhoer-Dateien fuer die Sound-Einstellungen der Seite (out/previews/*.m4a).

Stems: die Valley-Pilgrim-Stems trocken. MIDI: die MIDI-Files bzw. Drum-Pattern mit einem einfachen Klavier- und Drumklang.
"""
import os, subprocess, numpy as np, mido

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'out', 'previews')
SR = 44100
BPM = 120
BEAT = 60 / BPM
MIDIS = {
    'bass': ('bass_renegade_Fmin.mid', -24), 'keys': ('keys_synthetic_tremolo_Cmin.mid', 0),
    'organ': ('organ_lofi_vinyl_Cmin.mid', 0), 'lead': ('lead_eighty_vibes_Gmin.mid', 0),
    'arp': ('arp_cased_Am.mid', 0), 'calling': ('synth_calling_Gmin.mid', 0),
    'salvation': ('pluck_salvation_Dbmin.mid', 0), 'within': ('synth_within_Bbmin.mid', 0),
}


def notes_of(kind):
    if kind == 'drums':
        pat = []
        for b in range(4):
            for s in range(16):
                t = b * 4 + s / 4
                if s in (0, 6, 8, 11): pat.append((t, 0.2, 36, 110))
                if s in (4, 12): pat.append((t, 0.2, 38, 105))
                if s == 12 and b % 2: pat.append((t, 0.2, 39, 90))
                if s % 2 == 0: pat.append((t, 0.1, 42, 70 + (s % 4 == 2) * 20))
        return pat
    if kind == 'kick':
        pat = []
        for b in range(4):
            for q in range(4): pat.append((b * 4 + q, 0.4, 36, 115))
            if b % 2: pat.append((b * 4 + 3.5, 0.3, 36, 90))
        return pat
    f, tr = MIDIS[kind]
    m = mido.MidiFile(os.path.join(ROOT, 'midi', f))
    notes, op = [], {}
    for track in m.tracks:
        t = 0
        for msg in track:
            t += msg.time
            if msg.type == 'note_on' and msg.velocity > 0:
                op[msg.note] = (t, msg.velocity)
            elif msg.type in ('note_off', 'note_on') and msg.note in op:
                s, v = op.pop(msg.note)
                notes.append((s / m.ticks_per_beat, (t - s) / m.ticks_per_beat, msg.note + tr, v))
    off = np.floor(min(n[0] for n in notes) / 4) * 4
    return [(s - off, d, n, v) for s, d, n, v in notes if s - off < 16]


def piano(n, d, v):
    f = 440 * 2 ** ((n - 69) / 12)
    L = int((d * BEAT + 0.6) * SR); t = np.arange(L) / SR
    env = np.exp(-t * (2.5 + f / 400)) * np.minimum(1, t / 0.004)
    rel = np.clip(1 - (t - d * BEAT) / 0.25, 0, 1)
    x = sum(a * np.sin(2 * np.pi * f * k * t) * np.exp(-t * k * 0.8) for k, a in ((1, 1), (2, .45), (3, .22), (4, .1)))
    return x * env * rel * (v / 127)


def drum(n, v):
    L = int(0.4 * SR); t = np.arange(L) / SR; rng = np.random.default_rng(n)
    if n == 36: x = np.sin(2 * np.pi * (45 + 120 * np.exp(-t * 30)) * t) * np.exp(-t * 9)
    elif n in (38, 39): x = rng.uniform(-1, 1, L) * np.exp(-t * 18) * .7 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25) * .5
    else: x = np.diff(rng.uniform(-1, 1, L + 1)) * np.exp(-t * 60) * .4
    return x * (v / 127)


def render(kind):
    ns = notes_of(kind)
    y = np.zeros(int(16 * BEAT * SR + SR))
    for s, d, n, v in ns:
        x = drum(n, v) if kind in ('drums', 'kick') else piano(n, d, v)
        i = int(s * BEAT * SR); y[i:i + len(x)] += x[:len(y) - i]
    y = y / (np.abs(y).max() + 1e-9) * 0.8
    return y


def enc(src_args, dst):
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error'] + src_args + ['-c:a', 'aac', '-b:a', '128k', dst], check=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    for k in list(MIDIS) + ['drums', 'kick']:
        y = (render(k) * 32767).astype(np.int16)
        raw = os.path.join(OUT, k + '.raw'); y.tofile(raw)
        enc(['-f', 's16le', '-ar', str(SR), '-ac', '1', '-i', raw], os.path.join(OUT, 'midi_' + k + '.m4a')); os.remove(raw)
    for i in range(1, 7):
        enc(['-i', os.path.join(ROOT, 'loops', f'vp_{i}.wav'), '-af', 'afade=t=out:st=7.3:d=0.3'], os.path.join(OUT, f'loop_vp_{i}.m4a'))
    print(sorted(os.listdir(OUT)))


if __name__ == '__main__':
    main()
