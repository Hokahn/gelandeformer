// Geländeformer GUI: map selection, settings, job polling.
const $ = s => document.querySelector(s);
const M_LAT = 111320;
let D = null;                 // server defaults
let mode = 'kerze';
let S = {};                   // state per mode
const STORE = 'gelaendeformer-v1';

if (/Android/.test(navigator.userAgent)) $('#theme option[value=system]').dataset.i18n = 'Wie das System';
// ---------------------------------------------------------------- language
// German is the source language. T maps German text -> current language (lang/<code>.json, served by /api/lang).
let T = {}, LANG = 'de';
const LANG_STORE = 'gelaendeformer-lang';
const t = (s, v = {}) => Object.entries(v).reduce((r, [k, x]) => r.replaceAll(`{${k}}`, x), T[s] ?? s);
const nf = (x, d = 0) => Number(x).toLocaleString(LANG, { maximumFractionDigits: d });

function applyStatic() {
  document.documentElement.lang = LANG;
  document.querySelectorAll('[data-i18n]').forEach(el => el.textContent = t(el.dataset.i18n));
  document.querySelectorAll('[data-i18n-ph]').forEach(el => el.placeholder = t(el.dataset.i18nPh));
  document.querySelectorAll('[data-i18n-title]').forEach(el => el.title = t(el.dataset.i18nTitle));
  if (D) [...$('#source').options].forEach(o => o.text = t(D.sources[o.value]));
  buildLayerControl();
}

// ---------------------------------------------------------------- light / dark
const THEME_STORE = 'gelaendeformer-theme', darkMQ = matchMedia('(prefers-color-scheme: dark)');
function applyTheme() {
  const v = localStorage.getItem(THEME_STORE) || 'system';
  $('#theme').value = v;
  document.documentElement.dataset.theme = v === 'dark' || (v === 'system' && darkMQ.matches) ? 'dark' : 'light';
}
$('#theme').onchange = () => { localStorage.setItem(THEME_STORE, $('#theme').value); applyTheme(); };
darkMQ.addEventListener('change', applyTheme);  // "Wie Windows" follows a switch in Windows right away
applyTheme();

async function setLang(code) {
  LANG = code;
  T = code === 'de' ? {} : await (await fetch('/api/lang/' + code)).json();
  localStorage.setItem(LANG_STORE, code);
  applyStatic();
  if (S[mode]) { renderFields(); draw(); }
}

// ---------------------------------------------------------------- map
const map = L.map('map', { zoomControl: true }).setView([46.565, 7.996], 12);
const base = {
  'OpenTopoMap': L.tileLayer('https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', { maxZoom: 17, attribution: '© OpenStreetMap, SRTM | © OpenTopoMap (CC-BY-SA)' }),
  'OpenStreetMap': L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }),
  'swisstopo Landeskarte': L.tileLayer('https://wmts.geo.admin.ch/1.0.0/ch.swisstopo.pixelkarte-farbe/default/current/3857/{z}/{x}/{y}.jpeg', { maxZoom: 19, attribution: '© swisstopo' }),
  'swisstopo Luftbild': L.tileLayer('https://wmts.geo.admin.ch/1.0.0/ch.swisstopo.swissimage/default/current/3857/{z}/{x}/{y}.jpeg', { maxZoom: 20, attribution: '© swisstopo' }),
};
base['OpenTopoMap'].addTo(map);
let layerCtl = null;
function buildLayerControl() {  // rebuilt on language change, the layer names are translated
  if (layerCtl) layerCtl.remove();
  layerCtl = L.control.layers(Object.fromEntries(Object.entries(base).map(([k, l]) => [t(k), l]))).addTo(map);
}
L.control.scale({ imperial: false }).addTo(map);
const layer = L.layerGroup().addTo(map);

const toLL = (c, x, y) => [c.lat + y / M_LAT, c.lon + x / (M_LAT * Math.cos(c.lat * Math.PI / 180))];
const toM = (c, lat, lon) => [(lon - c.lon) * M_LAT * Math.cos(c.lat * Math.PI / 180), (lat - c.lat) * M_LAT];
const dot = (cls, size = 14) => L.divIcon({ className: cls, iconSize: [size, size] });

// outline in mm, same as common.outline_mm on the server
function outlineMM(p) {
  let pts = [];
  if (p.shape === 'circle') for (let i = 0; i < 128; i++) { const a = i / 128 * 2 * Math.PI; pts.push([Math.cos(a) * p.size_w / 2, Math.sin(a) * p.size_w / 2]); }
  else if (p.shape === 'ngon') for (let i = 0; i < p.n; i++) { const a = Math.PI / 2 + i * 2 * Math.PI / p.n; pts.push([Math.cos(a) * p.size_w / 2, Math.sin(a) * p.size_w / 2]); }
  else { const w = p.size_w / 2, h = p.size_h / 2; pts = [[-w, -h], [w, -h], [w, h], [-w, h]]; }
  const r = p.rot * Math.PI / 180, c = Math.cos(r), s = Math.sin(r);
  return pts.map(([x, y]) => [x * c + y * s, -x * s + y * c]);
}
function inPoly(pt, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > pt[1]) !== (yj > pt[1]) && pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

// ---------------------------------------------------------------- fields
const CUBES = ['eis', 'schoko'];  // modes with mountains picked on the map
const isCubes = m => CUBES.includes(m);
const cavities = p => p.cols * p.rows;
const LAYOUT = { 4: [2, 2], 6: [3, 2], 8: [4, 2] };  // ice trays from before the free grid
const fixOld = q => { if (q && q.count && !q.cols && LAYOUT[q.count]) [q.cols, q.rows] = LAYOUT[q.count]; return q; };
const times = c => Math.max(1, parseInt(c.times) || 1);
const SHAPE = { key: 'shape', label: 'Form', type: 'select', options: { circle: 'Kreis', ngon: 'N-Eck', rect: 'Rechteck' } };
const LOWPOLY = { key: 'lowpoly', label: 'Low Poly (0 = Original)', type: 'range', min: 0, max: 50, step: 0.5, unit: 'mm' };
const F = {
  kerze: [
    ['Form', [
      { ...SHAPE, options: { circle: 'Kreis', ngon: 'N-Eck', rect: 'Rechteck' } },
      { key: 'n', label: 'Anzahl Ecken', type: 'num', step: 1, min: 3, show: p => p.shape === 'ngon' },
      { key: 'size_w', label: p => p.shape === 'rect' ? 'Breite' : 'Durchmesser', type: 'num', unit: 'mm' },
      { key: 'size_h', label: 'Tiefe', type: 'num', unit: 'mm', show: p => p.shape === 'rect' },
      { key: 'rot', label: 'Drehung', type: 'num', unit: '°', show: p => p.shape !== 'circle' },
      { key: 'scale_den', label: 'Massstab 1:', type: 'num', step: 500 },
    ]],
    ['Höhe', [
      { key: 'exag_mode', label: 'Überhöhung', type: 'select', options: { fixed: 'fix', auto: 'automatisch (aus Gesamthöhe)' } },
      { key: 'exag', label: 'Überhöhungsfaktor', type: 'num', step: 0.05, unit: '×', disabled: p => p.exag_mode === 'auto' },
      { key: 'total_h', label: 'Gesamthöhe', type: 'num', unit: 'mm', disabled: p => p.exag_mode !== 'auto' },
      { key: 'base', label: 'Sockel unter tiefstem Punkt', type: 'num', unit: 'mm' },
      { key: 'min_bottom', label: 'Beton unter dem Kerzenloch', type: 'num', step: 0.5, min: 1, unit: 'mm' },
    ]],
    ['Form-Details', [
      { key: 'fillet', label: 'Rundungen', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'draft', label: 'Entformschräge', type: 'num', step: 0.5, unit: '°' },
      { key: 'wall', label: 'Wandstärke Form', type: 'num', step: 0.5, unit: 'mm', show: p => p.body !== 'silikon' },
      { key: 'floor', label: 'Boden unter höchstem Gipfel', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'core', label: 'Gipssparmodus (Einsatz drucken)', type: 'check' },
      { key: 'core_wall', label: 'Gipswand um den Einsatz', type: 'num', step: 0.5, min: 1, unit: 'mm', show: p => p.core },
      { key: 'core_sink', label: 'Gipsdecke unter dem Einsatz', type: 'num', step: 0.5, min: 1, unit: 'mm', show: p => p.core },
      { key: 'body', label: 'Formart', type: 'select', options: { silikon: 'Silikon (Master und Becher drucken)', cross: 'hohl mit Kreuz', full: 'voll (massiv)' } },
      { key: 'sil', label: 'Silikonwand (Schale, Rand, Rippen)', type: 'num', step: 0.5, min: 3, unit: 'mm', show: p => p.body === 'silikon' },
      { key: 'shell', label: 'Hohle Form: Wandstärke (0 = massiv)', type: 'num', step: 0.5, min: 0, unit: 'mm', show: p => p.body === 'cross' },
      { key: 'shell_poly', label: 'Hohle Form: Low Poly aussen', type: 'num', step: 0.5, min: 0.5, unit: 'mm', show: p => p.body === 'silikon' || (p.body === 'cross' && p.shell > 0) },
      { key: 'pad_rim', label: 'Flacher Rand um die Kerze', type: 'num', step: 0.5, min: 0, unit: 'mm' },
      { key: 'blend', label: 'Breite des Übergangs', type: 'num', step: 0.5, min: 0.5, unit: 'mm' },
      LOWPOLY,
      { key: 'grid', label: 'Auflösung', type: 'num', step: 0.05, unit: 'mm' },
    ]],
  ],
  eis: [
    ['Würfel', [
      { key: 'cols', label: 'Spalten', type: 'num', step: 1, min: 1 },
      { key: 'rows', label: 'Reihen', type: 'num', step: 1, min: 1 },
      { key: 'cube_d', label: 'Durchmesser', type: 'num', unit: 'mm' },
      { key: 'cube_h', label: 'Gesamthöhe', type: 'num', unit: 'mm' },
      { key: 'base', label: 'Sockel unter tiefstem Punkt', type: 'num', unit: 'mm' },
      { key: 'exag_mode', label: 'Überhöhung', type: 'select', options: { auto: 'automatisch', fixed: 'fix' } },
      { key: 'exag', label: 'Überhöhungsfaktor', type: 'num', step: 0.05, unit: '×', disabled: p => p.exag_mode === 'auto' },
      { key: 'max_auto_exag', label: 'max. automatisch', type: 'num', step: 0.1, unit: '×', disabled: p => p.exag_mode !== 'auto' },
      { key: 'min_exag', label: 'min. automatisch (0 = aus)', type: 'num', step: 0.1, min: 0, unit: '×', disabled: p => p.exag_mode !== 'auto' },
    ]],
    ['Form-Details', [
      { key: 'fillet', label: 'Rundungen', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'draft', label: 'Entformschräge', type: 'num', step: 0.5, unit: '°' },
      { key: 'wall', label: 'Silikonwand', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'floor', label: 'Silikonboden', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'gap', label: 'Abstand zwischen Würfeln', type: 'num', unit: 'mm' },
      { key: 'rim', label: 'Silikonrand aussen', type: 'num', step: 1, unit: 'mm' },
      { key: 'corner', label: 'Eckenradius Silikonplatte', type: 'num', step: 1, unit: 'mm' },
      { key: 'pin_d', label: 'Metallstifte Ø', type: 'num', step: 1, unit: 'mm' },
      { key: 'plate_t', label: 'Dicke Silikonplatte', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'pin_depth', label: 'Stifte: Tiefe in der Aussenform', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'pin_press', label: 'Stifte: Zugabe Presssitz', type: 'num', step: 0.05, unit: 'mm' },
      { key: 'pin_slip', label: 'Stifte: Spiel beim Aufsetzen', type: 'num', step: 0.05, unit: 'mm' },
      { key: 'lid', label: 'Schiebedeckel (PETG)', type: 'check' },
      { key: 'lid_clear', label: 'Deckel: Spiel', type: 'num', step: 0.05, unit: 'mm', show: p => p.lid },
      { key: 'lid_top', label: 'Deckel: Plattendicke', type: 'num', step: 0.5, unit: 'mm', show: p => p.lid },
      { key: 'lid_wall', label: 'Deckel: Wandstärke', type: 'num', step: 0.5, unit: 'mm', show: p => p.lid },
      { key: 'lid_lip', label: 'Deckel: Lippenbreite', type: 'num', step: 0.5, unit: 'mm', show: p => p.lid },
      { key: 'lid_round', label: 'Deckel: Kantenrundung', type: 'num', step: 0.5, unit: 'mm', show: p => p.lid },
      { key: 'label', label: 'Gravur im Rahmen', type: 'text' },
      { key: 'label_depth', label: 'Gravurtiefe', type: 'num', step: 0.2, unit: 'mm' },
      LOWPOLY,
      { key: 'grid', label: 'Auflösung', type: 'num', step: 0.05, unit: 'mm' },
    ]],
  ],
  schoko: [
    ['Pralinen', [
      { key: 'shape', label: 'Form', type: 'select', options: { circle: 'rund', ngon: 'N-Eck' } },
      { key: 'n', label: 'Anzahl Ecken', type: 'num', step: 1, min: 3, show: p => p.shape === 'ngon' },
      { key: 'cols', label: 'Spalten', type: 'num', step: 1, min: 1 },
      { key: 'rows', label: 'Reihen', type: 'num', step: 1, min: 1 },
      { key: 'cube_d', label: p => p.shape === 'ngon' ? 'Durchmesser (Ecke zu Ecke)' : 'Durchmesser', type: 'num', unit: 'mm' },
      { key: 'cube_h', label: 'Gesamthöhe', type: 'num', unit: 'mm' },
      { key: 'base', label: 'Sockel unter tiefstem Punkt', type: 'num', unit: 'mm' },
      { key: 'exag_mode', label: 'Überhöhung', type: 'select', options: { auto: 'automatisch', fixed: 'fix' } },
      { key: 'exag', label: 'Überhöhungsfaktor', type: 'num', step: 0.05, unit: '×', disabled: p => p.exag_mode === 'auto' },
      { key: 'max_auto_exag', label: 'max. automatisch', type: 'num', step: 0.1, unit: '×', disabled: p => p.exag_mode !== 'auto' },
      { key: 'min_exag', label: 'min. automatisch (0 = aus)', type: 'num', step: 0.1, min: 0, unit: '×', disabled: p => p.exag_mode !== 'auto' },
    ]],
    ['Form-Details', [
      { key: 'fillet', label: 'Rundungen', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'draft', label: 'Entformschräge', type: 'num', step: 0.5, unit: '°' },
      { key: 'wall', label: 'Silikonwand', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'floor', label: 'Silikonboden', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'gap', label: 'Abstand zwischen Würfeln', type: 'num', unit: 'mm' },
      { key: 'rim', label: 'Silikonrand aussen', type: 'num', step: 1, unit: 'mm' },
      { key: 'corner', label: 'Eckenradius Silikonplatte', type: 'num', step: 1, unit: 'mm' },
      { key: 'pin_d', label: 'Metallstifte Ø', type: 'num', step: 1, unit: 'mm' },
      { key: 'plate_t', label: 'Dicke Silikonplatte', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'pin_depth', label: 'Stifte: Tiefe in der Aussenform', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'pin_press', label: 'Stifte: Zugabe Presssitz', type: 'num', step: 0.05, unit: 'mm' },
      { key: 'pin_slip', label: 'Stifte: Spiel beim Aufsetzen', type: 'num', step: 0.05, unit: 'mm' },
      LOWPOLY,
      { key: 'grid', label: 'Auflösung', type: 'num', step: 0.05, unit: 'mm' },
    ]],
  ],
  linien: [
    ['Ausschnitt', [
      SHAPE,
      { key: 'n', label: 'Anzahl Ecken', type: 'num', step: 1, min: 3, show: p => p.shape === 'ngon' },
      { key: 'size_w', label: p => p.shape === 'rect' ? 'Breite (X)' : 'Durchmesser', type: 'num', unit: 'mm' },
      { key: 'size_h', label: 'Höhe (Y)', type: 'num', unit: 'mm', show: p => p.shape === 'rect' },
      { key: 'rot', label: 'Drehung', type: 'num', unit: '°', show: p => p.shape !== 'circle' },
      { key: 'scale_den', label: 'Massstab 1:', type: 'num', step: 1000 },
    ]],
    ['Höhenlinien', [
      { key: 'unit', label: 'Einheit Abstand', type: 'select', options: { m: 'Meter', ft: 'Fuss' } },
      { key: 'interval', label: 'Abstand', type: 'num', unit: p => p.unit },
      { key: 'major_every', label: 'Hauptlinie jede n-te (0 = keine)', type: 'num', step: 1, min: 0 },
      { key: 'labels', label: 'Beschriftung', type: 'select', options: { m: 'Meter', ft: 'Fuss', none: 'keine' } },
      { key: 'style', label: 'Linien', type: 'select', options: { open: 'offen (Gravur/Schnitt)', closed: 'geschlossen (Kontur)' } },
      { key: 'line_w', label: 'Linienbreite', type: 'num', step: 0.05, unit: 'mm', show: p => p.style === 'closed' },
      { key: 'major_w', label: 'Breite Hauptlinien', type: 'num', step: 0.05, unit: 'mm', show: p => p.style === 'closed' },
      { key: 'smooth', label: 'Glättung', type: 'num', step: 0.5 },
      { key: 'font_mm', label: 'Schriftgrösse', type: 'num', step: 0.5, unit: 'mm' },
      { key: 'res_mm', label: 'Auflösung', type: 'num', step: 0.05, min: 0.05, unit: 'mm' },
    ]],
    ['Gipfel', [
      { key: 'show_peaks', label: 'Gipfel anzeigen', type: 'check' },
      { key: 'show_ele', label: 'Höhe neben dem Namen', type: 'check', show: p => p.show_peaks },
    ]],
  ],
};

// wax candle: the shape and height fields of the candle holder, plus the catch ring and the wick
F.wachs = [
  F.kerze[0],
  ['Höhe', F.kerze[1][1].filter(f => f.key !== 'min_bottom')],
  ['Rinne', [
    { key: 'ring', label: 'Rinne, die das Wachs auffängt', type: 'check' },
    { key: 'groove_w', label: 'Breite der Rinne (x)', type: 'num', step: 0.5, min: 2, unit: 'mm', show: p => p.ring },
    { key: 'groove_y', label: 'Wachsdicke unter der Rinne (y)', type: 'num', step: 0.5, min: 1, unit: 'mm', show: p => p.ring },
    { key: 'lip', label: 'Flacher Rand aussen', type: 'num', step: 0.5, min: 0, unit: 'mm', show: p => p.ring },
  ]],
  ['Docht', [{ key: 'wick_d', label: 'Dochtloch Ø', type: 'num', step: 0.1, min: 0.5, unit: 'mm' }]],
  ['Form-Details', F.kerze[2][1].filter(f => ['fillet', 'draft', 'wall', 'floor', 'body', 'sil', 'shell', 'shell_poly', 'lowpoly', 'grid'].includes(f.key))],
];

// the few fields most runs need; everything else sits in the Expert section
const STD = {
  kerze: ['shape', 'n', 'size_w', 'size_h', 'scale_den', 'exag', 'base', 'body', 'lowpoly'],
  wachs: ['shape', 'n', 'size_w', 'size_h', 'scale_den', 'exag', 'base', 'body', 'lowpoly'],
  eis: ['cols', 'rows', 'cube_d', 'cube_h', 'lid', 'lowpoly'],
  schoko: ['shape', 'n', 'cols', 'rows', 'cube_d', 'cube_h', 'lowpoly'],
  linien: ['shape', 'n', 'size_w', 'size_h', 'scale_den', 'interval', 'labels'],
};
let expertOpen = false;

function val(f, p, k) { return typeof f[k] === 'function' ? f[k](p) : f[k]; }

function renderFields() {
  const p = S[mode], box = $('#fields');
  box.innerHTML = '';
  const all = F[mode].flatMap(([, fields]) => fields), std = STD[mode];
  const expert = document.createElement('details');
  expert.open = expertOpen; expert.ontoggle = () => { expertOpen = expert.open; };
  expert.innerHTML = `<summary>${t('Experte')}</summary>`;
  const groups = [[box, 'Standard', all.filter(f => std.includes(f.key))],
    ...F[mode].map(([title, fields]) => [expert, title, fields.filter(f => !std.includes(f.key) && (!f.show || f.show(p)))])];
  for (const [parent, title, fields] of groups) {
    if (!fields.length) continue;
    const g = document.createElement('div');
    g.innerHTML = `<h3>${t(title)}</h3>`;
    for (const f of fields) {
      if (f.show && !f.show(p)) continue;
      const row = document.createElement('label'); row.className = 'row';
      row.innerHTML = `<span>${t(val(f, p, 'label'))}</span>`;
      let el;
      if (f.type === 'select') {
        el = document.createElement('select');
        for (const [k, v] of Object.entries(f.options)) el.add(new Option(t(v), k));
        el.value = String(p[f.key]);
      } else if (f.type === 'check') {
        el = document.createElement('input'); el.type = 'checkbox'; el.checked = !!p[f.key];
      } else if (f.type === 'range') {
        el = document.createElement('input'); el.type = 'range';
        el.min = f.min; el.max = f.max; el.step = f.step; el.value = p[f.key];
        el.oninput = () => { el.nextSibling.textContent = el.value + ' ' + f.unit; };
      } else {
        el = document.createElement('input'); el.type = f.type === 'text' ? 'text' : 'number';
        if (f.step) el.step = f.step; if (f.min !== undefined) el.min = f.min;
        el.value = p[f.key];
      }
      if (f.disabled && f.disabled(p)) el.disabled = true;
      el.onchange = () => {
        let v = f.type === 'check' ? el.checked : el.value;
        if (f.type === 'num' || f.type === 'range') v = parseFloat(v);
        if (['count', 'cols', 'rows', 'n'].includes(f.key)) v = Math.max(f.min ?? 1, parseInt(v) || 1);
        p[f.key] = v; save(); renderFields(); draw();
      };
      row.appendChild(el);
      const u = f.type === 'range' ? p[f.key] + ' ' + f.unit : val(f, p, 'unit');
      if (u) { const s = document.createElement('span'); s.className = 'unit'; s.textContent = u; row.appendChild(s); }
      g.appendChild(row);
    }
    parent.appendChild(g);
  }
  box.appendChild(expert);
  renderExtra();
}

// ---------------------------------------------------------------- mode-specific lists
function renderExtra() {
  const box = $('#extra'), p = S[mode];
  box.innerHTML = '';
  if (mode === 'kerze') {
    box.innerHTML = `<h3>${t('Kerzen')}</h3>`;
    p.candles.forEach((c, i) => {
      const it = document.createElement('div'); it.className = 'item';
      it.innerHTML = `<div class="head"><b>${t('Kerze {n}', { n: i + 1 })}</b><span style="flex:1"></span><button title="${t('Entfernen')}">✕</button></div>
        <label class="row"><span>${t('Loch-Durchmesser')}</span><input type="number" step="0.5" value="${c.d}"><span class="unit">mm</span></label>
        <label class="row"><span>${t('Tiefe')}</span><input type="number" step="0.5" value="${c.depth}"><span class="unit">mm</span></label>`;
      const [del] = it.querySelectorAll('button'), [d, dep] = it.querySelectorAll('input');
      del.onclick = () => { p.candles.splice(i, 1); save(); renderExtra(); draw(); };
      d.onchange = () => { c.d = parseFloat(d.value); save(); draw(); };
      dep.onchange = () => { c.depth = parseFloat(dep.value); save(); };
      box.appendChild(it);
    });
    const b = document.createElement('div'); b.className = 'btns';
    b.innerHTML = `<button id="addc">${t('+ Kerze (Teelicht)')}</button><button id="addm">${t('+ Maxi-Teelicht')}</button><button id="autoc">${t('Automatisch platzieren')}</button>`;
    box.appendChild(b);
    const add = (d, depth) => { const [x, y] = [0, 0]; p.candles.push({ d, depth, lat: p.lat, lon: p.lon }); save(); renderExtra(); draw(); };
    $('#addc').onclick = () => add(40, 15);
    $('#addm').onclick = () => add(60.5, 22);
    $('#autoc').onclick = autoPlace;
    hint(t('Klick auf die Karte setzt die Mitte. Rosa Punkt am Rand ziehen = Grösse/Massstab. Kerzen (blau) frei verschieben.'));
  } else if (mode === 'wachs') {
    box.innerHTML = `<h3>${t('Dochte')}</h3>`;
    p.wicks.forEach((w, i) => {
      const it = document.createElement('div'); it.className = 'item';
      it.innerHTML = `<div class="head"><b>${t('Docht {n}', { n: i + 1 })}</b><span style="flex:1"></span>${p.wicks.length > 1 ? `<button title="${t('Entfernen')}">✕</button>` : ''}</div>`;
      const del = it.querySelector('button');
      if (del) del.onclick = () => { p.wicks.splice(i, 1); save(); renderExtra(); draw(); };
      box.appendChild(it);
    });
    const b = document.createElement('div'); b.className = 'btns';
    b.innerHTML = `<button id="addw">${t('+ Docht')}</button>`;
    box.appendChild(b);
    $('#addw').onclick = () => { p.wicks.push({ lat: p.lat, lon: p.lon }); save(); renderExtra(); draw(); };
    hint(t('Klick auf die Karte setzt die Mitte. Dochte (blau) frei verschieben, je einen unter jeden Gipfel. Rosa Punkt am Rand ziehen = Grösse/Massstab.'));
  } else if (isCubes(mode)) {
    const used = p.cubes.reduce((a, c) => a + times(c), 0);
    box.innerHTML = `<h3>${t(mode === 'schoko' ? 'Berge ({n} ausgewählt, {s} von {c} Mulden)' : 'Berge ({n} ausgewählt, {s} von {c} Würfeln)', { n: p.cubes.length, s: used, c: cavities(p) })}</h3>`;
    p.cubes.forEach((c, i) => {
      const it = document.createElement('div'); it.className = 'item' + (i === p.active ? ' active' : '');
      const den = 2 * c.radius_m * 1000 / p.cube_d;
      it.innerHTML = `<div class="head"><input type="text" value="${c.name || ''}" placeholder="${t('Name')}"><button title="${t('Entfernen')}">✕</button></div>
        <label class="row"><span>${t('Massstab 1:')}</span><input type="number" step="1000" value="${Math.round(den)}">
          <span class="unit">${t('Anzahl')}</span><input class="times" type="number" min="1" step="1" value="${times(c)}" title="${t('So oft kommt dieser Berg in der Form vor')}"></label>`;
      const [name, sc, tm] = it.querySelectorAll('input'), [del] = it.querySelectorAll('button');
      tm.onchange = () => { c.times = times({ times: tm.value }); tm.value = c.times; save(); renderExtra(); draw(); };
      it.onclick = e => { if (p.active !== i) { p.active = i; renderExtra(); draw(); } };
      name.onchange = () => { c.name = name.value; save(); };
      sc.onchange = () => { c.radius_m = parseFloat(sc.value) * p.cube_d / 2000; save(); draw(); };
      del.onclick = e => { e.stopPropagation(); p.cubes.splice(i, 1); p.active = Math.max(0, Math.min(p.active, p.cubes.length - 1)); save(); renderExtra(); draw(); };
      box.appendChild(it);
    });
    const b = document.createElement('div'); b.className = 'btns';
    b.innerHTML = `<button id="addb">${t('+ Berg in Kartenmitte')}</button>`;
    box.appendChild(b);
    $('#addb').onclick = () => addCube(map.getCenter());
    hint(mode === 'schoko'
      ? t('„+ Berg“ fügt den Gipfel nahe der Kartenmitte hinzu. Klick auf die Karte verschiebt den aktiven Berg. Rosa Punkt ziehen = Massstab. Weniger Berge als Mulden werden wiederholt.')
      : t('„+ Berg“ fügt den Gipfel nahe der Kartenmitte hinzu. Klick auf die Karte verschiebt den aktiven Berg. Rosa Punkt ziehen = Massstab. Weniger Berge als Würfel werden wiederholt.'));
  } else {
    box.innerHTML = `<h3>${t('Gipfel im Ausschnitt')}</h3>`;
    const b = document.createElement('div'); b.className = 'btns';
    b.innerHTML = `<button id="loadp">${t('Gipfel laden')}</button><button id="allp">${t('alle')}</button><button id="nonep">${t('keine')}</button>`;
    box.appendChild(b);
    const wrap = document.createElement('div'); wrap.className = 'tablewrap'; wrap.style.marginTop = '8px';
    const sortK = p.sortKey || 'ele';
    const list = [...p.peakList].filter(k => k.inside).sort((a, b) => sortK === 'name' ? a.name.localeCompare(b.name) : (b.ele ?? -1) - (a.ele ?? -1));
    wrap.innerHTML = `<table><thead><tr><th></th><th data-k="name">${t('Name')} ${sortK === 'name' ? '▲' : ''}</th><th data-k="ele" class="num">${t('Höhe')} ${sortK === 'ele' ? '▼' : ''}</th></tr></thead><tbody></tbody></table>`;
    const tb = wrap.querySelector('tbody');
    for (const k of list) {
      const tr = document.createElement('tr');
      tr.innerHTML = `<td><input type="checkbox" ${k.on ? 'checked' : ''}></td><td>${k.name}</td><td class="num">${k.ele != null ? Math.round(k.ele) + ' m' : '?'}</td>`;
      tr.querySelector('input').onchange = e => { k.on = e.target.checked; save(); draw(); };
      tb.appendChild(tr);
    }
    wrap.querySelectorAll('th[data-k]').forEach(th => th.onclick = () => { p.sortKey = th.dataset.k; renderExtra(); });
    if (list.length) box.appendChild(wrap);
    else { const e = document.createElement('p'); e.className = 'hint'; e.textContent = t('Noch keine Gipfel geladen.'); box.appendChild(e); }
    $('#loadp').onclick = loadPeaks;
    $('#allp').onclick = () => { p.peakList.forEach(k => k.on = true); save(); renderExtra(); draw(); };
    $('#nonep').onclick = () => { p.peakList.forEach(k => k.on = false); save(); renderExtra(); draw(); };
    hint(t('Klick auf die Karte setzt die Mitte. Rosa Punkt ziehen = Grösse/Massstab. Gipfel per Häkchen an- oder abwählen.'));
  }
}
const hint = t => $('#hint').textContent = t;

// ---------------------------------------------------------------- drawing
function shapeLL(p, c) {
  const k = p.scale_den / 1000;
  return outlineMM(p).map(([x, y]) => toLL(c, x * k, y * k));
}

function draw() {
  layer.clearLayers();
  const p = S[mode];
  if (isCubes(mode)) {
    p.cubes.forEach((c, i) => {
      const act = i === p.active, style = { color: act ? '#d0d' : '#888', weight: act ? 3 : 2, fill: false };
      const n = mode === 'schoko' && p.shape === 'ngon' ? Math.max(3, p.n | 0) : 0;  // n-gon with a corner to the east, as in the mold
      (n ? L.polygon([...Array(n)].map((_, k) => toLL(c, c.radius_m * Math.cos(2 * Math.PI * k / n), c.radius_m * Math.sin(2 * Math.PI * k / n))), style)
         : L.circle([c.lat, c.lon], { radius: c.radius_m, ...style })).addTo(layer)
        .on('click', () => { p.active = i; renderExtra(); draw(); });
      L.tooltip({ permanent: true, direction: 'top', className: '' }).setLatLng([c.lat + c.radius_m / M_LAT, c.lon]).setContent((c.name || t('Berg {n}', { n: i + 1 })) + (times(c) > 1 ? ` ×${times(c)}` : '')).addTo(layer);
      if (!act) return;
      const m = L.marker([c.lat, c.lon], { draggable: true, icon: dot('centre') }).addTo(layer);
      m.on('dragend', e => { const ll = e.target.getLatLng(); c.lat = ll.lat; c.lon = ll.lng; save(); draw(); });
      const h = L.marker(toLL(c, c.radius_m, 0), { draggable: true, icon: dot('handle') }).addTo(layer);
      h.on('drag', e => { const ll = e.target.getLatLng(); const [x, y] = toM(c, ll.lat, ll.lng); c.radius_m = Math.max(50, Math.hypot(x, y)); });
      h.on('dragend', () => { save(); renderExtra(); draw(); });
    });
    return;
  }
  const c = { lat: p.lat, lon: p.lon };
  L.polygon(shapeLL(p, c), { color: '#d0d', weight: 3, fill: false, interactive: false }).addTo(layer);
  const m = L.marker([c.lat, c.lon], { draggable: true, icon: dot('centre', 12) }).addTo(layer);
  m.on('dragend', e => { const ll = e.target.getLatLng(); moveCentre(ll); });
  const v0 = outlineMM(p)[0], k = p.scale_den / 1000;
  const h = L.marker(toLL(c, v0[0] * k, v0[1] * k), { draggable: true, icon: dot('handle') }).addTo(layer);
  h.bindTooltip(t('Ziehen: Massstab ändern'));
  h.on('dragend', e => {
    const ll = e.target.getLatLng(); const [x, y] = toM(c, ll.lat, ll.lng);
    p.scale_den = Math.round(Math.hypot(x, y) / Math.hypot(...v0) * 1000 / 50) * 50; save(); renderFields(); draw();
  });
  if (mode === 'wachs') {
    p.wicks.forEach((w, i) => {
      const wm = L.marker([w.lat, w.lon], { draggable: true, icon: dot('cmark', 12) }).addTo(layer).bindTooltip(t('Docht {n}', { n: i + 1 }));
      wm.on('dragend', e => { const ll = e.target.getLatLng(); w.lat = ll.lat; w.lon = ll.lng; save(); draw(); });
    });
  }
  if (mode === 'kerze') {
    p.candles.forEach((cd, i) => {
      L.circle([cd.lat, cd.lon], { radius: cd.d / 2 * k, color: '#0bd', weight: 3, fillOpacity: .15, interactive: false }).addTo(layer);
      const cm = L.marker([cd.lat, cd.lon], { draggable: true, icon: dot('cmark', 12) }).addTo(layer).bindTooltip(t('Kerze {n}', { n: i + 1 }));
      cm.on('dragend', e => { const ll = e.target.getLatLng(); cd.lat = ll.lat; cd.lon = ll.lng; save(); draw(); });
    });
  }
  if (mode === 'linien') {
    for (const pk of p.peakList.filter(k => k.inside))
      L.circleMarker([pk.lat, pk.lon], { radius: 4, color: pk.on ? '#e00' : '#999', weight: 2, fillOpacity: .8 })
        .bindTooltip(`${pk.name}${pk.ele != null ? ' ' + Math.round(pk.ele) + ' m' : ''}`).addTo(layer)
        .on('click', () => { pk.on = !pk.on; save(); renderExtra(); draw(); });
    markInside();
  }
}

function moveCentre(ll) {
  const p = S[mode];
  const dx = ll.lat - p.lat, dy = ll.lng - p.lon;
  p.lat = ll.lat; p.lon = ll.lng;
  if (mode === 'kerze') p.candles.forEach(c => { c.lat += dx; c.lon += dy; });  // candles move with the shape
  if (mode === 'wachs') p.wicks.forEach(w => { w.lat += dx; w.lon += dy; });  // so do the wicks
  save(); if (mode === 'linien') renderExtra(); draw();
}

map.on('click', e => {
  if (isCubes(mode)) {
    const p = S[mode];
    if (!p.cubes.length) return addCube(e.latlng);
    const c = p.cubes[p.active]; c.lat = e.latlng.lat; c.lon = e.latlng.lng; save(); draw();
  } else moveCentre(e.latlng);
});

// ---------------------------------------------------------------- peaks
function markInside() {
  const p = S.linien, c = { lat: p.lat, lon: p.lon }, k = p.scale_den / 1000;
  const poly = outlineMM(p).map(([x, y]) => [x * k, y * k]);
  p.peakList.forEach(pk => pk.inside = inPoly(toM(c, pk.lat, pk.lon), poly));
}

async function peaksIn(w, s, e, n) {
  const r = await fetch('/api/peaks', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ w, s, e, n, lang: LANG }) });
  const j = await r.json(); if (j.error) throw new Error(j.error); return j.peaks;
}

async function loadPeaks() {
  const p = S.linien, ll = shapeLL(p, { lat: p.lat, lon: p.lon });
  const lats = ll.map(a => a[0]), lons = ll.map(a => a[1]);
  status(t('Gipfel laden … (beim ersten Mal in einer Gegend bis zu 1–2 Minuten)'));
  try {
    const old = new Map(p.peakList.map(k => [k.id, k.on]));
    p.peakList = (await peaksIn(Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)))
      .map(k => ({ ...k, on: old.has(k.id) ? old.get(k.id) : (k.ele || 0) > 0 }));
    markInside();
    const n = p.peakList.filter(k => k.inside).length;
    // preselect only the 8 highest so the map stays readable
    const top = p.peakList.filter(k => k.inside).sort((a, b) => (b.ele || 0) - (a.ele || 0)).slice(0, 8).map(k => k.id);
    p.peakList.forEach(k => { if (!old.has(k.id)) k.on = top.includes(k.id); });
    status(t('{n} Gipfel gefunden (die 8 höchsten sind ausgewählt).', { n }));
    save(); renderExtra(); draw();
  } catch (e) { status(e.message, true); }
}

async function addCube(ll) {
  const p = S[mode], c = { name: '', lat: ll.lat, lon: ll.lng, radius_m: mode === 'schoko' ? 700 : 1200 };
  p.cubes.push(c); p.active = p.cubes.length - 1; save(); renderExtra(); draw();
  try {  // snap to the highest named peak within ~1.5 km
    const d = 0.015;
    const pk = (await peaksIn(c.lon - d * 1.5, c.lat - d, c.lon + d * 1.5, c.lat + d)).filter(k => k.ele != null)
      .filter(k => Math.hypot(...toM(c, k.lat, k.lon)) < 1500).sort((a, b) => b.ele - a.ele)[0];
    if (pk) { c.name = pk.name; c.lat = pk.lat; c.lon = pk.lon; save(); renderExtra(); draw(); }
    else c.name = t('Berg {n}', { n: p.cubes.length });
  } catch (e) { c.name = t('Berg {n}', { n: p.cubes.length }); renderExtra(); }
}

// ---------------------------------------------------------------- jobs
function status(t, err) { const s = $('#status'); s.textContent = t; s.className = err ? 'err' : ''; }

async function runJob(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const { job } = await r.json();
  while (true) {
    await new Promise(res => setTimeout(res, 800));
    const j = await (await fetch('/api/job/' + job)).json();
    status(j.log.slice(-3).join('\n'));
    if (j.state === 'done') return j;
    if (j.state === 'error') throw new Error(j.error);
  }
}

function payload() {
  const p = { ...S[mode], source: $('#source').value, lang: LANG };
  if (mode === 'linien') { p.peaks = p.peakList.filter(k => k.on && k.inside); delete p.peakList; }
  return p;
}

async function autoPlace() {
  const p = S.kerze;
  if (!p.candles.length) p.candles.push({ d: 40, depth: 15, lat: p.lat, lon: p.lon });
  $('#go').disabled = true;
  try {
    const j = await runJob('/api/auto', payload());
    p.candles = j.result; save(); renderExtra(); draw(); status(t('Kerzen platziert.'));
  } catch (e) { status(e.message, true); }
  $('#go').disabled = false;
}

$('#go').onclick = async () => {
  if (isCubes(mode) && !S[mode].cubes.length) return status(t('Bitte zuerst mindestens einen Berg hinzufügen.'), true);
  if (mode === 'linien' && !S.linien.peakList.length && S.linien.show_peaks) await loadPeaks();
  $('#go').disabled = true; status(t('Start …'));
  const t0 = Date.now();
  try {
    const j = await runJob('/api/generate/' + mode, payload());
    showResult(j.folder, j.result);
    status(t('Fertig in {s} s.', { s: Math.round((Date.now() - t0) / 1000) }));
  } catch (e) { status(t('Fehler: {m}', { m: e.message }), true); }
  $('#go').disabled = false;
};

let lastFolder = null;
// labels of the result values (keys as in einstellungen.json); material values get their own box
const INFO = {
  Massstab: 'Massstab', Ueberhoehung: 'Überhöhung', Hoehe_mm: 'Höhe (mm)', Formhoehe_mm: 'Formhöhe (mm)', Angehoben_mm: 'Angehoben (mm)', Gespart_cm3: 'Gespart (cm³)', Beschweren_g: 'Beschweren (g)', Gelaende_m: 'Gelände (m)',
  Kerzen: 'Kerzen', Becher_tiefe_mm: 'Bechertiefe (mm)', Wand_unten_mm: 'Wand unten (mm)', Eis_cm3: 'Eis (cm³)',
  Rahmen_mm: 'Rahmen (mm)', Verankerungen: 'Verankerungen', Mulden: 'Mulden', Schokolade_g: 'Schokolade (g)', Stifte: 'Stifte', Groesse_mm: 'Grösse (mm)', Linien: 'Linien', Gipfel: 'Gipfel',
  Form_cm3: 'Form (cm³)', Docht_mm: 'Docht (mm)', Gipfelversatz_mm: 'Gipfel neben der Mitte (mm)',
};
const INFO_HIDE = ['Wuerfel', 'Material', 'Volumen_cm3', 'Gewicht_Beton_kg', 'Silikon_cm3'];

function materialHTML(m) {
  if (!m) return '';
  const w = g => g >= 1000 ? nf(g / 1000, 2) + ' kg' : nf(g) + ' g';
  const sil = m.Art === 'Silikon', wax = m.Art === 'Wachs';
  return `<div class="material"><b>${sil ? t('Benötigtes Silikon') : wax ? t('Benötigtes Wachs') : t('Benötigter Beton / Zement')}</b>
    <div>${t('{v} cm³ ≈ {w}', { v: nf(m.cm3), w: w(m.g) })}${m.Ohne_cm3 ? ' ' + t('mit Spareinsatz') : ''}</div>
    ${m.Ohne_cm3 ? `<div>${t('{v} cm³ ≈ {w}', { v: nf(m.Ohne_cm3), w: w(m.Ohne_g) })} ${t('ohne Spareinsatz')}</div>` : ''}
    <div><b>${t('mit 10 % Reserve: {v} cm³ ≈ {w}', { v: nf(m.Reserve_cm3), w: w(m.Reserve_g) })}</b></div>
    <div class="hint">${sil ? t('Gewicht bei {d} g/cm³. Bei Mischverhältnis 1:1 je {h} Komponente A und B, sonst laut Hersteller.', { d: nf(m.Dichte, 1), h: w(m.Reserve_g / 2) })
      : wax ? t('Gewicht bei {d} g/cm³. Das Wachs schrumpft beim Erkalten, die Reserve dient zum Nachgiessen.', { d: nf(m.Dichte, 1) })
      : t('Gewicht bei {d} g/cm³, angemischt.', { d: nf(m.Dichte, 1) })}</div></div>`;
}
function showResult(folder, r) {
  lastFolder = folder;
  $('#result').hidden = false;
  $('#rimg').src = `/ausgabe/${folder}/${r.preview}?t=${Date.now()}`;
  const info = Object.entries(r.info).filter(([k]) => !INFO_HIDE.includes(k));
  $('#rinfo').textContent = `ausgabe/${folder} · ` + info.map(([k, v]) => `${t(INFO[k] || k.replace(/_/g, ' '))}: ${v}`).join(' · ');
  $('#rfiles').innerHTML = materialHTML(r.info.Material)
    + `<b>${t('Dateien')}</b>` + Object.entries(r.files).map(([k, f]) => `<a href="/ausgabe/${folder}/${f}" download>${k}</a>`).join('')
    + (r.info.Wuerfel ? `<br><b>${t('Berge')}</b>` + [...new Set(r.info.Wuerfel.map(w =>  // each mountain once, also when repeated
        `<div class="hint">${w.name}: ${w.Massstab}, ${nf(w.Ueberhoehung, 2)}×, ${t('Sockel {b} mm', { b: nf(w.Sockel_mm, 1) })}</div>`))].join('') : '');
  setTimeout(() => { map.invalidateSize(); if (matchMedia('(max-width: 700px)').matches) $('#result').scrollIntoView(); }, 50);
}
$('#ropen').onclick = () => fetch('/api/open', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ folder: lastFolder, lang: LANG }) });
$('#rclose').onclick = () => { $('#result').hidden = true; setTimeout(() => map.invalidateSize(), 50); };

// ---------------------------------------------------------------- search, tabs, storage
$('#search').onsubmit = async e => {
  e.preventDefault();
  const q = $('#q').value.trim(); if (!q) return;
  const r = await (await fetch('https://nominatim.openstreetmap.org/search?format=json&limit=1&q=' + encodeURIComponent(q))).json();
  if (!r.length) return status(t('Nichts gefunden.'), true);
  const ll = L.latLng(+r[0].lat, +r[0].lon);
  map.setView(ll, 13);
  if (!isCubes(mode)) moveCentre(ll);
};

document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => {
  document.querySelectorAll('#tabs button').forEach(x => x.classList.toggle('active', x === b));
  mode = b.dataset.mode; S.mode = mode; save(); renderFields(); draw();
});

// load an einstellungen.json written by an earlier run: mode, area, all settings, candles / mountains / peaks
$('#loadbtn').onclick = () => $('#loadcfg').click();
$('#loadcfg').onchange = async () => {
  const f = $('#loadcfg').files[0]; if (!f) return;
  $('#loadcfg').value = '';
  try {
    const j = JSON.parse(await f.text()), p = j.params || {};
    const m = j.Modus || (p.cubes ? (p.kind === 'schoko' ? 'schoko' : 'eis') : p.candles ? 'kerze' : p.interval !== undefined ? 'linien' : null);
    if (!m || !S[m]) throw new Error(t('Diese Datei enthält keine Einstellungen des Geländeformers.'));
    const q = fixOld({ ...p }); delete q.lang;
    if (q.source && D.sources[q.source]) $('#source').value = q.source;
    delete q.source;
    if (m === 'linien') { q.peakList = (q.peaks || []).map(k => ({ ...k, on: true, inside: true })); delete q.peaks; }
    S[m] = { ...S[m], ...q };
    if (m === 'wachs' && !S.wachs.wicks?.length) S.wachs.wicks = [{ lat: S.wachs.lat, lon: S.wachs.lon }];
    if (isCubes(m)) S[m].active = 0;
    save();
    document.querySelector(`#tabs button[data-mode="${m}"]`).click();
    const c = isCubes(m) ? S[m].cubes[0] : S[m];
    if (c) map.setView([c.lat, c.lon], 12);
    status(t('Einstellungen geladen: {f}', { f: f.name }));
  } catch (e) { status(t('Fehler: {m}', { m: e.message }), true); }
};

function save() { localStorage.setItem(STORE, JSON.stringify({ ...S, source: $('#source').value })); }

(async function init() {
  D = await (await fetch('/api/defaults')).json();
  for (const [k, v] of Object.entries(D.sources)) $('#source').add(new Option(v, k));
  const langs = await (await fetch('/api/langs')).json();
  for (const [k, v] of Object.entries(langs)) $('#lang').add(new Option(v, k));
  const want = localStorage.getItem(LANG_STORE) || (navigator.language.startsWith('de') ? 'de' : 'en');
  $('#lang').value = langs[want] ? want : 'de';
  $('#lang').onchange = () => setLang($('#lang').value);
  await setLang($('#lang').value);
  const saved = JSON.parse(localStorage.getItem(STORE) || '{}');
  S = {
    kerze: { ...D.kerze, ...(saved.kerze || {}) },
    wachs: { ...D.wachs, ...(saved.wachs || {}) },
    eis: { ...D.eis, active: 0, ...fixOld(saved.eis ? { ...saved.eis } : {}) },
    schoko: { ...D.schoko, active: 0, ...(saved.schoko || {}) },
    linien: { ...D.linien, peakList: [], sortKey: 'ele', ...(saved.linien || {}) },
  };
  if (!S.wachs.wicks?.length) S.wachs.wicks = [{ lat: S.wachs.lat, lon: S.wachs.lon }];  // one wick in the middle
  if (!saved.kerze) S.kerze.candles = [{ d: 40, depth: 15, lat: 46.5791, lon: 7.9662 }];
  if (saved.source) $('#source').value = saved.source;
  $('#source').onchange = save;
  mode = saved.mode || 'kerze';
  document.querySelector(`#tabs button[data-mode="${mode}"]`).click();
  const p = S[mode];
  if (!isCubes(mode)) map.setView([p.lat, p.lon], 12);
  else if (p.cubes.length) map.setView([p.cubes[0].lat, p.cubes[0].lon], 13);
})();
