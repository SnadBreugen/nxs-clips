"""drive_sync.py: Abgleich der Pipeline mit der Google-Seite (Drive-Ordner "NXS Clips").

Ablauf in der taeglichen Aufgabe:
  python3 drive_sync.py prep <review.json> <catalog.json>
      liest die Wuensche der Seite, schreibt offene Render-Wuensche nach out/requests.json,
      wendet sie mit apply_requests.py auf devices.json an und gibt die FORCE-Liste aus.
      Offene Text-Wuensche (Feld request) stehen in out/open_requests.json.
  FORCE=<liste> MAX=8 python3 daily.py
  python3 drive_sync.py build <review.json> <catalog.json>
      macht fuer jeden neu gerenderten Clip eine Drive-Kopie (unter 2,9 MB) in out/drive/
      und schreibt out/upload.json: [{id, path, title, parent, old_file}]
  (Upload per Drive-Connector, neue Datei-IDs als {"<id>": "<fileId>"} nach out/ids.json)
  python3 drive_sync.py finalize <review.json> <catalog.json> [out/notes.json]
      schreibt den neuen Katalog nach out/nxs-catalog.json und die alten Datei-IDs
      zum Wegwerfen nach out/trash.json. notes.json (optional): {"<id>": "Text der Erledigt-Notiz"}
"""
import base64, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'out')
WERK = '1JafLFJh-OjYKKSMVVTwAds_8ZJRRt037'
APPR = '10Ey_HKYQxC3mLfsO6nEfXFr_iFF906dS'
LIVE = '1yeWpkYmyQBLMzNc-hNCKMhcJox5ZjZSl'
LIMIT = 2_900_000


def load(p, default=None):
    try:
        return json.load(open(p))
    except Exception:
        return default


def cat_clips(catalog):
    c = load(catalog, {}) or {}
    return {e['id']: e for e in c.get('clips', [])}


def pending_renders(review, catalog):
    R = (load(review, {}) or {}).get('clips', {})
    C = cat_clips(catalog)
    out = {}
    for d, r in R.items():
        rd = r.get('render')
        if rd and rd.get('t', 0) > (C.get(d, {}).get('rendered_t') or 0):
            out[d] = {k: v for k, v in rd.items() if k != 't'}
    return out


def describe(p):
    s = []
    if 'fx' in p:
        s.append('reverb and delay ' + ('on' if p['fx'] else 'off'))
    if p.get('midi'):
        s.append('MIDI ' + str(p['midi']))
    if p.get('loop'):
        s.append('Loop ' + str(p['loop']))
    if p.get('presetNames') or p.get('presets'):
        s.append('presets ' + ' / '.join(str(x) for x in (p.get('presetNames') or p['presets'])))
    return ', '.join(s)


def prep(review, catalog):
    os.makedirs(OUT, exist_ok=True)
    req = pending_renders(review, catalog)
    json.dump(req, open(os.path.join(OUT, 'requests.json'), 'w'), indent=1)
    R = (load(review, {}) or {}).get('clips', {})
    open_req = {d: r['request'] for d, r in R.items() if r.get('request')}
    json.dump(open_req, open(os.path.join(OUT, 'open_requests.json'), 'w'), indent=1, ensure_ascii=False)
    force = ''
    if req:
        force = subprocess.run(['python3', 'apply_requests.py', os.path.join(OUT, 'requests.json')],
                               cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    print(force)


def drive_copy(src, dst):
    if os.environ.get('FULL') or os.path.getsize(src) <= LIMIT:   # FULL: Upload ueber das Script, keine Groessengrenze
        subprocess.run(['cp', src, dst], check=True)
        return
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', src],
                               capture_output=True, text=True, check=True).stdout)
    kbit = int(LIMIT * 8 / dur / 1000 * 0.92) - 192
    for k in (kbit, int(kbit * 0.85), int(kbit * 0.7)):
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', src, '-c:v', 'libx264', '-preset', 'slow',
                        '-b:v', f'{k}k', '-maxrate', f'{int(k * 1.3)}k', '-bufsize', f'{k * 2}k', '-pix_fmt', 'yuv420p',
                        '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', dst], check=True)
        if os.path.getsize(dst) <= LIMIT:
            return
    raise SystemExit(f'{dst} bleibt ueber {LIMIT} Bytes')


def build(review, catalog):
    new = load(os.path.join(OUT, 'new.json'), {}) or {}
    clips = {c['id']: c for c in load(os.path.join(ROOT, 'review', 'clips.json'), [])}
    R = (load(review, {}) or {}).get('clips', {})
    C = cat_clips(catalog)
    os.makedirs(os.path.join(OUT, 'drive'), exist_ok=True)
    up = []
    for r in new.get('results', []):
        if not r.get('ok'):
            continue
        d = r['id']; e = clips[d]
        src = os.path.join(ROOT, 'review', r['file'])
        dst = os.path.join(OUT, 'drive', f'{d}_v{r["v"]}.mp4')
        drive_copy(src, dst)
        approved = R.get(d, {}).get('status') == 'approved'
        up.append({'id': d, 'path': dst, 'title': f'{e["name"].replace(" ", "_")}_v{r["v"]}.mp4',
                   'parent': APPR if approved else WERK, 'old_file': C.get(d, {}).get('file')})
    # Live-Vorschau: Preset-Zustaende und Device-Dateien der neu gerenderten Devices mitliefern
    done_ids = [u['id'] for u in up]
    if done_ids:
        subprocess.run(['python3', 'live_export.py'] + done_ids, cwd=ROOT, check=True, capture_output=True)
    live = [{'path': os.path.join(OUT, 'live', f'live__{d}.json'), 'title': f'live__{d}.json', 'parent': LIVE} for d in done_ids]
    json.dump(live, open(os.path.join(OUT, 'upload_live.json'), 'w'), indent=1)
    json.dump(up, open(os.path.join(OUT, 'upload.json'), 'w'), indent=1, ensure_ascii=False)
    print(json.dumps(up, indent=1, ensure_ascii=False))


def poster(d, v):
    src = os.path.join(ROOT, 'review', 'clips', f'{d}_v{v}.mp4')
    b = subprocess.run(['ffmpeg', '-loglevel', 'error', '-ss', '5', '-i', src, '-frames:v', '1', '-vf', 'scale=270:480',
                        '-q:v', '5', '-f', 'image2', '-c:v', 'mjpeg', '-'], capture_output=True, check=True).stdout
    return 'data:image/jpeg;base64,' + base64.b64encode(b).decode()


def finalize(review, catalog, notes_path=None):
    now = int(time.time() * 1000)
    ids = load(os.path.join(OUT, 'ids.json'), {}) or {}
    notes = load(notes_path, {}) if notes_path else {}
    req = load(os.path.join(OUT, 'requests.json'), {}) or {}
    new = {r['id']: r for r in (load(os.path.join(OUT, 'new.json'), {}) or {}).get('results', []) if r.get('ok')}
    C = cat_clips(catalog)
    trash = []
    out = []
    for e in load(os.path.join(ROOT, 'review', 'clips.json'), []):
        d = e['id']
        old = C.get(d, {})
        x = {k: v for k, v in e.items() if k not in ('file', 'poster')}
        x['file'] = old.get('file')
        x['poster'] = old.get('poster')
        x['rendered_t'] = old.get('rendered_t') or now
        x['done'] = list(old.get('done') or [])
        if old.get('live') or os.path.exists(os.path.join(OUT, 'live', f'live__{d}.json')):
            x['live'] = True
        if d in new and d in ids:
            if old.get('file') and old['file'] != ids[d]:
                trash.append(old['file'])
            x['file'] = ids[d]
            x['poster'] = poster(d, new[d]['v'])
            x['rendered_t'] = now
            text = notes.get(d) or (f'Done, v{new[d]["v"]}: ' + describe(req[d]) if d in req
                                    else f'Re-rendered, v{new[d]["v"]}.' if old else f'New, v{new[d]["v"]}.')
            x['done'].append({'t': now, 'text': text})
        elif d in notes:
            x['done'].append({'t': now, 'text': notes[d]})
        if not x['file']:
            continue
        out.append(x)
    json.dump({'updated': now, 'clips': out}, open(os.path.join(OUT, 'nxs-catalog.json'), 'w'), ensure_ascii=False)
    json.dump(trash, open(os.path.join(OUT, 'trash.json'), 'w'))
    print(f'{len(out)} Clips im Katalog, {len(trash)} alte Dateien zum Wegwerfen')


if __name__ == '__main__':
    cmd, *a = sys.argv[1:]
    {'prep': prep, 'build': build, 'finalize': finalize}[cmd](*a)
