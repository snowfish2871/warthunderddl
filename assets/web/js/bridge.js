'use strict';
/* ============ bridge / backend / jobs / UI kit ============ */

/* ----------------------------- events ----------------------------- */
const handlers = new Map();
function on(evt, fn) {
  if (!handlers.has(evt)) handlers.set(evt, []);
  handlers.get(evt).push(fn);
  return function(){ const a = handlers.get(evt) || []; const i = a.indexOf(fn); if (i >= 0) a.splice(i, 1); };
}
function emit(evt, data) { for (const fn of (handlers.get(evt) || []).slice()) { try { fn(data); } catch (e) { console.error(e); } } }

/* ----------------------------- logs ----------------------------- */
function pushLog(kind, text, source) {
  const item = { ts: Date.now(), kind: kind, text: String(text == null ? '' : text), source: source || 'ui' };
  state.logs.push(item);
  if (state.logs.length > 800) state.logs.splice(0, state.logs.length - 800);
  emit('log', item);
  const box = $('#globalActivity');
  if (box) renderActivity(box);
}
function logLineHTML(l) {
  const cls = l.kind === 'err' ? 'err' : l.kind === 'ok' ? 'ok' : l.kind === 'hint' ? 'hint' : '';
  const d = new Date(l.ts);
  const ts = String(d.getHours()).padStart(2,'0') + ':' + String(d.getMinutes()).padStart(2,'0') + ':' + String(d.getSeconds()).padStart(2,'0');
  return '<div class="ln ' + cls + '"><span class="ts">' + ts + '</span>' + esc(l.text) + '</div>';
}
function appendLogLine(box, text, stream) {
  if (!box) return;
  const empty = box.querySelector('.log-empty'); if (empty) empty.remove();
  const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 36;
  const div = document.createElement('div');
  div.className = 'ln' + (stream === 'stderr' ? ' err' : '');
  const d = new Date(); const ts = String(d.getHours()).padStart(2,'0') + ':' + String(d.getMinutes()).padStart(2,'0') + ':' + String(d.getSeconds()).padStart(2,'0');
  div.innerHTML = '<span class="ts">' + ts + '</span>' + esc(text);
  box.appendChild(div);
  if (box.children.length > 1500) box.removeChild(box.firstChild);
  if (atBottom) box.scrollTop = box.scrollHeight;
}
function mountLogBox(el, lines) {
  if (!el) return;
  el.innerHTML = lines && lines.length ? lines.map(logLineHTML).join('') : '<div class="log-empty">' + t('暂无日志') + '</div>';
  el.scrollTop = el.scrollHeight;
}
function renderActivity(box) {
  const list = state.logs.slice(-8).reverse();
  if (!list.length) { box.innerHTML = '<div class="empty" style="padding:26px">' + icon('clock', 30) + '<div>' + t('暂无日志') + '</div></div>'; return; }
  box.innerHTML = list.map(function(l){
    const cls = l.kind === 'err' ? 'err' : l.kind === 'ok' ? 'ok' : '';
    return '<div class="act"><span class="ad ' + cls + '"></span><span class="at">' + esc(l.text) + '</span><span class="ats">' + new Date(l.ts).toLocaleTimeString('zh-CN', {hour12:false}) + '</span></div>';
  }).join('');
}

/* ----------------------------- bridge ----------------------------- */
const pending = new Map();
let reqSeq = 0;
function post(obj) {
  if (window.chrome && window.chrome.webview) window.chrome.webview.postMessage(obj);
  else console.warn('WebView2 bridge unavailable', obj);
}
function call(method, params, timeout) {
  params = params || {};
  return new Promise(function(resolve, reject){
    const id = 'js-' + (++reqSeq) + '-' + Date.now();
    const timer = setTimeout(function(){ if (pending.has(id)) { pending.delete(id); reject(new Error('操作超时：' + method)); } }, timeout || 600000);
    pending.set(id, { resolve: resolve, reject: reject, timer: timer, method: method });
    try { post({ id: id, method: method, params: params }); }
    catch (e) { clearTimeout(timer); pending.delete(id); reject(e); }
  });
}
function handleBridgeMessage(raw) {
  let msg = raw;
  if (typeof msg === 'string') { try { msg = JSON.parse(msg); } catch (e) { return; } }
  if (!msg || typeof msg !== 'object') return;
  if (msg.id != null && pending.has(String(msg.id))) {
    const p = pending.get(String(msg.id)); pending.delete(String(msg.id)); clearTimeout(p.timer);
    if (msg.ok === false) p.reject(new Error(msg.error || '操作失败'));
    else p.resolve(msg.data == null ? {} : msg.data);
    return;
  }
  if (msg.event) {
    if (msg.event === 'backend.ready') { state.backendReady = true; if (msg.python) state.pythonVersion = String(msg.python); if (typeof updateChrome === 'function') updateChrome(); emit('backend', { ready: true }); return; }
    if (msg.event === 'backend.exit') { state.backendReady = false; emit('backend', { ready: false }); return; }
    if (msg.event === 'backend.error') { toast('Python 后端：' + (msg.message || '启动失败'), 'err'); emit('backend', { ready: false, error: msg.message }); return; }
    if (msg.event === 'job.log') { handleJobLog(msg); return; }
    if (msg.event === 'job.done') { handleJobDone(msg); return; }
    if (msg.event === 'job.error') { toast(msg.message || '任务启动失败', 'err'); emit('job:error', msg); return; }
    if (msg.event === 'launch.done') {
      if (msg.ok) pushLog('ok', '已启动：' + (msg.label || ''));
      else pushLog('err', '启动失败：' + (msg.label || '') + ' — ' + (msg.error || msg.output || ''));
      emit('launch', msg); return;
    }
    emit('event:' + msg.event, msg);
  }
}
if (window.chrome && window.chrome.webview) window.chrome.webview.addEventListener('message', function(e){ handleBridgeMessage(e.data); });

/* ----------------------------- backend helpers ----------------------------- */
async function ensureBackend() {
  if (state.backendReady) return true;
  for (let i = 0; i < 6; i++) {
    try {
      const pong = await call('ping', {}, 6000);
      state.backendReady = true;
      if (pong && pong.python) state.pythonVersion = String(pong.python);
      if (typeof updateChrome === 'function') updateChrome();
      return true;
    } catch (e) {}
    try { await call('backend.restart', {}, 15000); } catch (e) {}
    await sleep(500);
  }
  throw new Error('Python 后端未就绪');
}
function envParams(extra) { return Object.assign({ cdk_dir: state.config.cdkDir || '', game_dir: state.config.gameDir || '' }, extra || {}); }
async function bq(method, params, timeout) { await ensureBackend(); return call(method, envParams(params || {}), timeout || 600000); }

/* ----------------------------- jobs ----------------------------- */
function handleJobLog(msg) {
  const id = msg.jobId;
  let job = state.jobs[id];
  if (!job) { job = state.jobs[id] = { id: id, lines: [], started: Date.now(), label: msg.label || '', kind: msg.kind || '' }; }
  const line = msg.line == null ? '' : String(msg.line);
  job.lines.push({ text: line, stream: msg.stream });
  if (job.lines.length > 3000) job.lines.splice(0, job.lines.length - 3000);
  $$('[data-job-console="' + id + '"]').forEach(function(box){ appendLogLine(box, line, msg.stream); });
  emit('job:log', msg);
}
function handleJobDone(msg) {
  const job = state.jobs[msg.jobId] || { id: msg.jobId, lines: [] };
  job.done = true; job.code = msg.code; job.canceled = msg.canceled; job.seconds = msg.seconds;
  let result = null;
  try { result = msg.result ? (typeof msg.result === 'string' ? JSON.parse(msg.result) : msg.result) : null; } catch (e) { result = msg.result; }
  job.result = result;
  const ok = msg.code === 0 && !msg.canceled && (!result || result.ok !== false);
  const label = job.label || msg.label || '任务';
  if (msg.canceled) pushLog('hint', label + ' 已取消');
  else if (ok) pushLog('ok', label + ' 完成' + (msg.seconds ? '（' + msg.seconds + ' 秒）' : ''));
  else pushLog('err', label + ' 失败：' + ((result && result.error) || ('退出码 ' + msg.code)));
  state.jobs[msg.jobId] = job;
  emit('job:done', Object.assign({}, msg, { parsed: result, ok: ok }));
  if (ok) toast(label + ' 完成', 'ok');
  else if (!msg.canceled) toast(label + ' 失败' + (result && result.error ? '：' + result.error : ''), 'err');
}
async function startJob(opts) {
  await ensureBackend();
  const params = { kind: opts.kind || 'job', label: opts.label || '任务', script: opts.script || 'exporter:export_dag.py', args: opts.args || [] };
  const data = await call('job.start', params, 30000);
  const id = data.jobId;
  if (!id) throw new Error('任务启动失败');
  state.jobs[id] = { id: id, label: params.label, kind: params.kind, lines: [], started: Date.now(), onDone: opts.onDone };
  pushLog('hint', '开始任务：' + params.label);
  return id;
}
async function cancelJob(id) { try { await call('job.cancel', { jobId: id }); } catch (e) { toast(e.message, 'err'); } }
function attachJobConsole(id, el) {
  if (!el) return;
  el.dataset.jobConsole = id;
  const job = state.jobs[id];
  mountLogBox(el, job ? job.lines : []);
}

/* ----------------------------- toasts / modals ----------------------------- */
function toast(message, type, title) {
  type = type || 'info';
  const root = $('#toastRoot'); if (!root) return;
  if (!title) title = type === 'ok' ? t('成功') : type === 'err' ? t('错误') : t('提示');
  const ic = type === 'ok' ? 'check' : type === 'err' ? 'alert' : 'info';
  const el = document.createElement('div');
  el.className = 'toast ' + type;
  el.innerHTML = '<div class="ti">' + icon(ic, 16) + '</div><div style="min-width:0"><div class="tt">' + esc(title) + '</div><div class="tm">' + esc(String(message == null ? '' : message)) + '</div></div>';
  root.appendChild(el);
  setTimeout(function(){ el.classList.add('out'); setTimeout(function(){ el.remove(); }, 240); }, type === 'err' ? 7000 : 3800);
}
function openModal(opts) {
  opts = opts || {};
  const root = $('#overlayRoot');
  const wrap = document.createElement('div'); wrap.className = 'overlay';
  const cls = opts.width === 'narrow' ? 'narrow' : opts.width === 'wide' ? 'wide' : opts.width === 'full' ? 'full' : '';
  wrap.innerHTML = '<div class="modal ' + cls + '" style="' + (opts.maxWidth ? 'max-width:' + opts.maxWidth : '') + '">' +
    '<div class="modal-head">' + (opts.icon ? '<div class="mh-icon">' + icon(opts.icon, 20) + '</div>' : '') +
    '<div style="min-width:0;flex:1"><h3>' + esc(opts.title || t('提示')) + '</h3>' + (opts.subtitle ? '<div class="msub">' + opts.subtitle + '</div>' : '') + '</div>' +
    '<button class="modal-close" title="' + t('关闭') + '">' + icon('x', 16) + '</button></div>' +
    '<div class="modal-body"></div>' + (opts.actions && opts.actions.length ? '<div class="modal-foot"></div>' : '') + '</div>';
  const modal = wrap.firstElementChild;
  const body = $('.modal-body', modal);
  if (opts.bodyNode) body.appendChild(opts.bodyNode); else body.innerHTML = opts.body || '';
  if (opts.actions && opts.actions.length) {
    const foot = $('.modal-foot', modal);
    opts.actions.forEach(function(a){
      const b = document.createElement('button');
      b.className = 'btn ' + (a.kind || '');
      b.innerHTML = (a.icon ? icon(a.icon, 15) : '') + esc(a.label);
      b.addEventListener('click', async function(){
        if (a.onClick) {
          b.disabled = true; const old = b.innerHTML; b.innerHTML = '<span class="spin"></span>' + esc(a.label);
          try { const keep = await a.onClick(close); if (keep === false) { b.disabled = false; b.innerHTML = old; return; } }
          catch (e) { toast(e.message, 'err'); b.disabled = false; b.innerHTML = old; return; }
        }
        close();
      });
      foot.appendChild(b);
    });
  }
  $('#overlayRoot').appendChild(wrap);
  let closed = false;
  const close = function(){ if (closed) return; closed = true; wrap.remove(); document.removeEventListener('keydown', escHandler); if (opts.onClose) opts.onClose(); };
  const escHandler = function(e){ if (e.key === 'Escape' && opts.closable !== false) close(); };
  document.addEventListener('keydown', escHandler);
  $('.modal-close', modal).addEventListener('click', function(){ if (opts.closable !== false) close(); });
  wrap.addEventListener('mousedown', function(e){ if (e.target === wrap && opts.closable !== false) close(); });
  if (opts.onMount) setTimeout(function(){ try { opts.onMount(modal, close); } catch (e) { console.error(e); } }, 0);
  return { el: modal, body: body, close: close };
}
function confirmModal(title, message, okLabel, danger) {
  return new Promise(function(resolve){
    let settled = false;
    openModal({
      title: title, icon: danger ? 'alert' : 'info',
      body: '<div style="font-size:12.5px;line-height:1.8;color:var(--dim);white-space:pre-wrap">' + esc(message) + '</div>',
      actions: [
        { label: t('取消'), onClick: function(){ settled = true; resolve(false); } },
        { label: okLabel || t('确定'), kind: danger ? 'danger' : 'primary', onClick: function(){ settled = true; resolve(true); } }
      ],
      onClose: function(){ if (!settled) resolve(false); }, width: 'narrow'
    });
  });
}

/* ----------------------------- clipboard / misc ----------------------------- */
async function copyText(text) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(text);
    else {
      const ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
    }
    toast(t('已复制到剪贴板'), 'ok');
    return true;
  } catch (e) { toast(t('复制失败') + ': ' + e.message, 'err'); return false; }
}
function debounce(fn, ms) { let timer; return function(){ const args = arguments; clearTimeout(timer); timer = setTimeout(function(){ fn.apply(null, args); }, ms); }; }
function optionsHTML(map, current, allLabel) {
  let h = allLabel ? '<option value="">' + esc(allLabel) + '</option>' : '';
  const entries = Array.isArray(map) ? map.map(function(v){ return [v, v]; }) : Object.entries(map || {});
  entries.sort(function(a,b){ return Number(b[1]) - Number(a[1]); });
  for (const e of entries) {
    const v = e[0], n = e[1];
    h += '<option value="' + escAttr(v) + '"' + (String(current) === String(v) ? ' selected' : '') + '>' + esc(v) + (typeof n === 'number' ? ' (' + fmt.int(n) + ')' : '') + '</option>';
  }
  return h;
}
function field(label, control, cls) { return '<div class="field ' + (cls || '') + '"><label>' + esc(label) + '</label>' + control + '</div>'; }
function inputControl(id, value, ph) { return '<input class="input" id="' + id + '" value="' + escAttr(value || '') + '" placeholder="' + escAttr(ph || '') + '">'; }
function selectControl(id, options, value, extra) {
  return '<select class="select" id="' + id + '" ' + (extra || '') + '>' + options.map(function(o){
    const v = typeof o === 'string' ? o : o.v; const label = typeof o === 'string' ? o : o.l;
    return '<option value="' + escAttr(v) + '"' + (String(value) === String(v) ? ' selected' : '') + '>' + esc(label) + '</option>';
  }).join('') + '</select>';
}
function switchControl(id, checked, label, hint) {
  return '<label class="switch-row"><div><div>' + esc(label) + '</div>' + (hint ? '<div class="hint">' + esc(hint) + '</div>' : '') + '</div><span class="switch"><input type="checkbox" id="' + id + '"' + (checked ? ' checked' : '') + '><i></i></span></label>';
}
function readInput(id) { const el = document.getElementById(id); return el ? el.value : ''; }
function readChecked(id) { const el = document.getElementById(id); return !!(el && el.checked); }
function setBusy(key, value) { state.busy[key] = value; emit('busy', { key: key, value: value }); }

/* ----------------------------- window / navigation ----------------------------- */
const win = {
  drag: function(){ call('window.drag').catch(function(){}); },
  minimize: function(){ call('window.minimize').catch(function(){}); },
  maximize: function(){ call('window.maximize').catch(function(){}); },
  close: function(){ call('window.close').catch(function(){}); }
};
function navigate(page, params) {
  state.page = page;
  state.pageParams = params || {};
  emit('navigate', { page: page, params: state.pageParams });
}
