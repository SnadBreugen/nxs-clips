// NXS clip review, Google Workspace Web-App (v2.6)
// Daten: nxs-catalog.json (schreibt die Render-Pipeline), nxs-review.json (schreibt nur diese Seite)
// Clips: Ordner Approved im Drive-Ordner "NXS Clips", Werkstatt im eigenen Ordner "NXS Werkstatt (intern)"
// Neu-Marken: ein Clip gilt als neu, bis der Besitzer der Seite ihn abgespielt hat (seen_t)

const ROOT = '1-Lj_BPZBACb1CPxMXLP-w5O8wrmOQzP9';
const WERK = '1JafLFJh-OjYKKSMVVTwAds_8ZJRRt037';
const APPR = '10Ey_HKYQxC3mLfsO6nEfXFr_iFF906dS';
const REVIEW = '1nfckXZKuraF-SB68liU0F7NK9yr1AK7A';
const PREV = '1c66mw6B4ivK2-4-S4_Cxal88cMAsxkAM'; // Vorhoer-Dateien fuer Stems und MIDI (im Ordner NXS Werkstatt (intern))
const LIVE = '1yeWpkYmyQBLMzNc-hNCKMhcJox5ZjZSl'; // Dateien fuer die Live-Vorschau (Player, Devices, Noten, Presets)
const SEEN_BASE = 1796200000000; // alles, was vor v2.1 gerendert wurde, gilt als gesehen

function doGet(e) {
  if (e && e.parameter && e.parameter.live) {
    const t = HtmlService.createTemplateFromFile('Live');
    t.id = String(e.parameter.live).replace(/[^a-z0-9-]/g, '');
    t.url = ScriptApp.getService().getUrl();
    return t.evaluate().setTitle('NXS live preview').addMetaTag('viewport', 'width=device-width, initial-scale=1');
  }
  return HtmlService.createHtmlOutputFromFile('Index')
    .setTitle('NXS clip review')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

// Einmal von Hand ausführen: Ordner für alle mit Audiotool-Konto lesbar machen
function setup() {
  DriveApp.getFolderById(ROOT).setSharing(DriveApp.Access.DOMAIN, DriveApp.Permission.VIEW);
  Logger.log('Freigabe für die Domain gesetzt. Jetzt "Bereitstellen" ausführen.');
}

function catalog_() {
  const it = DriveApp.getFolderById(ROOT).getFilesByName('nxs-catalog.json');
  let best = null;
  while (it.hasNext()) {
    const f = it.next();
    if (f.isTrashed()) continue;
    if (!best || f.getLastUpdated() > best.getLastUpdated()) best = f;
  }
  return JSON.parse(best.getBlob().getDataAsString());
}

function review_() {
  return JSON.parse(DriveApp.getFileById(REVIEW).getBlob().getDataAsString());
}

function saveReview_(r) {
  DriveApp.getFileById(REVIEW).setContent(JSON.stringify(r));
}

function who_() {
  const e = Session.getActiveUser().getEmail();
  if (!e) return 'unknown';
  const n = e.split('@')[0].split('.')[0];
  return n.charAt(0).toUpperCase() + n.slice(1);
}

function owner_() {
  return Session.getActiveUser().getEmail() === Session.getEffectiveUser().getEmail();
}

function getData() {
  return JSON.stringify({ catalog: catalog_(), review: review_(), me: who_(), owner: owner_(), seenBase: SEEN_BASE, url: ScriptApp.getService().getUrl() });
}

function getVideo(fileId) {
  return Utilities.base64Encode(DriveApp.getFileById(fileId).getBlob().getBytes());
}

function liveFile_(name) {
  const it = DriveApp.getFolderById(LIVE).getFilesByName(name);
  let best = null;
  while (it.hasNext()) { const f = it.next(); if (!f.isTrashed() && (!best || f.getLastUpdated() > best.getLastUpdated())) best = f; }
  if (!best) throw new Error('Missing live file: ' + name);
  return best;
}

function getAsset(path) {
  if (!/^[A-Za-z0-9_.\-\/]+$/.test(path) || path.indexOf('..') >= 0) throw new Error('Unknown file');
  return Utilities.base64Encode(liveFile_(path.split('/').join('__')).getBlob().getBytes());
}

function getLive(id) {
  const live = JSON.parse(liveFile_('live__' + id + '.json').getBlob().getDataAsString());
  const notes = JSON.parse(liveFile_('live__notes.json').getBlob().getDataAsString());
  const cat = catalog_(), r = review_();
  const clip = cat.clips.find(x => x.id === id) || null;
  if (clip) delete clip.poster;
  return JSON.stringify({ live, notes, clip, review: r.clips[id] || null });
}

function getPreview(name) {
  if (!/^(loop|midi)_[a-z0-9_]+\.(m4a|flac)$/.test(name)) throw new Error('Unbekannte Vorhoer-Datei');
  const it = DriveApp.getFolderById(PREV).getFilesByName(name);
  if (!it.hasNext()) throw new Error('Vorhoer-Datei fehlt: ' + name);
  return Utilities.base64Encode(it.next().getBlob().getBytes());
}

function moveFile_(fileId, folderId) {
  try { DriveApp.getFileById(fileId).moveTo(DriveApp.getFolderById(folderId)); } catch (err) { Logger.log(err); }
}

function captions_(cat, r) {
  const lines = [];
  cat.clips.forEach(e => {
    const c = r.clips[e.id];
    if (c && c.status === 'approved') lines.push(e.name + ' (v' + e.v + ')\n' + (c.caption || e.caption));
  });
  const folder = DriveApp.getFolderById(APPR);
  const it = folder.getFilesByName('Captions.txt');
  const text = lines.join('\n\n') + '\n';
  if (it.hasNext()) it.next().setContent(text);
  else folder.createFile('Captions.txt', text, MimeType.PLAIN_TEXT);
}

function describe_(p) {
  const parts = [p.fx ? 'reverb and delay on' : 'reverb and delay off'];
  if (p.midi) parts.push('MIDI ' + p.midi);
  if (p.loop) parts.push('Loop ' + p.loop);
  if (p.presetNames) parts.push('presets ' + p.presetNames.join(' / '));
  return parts.join(', ');
}

function act(id, type, payload) {
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const r = review_();
    const c = r.clips[id] || (r.clips[id] = { status: 'werkstatt', request: null, render: null, caption: null, log: [] });
    const cat = catalog_();
    const e = cat.clips.find(x => x.id === id);
    const t = Date.now(), by = who_();
    if (type === 'approve') {
      c.status = 'approved'; c.log.push({ t, by, text: 'Approved, v' + e.v });
      moveFile_(e.file, APPR); captions_(cat, r);
    } else if (type === 'unapprove') {
      c.status = 'werkstatt'; c.log.push({ t, by, text: 'Back to in progress' });
      moveFile_(e.file, WERK); captions_(cat, r);
    } else if (type === 'request') {
      c.request = { t, by, text: payload }; c.log.push({ t, by, text: 'Change request: ' + payload });
    } else if (type === 'resolve') {
      c.log.push({ t, by, text: 'Change request done' }); c.request = null;
    } else if (type === 'caption') {
      c.caption = payload; c.log.push({ t, by, text: 'Caption changed' });
      if (c.status === 'approved') captions_(cat, r);
    } else if (type === 'park') {
      c.status = 'parked';
      if (payload) c.request = { t, by, text: payload };
      c.log.push({ t, by, text: 'Moved to Needs work' + (payload ? ': ' + payload : '') });
    } else if (type === 'unpark') {
      c.status = 'werkstatt'; c.log.push({ t, by, text: 'Back to in progress' });
    } else if (type === 'seen') {
      if (owner_()) c.seen_t = t;
    } else if (type === 'render') {
      c.render = Object.assign({ t }, payload); c.log.push({ t, by, text: 'Settings: ' + describe_(payload) });
    }
    saveReview_(r);
    return JSON.stringify(c);
  } finally {
    lock.releaseLock();
  }
}
