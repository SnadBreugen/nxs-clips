"""extras.py: Thumbnail (thumb2.py) und Captions fuer Instagram, TikTok und YouTube zu jedem approvten Clip.

Seit 16.12.2026 Standard (Snad). Beides kommt in den Ordner Approved neben das Video:
  <Name>_v<N>_thumb.jpg und <Name>_v<N>_captions.txt

  python3 extras.py prep <review.json> <catalog.json>
      fuer jeden Clip mit status "approved", dessen Version noch keine Extras hat (gapp/extras.json),
      Thumbnail und Captions bauen. Schreibt out/extras_upload.json: [{key, path, title, parent, mime}]
      und out/extras_trash.json (Datei-IDs der Extras zu alten Versionen).
  (Upload per Drive-Connector, neue Datei-IDs als {"<key>": "<fileId>"} nach out/extras_ids.json)
  python3 extras.py done
      traegt die hochgeladenen Extras in gapp/extras.json ein.

Eintraege mit "legacy": true in gapp/extras.json sind Clips, die schon vor dem 16.12. approved waren:
die bleiben, wie sie sind, bis Snad sie ausdruecklich neu haben will (Eintrag loeschen).
Captions: nur feste Bausteine plus die Originalbeschreibung aus dem Katalog, kein eigener Text.
"""
import json, os, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'out')
EXTRAS = os.path.join(ROOT, 'gapp', 'extras.json')
APPR = '10Ey_HKYQxC3mLfsO6nEfXFr_iFF906dS'
PORT = os.environ.get('APLUGINS_PORT', '8095')
APLUGINS = os.environ.get('APLUGINS', os.path.join(ROOT, '..', 'a-plugins'))


def load(p, default):
    try:
        return json.load(open(p))
    except Exception:
        return default


def orig_desc(d):
    # Originalbeschreibung mit Zeilenumbruechen aus a-plugins (der Katalog-Caption fehlen sie)
    c = load(os.path.join(APLUGINS, 'scripts', 'catalog.json'), {})
    items = c if isinstance(c, list) else c.get('plugins', c)
    for v in (items.values() if isinstance(items, dict) else items):
        if isinstance(v, dict) and v.get('id') == d:
            return (v.get('description') or '').strip()
    return ''


def captions(e, new=True):
    # new=False: Plugin ist schon laenger auf der Plugin-Seite, kein 'is now on' / 'New on'
    parts = e['caption'].split('\n\n')
    head, tags = parts[0], parts[-1]
    if not new:
        head = f'{e["name"]} by {e["by"]}, free on Audiotool.'
    desc = orig_desc(e['id']) or '\n\n'.join(p for p in parts[1:-1] if not p.startswith('Find all NXS devices'))
    body = head + '\n\n' + (desc + '\n\n' if desc else '')
    url = f'https://www.audiotool.com/nxs-plugins/{e["id"]}/'
    return (f'INSTAGRAM\n\n{body}Find all NXS devices at audiotool.com/a-plugins. Link in bio.\n\n{tags}\n\n\n'
            f'TIKTOK\n\n{body}Find all NXS devices at audiotool.com/a-plugins\n\n{tags}\n\n\n'
            f'YOUTUBE\n\nTitle:\n{e["name"]} by {e["by"]} | ' + ('New on Audiotool' if new else 'Free on Audiotool') + f'\n\nDescription:\n{body}'
            f'{e["name"]}: {url}\nAll NXS devices: https://www.audiotool.com/a-plugins/\n\n{tags}\n')


def server():
    try:
        urllib.request.urlopen(f'http://127.0.0.1:{PORT}/', timeout=2)
    except Exception:
        subprocess.Popen(['python3', '-m', 'http.server', PORT, '--bind', '127.0.0.1',
                          '--directory', os.path.join(APLUGINS, 'site')],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        time.sleep(1.5)


def prep(review, catalog):
    R = load(review, {}).get('clips', {})
    C = {e['id']: e for e in load(catalog, {}).get('clips', [])}
    X = load(EXTRAS, {})
    d_out = os.path.join(OUT, 'extras'); os.makedirs(d_out, exist_ok=True)
    up, trash, made = [], [], []
    for d, r in R.items():
        e = C.get(d)
        if r.get('status') != 'approved' or not e or not e.get('caption'):
            continue
        x = X.get(d, {})
        if x.get('legacy') or x.get('v') == e['v']:
            continue
        base = f'{e["name"].replace(" ", "_")}_v{e["v"]}'
        server()
        th = os.path.join(d_out, base + '_thumb.jpg')
        try:
            subprocess.run(['python3', os.path.join(ROOT, 'thumb2.py'), d, e['name'], e['by'], th, 'auto'], check=True)
        except Exception as ex:
            print('FEHLER Thumbnail', d, ex); continue
        cp = os.path.join(d_out, base + '_captions.txt')
        open(cp, 'w').write(captions(e))
        up += [{'key': f'{d}:thumb', 'v': e['v'], 'path': th, 'title': base + '_thumb.jpg', 'parent': APPR, 'mime': 'image/jpeg'},
               {'key': f'{d}:captions', 'v': e['v'], 'path': cp, 'title': base + '_captions.txt', 'parent': APPR, 'mime': 'text/plain'}]
        trash += [x[k] for k in ('thumb', 'captions') if x.get(k)]
        made.append(f'{e["name"]} v{e["v"]}')
    json.dump(up, open(os.path.join(OUT, 'extras_upload.json'), 'w'), indent=1)
    json.dump(trash, open(os.path.join(OUT, 'extras_trash.json'), 'w'), indent=1)
    print('Extras fuer:', ', '.join(made) if made else 'keine')


def done():
    X = load(EXTRAS, {})
    ids = load(os.path.join(OUT, 'extras_ids.json'), {})
    for u in load(os.path.join(OUT, 'extras_upload.json'), []):
        if u['key'] not in ids:
            continue
        d, kind = u['key'].split(':')
        x = X.setdefault(d, {})
        if x.get('v') != u['v']:
            X[d] = x = {'v': u['v']}
        x[kind] = ids[u['key']]
    json.dump(X, open(EXTRAS, 'w'), indent=1, sort_keys=True)
    print('gapp/extras.json aktualisiert')


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'prep':
        prep(sys.argv[2], sys.argv[3])
    elif cmd == 'done':
        done()
