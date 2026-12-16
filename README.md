# nxs-clips

Automatische Kurzvideos (hochkant, 1080x1920) für die NXS-Devices aus [audiotool/a-plugins](https://github.com/audiotool/a-plugins).

Privat: enthält die Lizenzschrift ES Build und lizenzierte MIDI-Files.

## Ablauf pro Device

1. `rec4.py <device> <takeordner>`: öffnet die Device-Seite aus a-plugins in headless Chrome, spielt MIDI (oder einen Loop bei Effekten) ins Device, wechselt alle 2 Takte das Preset, nimmt den Ton echtzeitig über ein AudioWorklet auf und rendert danach die Bilder Frame für Frame.
2. `level.py`: gleicht die Lautstärke pro Preset-Abschnitt an, dann statischer Gain auf -13,6 LUFS plus Limiter. Kein dynamisches loudnorm.
3. `cut4.py <device> <takeordner> <ausgabe>`: schneidet den Clip. Erst das ganze Device, dann Zoom auf die Stelle, an der sich etwas tut, darunter Name und "by <Bauer>". Am Ende die Karte "NXS DEVICES / New on Audiotool / audiotool.com/a-plugins".

## Benutzung

```
./setup.sh                 # einmal pro frischer Umgebung
./run.sh cascade reese     # rendert nach out/nxs_<device>_v<N>_hochkant.mp4
```

a-plugins wird nach `../a-plugins` geklont, falls nicht vorhanden (oder Pfad über `APLUGINS=` setzen). Die Seite wird lokal auf Port 8095 ausgeliefert.

## Konfiguration

- `devices.json`: pro Device MIDI-Spur (`bass`, `keys`, `organ`, Drums) oder `loop` für Effekte, Position der Preset-Pfeile oder Pads, Knopf für Sweeps, Ausschnitt des Devices auf der Seite (Viewport 1440x1300).
- `info.json`: Anzeigename, Typ und Bauer.
- Presets in einem eigenen Fenster des Devices (z. B. BRACHINSKI): `modal` mit `open` (Knopf, der das Fenster oeffnet), `item` (Eintraege) und optional `close`, dazu `presets` als 1-basierte Nummern der Eintraege.
- `arrows.py`: Hilfsskript, um Preset-Pfeile automatisch zu finden.

Neue Devices brauchen derzeit einen Eintrag in beiden Dateien. Geplant: das automatisch aus den Manifesten in `a-plugins/site/play/devices/` ableiten.

## Täglicher Lauf

`daily.py` holt a-plugins, vergleicht die Version jedes Plugins (Feld `version` im Manifest) mit `state.json` und rendert neue oder geänderte Plugins (höchstens `MAX`, Standard 8). Die Hälfte davon sind immer die neuesten Plugins (Feld `data-created` auf der a-plugins-Übersicht `site/plugins/index.html`), der Rest ausgewogen zwischen Instrumenten und Effekten. Neue Devices richtet `autoconf.py` selbst ein:

- Name, Typ und Bauer aus der Device-Seite
- Bildausschnitt aus `.player-box`
- Sound wechseln über das Preset-Menü, sonst über einen gefundenen "weiter"-Pfeil, sonst über einen Regler-Sweep
- Instrumente bekommen MIDI passend zum Typ, Effekte den ersten Loop der Seite

Ergebnis: `review/clips.json` (Liste für die Review-Seite), Videos und Poster in `review/clips` und `review/posters` (nicht im Repo), `out/new.json` (was neu ist). Audiotools eigene Devices bleiben draußen, außer mit `INCLUDE_AUDIOTOOL=1`.

Review-Seite: https://claude.ai/artifact/CGsH3FgwRrkVEgrv3LpNgU (Artifact-Slug `5b4baa73-693d-497e-bcd7-906125674c6d`). `review/index.html` ist ihr Quelltext.

## Review-Seite in Google Workspace (ab v2.0)

Link (nur mit Audiotool-Konto): https://script.google.com/a/macros/audiotool.com/s/AKfycbyQ40GYfsKGdsfqLY_8y06oLoRYLtqMjFqIWIzC7dKfeE8xx72HHZqOjhPkVG2q2adPkg/exec

Quelltext: `gapp/Code.gs` und `gapp/Index.html` (Apps-Script-Projekt von Snad). Ab v2.10 laedt `Code.gs` die Seite aus der neuesten `nxs-page.html` im Ordner "NXS Clips" (Datei muss Snad gehoeren, also per Drive-Connector hochgeladen). Aenderungen an `gapp/Index.html` gehen damit ohne neues Deployment live: Datei als `nxs-page.html` hochladen, die alte in den Papierkorb. Fehlt die Datei, nimmt die Seite die eingebaute Index.html. Daten im Drive-Ordner "NXS Clips":
- `nxs-catalog.json`: schreibt die Pipeline (neue Datei pro Lauf, alte in den Papierkorb), enthält Clips mit Drive-Datei-ID, `rendered_t` und `done`-Notizen.
- `nxs-review.json`: schreibt nur die Seite (Status, Änderungswünsche, Render-Wünsche `render` mit Zeitstempel `t`, Captions, Protokoll). Ein Render-Wunsch ist offen, solange `render.t` größer als `rendered_t` im Katalog ist.
- Ordner `Werkstatt` und `Approved` mit den Videos. Approve verschiebt die Datei, neben jedem approvten Video legt die Seite eine Textdatei mit der Caption (gleicher Name, .txt).

### Täglicher Abgleich mit der Google-Seite

`drive_sync.py` verbindet die Pipeline mit der Seite. Der Katalog im Repo (`gapp/nxs-catalog.json`) ist die maßgebliche Kopie, nur die Pipeline schreibt ihn. Ablauf: `prep` (Render-Wünsche aus nxs-review.json übernehmen, FORCE-Liste), `daily.py`, `build` (Drive-Kopien unter 2,9 MB, Upload-Liste), Upload per Drive-Connector, `finalize` (neuer Katalog, alte Datei-IDs zum Wegwerfen). Details im Kopf von drive_sync.py.

## Thumbnails und Captions für approvte Clips (ab 16.12.2026)

Zu jedem approvten Clip legt der tägliche Lauf ein Thumbnail und eine Caption-Datei für Instagram, TikTok und YouTube in den Ordner Approved (`extras.py`, Ablauf im Kopf der Datei, Stand in `gapp/extras.json`).

- Thumbnail (`thumb2.py`): Device-UI vollflächig (scharfer Screenshot der Device-Seite, 9:16-Ausschnitt an der farbigsten Stelle). Unten links ein Feld in der Akzentfarbe des Devices, y 1320 bis 1563 (im 3:4- und 4:5-Bereich): Name groß in ES Build Bold (schwarz), darunter "by <Bauer>" in Sometype Mono (weiß, bei hellen Farben schwarz), "NXS DEVICES" klein (28) schwarz direkt unten rechts an der Kante. Vorlage: Nitida_Organ_v1_thumb.jpg.
- Captions: Instagram mit "Link in bio.", TikTok ohne, YouTube mit Titel "<Name> by <Bauer> | New on Audiotool" und Links auf https://www.audiotool.com/nxs-plugins/<id>/ und https://www.audiotool.com/a-plugins/.
- Clips, die schon vor dem 16.12. approved waren, stehen als `legacy` in `gapp/extras.json` und bleiben unverändert.

## Captions

Die Caption eines Clips besteht nur aus festen Bausteinen (Name, "by" Anzeigename, Link, Hashtags) und der Originalbeschreibung des Bauers aus `a-plugins/scripts/catalog.json` (Feld `description`, kommt von Audiotool), 1:1 übernommen. Nicht der Seitentext `<p class="lede">` von a-plugins, der ist umgeschrieben. Kein selbst formulierter Text. Fehlt die Beschreibung, bleibt die Caption ohne Beschreibung und der Lauf meldet es. `daily.py` setzt die Captions bei jedem Lauf neu. Snad braucht die Texte immer für Instagram (mit "link in bio"), TikTok (ohne) und YouTube (Titel plus Beschreibung mit Link zur Device-Seite).

## Bauer-Namen

Im Clip und in der Caption steht der Anzeigename von audiotool.com/user/<handle>, nicht der Anmeldename aus a-plugins. Zuordnung in `authors.json`, Code in `authors.py`. Die Shell erreicht audiotool.com nicht: `python3 authors.py missing` listet Handles ohne Eintrag, den Namen per WebFetch holen und mit `python3 authors.py set <handle> <Name>` eintragen, vor `daily.py`.

## Sounds (MIDI und Loops)

Alle MIDI-Spuren und Loops stehen in `sounds.py`. Neue Sounds kommen von Snad (Splice, Audiotool), Claude komponiert keine eigenen.

Neue Files aufnehmen: `python3 add_sounds.py <Dateien>`. Der Zweck kommt aus dem Dateinamen (Splice-Schema `<Pack>_<BPM>_<Beschreibung>_<Tonart>`):
- MIDI mit drum, beat, perc, groove, kit, hat oder top: Drums. Mit bass, 808, sub oder reese: Bass (wird automatisch in die Lage A1 bis G#2 oktaviert). Sonst Keys (Synth, Arp, Lead, Chords, Pad ...).
- Name auf der Seite: Rolle aus dem Namen plus Rest plus Tonart, z. B. `SO_TH_125_bass_synth_acid_Cmin.mid` wird "Bass (Acid, C minor)".
- Audio-Dateien sind Loops fuer Effekte, brauchen die BPM im Namen, werden nach `loops/lp_*.wav` umgewandelt und in `loops/index.json` eingetragen. Nur Loops mit ganzen Takten (1, 2, 4, 8, 16) kommen in den Pool.

Neue Devices bekommen ohne festen Wunsch die am wenigsten benutzte Spur ihres Pools, gemerkt in `sounds_picks.json`. Devices aus `sounds_legacy.json` (vor Dez. 2026 gerendert) behalten ihre alte Spur.

Danach:
1. `python3 sounds.py check` (Uebersicht) und `python3 sounds.py js`, die Zeilen `const MIDI=` und `const LOOPS=` in `gapp/Index.html` und `gapp/Live.html` ersetzen.
2. `python3 make_previews.py` und die neuen Dateien aus `out/previews/` in den Drive-Ordner fuer Vorhoer-Dateien laden, `python3 live_export.py` und `out/live/live__notes.json` in den Ordner Live.
3. `gapp/Index.html` als `nxs-page.html` und `gapp/Live.html` als `nxs-live.html` in den Ordner "NXS Clips" laden (alte Datei in den Papierkorb).
