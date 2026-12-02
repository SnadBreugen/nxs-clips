"""merge_presets.py: Presetlisten aus S/<id>/presets.json bzw. T/<id>/meta.json in review/clips.json uebernehmen."""
import json, os
ROOT = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(ROOT, 'devices.json')))
P = os.path.join(ROOT, 'review', 'clips.json')
clips = json.load(open(P))
for c in clips:
    d = c['id']; C = D.get(d, {})
    src = None
    for f in (os.path.join(ROOT, 'T', d, 'meta.json'), os.path.join(ROOT, 'S', d, 'presets.json')):
        if os.path.exists(f):
            j = json.load(open(f)); src = j
            if 'presets_all' in j: j = {'all': j['presets_all'], 'picked': j['presets_picked'], 'midi': j.get('midi'), 'loop': j.get('loop')}
            src = j; break
    c['loop'] = ((src or {}).get('loop') if C.get('loop') and src and src.get('loop') else C.get('loop'))
    c['sweep'] = 'knob' in C
    c['fx'] = C.get('space', True) is not False
    if src:
        c['presets_all'] = src.get('all') or []
        pk = C.get('presets') or src.get('picked') or []
        if not pk and c['presets_all'] and C.get('midi') in ('drums', 'kick'):
            pk = [k for k, _ in c['presets_all'][:4]]
        c['presets_picked'] = pk
        c['midi'] = C.get('midi') if C.get('fixed_midi') or C.get('midi') != 'keys' else (src.get('midi') or C.get('midi'))
    else:
        c['midi'] = C.get('midi')
json.dump(clips, open(P, 'w'), indent=1, ensure_ascii=False)
print(sum(1 for c in clips if c.get('presets_all')), 'mit Presetliste')
