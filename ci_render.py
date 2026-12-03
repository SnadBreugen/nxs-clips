"""ci_render.py: Sofort-Render fuer die GitHub Action (render.yml).

Holt die Wuensche von der Seite (Google-Script, doPost), rendert alle offenen Render-Wuensche,
laedt Videos, Live-Daten und den neuen Katalog ueber das Script hoch und meldet den Fortschritt.
Umgebung: HOOK_URL (Bereitstellung "Anyone" des Scripts), HOOK_SECRET.
"""
import base64, json, os, subprocess, sys, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'out')
URL, SECRET = os.environ['HOOK_URL'], os.environ['HOOK_SECRET']


def hook(action, **data):
    body = json.dumps({'secret': SECRET, 'action': action, **data}).encode()
    req = urllib.request.Request(URL, data=body, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=300) as r:   # Apps Script leitet einmal um, urllib folgt bei POST nicht immer
        res = json.loads(r.read().decode())
    if not res.get('ok'):
        raise RuntimeError(f'{action}: {res.get("error")}')
    return res


class Redirect(urllib.request.HTTPRedirectHandler):
    # Die Antwort von Apps Script liegt hinter einer Umleitung, die per GET abgeholt werden muss
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return urllib.request.Request(newurl, method='GET')


urllib.request.install_opener(urllib.request.build_opener(Redirect))


def fetch_own(review):
    """Eigene MIDI-Files und Samples aus offenen Render-Wuenschen holen (midi/own_<id>.mid, loops/own_<id>.wav)."""
    for c in review.get('clips', {}).values():
        rd = c.get('render') or {}
        for key, folder, ext in (('midi', 'midi', '.mid'), ('loop', 'loops', '.wav')):
            v = str(rd.get(key) or '')
            if not v.startswith('own:'):
                continue
            dst = os.path.join(ROOT, folder, 'own_' + v[4:] + ext)
            if os.path.exists(dst):
                continue
            raw = base64.b64decode(hook('file', fid=v[4:])['b64'])
            if ext == '.mid':
                open(dst, 'wb').write(raw)
            else:
                tmp = dst + '.src'
                open(tmp, 'wb').write(raw)
                subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', tmp, '-ar', '48000', '-ac', '2', '-c:a', 'pcm_s16le', dst], check=True)
                os.remove(tmp)
            print('eigene Datei', dst, flush=True)


def run(*cmd, **kw):
    print('+', ' '.join(cmd), flush=True)
    return subprocess.run(cmd, cwd=ROOT, check=True, text=True, capture_output=True, **kw).stdout


def main():
    os.makedirs(OUT, exist_ok=True)
    review = hook('review')['review']
    json.dump(review, open('/tmp/review.json', 'w'))
    fetch_own(review)
    force = run('python3', 'drive_sync.py', 'prep', '/tmp/review.json', 'gapp/nxs-catalog.json').strip()
    if not force:
        print('Nichts zu rendern'); return
    ids = force.split(',')
    hook('progress', ids=ids, state='rendering', text='Rendering')
    try:
        r = subprocess.run(['python3', 'daily.py'], cwd=ROOT, text=True,
                           env={**os.environ, 'FORCE': force, 'ONLY': force, 'MAX': str(len(ids)), 'FULL': '1'})
        new = json.load(open(os.path.join(OUT, 'new.json')))
        ok = [x for x in new.get('results', []) if x.get('ok')]
        bad = [x for x in new.get('results', []) if not x.get('ok')]
        if bad:
            for x in bad:
                lp = os.path.join(ROOT, 'T', x['id'] + '.log')
                if os.path.exists(lp):
                    print('---- log', x['id'], '----\n' + open(lp, errors='replace').read()[-4000:], flush=True)
            hook('progress', ids=[x['id'] for x in bad], state='failed', text='; '.join(x.get('reason', '?')[:80] for x in bad))
        if not ok:
            return
        hook('progress', ids=[x['id'] for x in ok], state='uploading', text='Uploading')
        run('python3', 'drive_sync.py', 'build', '/tmp/review.json', 'gapp/nxs-catalog.json', env={**os.environ, 'FULL': '1'})
        fids = {}
        for u in json.load(open(os.path.join(OUT, 'upload.json'))):
            fids[u['id']] = hook('video', id=u['id'], title=u['title'], b64=base64.b64encode(open(u['path'], 'rb').read()).decode())['file']
        json.dump(fids, open(os.path.join(OUT, 'ids.json'), 'w'))
        for u in json.load(open(os.path.join(OUT, 'upload_live.json'))):
            hook('live', name=u['title'], b64=base64.b64encode(open(u['path'], 'rb').read()).decode())
        run('python3', 'drive_sync.py', 'finalize', '/tmp/review.json', 'gapp/nxs-catalog.json')
        cat = open(os.path.join(OUT, 'nxs-catalog.json')).read()
        hook('catalog', json=cat, trash=json.load(open(os.path.join(OUT, 'trash.json'))))
        open(os.path.join(ROOT, 'gapp', 'nxs-catalog.json'), 'w').write(cat)
        hook('progress', ids=[x['id'] for x in ok], state=None)
    except Exception as err:
        hook('progress', ids=ids, state='failed', text=str(err)[:200])
        raise


if __name__ == '__main__':
    main()
