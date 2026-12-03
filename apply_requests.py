"""apply_requests.py <requests.json>

Uebernimmt die "Re-render"-Wuensche aus der Review-Seite in devices.json.
requests.json: {"<device>": {"fx": true, "midi": "arp" | "loop": "drums", "presets": [12, 30, 31, 40]}}
Gibt die Device-Liste fuer FORCE aus.
"""
import json, os, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(ROOT, 'devices.json')
D = json.load(open(P))
R = json.load(open(sys.argv[1]))
for d, r in R.items():
    if d not in D: continue
    C = D[d]
    if 'fx' in r: C['space'] = bool(r['fx'])
    own = lambda v: 'own_' + v[4:] if str(v).startswith('own:') else v   # eigene Datei von der Seite (own:<Drive-ID>)
    if r.get('midi') and 'loop' not in C: C['midi'] = own(r['midi']); C['fixed_midi'] = True
    if r.get('loop') and 'loop' in C: C['loop'] = own(r['loop']); C['fixed_loop'] = True
    if r.get('presets'): C['presets'] = [int(k) for k in r['presets']]
json.dump(D, open(P, 'w'), indent=1, ensure_ascii=False)
print(','.join(d for d in R if d in D))
