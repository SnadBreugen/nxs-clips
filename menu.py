"""menu.py: Presets aus der Oberflaeche des Devices (Auswahlmenue oder Button-Liste), gemeinsam fuer rec4 und autoconf."""
# Presets aus dem Device selbst: Auswahlmenue (select) oder Liste von Buttons unter einer "Preset"-Ueberschrift
MENU_JS = r"""(k)=>{
 const txt=e=>(e.textContent||'').trim();
 if(k!==null&&k!==undefined){const s=document.querySelectorAll('select')[k];if(!s)return [];
   return [...s.options].map((o,j)=>({sel:k,j,name:txt(o)})).filter(e=>!/^(load|select|choose|--|\u2014|preset)/i.test(e.name)&&e.name)}
 const head=[...document.querySelectorAll('*')].find(e=>e.children.length<=1&&/preset|program|\bkits?\b/i.test(txt(e))&&txt(e).length<40&&!['SCRIPT','STYLE'].includes(e.tagName));
 if(!head)return [];
 let p=head;for(let n=0;n<6&&p.parentElement;n++){p=p.parentElement;if(p.querySelectorAll('button,[role=option],li').length>=6)break}
 const els=[...p.querySelectorAll('button,[role=option],li')].filter(e=>txt(e)&&txt(e).length<40&&!/^[\u25c0\u25b6<>\u2039\u203a]$|learn|^gm$|^\?$/i.test(txt(e)));
 const g={};for(const e of els){const c=e.tagName+'|'+(typeof e.className==='string'?e.className.replace(/(bg|text|border|shadow|font)-[^ ]+/g,''):'');(g[c]=g[c]||[]).push(e)}
 const groups=Object.entries(g).filter(([c,a])=>a.length>=2);
 const tabs=groups.find(([c,a])=>a.every(e=>/\(\d+\)$/.test(txt(e))));
 const items=groups.filter(x=>x!==tabs).sort((a,b)=>b[1].length-a[1].length)[0];
 if(!items||items[1].length<3)return [];
 window.__menu={tabs:tabs?tabs[0]:null,items:items[0]};
 return items[1].map((e,j)=>({tab:-1,j,name:txt(e).replace(/#\d+$/,'').trim()}))}"""
MENU_TABS_JS = r"""()=>{const m=window.__menu;if(!m||!m.tabs)return 0;return [...document.querySelectorAll('button,[role=option],li')].filter(e=>(e.tagName+'|'+(typeof e.className==='string'?e.className.replace(/(bg|text|border|shadow|font)-[^ ]+/g,''):''))===m.tabs).length}"""
MENU_CLICK_JS = r"""([kind,j])=>{const m=window.__menu;const sig=e=>e.tagName+'|'+(typeof e.className==='string'?e.className.replace(/(bg|text|border|shadow|font)-[^ ]+/g,''):'');
 const el=[...document.querySelectorAll('button,[role=option],li')].filter(e=>sig(e)===m[kind])[j];if(!el)return false;
 const r=el.getBoundingClientRect(),o={bubbles:true,cancelable:true,clientX:r.x+r.width/2,clientY:r.y+r.height/2,pointerId:1,pointerType:'mouse',isPrimary:true,button:0,buttons:1};
 el.dispatchEvent(new PointerEvent('pointerdown',o));el.dispatchEvent(new MouseEvent('mousedown',o));const u={...o,buttons:0};
 el.dispatchEvent(new PointerEvent('pointerup',u));el.dispatchEvent(new MouseEvent('mouseup',u));el.dispatchEvent(new MouseEvent('click',u));return true}"""
MENU_SELECT_JS = r"""([k,j])=>{const s=document.querySelectorAll('select')[k];s.selectedIndex=j;s.dispatchEvent(new Event('input',{bubbles:true}));s.dispatchEvent(new Event('change',{bubbles:true}));return true}"""



SELECT_FIND_JS = r"""()=>{const s=[...document.querySelectorAll('select')];return s.findIndex(x=>x.options.length>2&&/preset|program|patch|\bkits?\b/i.test((x.options[0]||{}).textContent||''))}"""
WORDS_JS = r"""()=>/preset|program|\bkits?\b/i.test(document.body.innerText||'')"""
