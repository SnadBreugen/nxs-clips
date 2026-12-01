# nxs-clips

Automatische Kurzvideos (hochkant, 1080x1920) für die NXS-Devices aus [audiotool/a-plugins](https://github.com/audiotool/a-plugins).

Privat: enthält die Lizenzschrift ES Build und lizenzierte MIDI-Files.

## Ablauf pro Device

1. `rec4.py <device> <takeordner>`: öffnet die Device-Seite aus a-plugins in headless Chrome, spielt MIDI (oder einen Loop bei Effekten) ins Device, wechselt alle 2 Takte das Preset, nimmt den Ton echtzeitig über ein AudioWorklet auf und rendert danach die Bilder Frame für Frame.
2. `level.py`: gleicht die Lautstärke pro Preset-Abschnitt an, dann statischer Gain auf -13,6 LUFS plus Limiter. Kein dynamisches loudnorm.
3. `cut4.py <device> <takeordner> <ausgabe>`: schneidet den Clip. Erst das ganze Device, dann Zoom auf die Stelle, an der sich etwas tut, darunter Name und "by <Bauer>". Am Ende die Karte "NXS DEVICES / New on Audiotool / audiotool.github.io/a-plugins".

## Benutzung

```
./setup.sh                 # einmal pro frischer Umgebung
./run.sh cascade reese     # rendert nach out/nxs_<device>_v<N>_hochkant.mp4
```

a-plugins wird nach `../a-plugins` geklont, falls nicht vorhanden (oder Pfad über `APLUGINS=` setzen). Die Seite wird lokal auf Port 8095 ausgeliefert.

## Konfiguration

- `devices.json`: pro Device MIDI-Spur (`bass`, `keys`, `organ`, Drums) oder `loop` für Effekte, Position der Preset-Pfeile oder Pads, Knopf für Sweeps, Ausschnitt des Devices auf der Seite (Viewport 1440x1300).
- `info.json`: Anzeigename, Typ und Bauer.
- `arrows.py`: Hilfsskript, um Preset-Pfeile automatisch zu finden.

Neue Devices brauchen derzeit einen Eintrag in beiden Dateien. Geplant: das automatisch aus den Manifesten in `a-plugins/site/play/devices/` ableiten.
