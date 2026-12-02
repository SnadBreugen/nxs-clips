"""autoconf.py <device> [<device> ...]

Legt fuer neue Devices automatisch Eintraege in devices.json und info.json an.
Bestehende Eintraege ohne "auto": true (von Hand gepflegt) werden nicht angefasst.

Quelle:
- Name, Typ, Bauer, Loops, Tastatur: Device-Seite in a-plugins (site/<id>/index.html)
- Bildausschnitt: .player-box auf der Seite (Viewport 1440x1300)
- Sound wechseln: 1) Preset-Menue des Players (Manifest-Presets)
                  2) "weiter"-Pfeil im Device, geprueft durch Klick
                  3) Regler, der beim Ziehen einen Parameter aendert (Sweep)
"""
import menu, asyncio, json, os, re, sys, html
from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.abspath(__file__))
APLUGINS = os.environ.get('APLUGINS', os.path.join(ROOT, '..', 'a-plugins'))
PORT = os.environ.get('APLUGINS_PORT', '8095')
CHROME = '/usr/bin/google-chrome' if os.path.exists('/usr/bin/google-chrome') else None
ARGS = ['--autoplay-policy=no-user-gesture-required', '--enable-unsafe-swiftshader',
        '--use-angle=swiftshader', '--ignore-gpu-blocklist']


def page_info(dev):
    h = open(os.path.join(APLUGINS, 'site', dev, 'index.html'), encoding='utf-8').read()
    man = json.load(open(os.path.join(APLUGINS, 'site', 'play', 'devices', dev + '.json')))
    p = re.search(r'class="player"[^>]*', h).group(0)
    a = {k: html.unescape(v) for k, v in re.findall(r'data-([a-z-]+)="([^"]*)"', p)}
    au = re.search(r'"author":\{"@type":"\w+","name":"([^"]+)"', h)
    title = html.unescape(re.search(r'<title>([^<]*)', h).group(1))
    typ = re.sub(r'^.*?:\s*', '', title.split('|')[0]).split(',')[0].strip()
    typ = re.sub(r'^free\s+', '', typ, flags=re.I).strip(' :')
    return {
        'name': man['name'], 'by': au.group(1) if au else '', 'type': typ[:1].upper() + typ[1:],
        'version': man.get('version', ''), 'kind': man.get('type', ''),
        'presets': len(man.get('presets') or []), 'keys': a.get('keys', 'on') != 'off',
        'loops': [x for x in a.get('loops', '').split(',') if x], 'octave': a.get('octave'),
    }


def midi_for(info):
    t = (info['type'] + ' ' + info['name']).lower()
    if re.search(r'\bkick\b', t): return 'kick'
    if re.search(r'drum|beat|rhythm box|percussion|kit\b', t): return 'drums'
    if 'bass' in t: return 'bass'
    if re.search(r'organ|ensemble|string|pad|choir|vocal|voice|talk|formant', t): return 'organ'
    return 'keys'


ARROWS_JS = """()=>{const out=[];for(const e of document.querySelectorAll('*')){
 if(e.children.length>1)continue;const t=(e.innerText||e.textContent||'').trim();
 const a=((e.getAttribute('aria-label')||'')+' '+(e.title||'')+' '+(e.className&&e.className.baseVal!==undefined?e.className.baseVal:e.className||'')).toLowerCase();
 if(/skin|theme|colou?r|style|zoom|page|tab\b/.test(a))continue;
 if(['▶','►','›','>','❯','→','⏵','▸','⟩','〉','»','⯈','▼'].includes(t)||/(^|[^a-z])(next|forward|preset-?next|nxt)([^a-z]|$)/.test(a)){
  const r=e.getBoundingClientRect();if(r.width>0&&r.width<140&&r.height>0&&r.height<140)out.push([t||a.trim().slice(0,30),r.x+r.width/2,r.y+r.height/2])}}
 return out}"""

KNOBS_JS = """()=>{const out=[];for(const e of document.querySelectorAll('[role=slider],input[type=range],[class*=knob i],[class*=dial i],[class*=rotary i],canvas,svg')){
 const r=e.getBoundingClientRect();if(r.width<24||r.height<24||r.width>220||r.height>220)continue;
 const lab=((e.getAttribute('aria-label')||'')+' '+(e.title||'')+' '+((e.closest('[class]')||e).innerText||'')).toLowerCase().slice(0,80);
 out.push([r.x+r.width/2,r.y+r.height/2,r.width*r.height,lab])}return out}"""

PREF = ['cutoff', 'filter', 'freq', 'tone', 'drive', 'mix', 'amount', 'depth', 'size', 'decay', 'morph', 'timbre', 'color', 'colour']

SNAP = "()=>JSON.stringify([...window.__aPluginsPlayer.device.normalized].concat([JSON.stringify(window.__aPluginsPlayer.device.customState??null)]))"


async def open_page(b, dev):
    pg = await b.new_page(viewport={'width': 1440, 'height': 1300}, device_scale_factor=1)
    await pg.goto(f'http://127.0.0.1:{PORT}/{dev}/')
    await pg.wait_for_timeout(2500)
    bb = await pg.locator('.player-bar').bounding_box()
    await pg.mouse.click(bb['x'] + bb['width'] * 0.6, bb['y'] + bb['height'] / 2)
    for _ in range(60):
        if await pg.evaluate("()=>!!(window.__aPluginsPlayer&&window.__aPluginsPlayer.device&&window.__aPluginsPlayer.device.node)"):
            break
        await pg.wait_for_timeout(250)
    await pg.mouse.move(1, 1)
    await pg.wait_for_timeout(1500)
    return pg


async def frame_geo(pg):
    el = await pg.query_selector('iframe.player-frame') or await pg.query_selector('iframe')
    fb = await el.bounding_box()
    fr = [f for f in pg.frames if f != pg.main_frame][0]
    sz = await fr.evaluate("()=>[innerWidth,innerHeight]")
    return fr, fb, fb['width'] / sz[0]


async def dispatch_click(fr, x, y):
    await fr.evaluate("""([x,y])=>{const e=document.elementFromPoint(x,y);if(!e)return;
      const o={bubbles:true,cancelable:true,clientX:x,clientY:y,pointerId:1,pointerType:'mouse',isPrimary:true,button:0,buttons:1};
      e.dispatchEvent(new PointerEvent('pointerover',o));e.dispatchEvent(new PointerEvent('pointerenter',o));
      e.dispatchEvent(new PointerEvent('pointerdown',o));e.dispatchEvent(new MouseEvent('mousedown',o));
      const u={...o,buttons:0};e.dispatchEvent(new PointerEvent('pointerup',u));e.dispatchEvent(new MouseEvent('mouseup',u));
      e.dispatchEvent(new MouseEvent('click',u))}""", [x, y])


async def find_next(pg):
    fr, fb, s = await frame_geo(pg)
    items = await fr.evaluate(ARROWS_JS)
    for label, x, y in items:
        before = await pg.evaluate(SNAP)
        await dispatch_click(fr, x, y)
        await pg.wait_for_timeout(500)
        after = await pg.evaluate(SNAP)
        if before != after:
            n = sum(1 for a, b in zip(json.loads(before), json.loads(after)) if a != b)
            if n >= 2 or json.loads(before)[-1] != json.loads(after)[-1]:
                return [round(fb['x'] + x * s), round(fb['y'] + y * s)], label
    return None, None


async def find_knob(pg):
    fr, fb, s = await frame_geo(pg)
    ks = await fr.evaluate(KNOBS_JS)
    ks.sort(key=lambda k: (-max([1 if p in k[3] else 0 for p in PREF] + [0]), -k[2]))
    snap = "()=>Object.fromEntries([...window.__aPluginsPlayer.device.normalized])"
    for x, y, _, lab in ks[:12]:
        px, py = fb['x'] + x * s, fb['y'] + y * s
        a = await pg.evaluate(snap)
        await pg.mouse.move(px, py); await pg.mouse.down(); await pg.mouse.move(px, py - 40, steps=6); await pg.mouse.up()
        await pg.mouse.move(1, 1); await pg.wait_for_timeout(300)
        c = await pg.evaluate(snap)
        diff = [k for k, v in c.items() if a.get(k) != v]
        if len(diff) == 1:
            await pg.evaluate(f"()=>window.__aPluginsPlayer.device.setNormalized({int(diff[0])},{a[diff[0]]})")
            return [round(px), round(py)]
    return None


async def configure(b, dev, info):
    pg = await open_page(b, dev)
    box = await pg.locator('.player-box').bounding_box()
    x0, y0 = max(0, box['x']), max(0, box['y'])
    x1, y1 = min(1440, box['x'] + box['width']), min(1300, box['y'] + box['height'])
    cfg = {'auto': True, 'stage': [round(x0), round(y0), round(x1 - x0), round(y1 - y0)]}
    if info['kind'] == 'vst_effect' or not info['keys']:
        cfg['loop'] = 'vp_2'   # eigene Loops (Valley Pilgrim), nicht die Loops aus a-plugins
    else:
        cfg['midi'] = midi_for(info)
        if info['octave'] and int(info['octave']) <= 36 and cfg['midi'] not in ('drums', 'kick'):
            cfg['midi'] = 'drums'
    how = 'none'
    fr0 = [f for f in pg.frames if f != pg.main_frame][0]
    if info['presets']:
        cfg['select'] = True; how = 'select'
    elif await fr0.evaluate(menu.SELECT_FIND_JS) >= 0:
        cfg['iselect'] = await fr0.evaluate(menu.SELECT_FIND_JS); how = 'iselect'
    else:
        nxt, label = await find_next(pg)
        if nxt:
            cfg['next'] = nxt; how = f'next ({label})'
        elif len(await fr0.evaluate(menu.MENU_JS, None)) >= 4:
            # Button-Liste unter "Preset": oft richtig, manchmal Pads oder Schalter. Erst nach Pruefung im Chat rendern.
            cfg['ilist'] = True; cfg['check'] = 'preset-list'; how = 'ilist (bitte pruefen)'
        else:
            await pg.close(); pg = await open_page(b, dev)
            k = await find_knob(pg)
            if k:
                cfg['knob'] = k; cfg['lo'] = 0.15; cfg['hi'] = 0.9; how = 'knob'
            fr1 = [f for f in pg.frames if f != pg.main_frame][0]
            if await fr1.evaluate(menu.WORDS_JS):
                # Sicherheitsnetz: Das Device zeigt eine Preset-Oberflaeche, aber keine wurde gefunden. Nicht stillschweigend rendern.
                cfg['check'] = 'preset-ui'; how += ' (Preset-Oberflaeche erkannt, keine Presets gefunden)'
    await pg.close()
    return cfg, how


async def main(devs):
    dpath, ipath = os.path.join(ROOT, 'devices.json'), os.path.join(ROOT, 'info.json')
    D, I = json.load(open(dpath)), json.load(open(ipath))
    report = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME, headless=True, args=ARGS)
        for dev in devs:
            if dev in D and not D[dev].get('auto'):
                report[dev] = 'manual'; continue
            try:
                info = page_info(dev)
                cfg, how = await configure(b, dev, info)
                D[dev] = cfg
                I[dev] = {'name': info['name'], 'type': info['type'], 'by': info['by']}
                report[dev] = how
                print(dev, how, cfg, flush=True)
            except Exception as e:
                report[dev] = f'error: {e}'
                print(dev, 'ERROR', e, flush=True)
        await b.close()
    json.dump(D, open(dpath, 'w'), indent=1, ensure_ascii=False)
    json.dump(I, open(ipath, 'w'), indent=1, ensure_ascii=False)
    return report


if __name__ == '__main__':
    r = asyncio.run(main(sys.argv[1:]))
    os.makedirs(os.path.join(ROOT, 'out'), exist_ok=True)
    json.dump(r, open(os.path.join(ROOT, 'out', 'autoconf.json'), 'w'), indent=1)
    print(json.dumps(r, indent=1))
