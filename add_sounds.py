"""add_sounds.py <Datei> [<Datei> ...]   neue Sounds von Snad aufnehmen

MIDI (.mid): kommt so nach midi/, sounds.py erkennt Zweck (keys, bass, drums) und Namen am Dateinamen.
Audio (.wav .mp3 .aif .flac .ogg): Loop fuer Effekte, braucht die BPM im Dateinamen (Splice-Schema
<Pack>_<BPM>_<Beschreibung>_<Tonart>). Wird nach loops/lp_<name>.wav (44,1 kHz, Stereo) umgewandelt und in
loops/index.json eingetragen. Prueft, ob die Laenge ganze Takte ergibt.
Danach: python3 sounds.py check
"""
import json, os, re, shutil, subprocess, sys
import sounds

ROOT = sounds.ROOT


def clean(name):
    return re.sub(r'^[0-9a-f]{8}-', '', os.path.basename(name))   # Upload-Praefix aus dem Chat


def add_midi(src):
    dst = os.path.join(ROOT, 'midi', clean(src))
    shutil.copy(src, dst)
    cat, label, _ = sounds.parse_name(os.path.basename(dst))
    print('MIDI', os.path.basename(dst), '->', cat, '|', label)


def add_loop(src):
    base = clean(src)
    toks = re.split(r'[_\s\-]+', os.path.splitext(base)[0])
    bpm = next((int(t) for t in toks if t.isdigit() and 60 <= int(t) <= 200), None)
    if not bpm:
        print('FEHLT BPM im Namen, uebersprungen:', base); return
    _, label, _ = sounds.parse_name(base)
    label = label.replace('Synth (', 'Loop (', 1) if label.startswith('Synth') else label
    kid = 'lp_' + sounds._slug(label.split('(', 1)[-1].replace(')', '') or base)
    idx_p = os.path.join(ROOT, 'loops', 'index.json')
    idx = sounds._load(idx_p, {})
    while kid in idx and idx[kid].get('file') != base: kid += '_2'
    wav = os.path.join(ROOT, 'loops', kid + '.wav')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', src, '-ar', '44100', '-ac', '2', '-c:a', 'pcm_s16le', wav], check=True)
    dur = float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', wav]))
    bars = dur * bpm / 240
    ok = abs(bars - round(bars)) < 0.02 and round(bars) in (1, 2, 4, 8, 16)
    idx[kid] = {'label': label, 'bpm': bpm, 'file': base, 'bars': round(bars, 2), 'pool': ok}
    json.dump(idx, open(idx_p, 'w'), indent=1, sort_keys=True, ensure_ascii=False)
    print('LOOP', base, '->', kid, '|', label, '|', bpm, 'BPM,', round(bars, 2), 'Takte', '' if ok else '(keine ganzen Takte: nicht im Pool)')


if __name__ == '__main__':
    for f in sys.argv[1:]:
        (add_midi if f.lower().endswith(('.mid', '.midi')) else add_loop)(f)
