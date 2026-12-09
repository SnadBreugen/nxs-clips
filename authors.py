"""authors.py: Anzeigenamen der Bauer (audiotool.com/user/<handle>) statt Anmeldenamen.

a-plugins kennt nur den Anmeldenamen (handle). Der Anzeigename steht auf der Profilseite
und wird in authors.json gepflegt ({"<handle>": "<Anzeigename>"}). Die Shell erreicht
audiotool.com nicht, darum holt die taegliche Aufgabe fehlende Namen per WebFetch.

  python3 authors.py missing           # Handles aus a-plugins ohne Eintrag (eine Zeile pro Handle)
  python3 authors.py set <handle> <Anzeigename>
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(ROOT, 'authors.json')
APLUGINS = os.environ.get('APLUGINS', os.path.join(ROOT, '..', 'a-plugins'))


def load():
    try:
        return json.load(open(FILE))
    except Exception:
        return {}


def display(handle):
    return load().get(handle) or handle


def handles():
    out = set()
    try:
        for p in json.load(open(os.path.join(APLUGINS, 'scripts', 'catalog.json')))['plugins']:
            if p.get('author'):
                out.add(p['author'])
    except Exception:
        pass
    try:
        for v in json.load(open(os.path.join(ROOT, 'info.json'))).values():
            if v.get('by'):
                out.add(v['by'])
    except Exception:
        pass
    return out


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'missing'
    if cmd == 'missing':
        A = load()
        for h in sorted(handles() - set(A)):
            print(h)
    elif cmd == 'set':
        A = load()
        A[sys.argv[2]] = ' '.join(sys.argv[3:])
        json.dump(dict(sorted(A.items())), open(FILE, 'w'), indent=1, ensure_ascii=False)
        print(sys.argv[2], '->', A[sys.argv[2]])
