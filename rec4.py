import asyncio, json, base64, sys, os, numpy as np, mido
ROOT = os.path.dirname(os.path.abspath(__file__))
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
}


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
    path, tr = MIDIS[kind]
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
    lb = max(4, int(np.ceil(max(s + d for s, d, _, _ in notes) / 4 - 1e-6)) * 4)
    return notes, lb


LOOP = C.get('loop')
if LOOP:
    LOOPLEN = 8.057324
    DUR = 2 * LOOPLEN
    BAR = LOOPLEN / 4
    notes, lb = [], 16
else:
    notes, lb = load_midi(C['midi'])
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
async ([seq, end, loop]) => {
  const P = window.__aPluginsPlayer; const ctx = P.ctx; const R = P.router;
  let lsrc = null;
  if (loop) {
    const buf = await ctx.decodeAudioData(await (await fetch('../media/loops/' + loop + '.m4a')).arrayBuffer());
    window.__loopBuf = buf;
    lsrc = ctx.createBufferSource(); lsrc.buffer = buf; lsrc.loop = true;
    const g = ctx.createGain(); g.gain.value = 0.55; lsrc.connect(g); g.connect(P.device.node);
  }
  const chunks = [];
  const code = `class R extends AudioWorkletProcessor{constructor(){super();this.on=false;this.port.onmessage=e=>this.on=e.data;}
    process(i){const x=i[0];if(this.on&&x&&x.length){this.port.postMessage([x[0].slice(),(x[1]||x[0]).slice()]);}return true;}}
    registerProcessor('rec-proc',R);`;
  await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([code], {type: 'application/javascript'})));
  const rn = new AudioWorkletNode(ctx, 'rec-proc', {numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [2]});
  rn.port.onmessage = (e) => chunks.push(e.data);
  const mute = ctx.createGain(); mute.gain.value = 0;
  P.out.connect(rn); rn.connect(mute); mute.connect(ctx.destination);
  window.__rec = { chunks };
  await new Promise(r => setTimeout(r, 300));
  rn.port.postMessage(true);
  if (lsrc) lsrc.start();
  const start = performance.now(); window.__t0 = start;
  const ev = [];
  for (const [t, n, d, v] of seq) { ev.push([t, 'on', n, v]); ev.push([t + Math.max(0.02, d - 0.004), 'off', n, 0]); }
  ev.sort((a, b) => a[0] - b[0] || (a[1] === 'off' ? -1 : 1));
  let i = 0;
  await new Promise((res) => {
    const tick = () => {
      const now = (performance.now() - start) / 1000;
      while (i < ev.length && ev[i][0] <= now) {
        const [, k, n, v] = ev[i++];
        if (k === 'on') R.press('seq', n, v); else R.release('seq', n);
      }
      if (window.__sweep) { const s = window.__sweep; const x = Math.min(1, Math.max(0, (now - s.t0) / (s.t1 - s.t0)));
        const v = s.lo + (s.hi - s.lo) * x * x * (3 - 2 * x); if (Math.abs(v - (s.last ?? -1)) > 0.003) { P.device.setNormalized(s.id, v); s.last = v; } }
      if (now < end) setTimeout(tick, 3); else res();
    };
    tick();
  });
  if (lsrc) lsrc.stop();
  rn.port.postMessage(false); await new Promise(r => setTimeout(r, 300));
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
    cand = [x for x in new if x not in old and re.search('[A-Za-z]{2}', x) and len(x) <= 32
            and not re.fullmatch(r'[-+0-9.,% ]*(ms|hz|khz|db|ct|st|s|%)?', x.lower())]
    return cand[0].replace(' *', '') if cand else None


async def step(pg, i):
    """Naechster Sound: Element im iframe unter dem Punkt per DOM-Events ausloesen (robust gegen Screenshots)."""
    x, y = C['next'] if 'next' in C else C['pads'][i % len(C['pads'])]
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
    await pg.wait_for_timeout(60)


async def main():
    os.makedirs(OUT, exist_ok=True)
    meta = {'changes': [], 'sweep': None}
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=('/usr/bin/google-chrome' if os.path.exists('/usr/bin/google-chrome') else None), headless=True,
                                    args=['--autoplay-policy=no-user-gesture-required','--enable-unsafe-swiftshader','--use-angle=swiftshader','--ignore-gpu-blocklist'])
        # 1) Ton
        pg = await open_page(b)
        sweep = None
        if 'knob' in C:
            pid = await find_param(pg, *C['knob'])
            if pid is not None:
                sweep = {'id': pid, 'lo': C.get('lo', 0.12), 'hi': C.get('hi', 0.9), 't0': BAR, 't1': 6 * BAR}
                await pg.evaluate(f"()=>window.__aPluginsPlayer.device.setNormalized({pid},{sweep['lo']})")
        names = []
        if 'next' in C or 'pads' in C:
            l0 = await lines(pg)
            await step(pg, 0); await pg.wait_for_timeout(500)
            l1 = await lines(pg); names.append(new_name(l0, l1)); l0 = l1
        await pg.evaluate(f"()=>{{window.__sweep={json.dumps(sweep) if sweep else 'null'}}}")
        run = asyncio.ensure_future(pg.evaluate(REC_JS, [SEQ, DUR + (0.3 if LOOP else TAIL), LOOP]))
        while await pg.evaluate("()=>window.__t0===undefined"):
            await asyncio.sleep(0.005)
        if 'next' in C or 'pads' in C:
            for i, c in enumerate(CHANGES):
                while True:
                    now = await pg.evaluate("()=>(performance.now()-window.__t0)/1000")
                    if now >= c - 0.03: break
                    await asyncio.sleep(min(0.05, max(0.002, c - 0.03 - now - 0.01)))
                await step(pg, i + 1)
                meta['changes'].append(await pg.evaluate("()=>(performance.now()-window.__t0)/1000"))
                l1 = await lines(pg); names.append(new_name(l0, l1)); l0 = l1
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
        await b.close() if False else None
        pg = await open_page(b)
        if sweep:
            await pg.evaluate(f"()=>window.__aPluginsPlayer.device.setNormalized({sweep['id']},{sweep['lo']})")
        if 'next' in C or 'pads' in C:
            await step(pg, 0); await pg.wait_for_timeout(500)
        if LOOP:
            await pg.evaluate('''async (loop)=>{const P=window.__aPluginsPlayer;const ctx=P.ctx;
              window.__loopBuf=await ctx.decodeAudioData(await (await fetch('../media/loops/'+loop+'.m4a')).arrayBuffer());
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
                v = sweep['lo'] + (sweep['hi'] - sweep['lo']) * x * x * (3 - 2 * x)
                js += f"P.device.setNormalized({sweep['id']},{v});"
            want = {nn for (s0, nn, d, vv) in SEQ if s0 <= t < s0 + d}
            js += ''.join([f"P.router.release('seq',{k});" for k in held - want] + [f"P.router.press('seq',{k},100);" for k in want - held])
            held = want
            if LOOP:
                js += f"window.__play({t - 0.25});"
            if js:
                await pg.evaluate(f"()=>{{const P=window.__aPluginsPlayer;{js}}}")
            await pg.wait_for_timeout(250 if LOOP else 20)
            await pg.screenshot(path=f'{OUT}/f{f:05d}.png', clip=clip)
        await b.close()
    meta.update({'sr': audio['sr'], 'sweep': sweep, 'dur': DUR, 'names': names})
    json.dump(meta, open(f'{OUT}/meta.json', 'w'))
    print('done', DEV, meta['changes'], sweep, names)

asyncio.run(main())
