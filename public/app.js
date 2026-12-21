const APP_DB = 'fieldhealth-pwa';
const APP_STORE = 'visits';
const DEMO_CODE_KEY = 'fieldhealth_demo_code';
const WORKSPACE_KEY = 'fieldhealth_workspace';
const QUESTIONS_KEY = 'fieldhealth_questions';

const fields = [
  ['household_code', 'Household code'],
  ['households_visited', 'Households visited'],
  ['people_present', 'People present'],
  ['water_source', 'Water source'],
  ['follow_up_required', 'Follow-up required'],
  ['follow_up_type', 'Follow-up type']
];

const fieldLabels = {
  household_code: 'Household code',
  households_visited: 'Households visited',
  people_present: 'People present',
  water_source: 'Where does their drinking water mainly come from?',
  follow_up_required: 'Should someone come back?',
  follow_up_type: 'What is the follow-up for?'
};

const state = {
  route: 'dashboard',
  step: 'note',              // note, check, confirm or done
  records: [],
  current: null,             // the visit being written or viewed
  manualFields: new Set(),   // answers the worker typed; the AI never changes these
  answers: null,             // the latest AI answers and their evidence
  withoutAi: false,          // true when word rules had to stand in for the AI
  showMissing: false,
  dirty: false,
  aiReady: false,
  aiCompany: '',             // set when notes are sent to an outside company
  aiBusy: false,
  reading: null,             // lets the worker cancel a slow AI answer
  aiError: '',
  listening: false,
  installPrompt: null,
  serverOnline: false,
  publicDemo: false,
  questions: { title: '', questions: [] },   // the organisation's own questions
  syncConflict: null
};

const $ = (selector) => document.querySelector(selector);
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));
const uid = () => (window.crypto && crypto.randomUUID ? crypto.randomUUID() : '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, (c) => (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16)));
const nowIso = () => new Date().toISOString();
const today = () => new Date().toLocaleDateString('en-CA'); // YYYY-MM-DD on the worker's own calendar
const numberValue = (value) => value === null || value === undefined ? '' : String(value);
const token = () => sessionStorage.getItem(DEMO_CODE_KEY) || '';

// In the public demo, this random ID keeps one visitor's records apart from another's.
let workspaceId = '';
function workspace() {
  if (workspaceId) return workspaceId;
  try { workspaceId = localStorage.getItem(WORKSPACE_KEY) || ''; } catch { /* storage unavailable */ }
  if (!workspaceId) {
    workspaceId = uid();
    try { localStorage.setItem(WORKSPACE_KEY, workspaceId); } catch { /* lasts for this page only */ }
  }
  return workspaceId;
}

// Built-in examples let people explore the app. They never leave the device,
// and they drop out of the totals once the worker has a visit of their own.
const waitingToSync = (record) => !record.synced && !record.example;
function reportableVisits() {
  const own = state.records.filter((record) => !record.example);
  return (own.length ? own : state.records).filter((record) => record.status === 'confirmed');
}

function emptyRecord() {
  return {
    id: uid(),
    activity: 'household_visit',
    community: 'Fictional demo workspace',
    visit_date: today(),
    follow_up_status: 'open',
    server_revision: 0,
    sync_state: 'pending',
    household_code: '',
    households_visited: null,
    people_present: null,
    water_source: '',
    water_detail: '',          // international code, asked only where the source alone is not enough
    extra: {},                 // answers to the organisation's own questions
    follow_up_required: null,
    follow_up_type: '',
    note: '',
    evidence: {},              // the words in the note behind each answer
    status: 'draft',
    created_at: nowIso(),
    updated_at: nowIso(),
    synced: false
  };
}

function normalizeRecord(record) {
  const normalized = { ...emptyRecord(), ...record };
  normalized.evidence = { ...normalized.evidence };
  normalized.extra = { ...normalized.extra };
  if (!WATER_DETAILS[normalized.water_source]?.options[normalized.water_detail]) normalized.water_detail = '';
  normalized.note = normalized.note || '';
  if (normalized.follow_up_required === 'true') normalized.follow_up_required = true;
  if (normalized.follow_up_required === 'false') normalized.follow_up_required = false;
  if (normalized.follow_up_required === '' || normalized.follow_up_required === undefined) normalized.follow_up_required = null;
  return normalized;
}

function openDb() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(APP_DB, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(APP_STORE, { keyPath: 'id' });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function localGetAll() {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const request = db.transaction(APP_STORE, 'readonly').objectStore(APP_STORE).getAll();
    request.onsuccess = () => resolve(request.result.filter((record) => !record.deleted).map(normalizeRecord).sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at)));
    request.onerror = () => reject(request.error);
  });
}

async function localGetDeleted() {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const request = db.transaction(APP_STORE, 'readonly').objectStore(APP_STORE).getAll();
    request.onsuccess = () => resolve(request.result.filter((record) => record.deleted).map(normalizeRecord));
    request.onerror = () => reject(request.error);
  });
}

async function localPut(record) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const request = db.transaction(APP_STORE, 'readwrite').objectStore(APP_STORE).put(normalizeRecord(record));
    request.onsuccess = () => resolve(record);
    request.onerror = () => reject(request.error);
  });
}

async function localDelete(id) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const request = db.transaction(APP_STORE, 'readwrite').objectStore(APP_STORE).delete(id);
    request.onsuccess = () => resolve();
    request.onerror = () => reject(request.error);
  });
}

function setNotice(message, type = 'info') {
  const notice = $('#notice');
  if (!notice) return;
  notice.className = `notice ${type}`;
  notice.textContent = message;
  notice.hidden = !message;
  if (message) window.setTimeout(() => { if (notice.textContent === message) notice.hidden = true; }, 6000);
}

async function api(path, options = {}) {
  const headers = { ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(options.headers || {}) };
  headers['X-Workspace'] = workspace();
  if (token()) headers.Authorization = `Bearer ${token()}`;
  const response = await fetch(path, { ...options, headers });
  let body = {};
  try { body = await response.json(); } catch { body = {}; }
  if (!response.ok) {
    const error = new Error(body.error || (response.status === 401 ? 'Enter the demo access code in Settings.' : 'The service is unavailable right now.'));
    error.status = response.status;
    error.data = body;
    throw error;
  }
  return body;
}

function normalizedHouseholdCode(record) {
  return String(record?.household_code || '').trim().toUpperCase();
}

function duplicateVisit(record) {
  const householdCode = normalizedHouseholdCode(record);
  if (!householdCode || !record?.visit_date) return null;
  return state.records.find((candidate) => candidate.id !== record.id && normalizedHouseholdCode(candidate) === householdCode && candidate.visit_date === record.visit_date) || null;
}

function fieldIssueMap(record) {
  const issues = {};
  if (!record.household_code || !/^HH-[A-Za-z0-9-]{1,30}$/.test(record.household_code)) issues.household_code = 'Add a household code like HH-014.';
  if (!record.households_visited || Number(record.households_visited) < 1) issues.households_visited = 'Add the number of households visited.';
  if (record.people_present === null || record.people_present === '' || Number(record.people_present) < 0) issues.people_present = 'Add the number of people present.';
  if (!record.water_source) issues.water_source = 'Say where they get water. Choose “Not recorded” if you didn’t ask.';
  if (record.follow_up_required === null) issues.follow_up_required = 'Say whether someone should come back.';
  if (record.follow_up_required && !record.follow_up_type) issues.follow_up_type = 'Say what the follow-up is for.';
  const duplicate = duplicateVisit(record);
  if (duplicate) issues.household_code = `A visit for ${duplicate.household_code} already exists for ${duplicate.visit_date}.`;
  return issues;
}

function qualityIssues(record) {
  return Object.values(fieldIssueMap(record));
}

function pendingCount() {
  return state.records.filter(waitingToSync).length;
}

function connectionStatus() {
  if (navigator.onLine === false) return ['offline', 'Offline'];
  if (state.syncConflict) return ['problem', 'Needs a choice'];
  if (!state.serverOnline) return ['offline', 'Connecting…'];
  if (!token() && !state.publicDemo) return ['offline', 'Access code needed'];
  return pendingCount() ? ['waiting', 'Online'] : ['online', 'All synced'];
}

function connectionMarkup() {
  const [status, label] = connectionStatus();
  return `<span id="connection" class="connection ${status}" role="status">${label}</span>`;
}

const icons = {
  dashboard: '<path d="M4 11.5 12 5l8 6.5V20h-5.5v-5h-5v5H4z"/>',
  records: '<path d="M6 4h12v16H6zM9 9h6M9 13h6"/>',
  reports: '<path d="M5 20V11M12 20V5M19 20v-6"/>',
  settings: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>',
  back: '<path d="M15 5l-7 7 7 7"/>'
};
const icon = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${icons[name]}</svg>`;
const plural = (count, one, many = `${one}s`) => `${count} ${count === 1 ? one : many}`;
const dayLabel = (value) => value ? new Intl.DateTimeFormat('en-NG', { day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(`${value}T12:00:00`)) : 'No date';
const isBlank = (value) => value === null || value === undefined || value === '';

const WATER_LABELS = { borehole: 'Borehole', tap: 'Tap', well: 'Well', surface_water: 'Stream, river or pond', rainwater: 'Rainwater', other: 'Other', not_recorded: 'Not recorded' };
// Codes and groups follow the WHO/UNICEF JMP core questions (2018 update), so
// results can be compared with national surveys. "Improved" is their term.
const WATER_DETAILS = {
  tap: { label: 'Where is the tap?', options: { 11: 'Inside the home', 12: 'In the yard or compound', 13: 'At a neighbour’s', 14: 'Public tap' } },
  well: { label: 'Is the well protected?', options: { 31: 'Yes: lined, raised and covered', 32: 'No' } },
  other: { label: 'What kind of source?', options: { 82: 'Sachet water', 81: 'Bottled water', 61: 'Tanker truck', 62: 'Cart with a small tank', 72: 'Water kiosk', 41: 'Protected spring', 42: 'Unprotected spring', 96: 'Something else' } }
};
const WATER_CODES = { borehole: '21', rainwater: '51', surface_water: '91' };
const UNIMPROVED = ['32', '42', '91', '96'];
const waterCode = (record) => WATER_CODES[record.water_source] || record.water_detail || '';
function waterImproved(record) {
  const code = waterCode(record);
  if (code) return UNIMPROVED.includes(code) ? 'no' : 'yes';
  return record.water_source === 'tap' ? 'yes' : 'unknown';   // every kind of tap counts
}
const waterDetailLabel = (record) => WATER_DETAILS[record.water_source]?.options[record.water_detail] || '';

const FOLLOW_UP_LABELS = { health_education: 'Health education', administrative: 'Administrative', other: 'Other' };
function displayValue(key, value) {
  if (isBlank(value)) return 'Not answered';
  if (key === 'follow_up_required') return value ? 'Yes' : 'No';
  if (key === 'water_source') return WATER_LABELS[value] || value;
  if (key === 'follow_up_type') return FOLLOW_UP_LABELS[value] || value;
  return String(value);
}

function navMarkup() {
  return [['dashboard', 'Today'], ['records', 'Records'], ['reports', 'Reports'], ['settings', 'Settings']]
    .map(([route, label]) => `<a class="nav-link" href="#${route}" data-route="${route}" ${state.route === route ? 'aria-current="page"' : ''}>${icon(route)}<span>${label}</span></a>`).join('');
}

function shellMarkup() {
  return `
    <a class="skip-link" href="#main">Skip to content</a>
    <header class="topbar">
      <a class="brand" href="#dashboard" data-route="dashboard" aria-label="FieldHealth, go to Today"><img src="/icon.svg" alt="" width="36" height="36"><span>FieldHealth</span></a>
      <div class="topbar-actions">${connectionMarkup()}<button id="sync" class="button quiet" type="button">Sync <span id="pending"></span></button></div>
    </header>
    <nav class="main-nav" aria-label="Main">${navMarkup()}</nav>
    <main id="main" tabindex="-1"></main>
    <div id="notice" class="notice" role="status" hidden></div>`;
}

function rowState(record) {
  if (record.example) return '<span class="tag">Example</span>';
  if (record.status === 'draft') return '<span class="tag warn">Draft</span>';
  return record.synced ? '<span class="tag ok">Synced</span>' : '<span class="tag">Not synced yet</span>';
}

function visitRows(records) {
  return `<ul class="rows">${records.map((record) => `<li><button class="row" data-action="open-visit" data-id="${esc(record.id)}" type="button"><span class="row-main"><strong>${esc(record.household_code || 'No household code yet')}</strong><span>${record.status === 'draft' && record.note ? esc(record.note.slice(0, 70)) : `${dayLabel(record.visit_date)}, ${isBlank(record.people_present) ? 'people not counted' : plural(record.people_present, 'person', 'people') + ' present'}`}</span></span>${rowState(record)}</button></li>`).join('')}</ul>`;
}

function totals() {
  const visits = reportableVisits();
  const sum = (key) => visits.reduce((total, record) => total + Number(record[key] || 0), 0);
  const water = {};
  visits.forEach((record) => { const key = record.water_source || 'not_recorded'; water[key] = (water[key] || 0) + 1; });
  const drinking = visits.filter((record) => waterImproved(record) !== 'unknown');
  return { drinking: drinking.length, improved: drinking.filter((record) => waterImproved(record) === 'yes').length, visits, households: sum('households_visited'), people: sum('people_present'), followUps: visits.filter((record) => record.follow_up_required).length, water, examples: visits.length > 0 && visits.every((record) => record.example) };
}

function dashboardView() {
  const drafts = state.records.filter((record) => record.status === 'draft');
  const done = state.records.filter((record) => record.status === 'confirmed');
  const { visits, people, followUps, examples } = totals();
  return `<section class="start"><h1>Write what you saw. We’ll help with the form.</h1><p>Speak or type a short note about the visit, check the details, then confirm. It works without internet.</p><button class="button primary large" data-action="new-visit" type="button">Start a visit</button></section>
    ${syncConflictMarkup()}
    ${drafts.length ? `<section><h2>Finish these visits</h2>${visitRows(drafts.slice(0, 5))}</section>` : ''}
    <section><h2>So far</h2><p class="summary"><strong>${plural(visits.length, 'visit')}</strong> confirmed, <strong>${plural(people, 'person', 'people')}</strong> present, <strong>${plural(followUps, 'follow-up')}</strong> needed.</p>${examples ? '<p class="muted">These are examples. They leave the totals when you save your first visit.</p>' : ''}</section>
    ${done.length ? `<section><div class="section-head"><h2>Recent visits</h2><button class="link" data-route="records" type="button">See all</button></div>${visitRows(done.slice(0, 3))}</section>` : ''}`;
}

function syncConflictMarkup() {
  const conflict = state.syncConflict;
  if (!conflict) return '';
  const differs = [...fields.map(([key, label]) => [key, label]), ['note', 'Note']].filter(([key]) => String(conflict.local?.[key] ?? '') !== String(conflict.server?.[key] ?? ''));
  const show = (record, key) => key === 'note' ? record?.note || 'No note' : displayValue(key, record?.[key]);
  return `<section class="conflict" role="alert"><h2>${esc(conflict.server.household_code || 'This visit')} was changed in two places</h2><p>Choose the copy to keep. Nothing is replaced until you decide.</p><table><thead><tr><th scope="col">Detail</th><th scope="col">This device</th><th scope="col">Online</th></tr></thead><tbody>${differs.map(([key, label]) => `<tr><th scope="row">${label}</th><td>${esc(show(conflict.local, key))}</td><td>${esc(show(conflict.server, key))}</td></tr>`).join('')}</tbody></table><div class="actions"><button class="button primary" data-action="keep-local-conflict" type="button">Keep this device’s copy</button><button class="button" data-action="use-server-conflict" type="button">Use the online copy</button></div></section>`;
}

function recordsView() {
  const drafts = state.records.filter((record) => record.status === 'draft');
  const done = state.records.filter((record) => record.status === 'confirmed');
  return `<div class="section-head"><h1>Records</h1><button class="button primary" data-action="new-visit" type="button">Start a visit</button></div>${syncConflictMarkup()}
    ${drafts.length ? `<section><h2>Drafts</h2>${visitRows(drafts)}</section>` : ''}
    <section><h2>Confirmed</h2>${done.length ? visitRows(done) : '<p class="muted">Confirmed visits will appear here.</p>'}</section>`;
}

function reportsView() {
  const { visits, households, people, followUps, water, examples, drinking, improved } = totals();
  const most = Math.max(1, ...Object.values(water));
  return `<h1>Reports</h1><p class="lede">Totals from confirmed visits on this device.${examples ? ' These are examples until you confirm your first visit.' : ''}</p>
    <dl class="totals"><div><dt>Households visited</dt><dd>${households}</dd></div><div><dt>People present</dt><dd>${people}</dd></div><div><dt>Follow-ups needed</dt><dd>${followUps}</dd></div></dl>
    <section><h2>Where water comes from</h2>${visits.length ? `<ul class="bars">${Object.entries(water).sort((a, b) => b[1] - a[1]).map(([key, count]) => `<li><span>${esc(displayValue('water_source', key))}</span><span class="bar"><span style="width:${count / most * 100}%"></span></span><strong>${count}</strong></li>`).join('')}</ul><p>${drinking ? `<strong>${improved} of ${drinking}</strong> use an “improved” source, as national surveys define it.` : ''}${visits.length > drinking ? ` ${plural(visits.length - drinking, 'visit')} ${visits.length - drinking === 1 ? 'needs' : 'need'} more detail to tell.` : ''}</p>` : '<p class="muted">Confirm a visit to see this.</p>'}</section>
    <section><h2>Share the records</h2><p>Download confirmed visits as a spreadsheet file. Drafts are left out.</p><button class="button primary" data-action="export-csv" type="button" ${visits.length ? '' : 'disabled'}>Download CSV</button><p>The data guide explains every column and code.</p><button class="button" data-action="export-guide" type="button">Download data guide</button></section>`;
}

function settingsView() {
  const access = state.publicDemo
    ? '<section><h2>Your demo space</h2><p>This demo needs no code. Visits you sync are kept apart from other visitors’ visits.</p></section>'
    : `<section><h2>Team access code</h2><p>Needed to sync and to use the AI. It is forgotten when you close this tab.</p><label class="field-label" for="demo-code">Access code</label><input id="demo-code" type="password" value="${esc(token())}" autocomplete="off"><div class="actions"><button class="button primary" data-action="save-token" type="button">Save code</button><button class="button" data-action="clear-token" type="button">Remove code</button></div></section>`;
  return `<h1>Settings</h1>${access}
    <section><h2>Made-up households only</h2><p>This is a prototype. Do not enter real names, phone numbers or health information.</p></section>
    <section><h2>What the AI does</h2><p>It suggests answers from your note and shows the words it used. It does not diagnose or give health advice, and nothing is confirmed until you confirm it.</p></section>
    <section><h2>Add to your phone</h2><p>Install FieldHealth to open it like any other app.</p><button class="button" data-action="install-app" type="button" ${state.installPrompt ? '' : 'disabled'}>${state.installPrompt ? 'Install FieldHealth' : 'Use your browser’s “Add to Home screen”'}</button></section>`;
}

/* ---------- Visit: note, check, confirm ---------- */

const STEPS = [['note', 'Note'], ['check', 'Check'], ['confirm', 'Confirm']];

function startVisit(record = null) {
  stopReading();
  setNotice('');
  const saved = Boolean(record);
  state.current = normalizeRecord(record ? { ...record, evidence: { ...record.evidence } } : emptyRecord());
  state.manualFields = new Set(saved ? fields.map(([key]) => key).filter((key) => !isBlank(record[key]) && !record.evidence?.[key]) : []);
  state.answers = null;
  state.aiError = '';
  state.showMissing = false;
  state.dirty = false;
  state.step = !saved ? 'note' : record.status === 'confirmed' ? 'confirm' : fields.some(([key]) => !isBlank(record[key])) ? 'check' : 'note';
  setRoute('visit');
}

function stepsMarkup() {
  const at = STEPS.findIndex(([key]) => key === state.step);
  return `<ol class="steps" aria-label="Visit steps">${STEPS.map(([key, label], index) => `<li ${index === at ? 'aria-current="step"' : ''} class="${index < at ? 'past' : ''}">${label}</li>`).join('')}</ol>`;
}

function flowHeader(title) {
  return `<div class="flow-head"><button class="icon-button" data-action="step-back" type="button" aria-label="Go back">${icon('back')}</button>${stepsMarkup()}</div><h1 id="step-title" tabindex="-1">${title}</h1>`;
}

// The worker's own words, with each phrase that filled in an answer marked.
function notePaper(record) {
  const note = record.note || '';
  const spans = Object.values(record.evidence || {}).concat(Object.values(state.answers || {}).filter((answer) => answer.status === 'check').map((answer) => answer.evidence))
    .filter(Boolean).map((quote) => [note.indexOf(quote), quote.length]).filter(([at]) => at >= 0).sort((a, b) => a[0] - b[0] || b[1] - a[1]);
  let html = '';
  let end = 0;
  spans.forEach(([at, length]) => {
    const from = Math.max(at, end);
    if (at + length <= end) return;
    html += `${esc(note.slice(end, from))}<mark>${esc(note.slice(from, at + length))}</mark>`;
    end = at + length;
  });
  return `<div class="paper"><p>${note ? html + esc(note.slice(end)) : '<span class="muted">No note written.</span>'}</p></div>`;
}

// Only offered once there is something saved to delete.
function deleteDraftMarkup(record) {
  return record.status === 'draft' && state.records.some((saved) => saved.id === record.id) ? '<button class="link danger" data-action="delete-visit" type="button">Delete this draft</button>' : '';
}

function noteStep(record) {
  const canRead = state.serverOnline && state.aiReady;
  const why = navigator.onLine === false || !state.serverOnline ? 'The AI can’t be reached right now. Fill in the details yourself, or wait a minute and it may reconnect.'
    : !state.aiReady ? 'The AI isn’t set up on this server. You can still fill in the details yourself.' : '';
  return `${flowHeader('What did you see?')}
    <label class="lede" for="note">Say who you visited, how many people were present, where they get water, and whether you should come back.</label>
    <div class="paper writing"><textarea id="note" name="note" rows="7" maxlength="4000" placeholder="Visited HH-014. Five people were present. They use a borehole. Please come back next week.">${esc(record.note)}</textarea></div>
    <button class="button voice ${state.listening ? 'listening' : ''}" data-action="voice" type="button" aria-pressed="${state.listening}">${icon('mic')}<span>${state.listening ? 'Stop listening' : 'Speak your note'}</span></button>
    <p class="muted">Use made-up households only. No names or phone numbers.${state.aiCompany ? ` “Find the details” sends your note to ${esc(state.aiCompany)}, which may use it to improve its products.` : ''}</p>
    ${state.aiError ? `<p class="message warn" role="alert">${esc(state.aiError)}</p>` : why ? `<p class="message">${why}</p>` : ''}
    ${deleteDraftMarkup(record)}
    <p id="ai-wait" class="message" role="status" hidden>${state.aiCompany ? 'Still reading. The free AI is busy, so this can take up to a minute or two.' : 'Still reading. This can take a few minutes on a small computer.'} Your note is saved, and you can fill in the details yourself instead.</p>
    <div class="action-bar">${canRead ? `<button class="button primary" data-action="read-note" type="button" ${state.aiBusy ? 'disabled' : ''}>${state.aiBusy ? 'Reading your note…' : 'Find the details'}</button>` : ''}<button class="button ${canRead ? '' : 'primary'}" data-action="fill-myself" type="button">Fill in myself</button></div>`;
}

function sourceMarkup(key, record) {
  const answer = state.answers?.[key];
  const quote = record.evidence?.[key];
  const problem = state.showMissing || key === 'household_code' && duplicateVisit(record) ? fieldIssueMap(record)[key] : '';
  if (problem) return `<p class="source problem">${esc(problem)}</p>`;
  if (!isBlank(record[key])) return quote ? `<p class="source found">From your note: <q>${esc(quote)}</q></p>` : '<p class="source">Entered by you</p>';
  if (answer?.status === 'check') return `<div class="source ask"><p>Did you mean <strong>${esc(displayValue(key, answer.value))}</strong>? You wrote: <q>${esc(answer.evidence)}</q></p><button class="button small" data-action="accept" data-key="${key}" type="button">Use ${esc(displayValue(key, answer.value))}</button></div>`;
  if (answer?.status === 'unsupported') return `<p class="source blank">Left blank. ${esc(answer.reason)}</p>`;
  if (answer) return '<p class="source">Not in your note</p>';
  return '';
}

function choices(key, options, record) {
  return Object.entries(options).map(([value, label]) => `<label class="choice"><input type="radio" name="${key}" value="${value}" ${String(record[key] ?? '') === value ? 'checked' : ''} aria-describedby="source-${key}"><span>${label}</span></label>`).join('');
}

function choiceList(name, options, selected) {
  return `<div class="choices">${Object.entries(options).map(([value, label]) => `<label class="choice"><input type="radio" name="${name}" value="${esc(value)}" ${String(selected ?? '') === value ? 'checked' : ''}><span>${esc(label)}</span></label>`).join('')}</div>`;
}

function waterDetailField(record) {
  const detail = WATER_DETAILS[record.water_source];
  return detail ? `<fieldset class="field sub"><legend class="field-label">${detail.label} <span class="optional">Optional</span></legend>${choiceList('water_detail', detail.options, record.water_detail)}</fieldset>` : '';
}

const YES_NO = { yes: 'Yes', no: 'No' };
function extraFields(record) {
  const { title, questions } = state.questions;
  if (!questions.length) return '';
  const answered = questions.filter((question) => !isBlank(record.extra[question.id])).length;
  const rows = questions.map((question) => {
    const name = `extra.${question.id}`;
    const value = record.extra[question.id];
    if (question.type === 'choice' || question.type === 'yes_no') return `<fieldset class="field"><legend class="field-label">${esc(question.label)}</legend>${choiceList(name, question.type === 'yes_no' ? YES_NO : question.options, value)}</fieldset>`;
    return `<div class="field"><label class="field-label" for="field-${name}">${esc(question.label)}</label><input id="field-${name}" name="${name}" ${question.type === 'number' ? 'type="number" inputmode="decimal" step="any"' : 'type="text" maxlength="500"'} value="${esc(value ?? '')}"></div>`;
  }).join('');
  return `<details class="extra" ${answered ? 'open' : ''}><summary>${esc(title)} <span class="optional">Optional, ${plural(questions.length, 'question')}</span></summary>${rows}</details>`;
}

function extraAnswer(question, value) {
  if (isBlank(value)) return '';
  return question.type === 'yes_no' ? YES_NO[value] || value : question.type === 'choice' ? question.options[value] || value : String(value);
}

function checkStep(record) {
  const wrap = (key, control, group = false) => {
    const label = fieldLabels[key];
    const inner = `${group ? `<legend class="field-label">${label}</legend>` : `<label class="field-label" for="field-${key}">${label}</label>`}${control}<div id="source-${key}">${sourceMarkup(key, record)}</div>`;
    return group ? `<fieldset class="field" id="wrap-${key}">${inner}</fieldset>` : `<div class="field" id="wrap-${key}">${inner}</div>`;
  };
  const input = (key, attributes) => `<input id="field-${key}" name="${key}" value="${esc(numberValue(record[key]))}" aria-describedby="source-${key}" ${attributes}>`;
  const found = Object.keys(record.evidence || {}).length;
  return `${flowHeader('Check the details')}
    ${state.answers && state.withoutAi ? '<div class="message warn"><p><strong>The AI didn’t read this note.</strong> It was unavailable, so the app matched common words instead and may have missed more.</p><button class="link" data-action="retry-ai" type="button">Try the AI again</button></div>' : ''}
    <p class="lede">${state.answers ? `${plural(found, 'answer')} came from your note. Correct anything that’s wrong and fill in the rest.` : record.status === 'confirmed' ? 'Change what you need, then continue.' : 'Fill in what you know. You can finish later.'}</p>
    <div class="check-layout"><section class="check-note"><div class="section-head"><h2>Your note</h2><button class="link" data-action="edit-note" type="button">Edit note</button></div>${notePaper(record)}</section>
    <form id="visit-form" novalidate>
      ${wrap('household_code', input('household_code', 'placeholder="HH-014" autocomplete="off" autocapitalize="characters"'))}
      ${wrap('households_visited', input('households_visited', 'type="number" min="1" max="1000" inputmode="numeric"'))}
      ${wrap('people_present', input('people_present', 'type="number" min="0" max="100" inputmode="numeric"'))}
      ${wrap('water_source', `<div class="choices">${choices('water_source', WATER_LABELS, record)}</div>`, true)}
      ${waterDetailField(record)}
      ${wrap('follow_up_required', `<div class="choices">${choices('follow_up_required', { true: 'Yes', false: 'No' }, record)}</div>`, true)}
      ${record.follow_up_required === true ? wrap('follow_up_type', `<div class="choices">${choices('follow_up_type', FOLLOW_UP_LABELS, record)}</div>`, true) : ''}
      <div class="field"><label class="field-label" for="field-visit_date">Date of visit</label><input id="field-visit_date" name="visit_date" type="date" max="${today()}" value="${esc(record.visit_date)}"></div>
      ${extraFields(record)}
    </form></div>
    ${deleteDraftMarkup(record)}
    <div class="action-bar"><button class="button primary" data-action="to-confirm" type="button">Continue</button>${record.status === 'draft' ? '<button class="button" data-action="finish-later" type="button">Finish later</button>' : ''}</div>`;
}

function confirmStep(record) {
  const viewing = record.status === 'confirmed' && !state.dirty;
  const rows = fields.filter(([key]) => key !== 'follow_up_type' || record.follow_up_required).map(([key]) => `<div><dt>${fieldLabels[key]}</dt><dd>${esc(displayValue(key, record[key]))}${key === 'water_source' && waterDetailLabel(record) ? `: ${esc(waterDetailLabel(record))}` : ''}<span>${record.evidence?.[key] ? 'From your note' : record.example ? 'Example' : 'Entered by you'}</span></dd></div>`).join('');
  const extras = state.questions.questions.filter((question) => !isBlank(record.extra[question.id])).map((question) => `<div><dt>${esc(question.label)}</dt><dd>${esc(extraAnswer(question, record.extra[question.id]))}<span>Entered by you</span></dd></div>`).join('');
  return `${viewing ? `<div class="flow-head"><button class="icon-button" data-action="step-back" type="button" aria-label="Go back">${icon('back')}</button>${rowState(record)}</div><h1 id="step-title" tabindex="-1">${esc(record.household_code)}</h1>` : flowHeader('Is this right?')}
    <dl class="receipt">${rows}${extras}<div><dt>Date of visit</dt><dd>${dayLabel(record.visit_date)}</dd></div></dl>
    <h2>Your note</h2>${notePaper(record)}
    ${viewing ? '<button class="link danger" data-action="delete-visit" type="button">Delete this visit</button>' : ''}
    <div class="action-bar">${viewing ? '<button class="button" data-action="edit-details" type="button">Change details</button>' : `<button class="button primary" data-action="confirm-visit" type="button">${record.status === 'confirmed' ? 'Save changes' : 'Confirm visit'}</button><button class="button" data-action="edit-details" type="button">Change details</button>`}</div>`;
}

function doneStep(record) {
  return `<section class="done"><h1 id="step-title" tabindex="-1">${esc(record.household_code)} is confirmed</h1><p>${state.serverOnline ? 'It’s saved on this device. Sync when you’re ready to send it.' : 'It’s saved on this device. Sync when you have internet.'}</p><div class="actions"><button class="button primary" data-action="new-visit" type="button">Start another visit</button><button class="button" data-route="dashboard" type="button">Back to Today</button></div></section>`;
}

function visitView() {
  if (!state.current) state.current = emptyRecord();
  return { note: noteStep, check: checkStep, confirm: confirmStep, done: doneStep }[state.step](state.current);
}

function render() {
  const inFlow = state.route === 'visit' && state.step !== 'done';
  document.body.classList.toggle('in-flow', inFlow);
  $('.main-nav').innerHTML = navMarkup();
  $('#main').innerHTML = { dashboard: dashboardView, visit: visitView, records: recordsView, reports: reportsView, settings: settingsView }[state.route]();
  const pending = pendingCount();
  $('#pending').textContent = pending || '';
  $('#sync').hidden = !pending && !state.publicDemo && !token();
  $('#connection').outerHTML = connectionMarkup();
}

function setRoute(route) {
  if (route !== 'visit') stopReading();
  state.route = route;
  if (location.hash !== `#${route}`) history.replaceState(null, '', `#${route}`);
  if (route !== 'visit') stopVoice();
  render();
  window.scrollTo(0, 0);
  $(route === 'visit' ? '#step-title' : '#main')?.focus({ preventScroll: true });
}

function goToStep(step) {
  stopVoice();
  state.step = step;
  setRoute('visit');
}

// A draft is saved at every step, so closing the app never loses a note.
async function keepDraft() {
  const record = state.current;
  if (!record || record.status !== 'draft') return;
  if (!record.note.trim() && fields.every(([key]) => isBlank(record[key]))) return;
  if (state.dirty) Object.assign(record, { synced: false, updated_at: nowIso() });
  state.dirty = false;
  await localPut(record);
  state.records = await localGetAll();
}

// If the note changed, answers quoted from words that are gone go too.
function dropStaleAnswers() {
  const record = state.current;
  Object.entries(record.evidence).forEach(([key, quote]) => {
    if (record.note.includes(quote)) return;
    delete record.evidence[key];
    record[key] = emptyRecord()[key];
    if (key === 'water_source') record.water_detail = '';
  });
}

async function leaveVisit() {
  const record = state.current;
  if (record?.status === 'confirmed' && state.dirty && !window.confirm('Leave without saving your changes?')) return;
  await keepDraft();
  setRoute(record?.status === 'confirmed' ? 'records' : 'dashboard');
}

async function stepBack() {
  if (state.step === 'check' && state.current.status === 'draft') { await keepDraft(); goToStep('note'); }
  else if (state.step === 'confirm' && (state.current.status === 'draft' || state.dirty)) goToStep('check');
  else await leaveVisit();
}

async function readNote() {
  stopVoice();
  const record = state.current;
  record.note = record.note.trim();
  if (!record.note) { state.aiError = 'Write or speak a note first.'; render(); $('#note').focus(); return; }
  state.aiError = '';
  state.aiBusy = true;
  render();
  const waiting = new AbortController();
  state.reading = waiting;
  const slow = window.setTimeout(() => { const wait = $('#ai-wait'); if (wait) wait.hidden = false; }, 6000);
  await keepDraft();
  try {
    const result = await api('/api/extract', { method: 'POST', body: JSON.stringify({ note: record.note, synthetic_data_confirmed: true }), signal: waiting.signal });
    if (state.current !== record || waiting.signal.aborted) return;
    fillFromNote(result);
    await keepDraft();
    if (state.route === 'visit') goToStep('check');
  } catch (error) {
    if (waiting.signal.aborted) return;
    state.aiError = `${error.status ? error.message : 'Could not reach the server.'} Your note is saved.`;
  } finally {
    window.clearTimeout(slow);
    if (state.reading !== waiting) return;
    state.reading = null;
    state.aiBusy = false;
    if (state.route === 'visit' && state.step === 'note') render();
  }
}

// The worker never has to wait: moving on cancels the reading.
function stopReading() {
  state.reading?.abort();
  state.reading = null;
  state.aiBusy = false;
}

// Answers the worker typed always win. Everything else follows the latest reading.
function fillFromNote(result) {
  const record = state.current;
  state.answers = result.fields;
  state.withoutAi = result.extraction_mode !== 'model_json';
  fields.forEach(([key]) => {
    if (state.manualFields.has(key)) return;
    const answer = result.fields[key];
    delete record.evidence[key];
    record[key] = result.draft[key] ?? emptyRecord()[key];
    if (!isBlank(result.draft[key])) record.evidence[key] = answer.evidence;
  });
  if (!WATER_DETAILS[record.water_source]?.options[record.water_detail]) record.water_detail = '';
  state.dirty = true;
}

function acceptSuggestion(key) {
  const answer = state.answers?.[key];
  if (!answer) return;
  state.current[key] = answer.value;
  if (key === 'water_source') state.current.water_detail = '';
  state.current.evidence[key] = answer.evidence;
  state.dirty = true;
  render();
  $(`#wrap-${key} input:checked, #field-${key}`)?.focus();
}

function answerChanged(input) {
  const record = state.current;
  const key = input.name;
  const value = input.value.trim();
  state.dirty = true;
  if (key === 'visit_date') { record.visit_date = value || today(); refreshSource('household_code'); return; }
  if (key === 'water_detail') { record.water_detail = value; return; }
  if (key.startsWith('extra.')) {
    const id = key.slice(6);
    if (value === '') delete record.extra[id]; else record.extra[id] = input.type === 'number' ? Number(value) : value;
    return;
  }
  record[key] = input.type === 'number' ? (value === '' ? null : Number(value)) : key === 'follow_up_required' ? value === 'true' : key === 'household_code' ? value.toUpperCase() : value;
  delete record.evidence[key];
  if (isBlank(record[key])) state.manualFields.delete(key); else state.manualFields.add(key);
  if (key === 'follow_up_required' || key === 'water_source') {
    if (!record.follow_up_required) { record.follow_up_type = ''; delete record.evidence.follow_up_type; }
    if (key === 'water_source') record.water_detail = '';
    render();
    $(`input[name="${key}"][value="${value}"]`).focus();
  } else {
    refreshSource(key);
    $('.check-note .paper').outerHTML = notePaper(record);
  }
}

function refreshSource(key) { $(`#source-${key}`).innerHTML = sourceMarkup(key, state.current); }

async function toConfirm() {
  const issues = Object.keys(fieldIssueMap(state.current));
  if (issues.length) {
    state.showMissing = true;
    render();
    const first = $(`#wrap-${issues[0]}`);
    first.scrollIntoView({ block: 'center' });
    first.querySelector('input').focus({ preventScroll: true });
    setNotice(`${plural(issues.length, 'answer')} still needed before you can confirm.`, 'warning');
    return;
  }
  state.showMissing = false;
  await keepDraft();
  goToStep('confirm');
}

async function confirmVisit() {
  const record = state.current;
  if (qualityIssues(record).length) { goToStep('check'); await toConfirm(); return; }
  const isNew = record.status !== 'confirmed';
  Object.assign(record, { status: 'confirmed', synced: false, updated_at: nowIso() });
  state.dirty = false;
  await localPut(record);
  state.records = await localGetAll();
  if (isNew) goToStep('done');
  else { setNotice('Changes saved.', 'success'); setRoute('records'); }
}

async function deleteCurrent() {
  const record = state.current;
  const draft = record.status === 'draft';
  if (!window.confirm(`Delete ${draft ? 'this draft' : `the visit to ${record.household_code || 'this household'}`}? This cannot be undone.`)) return;
  stopReading();
  if (!record.example && (record.synced || Number(record.server_revision) > 0)) await localPut({ ...record, deleted: true, synced: false, updated_at: nowIso() });
  else await localDelete(record.id);
  state.records = await localGetAll();
  state.current = null;
  setNotice(draft ? 'Draft deleted.' : 'Visit deleted.', 'success');
  setRoute(draft ? 'dashboard' : 'records');
}

let recognition = null;
function stopVoice() {
  if (recognition) { recognition.onend = null; recognition.stop(); recognition = null; }
  state.listening = false;
}

function toggleVoice() {
  if (state.listening) { stopVoice(); render(); return; }
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) { setNotice('This browser can’t listen. Use the microphone on your phone’s keyboard instead.', 'info'); return; }
  const before = state.current.note.trim();
  recognition = new Recognition();
  recognition.lang = 'en-NG';
  recognition.interimResults = true;
  recognition.continuous = true;
  recognition.onresult = (event) => {
    const heard = Array.from(event.results).map((result) => result[0].transcript.trim()).join(' ');
    state.current.note = [before, heard].filter(Boolean).join(' ');
    state.answers = null;
    state.dirty = true;
    const note = $('#note');
    if (note) note.value = state.current.note;
  };
  recognition.onerror = () => setNotice('Listening stopped. You can keep typing.', 'info');
  recognition.onend = () => { recognition = null; state.listening = false; if (state.step === 'note' && state.route === 'visit') render(); };
  recognition.start();
  state.listening = true;
  render();
}

function forServer(record) {
  const followUpTypes = ['health_education', 'administrative', 'other'];
  return {
    ...record,
    household_code: record.household_code || null,
    water_source: record.water_source || null,
    water_detail: record.water_detail || null,
    follow_up_type: record.follow_up_required ? (followUpTypes.includes(record.follow_up_type) || !record.follow_up_type ? record.follow_up_type || null : 'other') : null
  };
}

// A problem with one record is reported by name; it must not hold up the rest.
// Losing the connection or access affects every record, so that stops the sync.
const stopsSync = (error) => !error.status || error.status === 401 || error.status >= 500;

async function syncRecords() {
  if (!navigator.onLine) { setNotice('You are offline. Records are safe on this device and will sync later.', 'info'); return; }
  const problems = [];
  state.syncConflict = null;
  try {
    for (const record of await localGetDeleted()) {
      try {
        await api(`/api/visits/${encodeURIComponent(record.id)}?server_revision=${encodeURIComponent(record.server_revision || 0)}`, { method: 'DELETE' });
        await localDelete(record.id);
      } catch (error) {
        if (stopsSync(error)) throw error;
        if (error.status === 404) await localDelete(record.id);
        else problems.push(`${record.household_code || 'A deleted visit'}: ${error.message}`);
      }
    }
    for (const record of state.records.filter(waitingToSync)) {
      try {
        const result = await api('/api/visits', { method: 'POST', body: JSON.stringify(forServer(record)) });
        await localPut({ ...result.visit, synced: true });
      } catch (error) {
        if (stopsSync(error)) throw error;
        if (error.data?.server_record) state.syncConflict ||= { local: record, server: normalizeRecord(error.data.server_record) };
        else problems.push(`${record.household_code || 'Visit without a code'}: ${error.message}`);
      }
    }
    const remote = await api('/api/visits');
    // Never replace work on this device that has not reached the server yet.
    const unsent = new Set([...await localGetAll(), ...await localGetDeleted()].filter(waitingToSync).map((record) => record.id));
    for (const record of remote.visits || []) if (!unsent.has(record.id)) await localPut({ ...record, synced: true });
    if (state.syncConflict) setNotice('A visit changed online. Choose which copy to keep in Records.', 'warning');
    else if (problems.length) setNotice(`Some visits need attention. ${problems.join(' ')}`, 'warning');
    else setNotice('All visits are synced.', 'success');
  } catch (error) {
    setNotice(error.status ? error.message : 'Could not reach the server. Your records are safe on this device.', 'warning');
  }
  state.records = await localGetAll();
  render();
}

async function resolveSyncConflict(choice) {
  const conflict = state.syncConflict;
  if (!conflict) return;
  const server = conflict.server;
  const local = conflict.local;
  try {
    if (choice === 'server') {
      await localPut({ ...server, synced: true });
      setNotice('The online copy is now saved on this device.', 'success');
    } else if (local) {
      await localPut({ ...local, server_revision: server.server_revision, synced: false, updated_at: nowIso() });
      setNotice('Your copy is kept and ready to sync again.', 'success');
    }
    state.syncConflict = null;
    state.records = await localGetAll();
  } catch (error) {
    setNotice(error.message || 'The sync choice could not be saved.', 'warning');
  }
  render();
}

// A leading quote stops spreadsheets from running a note as a formula.
function csvCell(value) { return `"${String(value ?? '').replace(/^[=+\-@\t\r]/, "'$&").replace(/"/g, '""')}"`; }
// One list drives both the export and its guide, so they cannot disagree.
function exportColumns() {
  const codes = (options) => Object.entries(options).map(([value, label]) => `${value} = ${label}`).join('; ');
  const allWater = { ...WATER_DETAILS.tap.options, 21: 'Borehole', ...WATER_DETAILS.well.options, 51: 'Rainwater', ...WATER_DETAILS.other.options, 91: 'Surface water' };
  const plain = (key) => (record) => record[key];
  return [
    ['id', 'Unique ID of the visit', '', plain('id')],
    ['visit_date', 'Date of the visit', 'YYYY-MM-DD', plain('visit_date')],
    ['household_code', 'Household code', 'HH- followed by letters or numbers', plain('household_code')],
    ['households_visited', 'Number of households visited', 'Whole number', plain('households_visited')],
    ['people_present', 'Number of people present at the visit, not household size', 'Whole number', plain('people_present')],
    ['water_source', 'Main source of drinking water', codes(WATER_LABELS), plain('water_source')],
    ['water_source_code', 'The same, as a WHO/UNICEF JMP 2018 code. Blank if more detail is needed', codes(allWater), waterCode],
    ['water_source_improved', 'Whether JMP counts the source as improved', 'yes; no; unknown', waterImproved],
    ['follow_up_required', 'Whether someone should come back', 'true; false', plain('follow_up_required')],
    ['follow_up_type', 'What the follow-up is for', codes(FOLLOW_UP_LABELS), plain('follow_up_type')],
    ...state.questions.questions.map((question) => [`q_${question.id}`, question.label, question.type === 'yes_no' ? codes(YES_NO) : question.type === 'choice' ? codes(question.options) : question.type === 'number' ? 'Number' : 'Text', (record) => record.extra[question.id]]),
    ['answers_from_note', 'Answers taken from the note. The worker entered or changed the rest', 'Column names separated by spaces', (record) => fields.map(([key]) => key).filter((key) => record.evidence?.[key]).join(' ')],
    ['note', 'The original note', 'Text. A leading quote mark is added if it could run as a formula', plain('note')],
    ['status', 'Only confirmed visits are exported', 'confirmed', plain('status')],
    ['created_at', 'When the visit was started', 'ISO 8601, UTC', plain('created_at')],
    ['updated_at', 'When the visit was last changed', 'ISO 8601, UTC', plain('updated_at')]
  ];
}

function downloadCsv(name, rows) {
  // The first character tells Excel that the file is UTF-8, so Hausa letters show correctly.
  const blob = new Blob(['\ufeff' + rows.map((row) => row.map(csvCell).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' });
  const link = document.createElement('a'); link.href = URL.createObjectURL(blob); link.download = name; link.click(); URL.revokeObjectURL(link.href);
}

function exportCsv() {
  const columns = exportColumns();
  downloadCsv(`fieldhealth-visits-${today()}.csv`, [columns.map(([name]) => name), ...reportableVisits().map((record) => columns.map(([, , , read]) => read(record)))]);
  setNotice('Visits downloaded.', 'success');
}

function exportGuide() {
  downloadCsv('fieldhealth-data-guide.csv', [['column', 'meaning', 'values'], ...exportColumns().map(([name, meaning, values]) => [name, meaning, values])]);
  setNotice('Data guide downloaded.', 'success');
}

async function seedDemo() {
  // Earlier versions stored examples under IDs the server rejects.
  for (const record of await localGetAll()) if (String(record.id).startsWith('demo-')) await localDelete(record.id);
  state.records = await localGetAll();
  if (state.records.some((record) => !record.example)) return;
  const examples = [
    { id: '00000000-0000-4000-8000-000000000001', household_code: 'HH-DEMO-001', households_visited: 1, people_present: 4, water_source: 'borehole', follow_up_required: false, follow_up_type: '', note: 'Fictional demo record: household uses a borehole and reported no urgent concern.', status: 'confirmed', synced: false },
    { id: '00000000-0000-4000-8000-000000000002', household_code: 'HH-DEMO-002', households_visited: 1, people_present: 3, water_source: 'well', follow_up_required: true, follow_up_type: 'health_education', note: 'Fictional demo record: family requested a follow-up on safe water treatment.', status: 'confirmed', synced: false },
    { id: '00000000-0000-4000-8000-000000000003', household_code: 'HH-DEMO-003', households_visited: 1, people_present: 6, water_source: 'tap', follow_up_required: false, follow_up_type: '', note: 'Fictional demo record: household reported reliable tap water and no follow-up need.', status: 'confirmed', synced: false },
    { id: '00000000-0000-4000-8000-000000000004', household_code: 'HH-DEMO-004', households_visited: 1, people_present: 2, water_source: 'rainwater', follow_up_required: true, follow_up_type: 'administrative', note: 'Fictional demo record: household requested an administrative follow-up about water storage.', status: 'confirmed', synced: false },
    { id: '00000000-0000-4000-8000-000000000005', household_code: 'HH-DEMO-005', households_visited: 1, people_present: 7, water_source: 'surface_water', follow_up_required: true, follow_up_type: 'other', note: 'Fictional demo record: household uses surface water and requested a general follow-up.', status: 'confirmed', synced: false }
  ];
  const existingIds = new Set(state.records.map((record) => record.id));
  for (const example of examples) {
    if (existingIds.has(example.id)) continue;
    await localPut({ ...emptyRecord(), ...example, example: true, created_at: new Date(Date.now() - 86400000).toISOString(), updated_at: new Date(Date.now() - 3600000).toISOString() });
  }
  state.records = await localGetAll();
}

async function installApp() {
  if (!state.installPrompt) return;
  state.installPrompt.prompt();
  await state.installPrompt.userChoice;
  state.installPrompt = null;
  render();
}

const actions = {
  'new-visit': () => startVisit(),
  'open-visit': (element) => startVisit(state.records.find((record) => record.id === element.dataset.id)),
  'step-back': stepBack,
  voice: toggleVoice,
  'read-note': readNote,
  'fill-myself': async () => { stopReading(); state.current.note = state.current.note.trim(); dropStaleAnswers(); await keepDraft(); goToStep('check'); },
  'edit-note': async () => { await keepDraft(); goToStep('note'); },
  accept: (element) => acceptSuggestion(element.dataset.key),
  'retry-ai': () => { goToStep('note'); return readNote(); },
  'to-confirm': toConfirm,
  'finish-later': async () => { await keepDraft(); setNotice('Draft saved. Find it under “Finish these visits”.', 'success'); setRoute('dashboard'); },
  'edit-details': () => goToStep('check'),
  'confirm-visit': confirmVisit,
  'delete-visit': deleteCurrent,
  'export-csv': exportCsv,
  'export-guide': exportGuide,
  'use-server-conflict': () => resolveSyncConflict('server'),
  'keep-local-conflict': () => resolveSyncConflict('local'),
  'install-app': installApp,
  'save-token': async () => {
    const value = $('#demo-code').value.trim();
    if (value) sessionStorage.setItem(DEMO_CODE_KEY, value); else sessionStorage.removeItem(DEMO_CODE_KEY);
    try { await api('/api/visits'); setNotice('Code accepted.', 'success'); } catch (error) { setNotice(error.message, 'warning'); }
    render();
  },
  'clear-token': () => { sessionStorage.removeItem(DEMO_CODE_KEY); setNotice('Code removed.', 'info'); render(); }
};

// One set of listeners for the whole page, so redrawing a screen never loses them.
function bindEvents() {
  document.addEventListener('click', async (event) => {
    const element = event.target.closest('[data-action], [data-route], #sync');
    if (!element || element.disabled) return;
    if (element.id === 'sync') { await syncRecords(); return; }
    if (element.dataset.route) {
      event.preventDefault();
      if (state.route === 'visit' && state.step !== 'done') await keepDraft();
      setRoute(element.dataset.route);
      return;
    }
    try { await actions[element.dataset.action](element); }
    catch (error) { setNotice('That could not be saved on this device. Check its storage and try again.', 'warning'); console.error(error); }
  });
  document.addEventListener('input', (event) => {
    if (event.target.id === 'note') { state.current.note = event.target.value; state.answers = null; state.dirty = true; }
    else if (event.target.closest('#visit-form')) answerChanged(event.target);
  });
  document.addEventListener('submit', (event) => { event.preventDefault(); toConfirm(); });
  // Phones can close a background tab at any time.
  document.addEventListener('visibilitychange', () => { if (document.hidden && state.route === 'visit') keepDraft(); });
}

// Kept on the device, so an organisation's questions also appear offline.
async function refreshQuestions() {
  try {
    const form = await api('/api/questions');
    const changed = JSON.stringify(form) !== JSON.stringify(state.questions);
    state.questions = form;
    try { localStorage.setItem(QUESTIONS_KEY, JSON.stringify(form)); } catch { /* only affects offline use */ }
    if (changed && state.route === 'visit' && state.step === 'check') render();
  } catch { /* keep the questions already on this device */ }
}

function savedQuestions() {
  try {
    const form = JSON.parse(localStorage.getItem(QUESTIONS_KEY));
    if (Array.isArray(form?.questions)) state.questions = form;
  } catch { /* none saved yet */ }
}

let retry = 0;
async function refreshHealth() {
  const before = [state.serverOnline, state.publicDemo, state.aiReady].join();
  try {
    const health = await api('/api/health');
    state.serverOnline = true;
    state.publicDemo = health.public_demo === true;
    state.aiReady = health.ai === true;
    state.aiCompany = health.ai_company || '';
    await refreshQuestions();
  } catch {
    state.serverOnline = false;
    // Free hosting sleeps when idle and takes about a minute to wake up.
    window.clearTimeout(retry);
    if (navigator.onLine) retry = window.setTimeout(refreshHealth, 8000);
  }
  // Redraw only when something changed, so typing is not interrupted.
  if (before !== [state.serverOnline, state.publicDemo, state.aiReady].join()) refreshScreen();
}

function refreshScreen() {
  const focused = document.activeElement?.id === 'note' ? $('#note').selectionStart : null;
  render();
  if (focused !== null) { $('#note').focus(); $('#note').setSelectionRange(focused, focused); }
}

window.addEventListener('online', refreshHealth);
window.addEventListener('offline', () => { state.serverOnline = false; refreshScreen(); setNotice('You’re offline. Visits stay on this device.', 'info'); });
window.addEventListener('beforeinstallprompt', (event) => { event.preventDefault(); state.installPrompt = event; if (state.route === 'settings') render(); });
window.addEventListener('hashchange', () => { const route = location.hash.slice(1); if (['dashboard', 'visit', 'records', 'reports', 'settings'].includes(route) && route !== state.route) setRoute(route); });

(async function boot() {
  try {
    document.body.innerHTML = shellMarkup();
    bindEvents();
    savedQuestions();
    await seedDemo();
    render();
    await refreshHealth();
    if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
    if (location.hash) window.dispatchEvent(new Event('hashchange'));
  } catch (error) {
    document.body.innerHTML = '<main><h1>FieldHealth could not start</h1><p>Your saved visits were not changed. Reload the page, or use a browser that allows offline storage.</p><a class="button primary" href="/">Reload</a></main>';
  }
})();
