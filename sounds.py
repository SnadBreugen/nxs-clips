"""sounds.py: alle MIDI-Spuren und Loops der Pipeline an einer Stelle.

rec4.py, make_previews.py und live_export.py lesen von hier. `python3 sounds.py js` gibt die
Listen MIDI und LOOPS fuer gapp/Index.html und gapp/Live.html aus.

MIDI-Arten: eingebaute Patterns ('drums', 'kick'), MIDI-Files in midi/ und eigene Uploads ('own_*').
Pools: wenn ein Device nur die Grundart hat ('keys', 'bass', 'drums') und nichts fest gewaehlt ist,
bekommt es pro Device fest eine Spur aus dem Pool, damit nicht alle Clips gleich klingen.
"""
import json, os, sys, zlib
import mido, numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))

# Art: (Datei, Transponierung, Anzeigename auf der Seite)
MIDIS = {
    'keys': ('keys_synthetic_tremolo_Cmin.mid', 0, 'Keys (Synthetic Tremolo)'),
    'lead': ('lead_eighty_vibes_Gmin.mid', 0, 'Lead (Eighty Vibes)'),
    'arp': ('arp_cased_Am.mid', 0, 'Arp (Cased)'),
    'calling': ('synth_calling_Gmin.mid', 0, 'Synth (Calling)'),
    'salvation': ('pluck_salvation_Dbmin.mid', 0, 'Pluck (Salvation)'),
    'within': ('synth_within_Bbmin.mid', 0, 'Synth (Within)'),
    'organ': ('organ_lofi_vinyl_Cmin.mid', 0, 'Organ (Lofi Vinyl)'),
    'bass': ('bass_renegade_Fmin.mid', -24, 'Bass (Renegade)'),
}
BUILTIN = {'drums': 'Drums (Classic pattern)', 'kick': 'Kick pattern'}

POOLS = {
    'keys': ['keys', 'lead', 'arp', 'calling', 'salvation', 'within'],
    'bass': ['bass'],
    'drums': ['drums'],
}
# Salt pro Pool, damit 'keys' dieselbe Auswahl wie vor dem Paket trifft, solange der Pool gleich bleibt
SALT = {'keys': '3', 'bass': 'b', 'drums': 'd'}

# Loops fuer Effekte: Valley Pilgrim (wav in loops/, 4 Takte = 7.619 s) und die Loops der a-plugins-Seite (m4a, 8.057 s)
LOOPS = [
    ('vp_1', 'Valley Pilgrim Stem 1'), ('vp_2', 'Valley Pilgrim Stem 2'), ('vp_3', 'Valley Pilgrim Stem 3'),
    ('vp_4', 'Valley Pilgrim Stem 4'), ('vp_5', 'Valley Pilgrim Stem 5'), ('vp_6', 'Valley Pilgrim Vocal'),
    ('drums', 'Drum loop'), ('bass', 'Bass loop'), ('keys', 'Keys loop'), ('pad', 'Pad loop'),
    ('pluck', 'Pluck loop'), ('voice', 'Vocal loop'), ('speech', 'Spoken word'), ('mix', 'Full mix'),
]
LOOP_POOL = ['vp_1', 'vp_2', 'vp_3', 'vp_4', 'vp_5']   # wie bisher; die a-plugins-Loops nur auf Wunsch


def loop_len(name):
    return 7.619048 if name.startswith('vp') else 8.057324


def is_drum(kind):
    return kind in ('drums', 'kick') or str(kind).startswith('drums_')


def pick(kind, dev, fixed=False):
    """Grundart -> konkrete Spur aus dem Pool (fest pro Device).
    Vor dem Paket gerenderte Devices (sounds_legacy.json) behalten bei einem Neu-Render ihre alte Spur (Pool vor dem MIDI-Paket)."""
    if fixed or kind not in POOLS:
        return kind
    pool = POOLS[kind]
    if dev in _rendered():
        pool = pool[:6] if kind == 'keys' else pool[:1]
    return pool[zlib.crc32((SALT[kind] + dev).encode()) % len(pool)]


def _rendered():
    """Devices, die vor dem MIDI-Paket (Dez. 2026) gerendert wurden: behalten ihre alte Spur."""
    try:
        return set(json.load(open(os.path.join(ROOT, 'sounds_legacy.json'))))
    except Exception:
        return set()


def _builtin(kind):
    pat = []
    if kind == 'drums':   # LM-Drum: Kick 36, Snare 38, Hat zu 42, Clap 39
        for b in range(4):
            for s in range(16):
                t = b * 4 + s / 4
                if s in (0, 6, 8, 11): pat.append((t, 0.2, 36, 110))
                if s in (4, 12): pat.append((t, 0.2, 38, 105))
                if s == 12 and b % 2: pat.append((t, 0.2, 39, 90))
                if s % 2 == 0: pat.append((t, 0.1, 42, 70 + (s % 4 == 2) * 20))
    else:                 # Bass Drum 8: Kick auf jeder Zaehlzeit, letzte Takthaelfte mit Variation
        for b in range(4):
            for q in range(4): pat.append((b * 4 + q, 0.4, 36, 115))
            if b % 2: pat.append((b * 4 + 3.5, 0.3, 36, 90))
    return pat


def load(kind, transpose=0):
    """-> (notes [(start_beat, dur_beats, note, vel)], loop_beats)"""
    if kind in BUILTIN:
        return _builtin(kind), 16
    if kind.startswith('own_'):
        path, tr = os.path.join(ROOT, 'midi', kind + '.mid'), 0
    else:
        f, tr, _ = MIDIS[kind]
        path = os.path.join(ROOT, 'midi', f)
    m = mido.MidiFile(path)
    notes, open_ = [], {}
    for track in m.tracks:
        t = 0
        for msg in track:
            t += msg.time
            if msg.type == 'note_on' and msg.velocity > 0:
                open_[msg.note] = (t, msg.velocity)
            elif msg.type in ('note_off', 'note_on') and msg.note in open_:
                s, v = open_.pop(msg.note)
                notes.append((s / m.ticks_per_beat, (t - s) / m.ticks_per_beat, msg.note + tr + transpose, v))
    off = np.floor(min(s for s, _, _, _ in notes) / 4) * 4   # Leertakte am Anfang entfernen
    notes = [(s - off, d, n, v) for s, d, n, v in notes]
    lb = max(4, int(np.ceil(max(s + d for s, d, _, _ in notes) / 4 - 1e-6)) * 4)
    return notes, lb


def all_kinds():
    return list(MIDIS) + list(BUILTIN)


def js():
    order = [k for k in MIDIS if not is_drum(k) and not k.startswith('bass')] + \
            [k for k in MIDIS if k.startswith('bass')] + ['drums'] + [k for k in MIDIS if is_drum(k)] + ['kick']
    lab = lambda k: BUILTIN.get(k) or MIDIS[k][2]
    return ('const MIDI=' + json.dumps([[k, lab(k)] for k in order], ensure_ascii=False, separators=(',', ':')) + ';\n'
            'const LOOPS=' + json.dumps([list(x) for x in LOOPS], ensure_ascii=False, separators=(',', ':')) + ';')


if __name__ == '__main__':
    if sys.argv[1:] == ['js']:
        print(js())
