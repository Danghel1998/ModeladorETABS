'use strict';
// ======================= Modelador ETABS · interfaz =======================
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const fx = (v, d = 2) => (Number.isFinite(+v) ? (+v).toFixed(d) : '—');
const g = (v) => String(+(+v).toFixed(4));
let E = null;                                    // estado que devuelve el servidor
const U = { vista: 'dibujar', modo: 'Columna', sec: { Columna: '', Viga: '', Losa: '' }, piso: 1, nodoIni: null, raton: null, selFr: '', selLo: '', ocupado: false };

// ----------------------------------------------------------------- servidor
async function api(m, args = {}, { silencio = false } = {}) {
  let r;
  try {
    const res = await fetch('/api/' + m, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(args) });
    r = await res.json();
  } catch (e) { r = { ok: false, error: 'Sin respuesta del programa: ' + e.message }; }
  if (r.estado) { E = r.estado; render(); }
  if (!r.ok && !silencio) aviso(r.error, true); else if (r.ok) aviso('');
  pedirLog();
  return r;
}
function aviso(t, err) { const m = $('#msg'); m.textContent = t || ''; m.classList.toggle('err', !!err); }
function confirmar(tit, txt, si = 'Continuar') {
  return new Promise((ok) => {
    const d = $('#dlg'); $('#dTit').textContent = tit; $('#dTxt').textContent = txt; $('#dSi').textContent = si;
    const fin = (v) => { d.close(); $('#dSi').onclick = $('#dNo').onclick = null; ok(v); };
    $('#dSi').onclick = () => fin(true); $('#dNo').onclick = () => fin(false); d.onclose = () => ok(false);
    d.showModal();
  });
}

// ------------------------------------------------------------------- registro
let logI = 0, logT = null;
async function pedirLog() {
  clearTimeout(logT);
  try {
    const r = await (await fetch('/api/log_desde', { method: 'POST', body: JSON.stringify({ i: logI }) })).json();
    const d = r.res; if (d.lineas.length) { const t = $('#logtxt'); t.textContent += d.lineas.join('\n') + '\n'; t.scrollTop = t.scrollHeight; $('#logUlt').textContent = d.lineas.filter((x) => x.trim()).at(-1) || ''; }
    logI = d.i; ocupado(d.ocupado);
  } catch (e) { /* el programa se cerró */ }
  logT = setTimeout(pedirLog, U.ocupado ? 400 : 1500);
}
function ocupado(t) {
  U.ocupado = !!t; $('#spin').classList.toggle('on', U.ocupado);
  for (const b of $$('header .btn, #b1, #b2, #b3, #bSismo')) b.disabled = U.ocupado;
  if (t) $('#logUlt').textContent = t;
}
$('#logbar').onclick = () => { $('#log').classList.toggle('abierto'); $('#logTog').textContent = $('#log').classList.contains('abierto') ? '▼' : '▲'; const t = $('#logtxt'); t.scrollTop = t.scrollHeight; };

// ------------------------------------------------------------------- vistas
$('#nav').onclick = (e) => { const a = e.target.closest('a'); if (!a) return; U.vista = a.dataset.v; $$('#nav a').forEach((x) => x.classList.toggle('on', x === a)); $$('.view').forEach((v) => v.classList.toggle('on', v.id === 'v-' + U.vista)); render(); };

function secsDe(modo) { if (!E) return []; return modo === 'Losa' ? Object.keys(E.sec_losa) : Object.entries(E.sec_frame).filter(([, d]) => d.tipo === modo).map(([n]) => n); }
const pisosObj = () => ($('#cTodos').checked ? Array.from({ length: E.n_pisos }, (_, i) => i + 1) : [U.piso]);

function render() {
  if (!E) return;
  U.piso = Math.max(1, Math.min(E.n_pisos, U.piso));
  const cols = E.columnas.length, vigs = E.vigas.length, los = E.losas.length;
  for (const s of ['', '2']) { $('#estDot' + s).classList.toggle('on', E.conectado); $('#estTxt' + s).textContent = E.conectado ? (E.vivo ? 'Conectado a ETABS · en vivo' : 'Conectado a ETABS') : 'Sin conexión con ETABS'; }
  $('#arch').textContent = E.ruta ? E.ruta.split(/[\\/]/).pop() : 'modelo sin guardar';
  $('#resumen').textContent = `${E.n_pisos} pisos · ${cols} columnas · ${vigs} vigas · ${los} losas`;
  $('#cVivo').checked = E.vivo;
  $('#bConectar').textContent = E.conectado ? 'Reconectar ETABS' : 'Conectar ETABS';
  // barra de dibujo
  $$('#segModo button').forEach((b) => b.classList.toggle('on', b.dataset.m === U.modo));
  const ss = secsDe(U.modo); if (!ss.includes(U.sec[U.modo])) U.sec[U.modo] = ss[0] || '';
  $('#sSec').innerHTML = ss.map((n) => `<option ${n === U.sec[U.modo] ? 'selected' : ''}>${esc(n)}</option>`).join(''); $('#sSec').disabled = U.modo === 'Borrar' || !ss.length;
  $('#sPiso').innerHTML = Array.from({ length: E.n_pisos }, (_, i) => E.n_pisos - i).map((p) => `<option value="${p}" ${p === U.piso ? 'selected' : ''}>Piso ${p}  (z = ${fx(E.elev[p])} m)</option>`).join('');
  const enP = (L) => L.filter(([k]) => k[0] === U.piso).length;
  $('#kpi').innerHTML = `<div><b>${enP(E.columnas)}</b>columnas en el piso</div><div><b>${enP(E.vigas)}</b>vigas en el piso</div><div><b>${enP(E.losas)}</b>losas en el piso</div><div><b>${cols} · ${vigs} · ${los}</b>columnas · vigas · losas en total</div>`;
  dibujarPlanta();
  // geometría
  const sep = (v) => v.slice(1).map((x, i) => g(x - v[i])).join(', ');
  if (document.activeElement?.closest('#v-geometria') == null) { $('#gAlt').value = E.alturas.map(g).join(', '); $('#gX').value = sep(E.ejes_x); $('#gY').value = sep(E.ejes_y); }
  $('#gRes').innerHTML = [['Pisos', E.n_pisos], ['Altura total', fx(E.elev.at(-1)) + ' m'], ['Ejes en X', `${E.lab_x.length} (${E.lab_x[0]} … ${E.lab_x.at(-1)}) · largo ${fx(E.ejes_x.at(-1))} m`], ['Ejes en Y', `${E.lab_y.length} (${E.lab_y[0]} … ${E.lab_y.at(-1)}) · ancho ${fx(E.ejes_y.at(-1))} m`]].map(([a, b]) => `<tr><td>${a}</td><td class="n">${b}</td></tr>`).join('');
  // materiales
  $('#tConc').innerHTML = Object.entries(E.concretos).map(([n, fc]) => `<tr><td>${esc(n)}</td><td class="n">${g(fc)}</td><td class="n">${Math.round(15000 * Math.sqrt(fc)).toLocaleString('es')}</td><td class="n"><button class="btn sm" data-qc="${esc(n)}">Quitar</button></td></tr>`).join('');
  if (document.activeElement !== $('#mFy')) $('#mFy').value = g(E.fy);
  const mats = Object.keys(E.concretos).map((n) => `<option>${esc(n)}</option>`).join('');
  for (const id of ['#fMat', '#lMat']) { const v = $(id).value; $(id).innerHTML = mats; if (E.concretos[v]) $(id).value = v; }
  // secciones
  const usos = (L, n) => L.filter(([, s]) => s === n).length;
  $('#tFr').innerHTML = Object.entries(E.sec_frame).map(([n, d]) => `<tr data-fr="${esc(n)}" class="${n === U.selFr ? 'on' : ''}"><td><b>${esc(n)}</b></td><td>${d.tipo}</td><td class="n">${g(d.b)}</td><td class="n">${g(d.h)}</td><td>${esc(d.mat)}</td><td class="n">${usos(d.tipo === 'Columna' ? E.columnas : E.vigas, n)}</td><td class="n"><button class="btn sm" data-qf="${esc(n)}">Quitar</button></td></tr>`).join('');
  $('#tLo').innerHTML = Object.entries(E.sec_losa).map(([n, d]) => `<tr data-lo="${esc(n)}" class="${n === U.selLo ? 'on' : ''}"><td><b>${esc(n)}</b></td><td>${d.tipo}</td><td class="n">${g(d.e)}</td><td class="n">${g(d.cm)}</td><td class="n">${g(d.cv)}</td><td class="n">${usos(E.losas, n)}</td><td class="n"><button class="btn sm" data-ql="${esc(n)}">Quitar</button></td></tr>`).join('');
  // sismo
  const s = E.sismo, op = E.opciones, opc = { zona: op.zona, suelo: op.suelo, categoria: op.categoria, sist_x: op.sistema, sist_y: op.sistema };
  for (const el of $$('[data-s]')) {
    const k = el.dataset.s; if (document.activeElement === el) continue;
    if (el.tagName === 'SELECT') { el.innerHTML = opc[k].map((o) => `<option ${String(s[k]) === o ? 'selected' : ''}>${esc(o)}</option>`).join(''); }
    else if (el.type === 'checkbox') el.checked = !!s[k]; else el.value = g(s[k]);
  }
  // valores manuales: los campos solo se editan con la casilla activa
  for (const el of $$('#sManual input')) el.disabled = !s.manual;
  for (const k of ['zona', 'suelo']) { const el = $(`[data-s="${k}"]`); if (el) el.disabled = !!s.manual; }
  const P = E.params; let t = `Z = ${fx(P.Z)}   U = ${fx(P.U)}   S = ${fx(P.S)}   TP = ${fx(P.TP)} s   TL = ${fx(P.TL)} s${P.manual ? '   (manual)' : ''}\nhn = ${fx(P.hn)} m   masa = CM + ${P.masa_cv * 100} % CV\n`;
  for (const d of ['X', 'Y']) { const q = P[d]; t += `\n${d}: ${q.sistema}   R0 = ${q.R0}   R = ${g(q.R)}\n   T ≈ ${fx(q.T, 3)} s (hn/${q.CT})   C = ${fx(q.C)}   k = ${fx(q.k)}\n   ZUCS/R = ${fx(q.coef, 4)}\n`; }
  $('#sPar').textContent = t; dibujarEspectro();
  modelo3D();
}

// ------------------------------------------------------------------- acciones de cabecera
$('#bNuevo').onclick = async () => { if (await confirmar('Modelo nuevo', '¿Empezar un modelo nuevo? Se pierde lo que no hayas guardado.', 'Empezar nuevo')) { U.piso = 1; api('nuevo'); } };
$('#bAbrir').onclick = () => api('abrir');
$('#bGuardar').onclick = (e) => api('guardar', { como: e.shiftKey });
$('#bConectar').onclick = $('#b1').onclick = () => api('conectar');
const construir = async () => { if (await confirmar('Construir en ETABS', 'Se creará un modelo NUEVO en ETABS con todo lo de esta interfaz. Lo que tengas abierto en ETABS sin guardar se perderá.', 'Construir')) api('construir'); };
$('#bConstruir').onclick = $('#b2').onclick = construir;
const analizar = async () => {
  const r = await api('analizar', { detectar: $('#cDetectar').checked });
  if (r.ok) { $('#rep').textContent = r.res.reporte.join('\n'); $('#rep').classList.remove('mute'); $('#bCopiarRep').hidden = false; $('#nav a[data-v=etabs]').click(); }
};
$('#bAnalizar').onclick = $('#b3').onclick = analizar;
$('#bCopiarRep').onclick = () => navigator.clipboard?.writeText($('#rep').textContent).then(() => aviso('Reporte copiado.'));
$('#cVivo').onchange = (e) => api('poner_vivo', { vivo: e.target.checked });

// ------------------------------------------------------------------- geometría / materiales / secciones
$('#bGeo').onclick = async () => {
  const r = await api('geometria', { alturas: $('#gAlt').value, sx: $('#gX').value, sy: $('#gY').value });
  if (r.ok && r.res.reconstruir && await confirmar('ETABS', 'Cambiaste pisos o ejes. ¿Reconstruir el modelo en ETABS ahora?', 'Reconstruir')) api('construir');
};
$('#bConc').onclick = () => api('concreto_agregar', { fc: $('#mFc').value });
$('#bFy').onclick = () => api('acero', { fy: $('#mFy').value });
$('#tConc').onclick = (e) => { const b = e.target.closest('[data-qc]'); if (b) api('concreto_quitar', { nom: b.dataset.qc }); };
$('#tFr').onclick = (e) => {
  const q = e.target.closest('[data-qf]'); if (q) { api('frame_quitar', { nom: q.dataset.qf }); return; }
  const tr = e.target.closest('tr[data-fr]'); if (!tr) return; const n = tr.dataset.fr, d = E.sec_frame[n]; U.selFr = n;
  $('#fTipo').value = d.tipo; $('#fB').value = g(d.b); $('#fH').value = g(d.h); $('#fMat').value = d.mat; $('#fNom').value = n; render();
};
$('#tLo').onclick = (e) => {
  const q = e.target.closest('[data-ql]'); if (q) { api('losa_quitar', { nom: q.dataset.ql }); return; }
  const tr = e.target.closest('tr[data-lo]'); if (!tr) return; const n = tr.dataset.lo, d = E.sec_losa[n]; U.selLo = n;
  $('#lTipo').value = d.tipo; $('#lE').value = g(d.e); $('#lMat').value = d.mat; $('#lCm').value = g(d.cm); $('#lCv').value = g(d.cv); $('#lNom').value = n; render();
};
$('#bFr').onclick = async () => { const r = await api('frame_guardar', { tipo: $('#fTipo').value, b: $('#fB').value, h: $('#fH').value, mat: $('#fMat').value, nom: $('#fNom').value }); if (r.ok) { U.selFr = r.res.nombre; U.sec[$('#fTipo').value] = r.res.nombre; render(); } };
$('#bLo').onclick = async () => { const r = await api('losa_guardar', { tipo: $('#lTipo').value, e: $('#lE').value, mat: $('#lMat').value, cm: $('#lCm').value, cv: $('#lCv').value, nom: $('#lNom').value }); if (r.ok) { U.selLo = r.res.nombre; U.sec.Losa = r.res.nombre; render(); } };

// ------------------------------------------------------------------- sismo
let tS = null;
$('#v-sismo').addEventListener('change', (e) => {
  const el = e.target.closest('[data-s]'); if (!el) return;
  const datos = {}; for (const x of $$('[data-s]')) datos[x.dataset.s] = x.type === 'checkbox' ? x.checked : x.value;
  clearTimeout(tS); tS = setTimeout(() => api('sismo', { datos }), 60);
});
$('#bSismo').onclick = async () => { const r = await api('aplicar_sismo'); if (r.ok && r.res?.msg) aviso(r.res.msg); };
function dibujarEspectro() {
  const svg = $('#sEsp'); if (!svg || !E || U.vista !== 'sismo') return;
  const W = svg.clientWidth || 500, H = svg.clientHeight || 250, mx = 46, my = 22, T = E.espectro.T, tmax = 4;
  const smax = Math.max(...E.espectro.X, ...E.espectro.Y) * 1.15 || 1;
  const X = (t) => mx + (W - mx - 12) * t / tmax, Y = (v) => H - my - (H - 2 * my) * v / smax;
  const linea = (S) => T.map((t, i) => [t, S[i]]).filter(([t]) => t <= tmax).map(([t, s], i) => `${i ? 'L' : 'M'}${X(t).toFixed(1)},${Y(s).toFixed(1)}`).join('');
  let h = `<g stroke="var(--line)">${[0, 1, 2, 3, 4].map((t) => `<line x1="${X(t)}" x2="${X(t)}" y1="${my - 6}" y2="${H - my}"/>`).join('')}</g>`;
  h += `<line x1="${mx}" x2="${W - 8}" y1="${H - my}" y2="${H - my}" stroke="var(--mute)"/><line x1="${mx}" x2="${mx}" y1="${my - 8}" y2="${H - my}" stroke="var(--mute)"/>`;
  h += [0, 1, 2, 3, 4].map((t) => `<text x="${X(t)}" y="${H - my + 15}" text-anchor="middle" font-size="11" fill="var(--mute)">${t}</text>`).join('');
  h += `<text x="${mx - 6}" y="${Y(smax / 1.15) + 4}" text-anchor="end" font-size="11" fill="var(--mute)">${fx(smax / 1.15, 3)}</text><text x="${W - 10}" y="${H - my - 6}" text-anchor="end" font-size="11" fill="var(--mute)">T (s)</text><text x="${mx + 6}" y="${my - 6}" font-size="11" fill="var(--mute)">Sa/g</text>`;
  h += `<path d="${linea(E.espectro.X)}" fill="none" stroke="var(--col)" stroke-width="2.4"/><path d="${linea(E.espectro.Y)}" fill="none" stroke="var(--acc)" stroke-width="2" stroke-dasharray="6 4"/>`;
  h += `<text x="${W - 14}" y="${my + 4}" text-anchor="end" font-size="12" font-weight="600" fill="var(--col)">E030_X</text><text x="${W - 14}" y="${my + 20}" text-anchor="end" font-size="12" font-weight="600" fill="var(--acc)">E030_Y</text>`;
  svg.innerHTML = h;
}

// ------------------------------------------------------------------- planta
const cv = $('#cv'), cx = cv.getContext('2d');
const CSSC = {};
function css(v) { // resuelve var(--x) (con light-dark) a un color real
  const k = v + (matchMedia('(prefers-color-scheme: dark)').matches ? 'd' : 'l'); if (CSSC[k]) return CSSC[k];
  const i = document.createElement('i'); i.style.color = `var(${v})`; document.body.appendChild(i);
  const c = getComputedStyle(i).color; i.remove();
  const m = c.match(/[\d.]+/g); return (CSSC[k] = m ? '#' + m.slice(0, 3).map((x) => (+x | 0).toString(16).padStart(2, '0')).join('') : '#888888');
}
let ESC = null;
function escala() {
  const r = cv.getBoundingClientRect(), dx = Math.max(E.ejes_x.at(-1), 1), dy = Math.max(E.ejes_y.at(-1), 1), mg = 64, arriba = 46;
  const s = Math.min((r.width - 2 * mg) / dx, (r.height - 2 * mg - arriba) / dy);
  return { s, ox: (r.width - s * dx) / 2, oy: (r.height + arriba + s * dy) / 2, W: r.width, H: r.height };
}
const w2c = (x, y) => [ESC.ox + ESC.s * x, ESC.oy - ESC.s * y], c2w = (px, py) => [(px - ESC.ox) / ESC.s, (py - ESC.oy) / -ESC.s];
const xy = (n) => [E.ejes_x[n[0]], E.ejes_y[n[1]]];
function dibujarPlanta() {
  if (!E || U.vista !== 'dibujar') return;
  const r = cv.getBoundingClientRect(), dpr = devicePixelRatio || 1;
  if (!r.width) return;
  cv.width = r.width * dpr; cv.height = r.height * dpr; cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.clearRect(0, 0, r.width, r.height);
  ESC = escala(); const s = ESC.s, p = U.piso, ext = 0.6, x1 = E.ejes_x.at(-1), y1 = E.ejes_y.at(-1);
  const C = { ink: css('--ink'), mute: css('--mute'), line: css('--line'), col: css('--col'), vig: css('--vig'), los: css('--los'), sel: css('--sel'), card: css('--card'), acc: css('--acc') };
  cx.font = '12px Archivo, system-ui'; cx.textAlign = 'center'; cx.textBaseline = 'middle';
  // losas
  for (const [[pp, i, j], sec] of E.losas) {
    if (pp !== p) continue; const a = w2c(E.ejes_x[i], E.ejes_y[j]), b = w2c(E.ejes_x[i + 1], E.ejes_y[j + 1]);
    cx.fillStyle = C.los; cx.globalAlpha = 0.22; cx.fillRect(a[0], b[1], b[0] - a[0], a[1] - b[1]); cx.globalAlpha = 1;
    cx.fillStyle = C.mute; cx.fillText(sec, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
  }
  // ejes
  cx.setLineDash([5, 4]); cx.strokeStyle = C.mute; cx.lineWidth = 1; cx.globalAlpha = 0.6;
  E.ejes_x.forEach((x) => { const a = w2c(x, -ext), b = w2c(x, y1 + ext); cx.beginPath(); cx.moveTo(...a); cx.lineTo(...b); cx.stroke(); });
  E.ejes_y.forEach((y) => { const a = w2c(-ext, y), b = w2c(x1 + ext, y); cx.beginPath(); cx.moveTo(...a); cx.lineTo(...b); cx.stroke(); });
  cx.setLineDash([]); cx.globalAlpha = 1;
  const burb = (x, y, t) => { cx.beginPath(); cx.arc(x, y, 12, 0, 7); cx.fillStyle = C.card; cx.fill(); cx.strokeStyle = C.mute; cx.lineWidth = 1.4; cx.stroke(); cx.fillStyle = C.ink; cx.font = '600 12px Archivo, system-ui'; cx.fillText(t, x, y + 0.5); };
  E.ejes_x.forEach((x, i) => { const b = w2c(x, y1 + ext); burb(b[0], b[1] - 15, E.lab_x[i]); });
  E.ejes_y.forEach((y, j) => { const a = w2c(-ext, y); burb(a[0] - 15, a[1], E.lab_y[j]); });
  cx.font = '11.5px Archivo, system-ui'; cx.fillStyle = C.mute;
  for (let k = 0; k < E.ejes_x.length - 1; k++) { const [px, py] = w2c((E.ejes_x[k] + E.ejes_x[k + 1]) / 2, -ext); cx.fillText(g(E.ejes_x[k + 1] - E.ejes_x[k]), px, py + 14); }
  for (let k = 0; k < E.ejes_y.length - 1; k++) { const [px, py] = w2c(x1 + ext, (E.ejes_y[k] + E.ejes_y[k + 1]) / 2); cx.fillText(g(E.ejes_y[k + 1] - E.ejes_y[k]), px + 20, py); }
  // vigas
  cx.lineCap = 'butt';
  for (const [[pp, n1, n2], sec] of E.vigas) {
    if (pp !== p) continue; const a = w2c(...xy(n1)), b = w2c(...xy(n2));
    cx.strokeStyle = C.vig; cx.lineWidth = Math.max(4, (E.sec_frame[sec]?.b || 0.25) * s); cx.beginPath(); cx.moveTo(...a); cx.lineTo(...b); cx.stroke();
  }
  // columnas
  for (const [[pp, i, j], sec] of E.columnas) {
    if (pp !== p) continue; const d = E.sec_frame[sec] || { b: 0.4, h: 0.4 }, [px, py] = w2c(E.ejes_x[i], E.ejes_y[j]);
    const hb = Math.max(6, d.b * s / 2), hh = Math.max(6, d.h * s / 2);
    cx.fillStyle = C.col; cx.fillRect(px - hb, py - hh, 2 * hb, 2 * hh); cx.strokeStyle = C.card; cx.lineWidth = 1.5; cx.strokeRect(px - hb, py - hh, 2 * hb, 2 * hh);
  }
  // nudo cercano y vista previa de viga
  if (U.raton && U.modo !== 'Losa') { const n = nodoCercano(...U.raton); if (n) { const [px, py] = w2c(...xy(n)); cx.beginPath(); cx.arc(px, py, 9, 0, 7); cx.strokeStyle = C.sel; cx.lineWidth = 2; cx.globalAlpha = 0.6; cx.stroke(); cx.globalAlpha = 1; } }
  if (U.nodoIni) {
    const a = w2c(...xy(U.nodoIni)); cx.beginPath(); cx.arc(a[0], a[1], 9, 0, 7); cx.strokeStyle = C.sel; cx.lineWidth = 2.5; cx.stroke();
    if (U.raton) { cx.setLineDash([7, 4]); cx.beginPath(); cx.moveTo(...a); cx.lineTo(...U.raton); cx.stroke(); cx.setLineDash([]); }
  }
  if (U.raton && U.modo === 'Losa') { const pa = pano(...U.raton); if (pa) { const a = w2c(E.ejes_x[pa[0]], E.ejes_y[pa[1]]), b = w2c(E.ejes_x[pa[0] + 1], E.ejes_y[pa[1] + 1]); cx.strokeStyle = C.sel; cx.lineWidth = 2; cx.setLineDash([6, 4]); cx.strokeRect(a[0], b[1], b[0] - a[0], a[1] - b[1]); cx.setLineDash([]); } }
  $('#pTit').textContent = `Planta · Piso ${p}  (z = ${fx(E.elev[p])} m)`;
  const vivo = E.conectado && E.vivo; $('#pVivo').innerHTML = vivo ? '<span class="ok">● En vivo → ETABS</span>' : E.conectado ? '<span class="warn">● ETABS conectado (en vivo apagado)</span>' : '<span class="bad">● Sin ETABS: solo en esta interfaz</span>';
  $('#pAyuda').innerHTML = { Columna: 'Clic en una intersección de ejes', Viga: 'Clic en el nudo inicial y luego en el final · se encadenan · Esc corta', Losa: 'Clic dentro de un paño', Borrar: 'Clic sobre la columna, viga o losa a borrar' }[U.modo] + ($('#cTodos').checked ? '<br><b>Se aplica a todos los pisos</b>' : '');
}
function nodoCercano(px, py, tol = 18) { let m = null, dm = tol; E.ejes_x.forEach((x, i) => E.ejes_y.forEach((y, j) => { const [a, b] = w2c(x, y), d = Math.hypot(a - px, b - py); if (d < dm) { m = [i, j]; dm = d; } })); return m; }
function pano(px, py) { const [x, y] = c2w(px, py); for (let i = 0; i < E.ejes_x.length - 1; i++) if (E.ejes_x[i] < x && x < E.ejes_x[i + 1]) for (let j = 0; j < E.ejes_y.length - 1; j++) if (E.ejes_y[j] < y && y < E.ejes_y[j + 1]) return [i, j]; return null; }
function vigaCercana(px, py, tol = 9) {
  let m = null, dm = tol;
  for (const [k] of E.vigas) { if (k[0] !== U.piso) continue; const a = w2c(...xy(k[1])), b = w2c(...xy(k[2])), vx = b[0] - a[0], vy = b[1] - a[1], L2 = vx * vx + vy * vy || 1, t = Math.max(0, Math.min(1, ((px - a[0]) * vx + (py - a[1]) * vy) / L2)), d = Math.hypot(px - a[0] - t * vx, py - a[1] - t * vy); if (d < dm) { m = k; dm = d; } }
  return m;
}
const txtP = (ps) => (ps.length > 1 ? 'todos los pisos' : 'piso ' + ps[0]);
const nom = (n) => E.lab_x[n[0]] + '-' + E.lab_y[n[1]];
cv.addEventListener('pointermove', (e) => { const r = cv.getBoundingClientRect(); U.raton = [e.clientX - r.left, e.clientY - r.top]; dibujarPlanta(); });
cv.addEventListener('pointerleave', () => { U.raton = null; dibujarPlanta(); });
cv.addEventListener('click', async (e) => {
  if (!E || U.ocupado) return;
  const r = cv.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top, ps = pisosObj(), sec = U.sec[U.modo];
  const falta = () => aviso(`Primero crea una sección de ${U.modo.toLowerCase()} en la pestaña Secciones.`, true);
  if (U.modo === 'Columna') {
    const n = nodoCercano(px, py); if (!n) return; if (!sec) return falta();
    api('colocar', { tipo: 'C', claves: ps.map((p) => [p, ...n]), sec, texto: `Columna ${sec} en ${nom(n)}, ${txtP(ps)}` });
  } else if (U.modo === 'Viga') {
    const n = nodoCercano(px, py); if (!n) return;
    if (!U.nodoIni) { U.nodoIni = n; dibujarPlanta(); return; }
    if (n[0] === U.nodoIni[0] && n[1] === U.nodoIni[1]) return; if (!sec) return falta();
    const n1 = U.nodoIni; U.nodoIni = n;
    api('colocar', { tipo: 'V', claves: ps.map((p) => [p, n1, n]), sec, texto: `Viga ${sec} ${nom(n1)} → ${nom(n)}, ${txtP(ps)}` });
  } else if (U.modo === 'Losa') {
    const pa = pano(px, py); if (!pa) return; if (!sec) return falta();
    api('colocar', { tipo: 'L', claves: ps.map((p) => [p, ...pa]), sec, texto: `Losa ${sec} en paño ${E.lab_x[pa[0]]}-${E.lab_x[pa[0] + 1]} / ${E.lab_y[pa[1]]}-${E.lab_y[pa[1] + 1]}, ${txtP(ps)}` });
  } else {
    const n = nodoCercano(px, py, 11);
    if (n && ps.some((p) => E.columnas.some(([k]) => k[0] === p && k[1] === n[0] && k[2] === n[1]))) return api('borrar', { tipo: 'C', claves: ps.map((p) => [p, ...n]), texto: `Columna ${nom(n)} borrada, ${txtP(ps)}` });
    const k = vigaCercana(px, py); if (k) return api('borrar', { tipo: 'V', claves: ps.map((p) => [p, k[1], k[2]]), texto: `Viga ${nom(k[1])} → ${nom(k[2])} borrada, ${txtP(ps)}` });
    const pa = pano(px, py); if (pa) return api('borrar', { tipo: 'L', claves: ps.map((p) => [p, ...pa]), texto: `Losa borrada, ${txtP(ps)}` });
  }
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') { U.nodoIni = null; dibujarPlanta(); }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); $('#bGuardar').click(); }
});
$('#segModo').onclick = (e) => { const b = e.target.closest('button'); if (!b) return; U.modo = b.dataset.m; U.nodoIni = null; render(); };
$('#sSec').onchange = (e) => { U.sec[U.modo] = e.target.value; };
$('#sPiso').onchange = (e) => { U.piso = +e.target.value; U.nodoIni = null; render(); };
$('#cTodos').onchange = () => dibujarPlanta();
const llenar = (t, m) => { const sec = U.sec[m] || secsDe(m)[0]; if (!sec) return aviso(`Primero crea una sección de ${m.toLowerCase()}.`, true); api('llenar', { tipo: t, pisos: pisosObj(), sec }); };
$('#fCol').onclick = () => llenar('C', 'Columna'); $('#fVig').onclick = () => llenar('V', 'Viga'); $('#fLos').onclick = () => llenar('L', 'Losa');
$('#fCopia').onclick = async () => { if (await confirmar('Copiar piso', `¿Copiar los elementos del piso ${U.piso} a todos los demás pisos? Se reemplaza lo que tengan.`, 'Copiar')) api('copiar_piso', { piso: U.piso }); };
new ResizeObserver(() => dibujarPlanta()).observe(cv);
new ResizeObserver(() => dibujarEspectro()).observe($('#sEsp'));

// ------------------------------------------------------------------- 3D
const M = { listo: false, vista: '3d' };
function iniciar3D() {
  if (M.listo || !window.THREE) return;
  const box = $('#m3d'); box.textContent = '';
  let R;
  try { R = new THREE.WebGLRenderer({ antialias: true, alpha: true }); } catch (e) { box.textContent = 'Este equipo no permite gráficos 3D (WebGL) en la ventana.'; return; }
  R.setPixelRatio(Math.min(2, devicePixelRatio)); box.appendChild(R.domElement);
  const scene = new THREE.Scene(), camP = new THREE.PerspectiveCamera(40, 1, 0.05, 5000), camO = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.05, 10000), ctl = new THREE.OrbitControls(camP, R.domElement);
  ctl.enableDamping = true; ctl.dampingFactor = 0.12; ctl.screenSpacePanning = true;
  scene.add(new THREE.HemisphereLight(0xffffff, 0x888888, 0.85)); const dl = new THREE.DirectionalLight(0xffffff, 0.55); dl.position.set(1, 2, 1.5); scene.add(dl);
  Object.assign(M, { R, scene, cam: camP, camP, camO, ctl, grupo: new THREE.Group(), listo: true }); scene.add(M.grupo);
  M.redim = () => { const w = box.clientWidth, h = box.clientHeight; if (!w || !h) return; R.setSize(w, h); camP.aspect = w / h; camP.updateProjectionMatrix(); orto(); };
  new ResizeObserver(() => M.redim()).observe(box); M.redim();
  const ray = new THREE.Raycaster(), mv = new THREE.Vector2();
  R.domElement.addEventListener('pointermove', (e) => {
    const b = R.domElement.getBoundingClientRect(); mv.set(((e.clientX - b.left) / b.width) * 2 - 1, -((e.clientY - b.top) / b.height) * 2 + 1); ray.setFromCamera(mv, M.cam);
    const h = ray.intersectObjects(M.grupo.children.filter((o) => o.userData.t && o.visible), false)[0], t = $('#mTip');
    if (!h) { t.style.display = 'none'; return; }
    const u = h.object.userData; t.style.display = 'block'; t.style.left = (e.clientX - b.left + 12) + 'px'; t.style.top = (e.clientY - b.top + 12) + 'px'; t.textContent = `${u.t} ${u.lab} · piso ${u.p} · ${u.sec}`;
  });
  R.domElement.addEventListener('pointerleave', () => { $('#mTip').style.display = 'none'; });
  (function loop() { requestAnimationFrame(loop); ctl.update(); R.render(scene, M.cam); })();
}
const V3 = (x, y, z) => new THREE.Vector3(x, z, -y);                // ETABS (X, Y, Z arriba) → escena
function etiqueta(txt, col, circ, sz) {
  const c = document.createElement('canvas'), W = circ ? 128 : 64 + txt.length * 34; c.width = W; c.height = 128; const k = c.getContext('2d');
  k.font = 'bold 64px Archivo, system-ui, sans-serif'; k.textAlign = 'center'; k.textBaseline = 'middle';
  if (circ) { k.fillStyle = '#ffffff'; k.beginPath(); k.arc(64, 64, 56, 0, 7); k.fill(); k.lineWidth = 7; k.strokeStyle = col; k.stroke(); }
  k.fillStyle = col; k.fillText(txt, W / 2, 68);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false, transparent: true })); sp.scale.set(sz * W / 128, sz, 1); sp.renderOrder = 10; return sp;
}
function modelo3D() {
  if (!E) return; iniciar3D(); if (!M.listo) return;
  const G = M.grupo; G.traverse((o) => { if (o !== G) { o.geometry?.dispose(); o.material?.map?.dispose(); o.material?.dispose(); } }); G.clear();
  const col = (v) => new THREE.Color(css(v)), modo = $('#mPiso').value, pa = U.piso;
  const visP = (p) => !modo || (modo === 'act' ? p <= pa : p === pa);
  const mat = (c, act, op = 1) => new THREE.MeshLambertMaterial({ color: c, transparent: !act || op < 1, opacity: (act ? 1 : 0.28) * op, depthWrite: act && op === 1, side: THREE.DoubleSide });
  const borde = new THREE.LineBasicMaterial({ color: 0x0b1220, transparent: true, opacity: 0.35 });
  const add = (m, u) => { m.userData = u; if (u.t !== 'Losa') m.add(new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry, 30), borde)); G.add(m); };
  const cC = col('--col'), cV = col('--vig'), cL = col('--los');
  for (const [[p, i, j], sec] of E.columnas) {
    if (!visP(p)) continue; const d = E.sec_frame[sec] || { b: 0.4, h: 0.4 }, x = E.ejes_x[i], y = E.ejes_y[j], z0 = E.elev[p - 1], z1 = E.elev[p];
    const m = new THREE.Mesh(new THREE.BoxGeometry(d.b, z1 - z0, d.h), mat(cC, p === pa || !!modo)); m.position.copy(V3(x, y, (z0 + z1) / 2));
    add(m, { t: 'Columna', lab: E.lab_x[i] + '-' + E.lab_y[j], p, sec });
  }
  for (const [[p, n1, n2], sec] of E.vigas) {
    if (!visP(p)) continue; const d = E.sec_frame[sec] || { b: 0.25, h: 0.5 }, z = E.elev[p], A = V3(...xy(n1), z - d.h / 2), B = V3(...xy(n2), z - d.h / 2);
    const m = new THREE.Mesh(new THREE.BoxGeometry(d.b, d.h, A.distanceTo(B)), mat(cV, p === pa || !!modo)); m.position.copy(A).add(B).multiplyScalar(0.5); m.lookAt(B);
    add(m, { t: 'Viga', lab: `${E.lab_x[n1[0]]}${E.lab_y[n1[1]]}–${E.lab_x[n2[0]]}${E.lab_y[n2[1]]}`, p, sec });
  }
  if ($('#mLos').checked) for (const [[p, i, j], sec] of E.losas) {
    if (!visP(p)) continue; const e = E.sec_losa[sec]?.e || 0.2, xa = E.ejes_x[i], xb = E.ejes_x[i + 1], ya = E.ejes_y[j], yb = E.ejes_y[j + 1], z = E.elev[p];
    const m = new THREE.Mesh(new THREE.BoxGeometry(xb - xa, e, yb - ya), mat(cL, p === pa || !!modo, 0.45)); m.position.copy(V3((xa + xb) / 2, (ya + yb) / 2, z - e / 2));
    add(m, { t: 'Losa', lab: `${E.lab_x[i]}-${E.lab_x[i + 1]} / ${E.lab_y[j]}-${E.lab_y[j + 1]}`, p, sec });
  }
  // ejes, niveles y triedro
  const x0 = 0, x1 = E.ejes_x.at(-1), y0 = 0, y1 = E.ejes_y.at(-1), ext = Math.max(x1, y1, 3), m = ext * 0.1, sz = ext * 0.06, ink = '#' + col('--mute').getHexString();
  if ($('#mEjes').checked) {
    const lm = new THREE.LineDashedMaterial({ color: col('--mute'), dashSize: ext * 0.02, gapSize: ext * 0.012, transparent: true, opacity: 0.8 });
    const linea = (a, b, gp = G) => { const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints([a, b]), lm); l.computeLineDistances(); gp.add(l); };
    const burb = (v, t) => { const s = etiqueta(t, ink, true, sz); s.position.copy(v); G.add(s); };
    E.ejes_x.forEach((x, i) => { linea(V3(x, y0 - m, 0), V3(x, y1 + m, 0)); burb(V3(x, y0 - m - sz * 0.7, 0), E.lab_x[i]); burb(V3(x, y1 + m + sz * 0.7, 0), E.lab_x[i]); });
    E.ejes_y.forEach((y, j) => { linea(V3(x0 - m, y, 0), V3(x1 + m, y, 0)); burb(V3(x0 - m - sz * 0.7, y, 0), E.lab_y[j]); burb(V3(x1 + m + sz * 0.7, y, 0), E.lab_y[j]); });
    if (M.vista !== 'top') for (let p = 1; p <= E.n_pisos; p++) { const z = E.elev[p]; linea(V3(x1 + m, y0 - m, z), V3(x1 + m, y1 + m, z)); const s = etiqueta(`Piso ${p}  +${fx(z)}`, p === pa ? '#' + col('--acc').getHexString() : ink, false, sz * 0.75); s.center.set(0, 0.5); s.position.copy(V3(x1 + m * 1.3, y0 - m, z)); G.add(s); }
    const o = [x0 - m * 2.2, y0 - m * 2.2, 0], la = ext * 0.12;
    for (const [d, c, t] of [[[la, 0, 0], '#d6453d', 'X'], [[0, la, 0], '#2f9e5b', 'Y'], [[0, 0, la], '#2f6fd6', 'Z']]) {
      const A = V3(...o), B = V3(o[0] + d[0], o[1] + d[1], o[2] + d[2]); G.add(new THREE.ArrowHelper(B.clone().sub(A).normalize(), A, la, new THREE.Color(c).getHex(), la * 0.25, la * 0.12));
      const s = etiqueta(t, c, false, sz * 0.8); s.position.copy(A.clone().lerp(B, 1.25)); G.add(s);
    }
  }
  const huella = `${E.ejes_x.join()}|${E.ejes_y.join()}|${E.elev.join()}`;
  if (M.huella !== huella) { M.huella = huella; vista3D(M.vista); }
  $('#mLeg').innerHTML = `<span><i style="background:${css('--col')}"></i>Columnas</span><span><i style="background:${css('--vig')}"></i>Vigas</span><span><i style="background:${css('--los')}"></i>Losas</span><span class="mute">Piso ${pa} resaltado · arrastra para girar, rueda para zoom</span>`;
}
function orto() {
  if (!M.bb) return; const box = $('#m3d'), s = M.bb.getSize(new THREE.Vector3()), asp = box.clientWidth / Math.max(1, box.clientHeight);
  const a = { top: [s.x, s.z], x: [s.x, s.y], y: [s.z, s.y] }[M.vista] || [s.x, s.y], hh = Math.max(a[1], a[0] / asp) * 0.62 + 1;
  Object.assign(M.camO, { left: -hh * asp, right: hh * asp, top: hh, bottom: -hh }); M.camO.updateProjectionMatrix();
}
function vista3D(v) {
  if (!M.listo || !E) return;
  M.bb = new THREE.Box3().setFromPoints([V3(-0.5, -0.5, 0), V3(E.ejes_x.at(-1) + 0.5, E.ejes_y.at(-1) + 0.5, E.elev.at(-1))]);
  M.vista = v; const ort = v !== '3d', cam = ort ? M.camO : M.camP, c = M.bb.getCenter(new THREE.Vector3()), s = M.bb.getSize(new THREE.Vector3()), r = Math.max(s.x, s.y, s.z) * 1.25 + 2;
  const d = { '3d': [1, 0.8, 1.2], top: [0, 1, 0], x: [0, 0, 1], y: [1, 0, 0] }[v];
  const n = new THREE.Vector3(...d).normalize().multiplyScalar((s.length() / 2 + 1) / Math.sin(THREE.MathUtils.degToRad(20)) / Math.min(1, M.camP.aspect || 1));
  cam.up.set(0, v === 'top' ? 0 : 1, v === 'top' ? -1 : 0); cam.position.copy(c).add(n); cam.zoom = 1;
  M.cam = cam; M.ctl.object = cam; M.ctl.target.copy(c); M.ctl.enableRotate = !ort; cam.lookAt(c); orto(); cam.updateProjectionMatrix(); M.ctl.update();
  $$('[data-mv]').forEach((b) => b.classList.toggle('pri', b.dataset.mv === v));
}
$('.mhead').onclick = (e) => { const v = e.target.dataset.mv; if (v) { vista3D(v); modelo3D(); } };
for (const id of ['#mPiso', '#mEjes', '#mLos']) $(id).onchange = () => modelo3D();
(() => { // ancho del panel 3D
  try { const w = localStorage.getItem('me_mw'); if (w) document.body.style.setProperty('--mw', w); } catch (e) {}
  const gr = $('.mgrip'); gr.addEventListener('pointerdown', (e) => {
    gr.setPointerCapture(e.pointerId); const mv = (ev) => { const w = Math.min(Math.max(300, innerWidth - ev.clientX), innerWidth * 0.7); document.body.style.setProperty('--mw', w + 'px'); M.redim?.(); dibujarPlanta(); };
    gr.addEventListener('pointermove', mv); gr.addEventListener('pointerup', () => { gr.removeEventListener('pointermove', mv); try { localStorage.setItem('me_mw', document.body.style.getPropertyValue('--mw')); } catch (er) {} }, { once: true });
  });
})();
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => render());

// ------------------------------------------------------------------- inicio
api('estado').then(() => { vista3D('3d'); render(); window.MD3 = M; });
