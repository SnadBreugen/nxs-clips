"""sounds.py: alle MIDI-Spuren und Loops der Pipeline an einer Stelle.

rec4.py, make_previews.py und live_export.py lesen von hier. `python3 sounds.py js` gibt die
Listen MIDI und LOOPS fuer gapp/Index.html und gapp/Live.html aus.

MIDI-Arten: eingebaute Patterns ('drums', 'kick'), MIDI-Files in midi/ und eigene Uploads ('own_*').
Pools: wenn ein Device nur die Grundart hat ('keys', 'bass', 'drums') und nichts fest gewaehlt ist,
bekommt es pro Device fest eine Spur aus dem Pool, damit nicht alle Clips gleich klingen.
"""
import json, os, re, sys, zlib
import mido, numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))


def _load(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d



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
SALT = {'keys': '3', 'bass': 'b', 'drums': 'd'}

# ---------- Neue MIDI-Files: einfach nach midi/ legen, Zweck kommt aus dem Dateinamen ----------
# Splice-Schema: <Pack>_<BPM>_<Beschreibung>_<Tonart>.mid, z. B. SO_TH_125_bass_synth_acid_Cmin.mid
# Zweck: drums (drum, beat, perc, groove, kit, hat, top), sonst bass (bass, 808, sub, reese), sonst keys (Synth, Arp, Lead, Chords ...)
DRUM_W = {'drum', 'drums', 'beat', 'beats', 'perc', 'percussion', 'groove', 'kit', 'hat', 'hats', 'hihat', 'hihats', 'top', 'tops', 'break'}
BASS_W = {'bass', '808', 'sub', 'reese'}
ROLES = [('808', '808 bass'), ('bass', 'Bass'), ('arp', 'Arp'), ('lead', 'Lead'), ('chord', 'Chords'), ('chords', 'Chords'),
         ('pad', 'Pad'), ('pluck', 'Pluck'), ('stab', 'Stabs'), ('stabs', 'Stabs'), ('keys', 'Keys'), ('piano', 'Piano'),
         ('rhodes', 'Keys'), ('organ', 'Organ'), ('bell', 'Bells'), ('bells', 'Bells'), ('melody', 'Melody'),
         ('vocal', 'Vocal'), ('vocals', 'Vocal'), ('vox', 'Vocal'), ('voice', 'Vocal'), ('guitar', 'Guitar'),
         ('drum', 'Drums'), ('drums', 'Drums'), ('beat', 'Drums'), ('perc', 'Percussion'), ('synth', 'Synth')]
FILLER = {'loop', 'loops', 'midi', 'velo', 'wav', 'stem', 'dry', 'one', 'shot', 'full', 'main', 'part'} | {r for r, _ in ROLES}


def _key_label(t):
    m = re.fullmatch(r'([A-Ga-g])(#|b|s)?(maj|major|min|minor|m)?', t)
    if not m: return None
    note = m.group(1).upper() + {'#': '#', 's': '#', 'b': 'b'}.get(m.group(2) or '', '')
    q = m.group(3) or 'maj'
    return note + (' minor' if q.startswith('m') and q not in ('maj', 'major') else ' major')


def parse_name(fname):
    """-> (Zweck 'keys'|'bass'|'drums', Anzeigename, Tonart oder None)"""
    toks = [t for t in re.split(r'[_\s\-]+', os.path.splitext(fname)[0]) if t]
    key = _key_label(toks[-1]) if len(toks) > 1 else None
    if key: toks = toks[:-1]
    bi = next((i for i, t in enumerate(toks) if t.isdigit() and 60 <= int(t) <= 200), None)
    rest = toks[bi + 1:] if bi is not None else toks
    low = [t.lower() for t in rest]
    cat = 'drums' if DRUM_W & set(low) else 'bass' if BASS_W & set(low) else 'keys'
    role = next((lab for w, lab in ROLES if w in low), 'Synth')
    if cat == 'bass' and 'bass' not in role.lower(): role = 'Bass'
    name = ' '.join(t.capitalize() for t, l in zip(rest, low) if l not in FILLER and not l.isdigit())
    return cat, role + ' (' + ', '.join(x for x in (name, key) if x) + ')' if (name or key) else role, key


def _slug(x):
    return re.sub(r'[^a-z0-9]+', '_', x.lower()).strip('_')


def _bass_transpose(path):
    """Bass-Files in die Lage der bisherigen Basslines bringen: tiefster Ton zwischen 33 (A1) und 44 (G#2)."""
    lo = min(msg.note for tr in mido.MidiFile(path).tracks for msg in tr if msg.type == 'note_on' and msg.velocity > 0)
    tr = 0
    while lo + tr > 44: tr -= 12
    while lo + tr < 33: tr += 12
    return tr


def _register():
    known = {f for f, _, _ in MIDIS.values()}
    for f in sorted(os.listdir(os.path.join(ROOT, 'midi'))):
        if not f.lower().endswith('.mid') or f in known or f.startswith('own_'): continue
        cat, label, _ = parse_name(f)
        kid = cat + '_' + _slug(re.sub(r'\(|\)|,', ' ', label.split('(', 1)[-1]) or os.path.splitext(f)[0])
        while kid in MIDIS or kid in BUILTIN: kid += '_2'
        tr = _bass_transpose(os.path.join(ROOT, 'midi', f)) if cat == 'bass' else 0
        MIDIS[kid] = (f, tr, label)
        POOLS[cat].append(kid)


_register()

# Loops fuer Effekte: Valley Pilgrim (wav in loops/, 4 Takte = 7.619 s) und die Loops der a-plugins-Seite (m4a, 8.057 s)
LOOPS = [
    ('vp_1', 'Valley Pilgrim Stem 1'), ('vp_2', 'Valley Pilgrim Stem 2'), ('vp_3', 'Valley Pilgrim Stem 3'),
    ('vp_4', 'Valley Pilgrim Stem 4'), ('vp_5', 'Valley Pilgrim Stem 5'), ('vp_6', 'Valley Pilgrim Vocal'),
    ('drums', 'Drum loop'), ('bass', 'Bass loop'), ('keys', 'Keys loop'), ('pad', 'Pad loop'),
    ('pluck', 'Pluck loop'), ('voice', 'Vocal loop'), ('speech', 'Spoken word'), ('mix', 'Full mix'),
]
LOOP_POOL = ['vp_1', 'vp_2', 'vp_3', 'vp_4', 'vp_5']   # dazu kommen die eigenen Loops (lp_*), die a-plugins-Loops nur auf Wunsch

# Eigene Loops: add_sounds.py legt sie als loops/lp_<name>.wav ab und traegt Name und BPM in loops/index.json ein
LOOP_INFO = _load(os.path.join(ROOT, 'loops', 'index.json'), {})


for _k, _v in sorted(LOOP_INFO.items()):
    LOOPS.append((_k, _v['label']))
    if _v.get('pool', True): LOOP_POOL.append(_k)


def loop_len(name):
    """Laenge von 4 Takten in Sekunden (Clip = 2 x 4 Takte; laengere Loops laufen im Clip einmal durch)."""
    if name in LOOP_INFO:
        return 4 * 240 / LOOP_INFO[name]['bpm']
    return 7.619048 if name.startswith('vp') else 8.057324


def is_drum(kind):
    return kind in ('drums', 'kick') or str(kind).startswith('drums_')


PICKS = os.path.join(ROOT, 'sounds_picks.json')


def pick(kind, dev, fixed=False):
    """Grundart -> konkrete Spur aus dem Pool. Die Wahl wird in sounds_picks.json gemerkt, damit ein Device bei
    einem Neu-Render seine Spur behaelt, auch wenn spaeter neue Files dazukommen. Devices von vor Dez. 2026
    (sounds_legacy.json) behalten ihre alte Spur."""
    if fixed or kind not in POOLS:
        return kind
    pool = POOLS[kind]
    if dev in _rendered():
        pool = pool[:6] if kind == 'keys' else pool[:1]
        return pool[zlib.crc32((SALT[kind] + dev).encode()) % len(pool)]
    picks = _load(PICKS, {})
    k = picks.get(dev + ':' + kind)
    if k in pool:
        return k
    used = [v for v in picks.values() if v in pool]   # am wenigsten benutzte Spur zuerst, damit sich alles verteilt
    k = min(pool, key=lambda x: (used.count(x), zlib.crc32((SALT[kind] + dev + x).encode())))
    picks[dev + ':' + kind] = k
    json.dump(picks, open(PICKS, 'w'), indent=1, sort_keys=True)
    return k


def pick_loop(dev):
    """Loop fuer ein Effekt-Device ohne festen Wunsch: alte Devices wie bisher, neue verteilt und gemerkt."""
    old = LOOP_POOL[:5]
    if dev in _rendered():
        return old[zlib.crc32(('s' + dev).encode()) % 5]
    picks = _load(PICKS, {})
    k = picks.get(dev + ':loop')
    if k in LOOP_POOL:
        return k
    used = [v for v in picks.values() if v in LOOP_POOL]
    k = min(LOOP_POOL, key=lambda x: (used.count(x), zlib.crc32(('s' + dev + x).encode())))
    picks[dev + ':loop'] = k
    json.dump(picks, open(PICKS, 'w'), indent=1, sort_keys=True)
    return k


def _rendered():
    """Devices, die vor dem Umbau (Dez. 2026) gerendert wurden: behalten ihre alte Spur."""
    return set(_load(os.path.join(ROOT, 'sounds_legacy.json'), []))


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


def check():
    """Uebersicht: jede Spur mit Zweck, Laenge, Tonlage."""
    for pool, ks in POOLS.items():
        print('==', pool)
        for k in ks:
            ns, lb = load(k)
            ps = [n for _, _, n, _ in ns]
            print(f'  {k:28s} {BUILTIN.get(k) or MIDIS[k][2]:36s} {lb // 4} Takte, Toene {min(ps)}-{max(ps)}, {len(ns)} Noten')
    print('== loops', ', '.join(f'{k} ({loop_len(k):.2f} s)' for k in LOOP_POOL))


if __name__ == '__main__':
    if sys.argv[1:] == ['js']:
        print(js())
    elif sys.argv[1:] == ['check']:
        check()
