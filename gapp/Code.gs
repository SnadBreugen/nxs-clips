// NXS clip review, Google Workspace Web-App (v2.10)
// Sofort-Render: "Apply" startet die GitHub Action render.yml im Repo nxs-clips. Die Action meldet sich ueber doPost zurueck
// (zweite Bereitstellung "Anyone", geschuetzt mit HOOK_SECRET). GitHub-Schluessel: Script-Eigenschaft GH_TOKEN.
// Daten: nxs-catalog.json (schreibt die Render-Pipeline), nxs-review.json (schreibt nur diese Seite)
// Clips: Ordner Approved im Drive-Ordner "NXS Clips", Werkstatt im eigenen Ordner "NXS Werkstatt (intern)"
// Neu-Marken: ein Clip gilt als neu, bis der Besitzer der Seite ihn abgespielt hat (seen_t)

const ROOT = '1-Lj_BPZBACb1CPxMXLP-w5O8wrmOQzP9';
const WERK = '1JafLFJh-OjYKKSMVVTwAds_8ZJRRt037';
const APPR = '10Ey_HKYQxC3mLfsO6nEfXFr_iFF906dS';
const REVIEW = '1nfckXZKuraF-SB68liU0F7NK9yr1AK7A';
const PREV = '1c66mw6B4ivK2-4-S4_Cxal88cMAsxkAM'; // Vorhoer-Dateien fuer Stems und MIDI (im Ordner NXS Werkstatt (intern))
const LIVE = '1yeWpkYmyQBLMzNc-hNCKMhcJox5ZjZSl'; // Dateien fuer die Live-Vorschau (Player, Devices, Noten, Presets)
const UPLOADS = '1d0o2NRU_xOnC89k36_YdwIsHGTscpYMU'; // eigene MIDI-Files und Samples (im Ordner NXS Werkstatt (intern))
const HOOK_SECRET = '2BpEFu-K3CcNboZ6OMRVbBX2LrZtgnQB';
const GH_REPO = 'SnadBreugen/nxs-clips';
const SEEN_BASE = 1796200000000; // alles, was vor v2.1 gerendert wurde, gilt als gesehen

function doGet(e) {
  // Die offene Bereitstellung (fuer GitHub) zeigt keine Seite, nur Audiotool-Konten sehen die Seite
  if (!Session.getActiveUser().getEmail()) return HtmlService.createHtmlOutput('Not available.');
  if (e && e.parameter && e.parameter.live) {
    const t = liveTemplate_();
    t.id = String(e.parameter.live).replace(/[^a-z0-9-]/g, '');
    t.url = ScriptApp.getService().getUrl();
    return t.evaluate().setTitle('NXS live preview').addMetaTag('viewport', 'width=device-width, initial-scale=1');
  }
  return page_()
    .setTitle('NXS clip review')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

// Einmal von Hand ausführen: Ordner für alle mit Audiotool-Konto lesbar machen
function setup() {
  DriveApp.getFolderById(ROOT).setSharing(DriveApp.Access.DOMAIN, DriveApp.Permission.VIEW);
  Logger.log('Freigabe für die Domain gesetzt. Jetzt "Bereitstellen" ausführen.');
}

// Live-Vorschau genauso aus nxs-live.html (Vorlage mit id und url), sonst die eingebaute Live.html
function liveTemplate_() {
  const f = ownFile_('nxs-live.html');
  return f ? HtmlService.createTemplate(f.getBlob().getDataAsString()) : HtmlService.createTemplateFromFile('Live');
}

function ownFile_(name) {
  try {
    const me = Session.getEffectiveUser().getEmail();
    const it = DriveApp.getFolderById(ROOT).getFilesByName(name);
    let best = null;
    while (it.hasNext()) {
      const f = it.next();
      if (f.isTrashed() || !f.getOwner() || f.getOwner().getEmail() !== me) continue;
      if (!best || f.getDateCreated() > best.getDateCreated()) best = f;
    }
    return best;
  } catch (err) { Logger.log(err); return null; }
}

// Seite: neueste nxs-page.html im Ordner ROOT (laedt die Pipeline hoch, nur Dateien des Besitzers zaehlen),
// sonst die eingebaute Index.html. So kommen Updates der Seite ohne neues Deployment an.
function page_() {
  const f = ownFile_('nxs-page.html');
  return f ? HtmlService.createHtmlOutput(f.getBlob().getDataAsString()) : HtmlService.createHtmlOutputFromFile('Index');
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
  return JSON.stringify({ catalog: catalog_(), review: review_(), me: who_(), owner: owner_(), seenBase: SEEN_BASE, url: ScriptApp.getService().getUrl(), progress: progress_(), uploads: review_().uploads || [] });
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
  return JSON.stringify({ live, notes, clip, review: r.clips[id] || null, uploads: r.uploads || [] });
}

function getPreview(name) {
  if (!/^(loop|midi)_[a-z0-9_]+\.(m4a|flac)$/.test(name)) throw new Error('Unbekannte Vorhoer-Datei');
  const it = DriveApp.getFolderById(PREV).getFilesByName(name);
  if (!it.hasNext()) throw new Error('Vorhoer-Datei fehlt: ' + name);
  return Utilities.base64Encode(it.next().getBlob().getBytes());
}

// Eigene Dateien: kind 'midi' oder 'sample'; stehen danach bei allen Clips in der Auswahl
function uploadOwn(kind, name, b64) {
  if (kind !== 'midi' && kind !== 'sample') throw new Error('Unknown kind');
  const clean = String(name).replace(/[^A-Za-z0-9 ._()-]/g, '').slice(0, 80) || 'upload';
  const lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    const f = DriveApp.getFolderById(UPLOADS).createFile(Utilities.newBlob(Utilities.base64Decode(b64), kind === 'midi' ? 'audio/midi' : 'application/octet-stream', clean));
    const r = review_();
    r.uploads = r.uploads || [];
    r.uploads.push({ fid: f.getId(), kind, name: clean.replace(/\.[^.]+$/, ''), by: who_(), t: Date.now() });
    saveReview_(r);
    return JSON.stringify(r.uploads);
  } finally { lock.releaseLock(); }
}

function getOwn(fid) {
  const f = DriveApp.getFileById(fid);
  const p = f.getParents();
  if (!p.hasNext() || p.next().getId() !== UPLOADS) throw new Error('Unknown file');
  return Utilities.base64Encode(f.getBlob().getBytes());
}

function moveFile_(fileId, folderId) {
  try { DriveApp.getFileById(fileId).moveTo(DriveApp.getFolderById(folderId)); } catch (err) { Logger.log(err); }
}

// Pro approvtem Clip eine Textdatei mit der Caption neben dem Video in Approved (Name wie das Video, .txt).
// Die Datei-ID steht in review.clips[id].capFile, damit Umbenennen nichts kaputt macht. Aendert sich die
// Videodatei (Neu-Render), bekommt die Textdatei den neuen Videonamen. Nicht mehr approvte Clips: Textdatei weg.
function captions_(cat, r) {
  const folder = DriveApp.getFolderById(APPR);
  cat.clips.forEach(e => {
    const c = r.clips[e.id];
    if (!c) return;
    let f = null;
    if (c.capFile) { try { f = DriveApp.getFileById(c.capFile); if (f.isTrashed()) f = null; } catch (err) { f = null; } }
    if (c.status === 'approved') {
      const text = (c.caption || e.caption || '') + '\n';
      let base = e.name + '_v' + e.v;
      try { base = DriveApp.getFileById(e.file).getName().replace(/\.mp4$/i, ''); } catch (err) { Logger.log(err); }
      if (!f) { f = folder.createFile(base + '.txt', text, MimeType.PLAIN_TEXT); c.capFile = f.getId(); }
      else {
        if (f.getBlob().getDataAsString() !== text) f.setContent(text);
        if (c.capFor && c.capFor !== e.file) f.setName(base + '.txt');
      }
      c.capFor = e.file;
    } else if (f) {
      f.setTrashed(true); delete c.capFile; delete c.capFor;
    }
  });
  // die fruehere Sammeldatei gibt es nicht mehr
  const old = folder.getFilesByName('Captions.txt');
  while (old.hasNext()) old.next().setTrashed(true);
}

// Einmal von Hand ausfuehren (Neustart 11.12.2026): Approved leeren. Alle approvten Clips zurueck in die Werkstatt,
// Videos zurueck in den Werkstatt-Ordner, Textdateien und Captions.txt in den Papierkorb. Nichts wird endgueltig geloescht.
function resetApproved() {
  const lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    const r = review_(), t = Date.now(), by = who_();
    let n = 0, moved = 0, trashed = 0;
    Object.keys(r.clips).forEach(id => {
      const c = r.clips[id];
      if (c.status !== 'approved') return;
      c.status = 'werkstatt'; delete c.capFile; delete c.capFor;
      (c.log = c.log || []).push({ t, by, text: 'Back to in progress (Approved reset)' }); n++;
    });
    const werk = DriveApp.getFolderById(WERK), it = DriveApp.getFolderById(APPR).getFiles();
    while (it.hasNext()) {
      const f = it.next();
      if (f.isTrashed()) continue;
      if (/\.mp4$/i.test(f.getName())) { f.moveTo(werk); moved++; } else { f.setTrashed(true); trashed++; }
    }
    saveReview_(r);
    Logger.log(n + ' Clips zurueck in die Werkstatt, ' + moved + ' Videos verschoben, ' + trashed + ' Dateien im Papierkorb.');
  } finally { lock.releaseLock(); }
}

// Einmal von Hand ausfuehren: Textdateien fuer alle schon approvten Clips anlegen
function rebuildCaptions() {
  const lock = LockService.getScriptLock(); lock.waitLock(20000);
  try { const r = review_(); captions_(catalog_(), r); saveReview_(r); } finally { lock.releaseLock(); }
  Logger.log('Caption-Dateien angelegt.');
}

function describe_(p) {
  const parts = [p.fx ? 'reverb and delay on' : 'reverb and delay off'];
  if (p.midi) parts.push('MIDI ' + (p.midiName || p.midi));
  if (p.loop) parts.push('Loop ' + (p.loopName || p.loop));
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
      captions_(cat, r);
    } else if (type === 'unpark') {
      c.status = 'werkstatt'; c.log.push({ t, by, text: 'Back to in progress' });
    } else if (type === 'seen') {
      if (owner_()) c.seen_t = t;
    } else if (type === 'render') {
      c.render = Object.assign({ t }, payload); c.log.push({ t, by, text: 'Settings: ' + describe_(payload) });
      setProgress_(id, { state: 'queued', text: 'Waiting for the render machine', t });
    }
    saveReview_(r);
    if (type === 'render') dispatch_();
    return JSON.stringify(c);
  } finally {
    lock.releaseLock();
  }
}

// ---- Sofort-Render ueber GitHub ----

function progress_() {
  try { return JSON.parse(PropertiesService.getScriptProperties().getProperty('progress') || '{}'); } catch (err) { return {}; }
}

function setProgress_(id, p) {
  const all = progress_();
  if (p) all[id] = p; else delete all[id];
  PropertiesService.getScriptProperties().setProperty('progress', JSON.stringify(all));
}

function getProgress() {
  return JSON.stringify({ progress: progress_(), catalogUpdated: catalog_().updated });
}

function dispatch_() {
  const token = PropertiesService.getScriptProperties().getProperty('GH_TOKEN');
  if (!token) return;
  try {
    UrlFetchApp.fetch('https://api.github.com/repos/' + GH_REPO + '/actions/workflows/render.yml/dispatches', {
      method: 'post', contentType: 'application/json', muteHttpExceptions: true,
      headers: { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json' },
      payload: JSON.stringify({ ref: 'main' })
    });
  } catch (err) { Logger.log(err); }
}

// Antworten fuer die GitHub Action
function doPost(e) {
  const out = x => ContentService.createTextOutput(JSON.stringify(x)).setMimeType(ContentService.MimeType.JSON);
  let q;
  try { q = JSON.parse(e.postData.contents); } catch (err) { return out({ ok: false, error: 'bad json' }); }
  if (!q || q.secret !== HOOK_SECRET) return out({ ok: false, error: 'forbidden' });
  try {
    if (q.action === 'review') return out({ ok: true, review: review_() });
    if (q.action === 'file') return out({ ok: true, b64: getOwn(q.fid) });
    if (q.action === 'progress') {
      (q.ids || []).forEach(id => setProgress_(id, q.state ? { state: q.state, text: q.text || '', t: Date.now() } : null));
      return out({ ok: true });
    }
    if (q.action === 'video') {
      const r = review_(), st = (r.clips[q.id] || {}).status;
      const folder = DriveApp.getFolderById(st === 'approved' ? APPR : WERK);
      const f = folder.createFile(Utilities.newBlob(Utilities.base64Decode(q.b64), 'video/mp4', q.title));
      return out({ ok: true, file: f.getId() });
    }
    if (q.action === 'live') {
      const folder = DriveApp.getFolderById(LIVE);
      const it = folder.getFilesByName(q.name);
      while (it.hasNext()) it.next().setTrashed(true);
      folder.createFile(Utilities.newBlob(Utilities.base64Decode(q.b64), 'application/json', q.name));
      return out({ ok: true });
    }
    if (q.action === 'catalog') {
      const lock = LockService.getScriptLock(); lock.waitLock(20000);
      try {
        const root = DriveApp.getFolderById(ROOT);
        const old = root.getFilesByName('nxs-catalog.json');
        const keep = root.createFile(Utilities.newBlob(q.json, 'application/json', 'nxs-catalog.json'));
        while (old.hasNext()) { const f = old.next(); if (f.getId() !== keep.getId()) f.setTrashed(true); }
        (q.trash || []).forEach(id => { try { DriveApp.getFileById(id).setTrashed(true); } catch (err) { Logger.log(err); } });
        const cat = JSON.parse(q.json), r = review_();
        captions_(cat, r); saveReview_(r);
      } finally { lock.releaseLock(); }
      return out({ ok: true });
    }
    return out({ ok: false, error: 'unknown action' });
  } catch (err) {
    return out({ ok: false, error: String(err) });
  }
}
