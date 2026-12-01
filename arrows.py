import asyncio, json, sys
from playwright.async_api import async_playwright
DEVS = sys.argv[1].split(',')
JS = """()=>{const out=[];for(const e of document.querySelectorAll('*')){const t=(e.innerText||'').trim();const a=((e.getAttribute('aria-label')||'')+' '+(e.title||'')).toLowerCase();
 if(e.children.length>1)continue; if(['▶','►','›','>','❯','→','⏵','▸','⟩'].includes(t)||/next|forward/.test(a)){const r=e.getBoundingClientRect();if(r.width>0&&r.width<120)out.push([t||a,r.x,r.y,r.width,r.height])}}return out}"""
async def main():
    res={}
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True)
        for d in DEVS:
            pg=await b.new_page(viewport={'width':1440,'height':1300})
            await pg.goto(f'http://127.0.0.1:8095/{d}/'); await pg.wait_for_timeout(2500)
            fr=[f for f in pg.frames if f!=pg.main_frame]
            el=await pg.query_selector('iframe'); fb=await el.bounding_box()
            sz=await fr[0].evaluate("()=>[innerWidth,innerHeight]")
            s=fb['width']/sz[0]
            items=await fr[0].evaluate(JS)
            res[d]=[[t,round(fb['x']+(x+w/2)*s),round(fb['y']+(y+h/2)*s)] for t,x,y,w,h in items]
            print(d,res[d][:6],flush=True)
            await pg.close()
        await b.close()
asyncio.run(main())
