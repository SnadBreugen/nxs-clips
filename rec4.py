import asyncio, json, base64, sys, os, re, math, numpy as np, mido
import time
T_START = time.time()
# Lokal: Chrome for Testing. In der GitHub Action (CI=true): Playwright headless shell ohne GPU-Emulation.
CI = os.environ.get('CI') == 'true'
BROWSER = {'executable_path': '/usr/bin/google-chrome'} if os.path.exists('/usr/bin/google-chrome') else {}
ARGS = (['--autoplay-policy=no-user-gesture-required', '--disable-gpu'] if CI else
        ['--autoplay-policy=no-user-gesture-required','--enable-unsafe-swiftshader','--use-angle=swiftshader','--ignore-gpu-blocklist'])
ROOT = os.path.dirname(os.path.abspath(__file__))
APLUGINS = os.path.abspath(os.environ.get('APLUGINS', os.path.join(ROOT, '..', 'a-plugins')))
APP = os.environ.get('APLUGINS_PORT', '8095')
from playwright.async_api import async_playwright

# rec4.py <device> <out>   Konfiguration aus devices.json
DEV, OUT = sys.argv[1], sys.argv[2]
C = json.load(open(os.path.join(ROOT,'devices.json')))[DEV]
FPS, BPM, BARS, EVERY = 30, 144, 8, 2
BEAT = 60 / BPM
BAR = 4 * BEAT
TAIL = 2.0
DUR = BARS * BAR
MIDIS = {
    'bass': (os.path.join(ROOT,'midi','bass_renegade_Fmin.mid'), -24),
    'keys': (os.path.join(ROOT,'midi','keys_synthetic_tremolo_Cmin.mid'), 0),
    'organ': (os.path.join(ROOT,'midi','organ_lofi_vinyl_Cmin.mid'), 0),
    'lead': (os.path.join(ROOT,'midi','lead_eighty_vibes_Gmin.mid'), 0),
    'arp': (os.path.join(ROOT,'midi','arp_cased_Am.mid'), 0),
    'calling': (os.path.join(ROOT,'midi','synth_calling_Gmin.mid'), 0),
    'salvation': (os.path.join(ROOT,'midi','pluck_salvation_Dbmin.mid'), 0),
    'within': (os.path.join(ROOT,'midi','synth_within_Bbmin.mid'), 0),
}
# Melodische Instrumente ("keys") bekommen ein Motiv aus dem Pool, fest pro Device, damit nicht alle gleich klingen
POOL = ['keys', 'lead', 'arp', 'calling', 'salvation', 'within']


def load_midi(kind):
    if kind == 'drums':   # LM-Drum: Kick 36, Snare 38, Hat zu 42, Clap 39
        pat = []
        for b in range(4):
            for s in range(16):
                t = b * 4 + s / 4
                if s in (0, 6, 8, 11): pat.append((t, 0.2, 36, 110))
                if s in (4, 12): pat.append((t, 0.2, 38, 105))
                if s == 12 and b % 2: pat.append((t, 0.2, 39, 90))
                if s % 2 == 0: pat.append((t, 0.1, 42, 70 + (s % 4 == 2) * 20))
        return pat, 16
    if kind == 'kick':    # Bass Drum 8: Kick auf jeder Zaehlzeit, letzte Takthaelfte mit Variation
        pat = []
        for b in range(4):
            for q in range(4):
                pat.append((b * 4 + q, 0.4, 36, 115))
            if b % 2: pat.append((b * 4 + 3.5, 0.3, 36, 90))
        return pat, 16
    path, tr = (os.path.join(ROOT, 'midi', kind + '.mid'), 0) if kind.startswith('own_') else MIDIS[kind]   # own_*: von der Seite hochgeladen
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
                notes.append((s / m.ticks_per_beat, (t - s) / m.ticks_per_beat, msg.note + tr + C.get('transpose', 0), v))
    off = np.floor(min(s for s, _, _, _ in notes) / 4) * 4           # Leertakte am Anfang entfernen
    notes = [(s - off, d, n, v) for s, d, n, v in notes]
    lb = max(4, int(np.ceil(max(s + d for s, d, _, _ in notes) / 4 - 1e-6)) * 4)
    return notes, lb


LOOP = C.get('loop')
if LOOP == 'vp_2' and not C.get('fixed_loop'):
    # Default-Stem pro Device wechseln (fest je Device), Vocal-Stem nur auf Wunsch
    import zlib
    LOOP = ['vp_1', 'vp_2', 'vp_3', 'vp_4', 'vp_5'][zlib.crc32(('s' + DEV).encode()) % 5]
    print('loop', LOOP)
if LOOP:
    LOOPLEN = 7.619048 if LOOP.startswith('vp') else 8.057324   # vp_*: Valley Pilgrim, 4 Takte bei 126 BPM
    if LOOP.startswith('own_'):   # eigenes Sample von der Seite: Laenge aus der Datei, Clip 8 Takte bei 126 BPM
        import wave
        w = wave.open(os.path.join(ROOT, 'loops', LOOP + '.wav')); LOOPLEN = w.getnframes() / w.getframerate()
    DUR = 2 * LOOPLEN if not LOOP.startswith('own_') else 8 * 240 / 126
    BAR = LOOPLEN / 4 if not LOOP.startswith('own_') else 240 / 126
    notes, lb = [], 16
else:
    import zlib
    kind = C['midi']
    if kind == 'keys' and not C.get('fixed_midi'):
        kind = POOL[zlib.crc32(('3' + DEV).encode()) % len(POOL)]
    print('midi', kind)
    C['_midi'] = kind
    notes, lb = load_midi(kind)
SEQ = []
k = 0
while notes and k * lb < BARS * 4:
    for s, d, n, v in notes:
        st = k * lb + s
        if st < BARS * 4:
            SEQ.append([st * BEAT, n, min(d, BARS * 4 - st) * BEAT, v])
    k += 1
CHANGES = [i * EVERY * BAR for i in range(1, BARS // EVERY)]

REC_JS = """
async ([seq, end, loop, loff]) => {
  const P = window.__aPluginsPlayer; const ctx = P.ctx; const R = P.router;
  let lsrc = null;
  if (loop) {
    const buf = await ctx.decodeAudioData(await (await fetch('../media/loops/' + loop + (/^(vp|own)/.test(loop) ? '.wav' : '.m4a'))).arrayBuffer());
    window.__loopBuf = buf;
    lsrc = ctx.createBufferSource(); lsrc.buffer = buf; lsrc.loop = true;
    if (!window.__lg) { window.__lg = ctx.createGain(); window.__lg.gain.value = 0.55; window.__lg.connect(P.device.node); }
    lsrc.connect(window.__lg);
  }
  const chunks = [];
  if (!window.__rn) {
  // Aufnahme startet sampelgenau an einem vorgegebenen Frame (gleicher Startpunkt wie der Loop)
  const code = `class R extends AudioWorkletProcessor{constructor(){super();this.on=false;this.at=-1;this.port.onmessage=e=>{if(typeof e.data==='number'){this.at=e.data;this.on=false}else{this.on=e.data;this.at=-1}};}
    process(i){const x=i[0];if(!x||!x.length)return true;const L=x[0],Rr=x[1]||x[0];
      if(this.at>=0){const off=this.at-currentFrame;if(off<L.length){const o=Math.max(0,off);this.port.postMessage([L.slice(o),Rr.slice(o)]);this.on=true;this.at=-1;}return true;}
      if(this.on)this.port.postMessage([L.slice(),Rr.slice()]);return true;}}
    registerProcessor('rec-proc',R);`;
  await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([code], {type: 'application/javascript'})));
  window.__rn = new AudioWorkletNode(ctx, 'rec-proc', {numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [2]});
  const mute = ctx.createGain(); mute.gain.value = 0;
  P.out.connect(window.__rn); window.__rn.connect(mute); mute.connect(ctx.destination);
  }
  const rn = window.__rn;
  rn.port.onmessage = (e) => chunks.push(e.data);
  window.__rec = { chunks };
  await new Promise(r => setTimeout(r, 300));
  const T0 = ctx.currentTime + 0.2;
  rn.port.postMessage(Math.round(T0 * ctx.sampleRate));
  if (lsrc) lsrc.start(T0, (loff || 0) % lsrc.buffer.duration);
  await new Promise(res => { const w = () => { if (ctx.currentTime >= T0) res(); else setTimeout(w, 1); }; w(); });
  const start = performance.now() - (ctx.currentTime - T0) * 1000; window.__t0 = start;
  const ev = [];
  for (const [t, n, d, v] of seq) { ev.push([t, 'on', n, v]); ev.push([t + Math.max(0.02, d - 0.004), 'off', n, 0]); }
  ev.sort((a, b) => a[0] - b[0] || (a[1] === 'off' ? -1 : 1));
  let i = 0; const held = new Map();
  await new Promise((res) => {
    const tick = () => {
      const now = (performance.now() - start) / 1000;
      while (i < ev.length && ev[i][0] <= now) {
        const [, k, n, v] = ev[i++];
        if (k === 'on') { R.press('seq', n, v); held.set(n, v); } else { R.release('seq', n); held.delete(n); }
      }
      if (window.__retrig) { window.__retrig = false; for (const [n, v] of held) { R.release('seq', n); R.press('seq', n, v); } }
      if (window.__sweep) { const s = window.__sweep; const x = Math.min(1, Math.max(0, (now - s.t0) / (s.t1 - s.t0)));
        for (const k of s.list) { const v = k.lo + (k.hi - k.lo) * (0.5 - 0.5 * Math.cos(2 * Math.PI * k.cyc * x + k.ph));
          if (Math.abs(v - (k.last ?? -1)) > 0.003) { P.device.setNormalized(k.id, v); k.last = v; } } }
      if (now < end) setTimeout(tick, 3); else res();
    };
    tick();
  });
  if (lsrc) { lsrc.stop(); lsrc.disconnect(); }
  rn.port.postMessage(false); await new Promise(r => setTimeout(r, 300));
  for (const n of held.keys()) R.release('seq', n);
  return 0;
}
"""


async def open_page(b):
    pg = await b.new_page(viewport={'width': 1440, 'height': 1300}, device_scale_factor=2)
    await pg.goto(f'http://127.0.0.1:{APP}/{DEV}/')
    await pg.wait_for_timeout(2500)
    bb = await pg.locator('.player-bar').bounding_box()
    await pg.mouse.click(bb['x'] + bb['width'] * 0.6, bb['y'] + bb['height'] / 2)
    for _ in range(60):
        if await pg.evaluate("()=>!!(window.__aPluginsPlayer&&window.__aPluginsPlayer.device&&window.__aPluginsPlayer.device.node)"):
            break
        await pg.wait_for_timeout(250)
    await pg.mouse.move(1, 1)
    await pg.wait_for_timeout(1500)
    for x, y in C.get('pre_clicks', []):
        await pg.mouse.click(x, y); await pg.wait_for_timeout(400)
    await pg.mouse.move(1, 1)
    return pg


def align_lag(x, sr, onsets, maxms=40):
    """Versatz (in Samples) zwischen erwarteten Notenanfaengen und dem Aufgenommenen schaetzen."""
    if len(onsets) < 2: return 0
    m = np.abs(x).mean(1)
    hop = int(sr * 0.0005)
    env = np.sqrt(np.convolve(m ** 2, np.ones(hop * 4) / (hop * 4), 'same'))[::hop]
    flux = np.maximum(0, np.diff(env, prepend=env[0]))
    best, bl = -1, 0
    for l in range(-int(maxms / 0.5), int(maxms / 0.5) + 1):
        idx = [int(round(o / 0.0005)) + l for o in onsets]
        sc = sum(flux[max(0, k - 2):k + 3].max() for k in idx if 0 <= k < len(flux) - 3)
        if sc > best: best, bl = sc, l
    return bl * hop


def sweep_val(k, x):
    return k['lo'] + (k['hi'] - k['lo']) * (0.5 - 0.5 * math.cos(2 * math.pi * k['cyc'] * x + k['ph']))


KNOBS_JS = """()=>{const out=[];for(const e of document.querySelectorAll('[role=slider],input[type=range],[class*=knob i],[class*=dial i],[class*=rotary i],canvas,svg')){
 const r=e.getBoundingClientRect();if(r.width<24||r.height<24||r.width>220||r.height>220)continue;
 const lab=((e.getAttribute('aria-label')||'')+' '+(e.title||'')+' '+((e.closest('[class]')||e).innerText||'')).toLowerCase().slice(0,80);
 out.push([r.x+r.width/2,r.y+r.height/2,r.width*r.height,lab])}return out}"""
PREF = ['cutoff', 'filter', 'reso', 'freq', 'tone', 'drive', 'mod', 'lfo', 'rate', 'depth', 'morph', 'timbre', 'vowel', 'formant', 'pulse', 'width', 'color', 'colour', 'size', 'decay', 'feedback', 'time']
AVOID = re.compile(r'vol|level|gain|output|master|out\b|tune|pitch|octave|glide|attack|release', re.I)


async def find_extra(pg, skip, want=2):
    """Weitere Regler fuer die Bewegung suchen: jeder muss genau einen stufenlosen Parameter aendern."""
    fr = [f for f in pg.frames if f != pg.main_frame]
    if not fr: return []
    fr = fr[0]
    el = await pg.query_selector('iframe.player-frame') or await pg.query_selector('iframe')
    fb = await el.bounding_box()
    sz = await fr.evaluate("()=>[innerWidth,innerHeight]")
    sc = fb['width'] / sz[0]
    ks = await fr.evaluate(KNOBS_JS)
    ks.sort(key=lambda k: (-max([1 if p in k[3] else 0 for p in PREF] + [0]), -k[2]))
    man = {p['id']: p for p in json.load(open(os.path.join(APLUGINS, 'site', 'play', 'devices', DEV + '.json'))).get('params', [])}
    snap = "()=>Object.fromEntries([...window.__aPluginsPlayer.device.normalized])"
    got, seen = [], {skip}
    for x, y, _, lab in ks[:24]:
        if len(got) >= want: break
        if AVOID.search(lab): continue
        px, py = fb['x'] + x * sc, fb['y'] + y * sc
        a = await pg.evaluate(snap)
        await pg.mouse.move(px, py); await pg.mouse.down(); await pg.mouse.move(px, py - 40, steps=6); await pg.mouse.up()
        await pg.mouse.move(1, 1); await pg.wait_for_timeout(250)
        c = await pg.evaluate(snap)
        diff = [k for k, v in c.items() if a.get(k) != v]
        for k in diff:
            await pg.evaluate(f"()=>window.__aPluginsPlayer.device.setNormalized({int(k)},{a[k]})")
        if len(diff) != 1: continue
        pid = int(diff[0]); mp = man.get(pid, {})
        if pid in seen or mp.get('stepped') or (mp.get('min', 0) <= -24 and mp.get('max', 0) <= 24): continue
        seen.add(pid); got.append([pid, float(a[diff[0]])])
    return got


async def find_param(pg, x, y):
    snap = "()=>Object.fromEntries([...window.__aPluginsPlayer.device.normalized])"
    a = await pg.evaluate(snap)
    await pg.mouse.move(x, y); await pg.mouse.down(); await pg.mouse.move(x, y - 30, steps=6); await pg.mouse.up()
    await pg.mouse.move(1, 1); await pg.wait_for_timeout(300)
    c = await pg.evaluate(snap)
    diff = [int(k) for k, v in c.items() if a.get(k) != v]
    return diff[0] if diff else None


NAMES_JS = "()=>{const f=[...document.querySelectorAll('iframe')][0];return null}"


async def lines(pg):
    fr = [f for f in pg.frames if f != pg.main_frame]
    if not fr: return []
    try:
        t = await asyncio.wait_for(fr[0].evaluate("()=>document.body.innerText"), 1.5)
    except Exception:
        return []
    return [x.strip() for x in t.split('\n') if x.strip()]


def new_name(old, new):
    import re
    cand = [x for x in new if x not in old and re.search('[A-Za-z]{2}', x) and 3 <= len(x) <= 28
            and not re.search(r'\d\s*(%|ms|hz|khz|db|ct|st)\b|%', x.lower()) and not x.endswith('.')]
    return max(cand, key=len).replace(' *', '') if cand else None


async def step(pg, i):
    """Naechster Sound: Element im iframe unter dem Punkt per DOM-Events ausloesen (robust gegen Screenshots)."""
    if (C.get('iselect') is not None or C.get('ilist') or C.get('modal')) and TARGETS:   # Preset-Menue im Device
        await menu_apply(pg, MENU[TARGETS[min(i, len(TARGETS) - 1)]]); await pg.wait_for_timeout(60)
        return
    if C.get('select'):   # Preset-Menue des Players
        await pg.evaluate("""(i)=>{const s=document.querySelector('.player-presets select');const n=s.options.length-1;
          s.value=String(i%n);s.dispatchEvent(new Event('change',{bubbles:true}))}""", i)
        await pg.wait_for_timeout(60)
        return
    x, y = C['next'] if 'next' in C else C['pads'][i % len(C['pads'])]
    n = 1
    if 'next' in C and TARGETS:
        tgt = TARGETS[min(i, len(TARGETS) - 1)]
        n = max(0, tgt - CUR.get(id(pg), 0)); CUR[id(pg)] = tgt
        if n == 0: return
    el = await pg.query_selector('iframe'); fb = await el.bounding_box()
    fr = [f for f in pg.frames if f != pg.main_frame][0]
    sz = await fr.evaluate("()=>[innerWidth,innerHeight]")
    s = fb['width'] / sz[0]
    fx, fy = (x - fb['x']) / s, (y - fb['y']) / s
    ok = await fr.evaluate("""([x,y])=>{const e=document.elementFromPoint(x,y);if(!e)return false;
      const o={bubbles:true,cancelable:true,clientX:x,clientY:y,pointerId:1,pointerType:'mouse',isPrimary:true,button:0,buttons:1};
      e.dispatchEvent(new PointerEvent('pointerover',o));e.dispatchEvent(new PointerEvent('pointerenter',o));
      e.dispatchEvent(new PointerEvent('pointerdown',o));e.dispatchEvent(new MouseEvent('mousedown',o));
      const u={...o,buttons:0};e.dispatchEvent(new PointerEvent('pointerup',u));e.dispatchEvent(new MouseEvent('mouseup',u));
      e.dispatchEvent(new MouseEvent('click',u));return e.tagName+'.'+(e.className||'')}""", [fx, fy])
    for _ in range(n - 1):   # weitere Klicks einzeln, der Bild-Durchgang ist nicht zeitkritisch
        await pg.wait_for_timeout(40)
        await fr.evaluate("""([x,y])=>{const e=document.elementFromPoint(x,y);if(!e)return;
          const o={bubbles:true,cancelable:true,clientX:x,clientY:y,pointerId:1,pointerType:'mouse',isPrimary:true,button:0,buttons:1};
          const u={...o,buttons:0};e.dispatchEvent(new PointerEvent('pointerdown',o));e.dispatchEvent(new MouseEvent('mousedown',o));
          e.dispatchEvent(new PointerEvent('pointerup',u));e.dispatchEvent(new MouseEvent('mouseup',u));e.dispatchEvent(new MouseEvent('click',u))}""", [fx, fy])
    await pg.wait_for_timeout(60)


TARGETS, CUR, SNAPS, ALLNAMES = [], {}, {}, []
SNAP_JS = "()=>{const d=window.__aPluginsPlayer.device;return {v:[...d.normalized],s:d.customState===undefined?null:d.customState}}"
APPLY_JS = """(p)=>{const d=window.__aPluginsPlayer.device;for(const [id,v] of p.v)d.setNormalized(id,v);
  if(p.s!==null){d.customState=p.s;d.node.port.postMessage({t:'state',state:p.s});d.toFrame({t:'cs',v:p.s});}}"""


async def apply_preset(pg, i):
    """Ton-Durchgang: gemerkten Preset-Zustand direkt setzen, ohne Klick-Verzoegerung."""
    await pg.evaluate(APPLY_JS, SNAPS[TARGETS[min(i, len(TARGETS) - 1)]])
GOOD = re.compile(r'pluck|plk|bass|\bbs\b|sub\b|stab', re.I)
BAD = re.compile(r'pad|drone|string|choir|ambient|atmo|evolv|sweep|texture|swell|noise|fx|drift|wash|dream|space|cloud|riddim|tearout|wobble|wob|growl|gate|gated|chop|stutter|glitch|rhythm|seq|trance|neuro|reese|step|random|crush|bitcrush', re.I)


async def check_next(pg):
    """Prueft, ob unter dem gespeicherten Punkt noch ein Weiter-Pfeil liegt, sonst neu suchen und speichern."""
    el = await pg.query_selector('iframe'); fb = await el.bounding_box()
    fr = [f for f in pg.frames if f != pg.main_frame][0]
    sz = await fr.evaluate("()=>[innerWidth,innerHeight]"); s = fb['width'] / sz[0]
    x, y = C['next']
    t = await fr.evaluate("""([x,y])=>{const e=document.elementFromPoint(x,y);if(!e)return '';
      return ((e.innerText||'')+' '+(e.getAttribute('aria-label')||'')+' '+(e.title||'')+' '+(e.disabled?'disabled':'')).trim()}""",
                          [(x - fb['x']) / s, (y - fb['y']) / s])
    if re.search(r'^[▶►›>❯→⏵▸⟩〉»⯈▼]|next|forward', t, re.I) and 'disabled' not in t:
        return
    if 'disabled' not in t:                  # Symbol ohne Text: per Klick pruefen, ob sich der Klang aendert
        snap = "()=>JSON.stringify([...window.__aPluginsPlayer.device.normalized])+JSON.stringify(window.__aPluginsPlayer.device.customState??null)"
        a = await pg.evaluate(snap); CUR[id(pg)] = 0; TARGETS.clear(); TARGETS.append(1)
        await step(pg, 0); await pg.wait_for_timeout(400); TARGETS.clear(); CUR.clear()
        if await pg.evaluate(snap) != a:
            return
    import autoconf
    nxt, label = await autoconf.find_next(pg)
    print('Weiter-Pfeil neu gesucht:', t, '->', nxt, label, flush=True)
    if nxt:
        C['next'] = nxt
        D = json.load(open(os.path.join(ROOT, 'devices.json'))); D[DEV]['next'] = nxt
        json.dump(D, open(os.path.join(ROOT, 'devices.json'), 'w'), indent=1, ensure_ascii=False)
    else:
        C.pop('next')


MENU = {}
from menu import MENU_JS, MENU_TABS_JS, MENU_CLICK_JS, MENU_SELECT_JS


MODAL_OPEN_JS = r"""(sel)=>{const b=document.querySelector(sel);if(b)b.click();return !!b}"""
MODAL_LIST_JS = r"""(sel)=>[...document.querySelectorAll(sel)].map(e=>((e.querySelector('b')||e).textContent||'').trim().slice(0,28))"""
MODAL_CLICK_JS = r"""([sel,j])=>{const e=document.querySelectorAll(sel)[j];if(e)e.click();return !!e}"""
MODAL_CLOSE_JS = r"""(sel)=>{const b=sel?document.querySelector(sel):null;if(b&&b.offsetParent)b.click();return true}"""


def iframe(pg):
    return [f for f in pg.frames if f != pg.main_frame][0]


async def menu_entries(pg):
    fr = iframe(pg)
    if C.get('modal'):   # Preset-Fenster: Knopf oeffnet es, Klick auf einen Eintrag laedt und schliesst
        m = C['modal']
        await fr.evaluate(MODAL_OPEN_JS, m['open']); await pg.wait_for_timeout(300)
        names = await fr.evaluate(MODAL_LIST_JS, m['item'])
        await fr.evaluate(MODAL_CLOSE_JS, m.get('close', '')); await pg.wait_for_timeout(150)
        return [{'modal': 1, 'j': j, 'name': n} for j, n in enumerate(names) if not m.get('skip') or j not in m['skip']]
    if C.get('iselect') is not None:
        return await fr.evaluate(MENU_JS, C['iselect'])
    first = await fr.evaluate(MENU_JS, None)
    nt = await fr.evaluate(MENU_TABS_JS)
    if not nt:
        return first
    out = []
    for t in range(nt):
        await fr.evaluate(MENU_CLICK_JS, ['tabs', t]); await pg.wait_for_timeout(150)
        for e in await fr.evaluate(MENU_JS, None):
            out.append({**e, 'tab': t})
    return out


async def menu_apply(pg, e):
    fr = iframe(pg)
    if 'modal' in e:
        m = C['modal']
        await fr.evaluate(MODAL_OPEN_JS, m['open']); await pg.wait_for_timeout(120)
        await fr.evaluate(MODAL_CLICK_JS, [m['item'], e['j']]); await pg.wait_for_timeout(120)
        await fr.evaluate(MODAL_CLOSE_JS, m.get('close', ''))
        return
    if 'sel' in e:
        await fr.evaluate(MENU_SELECT_JS, [e['sel'], e['j']])
    else:
        await fr.evaluate(MENU_JS, None)
        if e['tab'] >= 0:
            await fr.evaluate(MENU_CLICK_JS, ['tabs', e['tab']]); await pg.wait_for_timeout(120)
            await fr.evaluate(MENU_JS, None)
        await fr.evaluate(MENU_CLICK_JS, ['items', e['j']])


async def scan_presets(b, limit=96):
    """Klickt sich einmal durch die Presets, merkt sich die Namen und waehlt Pluck- und Bass-Sounds."""
    pg = await open_page(b)
    if C.get('iselect') is not None or C.get('ilist') or C.get('modal'):
        ents = await menu_entries(pg)
        names = []
        for k, e in enumerate(ents[:limit], 1):
            await menu_apply(pg, e); await pg.wait_for_timeout(250)
            SNAPS[k] = await pg.evaluate(SNAP_JS); MENU[k] = e
            names.append((k, e['name']))
        await pg.close()
        print('menue-presets', len(names), flush=True)
        if len(names) < 2:
            return []
        return pick_presets(names)
    await check_next(pg)
    if 'next' not in C:
        await pg.close(); return []
    await pg.close(); pg = await open_page(b)
    names, l0 = [], await lines(pg)
    for k in range(1, limit + 1):
        CUR[id(pg)] = k - 1
        TARGETS.clear(); TARGETS.append(k)
        await step(pg, 0); await pg.wait_for_timeout(150)
        l1 = await lines(pg); nm = new_name(l0, l1); l0 = l1
        SNAPS[k] = await pg.evaluate(SNAP_JS)
        if k > 1 and SNAPS[k] == SNAPS[1]: break           # einmal rum
        if k > 1 and SNAPS.get(1) == SNAPS[k]: break           # einmal rum
        names.append((k, nm))
    await pg.close(); CUR.clear(); TARGETS.clear()
    return pick_presets(names)


def pick_presets(names):
    pick = _pick(names)
    need = BARS // EVERY
    if not C.get('presets') and len(pick) < need:   # Presets ohne lesbaren Namen: gleichmaessig verteilt auffuellen, damit immer alle Wechsel stattfinden
        rest = [k for k, _ in names if k not in pick and all(SNAPS.get(k) != SNAPS.get(q) for q in pick)]
        if rest:
            st = max(1, len(rest) // (need - len(pick) + 1))
            pick = sorted(pick + rest[st - 1::st][:need - len(pick)])
        print('aufgefuellt', pick, flush=True)
    return sorted(pick) if len(pick) >= 2 else []


def _pick(names):
    ALLNAMES[:] = names
    if C.get('presets'):                                   # feste Auswahl aus der Review-Seite
        pick = [k for k in C['presets'] if k in SNAPS]
        print('presets', len(names), 'vorgegeben', [n for k, n in names if k in pick], flush=True)
        return pick
    need = BARS // EVERY
    if LOOP or C.get('midi') in ('drums', 'kick'):
        pick, seen = [], set()
        if len(names) >= 2 * need:   # ueber die ganze Liste verteilt, damit sich die Sounds deutlich unterscheiden
            step_ = len(names) / need
            names = [names[int(i * step_)] for i in range(need)] + names
        for k, nm in names:
            if nm and nm not in seen: pick.append(k); seen.add(nm)
            if len(pick) == need: break
        print('presets', len(names), 'gewaehlt', [n for k, n in names if k in pick], flush=True)
        return pick
    good = [k for k, nm in names if nm and GOOD.search(nm) and not BAD.search(nm)]
    ok = [k for k, nm in names if nm and not BAD.search(nm) and k not in good]
    need = BARS // EVERY
    seen, g2 = set(), []
    for k in good:
        nm = dict(names)[k]
        if nm not in seen: g2.append(k); seen.add(nm)
    good = g2
    ok = [k for k in ok if dict(names)[k] not in seen]
    pick = good[:need]
    if len(pick) < need:
        pick = sorted(pick + ok[:need - len(pick)])
    print('presets', len(names), 'gewaehlt', [n for k, n in names if k in pick], flush=True)
    return sorted(pick)


async def main():
    os.makedirs(OUT, exist_ok=True)
    meta = {'changes': [], 'sweep': None}
    async with async_playwright() as p:
        b = await p.chromium.launch(**BROWSER, headless=True, args=ARGS)
        print('browser offen', round(time.time() - T_START), 's', flush=True)
        if ('next' in C or C.get('iselect') is not None or C.get('ilist') or C.get('modal')) and not C.get('keep_order'):
            TARGETS.extend(await scan_presets(b))
            # fuer die Live-Vorschau der Seite: Preset-Zustaende merken
            json.dump({'names': ALLNAMES, 'snaps': {str(k): v for k, v in SNAPS.items()}}, open(f'{OUT}/snaps.json', 'w'))
        # 1) Ton
        pg = await open_page(b)
        sweep = None
        if 'knob' in C:
            pid = await find_param(pg, *C['knob'])
            if pid is not None:
                # Bewegung ohne Presets: Hauptregler hin und zurueck, dazu bis zu zwei weitere Regler versetzt
                lst = [{'id': pid, 'lo': C.get('lo', 0.08), 'hi': C.get('hi', 0.95), 'cyc': 1.5, 'ph': 0.0}]
                extra = C.get('extra')
                if extra is None:
                    extra = await find_extra(pg, pid)
                    D = json.load(open(os.path.join(ROOT, 'devices.json'))); D[DEV]['extra'] = extra
                    json.dump(D, open(os.path.join(ROOT, 'devices.json'), 'w'), indent=1, ensure_ascii=False)
                for j, (eid, c0) in enumerate(extra[:2]):
                    lst.append({'id': eid, 'lo': max(0.05, c0 - 0.35), 'hi': min(0.95, c0 + 0.35), 'cyc': [1.0, 2.0][j], 'ph': [1.6, 0.8][j]})
                print('sweep', lst, flush=True)
                sweep = {'list': lst, 't0': 0.5 * BAR, 't1': DUR}
                for k in lst:
                    await pg.evaluate(f"()=>window.__aPluginsPlayer.device.setNormalized({k['id']},{sweep_val(k, 0)})")
        names = []
        l0 = []
        if TARGETS and SNAPS:
            await apply_preset(pg, 0); await pg.wait_for_timeout(500)
        elif 'next' in C or 'pads' in C or C.get('select'):
            l0 = await lines(pg)
            await step(pg, 0); await pg.wait_for_timeout(500)
            l1 = await lines(pg); names.append(new_name(l0, l1)); l0 = l1
        await pg.evaluate(f"()=>{{window.__sweep={json.dumps(sweep) if sweep else 'null'}}}")
        has_presets = 'next' in C or 'pads' in C or C.get('select') or bool(TARGETS and MENU)
        END = DUR + (0.3 if LOOP else TAIL)
        if has_presets:
            # Jeder Preset-Abschnitt wird einzeln aufgenommen (Preset vorher in Ruhe setzen) und mit kurzer Blende verbunden.
            # So entstehen beim Wechsel keine Aussetzer.
            PRE, XF, G = 0.6, 0.03, 0.004   # Vorlauf, Blende, Blende endet 4 ms vor dem Taktwechsel
            bounds = [0.0] + CHANGES + [END]
            parts = []
            for i in range(len(bounds) - 1):
                s0, s1 = bounds[i], bounds[i + 1]
                t0 = max(0.0, s0 - PRE)
                if i > 0:
                    if TARGETS and SNAPS: await apply_preset(pg, i)
                    else: await step(pg, i)
                    await pg.wait_for_timeout(700)
                    l1 = await lines(pg); names.append(new_name(l0, l1)); l0 = l1
                seg = [[st - t0, n, d, v] for st, n, d, v in SEQ if st < s1 + XF and st + d > t0]
                seg = [[max(0.0, st), n, d + min(0.0, st), v] for st, n, d, v in seg]
                pname = dict(ALLNAMES).get(TARGETS[min(i, len(TARGETS) - 1)]) if TARGETS else None
                if pname and re.search(r'bass|sub\b|\bbs\b|808', pname, re.I):
                    # Bass-Presets: nur der tiefste Ton jedes Akkords, ins Bassregister gelegt (Bass-Sounds sind meist einstimmig)
                    low = {}
                    for st, n, d, v in seg:
                        k = round(st, 2)
                        if k not in low or n < low[k][1]: low[k] = [st, n, d, v]
                    seg = sorted(low.values())
                    top = max(n for _, n, _, _ in seg) if seg else 0
                    sh = 0
                    while top + sh > 55: sh -= 12
                    seg = [[st, n + sh, d, v] for st, n, d, v in seg]
                print('aufnahme', i, round(time.time() - T_START, 1), 's', flush=True)
                await pg.evaluate(REC_JS, [seg, (s1 - t0) + XF + (TAIL if i == len(bounds) - 2 and not LOOP else 0) * 0, LOOP, t0])
                sr_ = await pg.evaluate("()=>window.__aPluginsPlayer.ctx.sampleRate")
                au = await pg.evaluate("""()=>{const c=window.__rec.chunks;let n=0;for(const x of c)n+=x[0].length;
                    const L=new Float32Array(n),R=new Float32Array(n);let o=0;for(const x of c){L.set(x[0],o);R.set(x[1],o);o+=x[0].length;}
                    const toB=a=>{const u=new Uint8Array(a.buffer);let s='';for(let i=0;i<u.length;i+=0x8000)s+=String.fromCharCode.apply(null,u.subarray(i,i+0x8000));return btoa(s)};
                    return {L:toB(L),R:toB(R)}}""")
                x = np.stack([np.frombuffer(base64.b64decode(au['L']), np.float32), np.frombuffer(base64.b64decode(au['R']), np.float32)], 1).astype(np.float64)
                lag = align_lag(x, sr_, [st for st, _, _, _ in seg if st > 0.03]) if seg else 0
                print('abschnitt', i, 'versatz ms', round(1000 * lag / sr_, 1), flush=True)
                parts.append((t0, x, lag))
            # Unsichere Schaetzung (weiche Einsaetze, grosse Streuung): alle Abschnitte gleich verschieben statt einzeln
            lags = [l for _, _, l in parts]
            if lags and max(lags) - min(lags) > 0.025 * sr_:
                med = int(np.median(lags)); lags = [med] * len(lags)
                print('versatz unsicher, einheitlich', round(1000 * med / sr_, 1), 'ms', flush=True)
            shifted = []
            for (t0, x, _), lag in zip(parts, lags):
                if lag > 0: x = x[lag:]
                elif lag < 0: x = np.concatenate([np.zeros((-lag, 2)), x])
                shifted.append((t0, x))
            parts = shifted
            meta['changes'] = list(CHANGES)
            N = int(round(END * sr_)); nx = int(round(XF * sr_))
            fin = np.sin(np.linspace(0, np.pi / 2, nx)) ** 2
            out = np.zeros((N, 2))
            for i, (t0, x) in enumerate(parts):
                lo = 0 if i == 0 else int(round((bounds[i] - G) * sr_)) - nx
                hi = N if i == len(parts) - 1 else int(round((bounds[i + 1] - G) * sr_))
                a = lo - int(round(t0 * sr_))
                y = x[a:a + hi - lo]
                if len(y) < hi - lo: y = np.concatenate([y, np.zeros((hi - lo - len(y), 2))])
                w = np.ones(hi - lo)
                if i > 0: w[:nx] = fin
                if i < len(parts) - 1: w[-nx:] = w[-nx:] * fin[::-1]
                out[lo:hi] += y * w[:, None]
            out = out[:int(END * sr_)].astype(np.float32)
            audio = {'sr': sr_}
            L, R = out[:, 0], out[:, 1]
        else:
            run = asyncio.ensure_future(pg.evaluate(REC_JS, [SEQ, END, LOOP, 0]))
            await run
            audio = await pg.evaluate("""()=>{const c=window.__rec.chunks;let n=0;for(const x of c)n+=x[0].length;
                const L=new Float32Array(n),R=new Float32Array(n);let o=0;for(const x of c){L.set(x[0],o);R.set(x[1],o);o+=x[0].length;}
                const toB=a=>{const u=new Uint8Array(a.buffer);let s='';for(let i=0;i<u.length;i+=0x8000)s+=String.fromCharCode.apply(null,u.subarray(i,i+0x8000));return btoa(s)};
                return {sr:window.__aPluginsPlayer.ctx.sampleRate,L:toB(L),R:toB(R)}}""")
            L = np.frombuffer(base64.b64decode(audio['L']), np.float32)
            R = np.frombuffer(base64.b64decode(audio['R']), np.float32)
        np.stack([L, R], 1).tofile(f'{OUT}/audio.f32')
        await pg.close()
        # 2) Bild in frischer Seite, gleiche Schritte
        ctx2 = await b.new_context(viewport={'width': 1440, 'height': 1300}, device_scale_factor=2)
        CUR.clear()
        pg = await open_page(b)
        if sweep:
            for k in sweep['list']:
                await pg.evaluate(f"()=>window.__aPluginsPlayer.device.setNormalized({k['id']},{sweep_val(k, 0)})")
        if 'next' in C or 'pads' in C or C.get('select') or (TARGETS and MENU):
            await step(pg, 0); await pg.wait_for_timeout(500)
        if LOOP:
            await pg.evaluate('''async (loop)=>{const P=window.__aPluginsPlayer;const ctx=P.ctx;
              window.__loopBuf=await ctx.decodeAudioData(await (await fetch('../media/loops/'+loop+(/^(vp|own)/.test(loop)?'.wav':'.m4a'))).arrayBuffer());
              window.__g=ctx.createGain();window.__g.gain.value=0.55;window.__g.connect(P.device.node);
              window.__play=(t)=>{if(window.__src){window.__src.stop();window.__src.disconnect();}
                const s=ctx.createBufferSource();s.buffer=window.__loopBuf;s.loop=true;s.connect(window.__g);
                s.start(0,Math.max(0,t)%window.__loopBuf.duration);window.__src=s;};}''', LOOP)
        else:
            await pg.evaluate("()=>window.__aPluginsPlayer.ctx.suspend()")
        st = C['stage']
        clip = {'x': st[0], 'y': st[1], 'width': st[2], 'height': st[3]}
        n = int((DUR + (0 if LOOP else TAIL)) * FPS)
        held, ci = set(), 0
        for f in range(n):
            t = f / FPS
            js = ''
            if ci < len(meta['changes']) and t >= meta['changes'][ci]:
                await step(pg, ci + 1); ci += 1
            if sweep:
                x = min(1, max(0, (t - sweep['t0']) / (sweep['t1'] - sweep['t0'])))
                for k in sweep['list']:
                    js += f"P.device.setNormalized({k['id']},{sweep_val(k, x)});"
            want = {nn for (s0, nn, d, vv) in SEQ if s0 <= t < s0 + d}
            js += ''.join([f"P.router.release('seq',{k});" for k in held - want] + [f"P.router.press('seq',{k},100);" for k in want - held])
            held = want
            if LOOP:
                js += f"window.__play({t - 0.25});"
            if js:
                await pg.evaluate(f"()=>{{const P=window.__aPluginsPlayer;{js}}}")
            await pg.wait_for_timeout(250 if LOOP else 20)
            await pg.screenshot(path=f'{OUT}/f{f:05d}.png', clip=clip, timeout=120000)
            if CI and f % 30 == 0: print('bild', f, '/', n, round(time.time() - T_START), 's', flush=True)
        await b.close()
    if TARGETS and ALLNAMES:
        nm = dict(ALLNAMES); names = [nm.get(k) for k in TARGETS]
    meta.update({'sr': audio['sr'], 'sweep': sweep, 'dur': DUR, 'names': names,
                 'presets_all': ALLNAMES, 'presets_picked': TARGETS, 'midi': C.get('_midi'), 'loop': LOOP})
    json.dump(meta, open(f'{OUT}/meta.json', 'w'))
    print('done', DEV, meta['changes'], sweep, names)

async def scan_only():
    async with async_playwright() as p:
        b = await p.chromium.launch(**BROWSER, headless=True, args=ARGS)
        print('browser offen', round(time.time() - T_START), 's', flush=True)
        pick = await scan_presets(b) if 'next' in C else []
        await b.close()
    os.makedirs(OUT, exist_ok=True)
    json.dump({'all': ALLNAMES, 'picked': pick, 'midi': C.get('_midi'), 'loop': LOOP}, open(f'{OUT}/presets.json', 'w'))


if '--scan' in sys.argv:
    asyncio.run(scan_only())
else:
    asyncio.run(main())
