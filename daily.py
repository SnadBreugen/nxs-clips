"""daily.py: neue oder geaenderte NXS-Plugins finden und rendern.

1. a-plugins holen bzw. aktualisieren (../a-plugins oder $APLUGINS)
2. Neue Plugins (noch nicht in state.json) rendern; Versions-Updates bekannter Plugins nur melden
3. Fuer neue Devices autoconf.py, dann rec4.py + cut4.py
4. Ergebnis: review/clips.json aktualisiert, Videos und Poster in review/clips und review/posters,
   Liste der Neuzugaenge in out/new.json (fuer den Upload auf die Review-Seite)

Optionen: FORCE=a,b (neu rendern, auch ohne Aenderung), ONLY=a,b (nur diese), MAX=8 (hoechstens so viele Devices pro Lauf), INCLUDE_AUDIOTOOL=1 (auch Audiotools eigene Devices)
"""
import html, json, os, re, subprocess, sys, glob, shutil, time
import authors

ROOT = os.path.dirname(os.path.abspath(__file__))
APLUGINS = os.path.abspath(os.environ.get('APLUGINS', os.path.join(ROOT, '..', 'a-plugins')))
PORT = os.environ.get('APLUGINS_PORT', '8095')
MAX = int(os.environ.get('MAX', '8'))
ENV = {**os.environ, 'APLUGINS': APLUGINS, 'APLUGINS_PORT': PORT}
STATE = os.path.join(ROOT, 'state.json')
REVIEW = os.path.join(ROOT, 'review')
FX_TAGS = 'audioeffects'


def sh(*a, **k):
    return subprocess.run(a, check=True, text=True, capture_output=True, **k).stdout


def update_repo():
    if os.path.isdir(os.path.join(APLUGINS, '.git')):
        sh('git', '-C', APLUGINS, 'fetch', '--depth', '1', 'origin', 'main')
        sh('git', '-C', APLUGINS, 'checkout', '-q', '--detach', 'FETCH_HEAD')
    else:
        sh('git', 'clone', '-q', '--depth', '1', 'https://github.com/audiotool/a-plugins', APLUGINS)
    return sh('git', '-C', APLUGINS, 'rev-parse', '--short', 'HEAD').strip()


def plugins():
    out = {}
    for f in sorted(glob.glob(os.path.join(APLUGINS, 'site', 'play', 'devices', '*.json'))):
        m = json.load(open(f))
        page = os.path.join(APLUGINS, 'site', m['id'], 'index.html')
        if not os.path.exists(page):
            continue
        h = open(page, encoding='utf-8').read()
        au = re.search(r'"author":\{"@type":"\w+","name":"([^"]+)"', h)
        author = au.group(1) if au else ''
        if author == 'Audiotool' and os.environ.get('INCLUDE_AUDIOTOOL') != '1':
            continue
        out[m['id']] = {'version': m.get('version', ''), 'kind': m.get('type', '')}
    return out


def created():
    """Anlegedatum je Plugin von der a-plugins-Uebersicht (site/plugins/index.html, data-created)."""
    try:
        h = open(os.path.join(APLUGINS, 'site', 'plugins', 'index.html'), encoding='utf-8').read()
    except Exception:
        return {}
    out = {}
    for c in re.findall(r'<article class="pcard"([^>]*)>', h):
        a = dict(re.findall(r'(data-[a-z-]+)="([^"]*)"', c))
        if a.get('data-id'): out[a['data-id']] = a.get('data-created', '')
    return out


def serve():
    for f in glob.glob(os.path.join(ROOT, 'loops', '*.wav')):
        shutil.copy(f, os.path.join(APLUGINS, 'site', 'media', 'loops'))
    try:
        subprocess.run(['curl', '-s', '-o', '/dev/null', f'http://127.0.0.1:{PORT}/'], check=True)
    except subprocess.CalledProcessError:
        subprocess.Popen(['python3', '-m', 'http.server', PORT, '--bind', '127.0.0.1', '--directory', os.path.join(APLUGINS, 'site')],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        time.sleep(1.5)


def lede(dev):
    """Originalbeschreibung des Bauers, 1:1 aus a-plugins/scripts/catalog.json (Feld description, kommt von Audiotool).
    Nicht der Seitentext <p class="lede"> (der ist redaktionell umgeschrieben). Kein eigener Text.
    Zeilenumbrueche innerhalb eines Absatzes werden zu Leerzeichen, Absaetze bleiben."""
    global _CAT
    if '_CAT' not in globals():
        try:
            _CAT = {p['id']: p for p in json.load(open(os.path.join(APLUGINS, 'scripts', 'catalog.json')))['plugins']}
        except Exception:
            _CAT = {}
    d = (_CAT.get(dev, {}).get('description') or '').strip()
    paras = [' '.join(x.split()) for x in re.split(r'\n\s*\n', d)]
    return '\n\n'.join(x for x in paras if x)


def caption(dev, info, kind):
    # Nur feste Bausteine plus die Originalbeschreibung des Bauers, nichts selbst formuliert.
    t = info['type']
    tag = 'audioeffects' if kind == 'vst_effect' else 'drummachine' if re.search(r'drum|beat|kick|rhythm', t.lower()) else 'synthesizer'
    desc = lede(dev)
    if not desc:
        print(f'WARNUNG: keine Originalbeschreibung fuer {dev}, Caption ohne Beschreibung', flush=True)
    return (f"{info['name']} by {authors.display(info['by'])} is now on Audiotool.\n\n"
            + (desc + '\n\n' if desc else '')
            + f"Find all NXS devices at audiotool.com/a-plugins\n\n#audiotool #nxs #musicproduction #{tag}")


def render(dev, v):
    take = os.path.join(ROOT, 'T', dev)
    shutil.rmtree(take, ignore_errors=True)
    log = open(os.path.join(ROOT, 'T', dev + '.log'), 'w')
    for cmd in (['python3', 'rec4.py', dev, take], ['python3', 'cut4.py', dev, take, f'out/nxs_{dev}_v{v}']):
        r = subprocess.run(['timeout', os.environ.get('RENDER_TIMEOUT', '600')] + cmd, cwd=ROOT, env=ENV, stdout=log, stderr=subprocess.STDOUT)
        if r.returncode:
            return False
    return os.path.exists(os.path.join(ROOT, 'out', f'nxs_{dev}_v{v}_hochkant.mp4'))


def main():
    os.makedirs(os.path.join(ROOT, 'T'), exist_ok=True)
    os.makedirs(os.path.join(ROOT, 'out'), exist_ok=True)
    os.makedirs(os.path.join(REVIEW, 'clips'), exist_ok=True)
    os.makedirs(os.path.join(REVIEW, 'posters'), exist_ok=True)
    head = update_repo()
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    clips = json.load(open(os.path.join(REVIEW, 'clips.json')))
    byid = {c['id']: c for c in clips}
    P = plugins()
    # Nur neue Plugins werden automatisch gerendert. Updates bekannter Plugins nur melden (out/new.json "updates"),
    # neu gerendert wird ein Update nur auf Wunsch (Apply auf der Seite, FORCE).
    todo = [d for d in P if not state.get(d, {}).get('version')]
    todo.sort()
    updates = []
    for d in P:
        st = state.get(d, {})
        if st.get('version') and st['version'] != P[d]['version'] and st.get('seen_update') != P[d]['version']:
            updates.append({'id': d, 'from': st['version'], 'to': P[d]['version']})
            state[d] = {**st, 'seen_update': P[d]['version']}
    # Instrumente und Effekte ausgewogen: immer aus der Gruppe nehmen, die bisher weniger Clips hat
    isfx = lambda d: P[d]['kind'] == 'vst_effect'
    have = [sum(1 for d in state if d in P and state[d].get('version') and isfx(d) == f) for f in (False, True)]
    groups = [[d for d in todo if not isfx(d)], [d for d in todo if isfx(d)]]
    mixed = []
    while groups[0] or groups[1]:
        g = 0 if not groups[1] else 1 if not groups[0] else (0 if have[0] <= have[1] else 1)
        mixed.append(groups[g].pop(0)); have[g] += 1
    todo = mixed
    skipped = [d for d in todo if state.get(d, {}).get('failed') == P[d]['version']]
    todo = [d for d in todo if d not in skipped]
    # Die Haelfte der Tagesauswahl sind die neuesten Plugins (data-created auf der a-plugins-Uebersicht),
    # damit frische Community-Plugins sofort drankommen; der Rest wie bisher ausgewogen aus dem Rest
    cr = created()
    newest = sorted(todo, key=lambda d: cr.get(d, ''), reverse=True)[:max(1, MAX // 2)]
    todo = newest + [d for d in todo if d not in newest]
    force = [d for d in os.environ.get('FORCE', '').split(',') if d and d in P]
    todo = force + [d for d in todo if d not in force]
    if os.environ.get('ONLY'):
        todo = [d for d in todo if d in os.environ['ONLY'].split(',')]
    todo = todo[:MAX]
    print(f'a-plugins {head}: {len(P)} Plugins, {len(todo)} zu rendern: {todo}', flush=True)
    serve()
    D = json.load(open(os.path.join(ROOT, 'devices.json')))
    need_conf = [d for d in todo if d not in D or D[d].get('auto')]
    how = {}
    if need_conf:
        r = subprocess.run(['python3', 'autoconf.py'] + need_conf, cwd=ROOT, env=ENV, capture_output=True, text=True)
        print(r.stdout[-3000:], r.stderr[-2000:], flush=True)
        try:
            how = json.load(open(os.path.join(ROOT, 'out', 'autoconf.json')))
        except Exception:
            how = {}
    D = json.load(open(os.path.join(ROOT, 'devices.json')))
    I = json.load(open(os.path.join(ROOT, 'info.json')))
    new = []
    for d in todo:
        if D.get(d, {}).get('check'):
            state[d] = {**state.get(d, {}), 'failed': P[d]['version']}
            new.append({'id': d, 'ok': False, 'reason': 'Preset-Oberflaeche erkannt, aber keine Presets gefunden. Bitte im Chat pruefen.'})
            continue
        if d not in D or d not in I:
            state[d] = {**state.get(d, {}), 'failed': P[d]['version']}
            new.append({'id': d, 'ok': False, 'reason': how.get(d, 'keine Konfiguration')})
            continue
        v = byid[d]['v'] + 1 if d in byid else 1
        while os.path.exists(os.path.join(ROOT, 'out', f'nxs_{d}_v{v}_hochkant.mp4')):
            v += 1
        serve()
        ok = render(d, v)
        print(('OK ' if ok else 'FAIL ') + d + f' v{v}', flush=True)
        if not ok:
            state[d] = {**state.get(d, {}), 'failed': P[d]['version']}
            new.append({'id': d, 'ok': False, 'reason': 'Render fehlgeschlagen, Log T/' + d + '.log'})
            continue
        src = os.path.join(ROOT, 'out', f'nxs_{d}_v{v}_hochkant.mp4')
        fn = f'{d}_v{v}.mp4'
        shutil.copy(src, os.path.join(REVIEW, 'clips', fn))
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', '1.2', '-i', src, '-frames:v', '1',
                        '-vf', 'scale=360:-2', '-q:v', '4', os.path.join(REVIEW, 'posters', d + '.jpg')], check=True)
        dur = float(sh('ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', src))
        info = I[d]
        entry = {'id': d, 'name': info['name'], 'type': info['type'], 'by': authors.display(info['by']), 'v': v,
                 'file': 'clips/' + fn, 'poster': f'posters/{d}.jpg', 'dur': round(dur, 1)}
        changed = d in byid
        if changed:
            old = byid[d]
            old.update(entry)
        else:
            clips.append(entry); byid[d] = entry
        state[d] = {'version': P[d]['version'], 'v': v}
        new.append({'id': d, 'ok': True, 'v': v, 'file': 'clips/' + fn, 'poster': f'posters/{d}.jpg',
                    'updated': changed, 'how': how.get(d, 'manual' if not D[d].get('auto') else '')})
    # Captions bei jedem Lauf aus der aktuellen Kurzbeschreibung auf a-plugins neu setzen
    for c in clips:
        if c['id'] in I:
            c['caption'] = caption(c['id'], I[c['id']], P.get(c['id'], {}).get('kind', ''))
    json.dump(clips, open(os.path.join(REVIEW, 'clips.json'), 'w'), indent=1, ensure_ascii=False)
    json.dump(state, open(STATE, 'w'), indent=1, sort_keys=True)
    subprocess.run(['python3', 'merge_presets.py'], cwd=ROOT)
    json.dump({'aplugins': head, 'results': new, 'skipped_failed': skipped, 'updates': updates,
               'left': max(0, len([d for d in P if not state.get(d, {}).get('version')]) - len(skipped))},
              open(os.path.join(ROOT, 'out', 'new.json'), 'w'), indent=1)
    print(json.dumps(new, indent=1))


if __name__ == '__main__':
    main()
