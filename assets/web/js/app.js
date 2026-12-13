
'use strict';
/* War Thunder CDK Workbench — app shell, navigation, boot */
const NAV = [
  { label: '工作台', items: [
    { page: 'home', text: '总览', icon: 'home' },
    { page: 'assets', text: '资源与导出', icon: 'grid' },
    { page: 'maps', text: '地图导出', icon: 'map' },
    { page: 'batch', text: '批量导出', icon: 'layers' }
  ]},
  { label: '资料库', items: [
    { page: 'tech', text: '科技树', icon: 'list' },
    { page: 'hidden', text: '隐藏载具', icon: 'eye' },
    { page: 'stats', text: '数值资料', icon: 'chart' },
    { page: 'munitions', text: '弹药库', icon: 'rocket' },
    { page: 'skins', text: '涂装工坊', icon: 'palette' }
  ]},
  { label: '系统', items: [
    { page: 'settings', text: '设置', icon: 'settings' },
    { page: 'about', text: '关于与日志', icon: 'info' }
  ]}
];
function renderSidebar() {
  const nav = $('#sidebarNav'); if (!nav) return;
  nav.innerHTML = NAV.map(function(g){
    return '<div class="nav-group"><div class="nav-label">' + t(g.label) + '</div>' + g.items.map(function(it){
      let badge = '';
      if (it.page === 'assets' && state.catalog && state.catalog.total) badge = '<span class="nav-badge">' + fmt.int(state.catalog.total) + '</span>';
      if (it.page === 'munitions' && state.munitions && state.munitions.total) badge = '<span class="nav-badge">' + fmt.int(state.munitions.total) + '</span>';
      return '<div class="nav-item' + (state.page === it.page ? ' active' : '') + '" data-page="' + it.page + '" role="button" tabindex="0">' + icon(it.icon, 18) + '<span class="nav-text">' + t(it.text) + '</span>' + badge + '</div>';
    }).join('') + '</div>';
  }).join('');
  $$('.nav-item', nav).forEach(function(el){
    el.addEventListener('click', function(){ navigate(el.dataset.page); });
    el.addEventListener('keydown', function(e){ if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); navigate(el.dataset.page); } });
  });
  updateChrome();
}
function sidePathRow(label, value) {
  if (!value) return '';
  return '<div class="sc-path"><span class="pk">' + esc(label) + '</span><span class="pv" title="' + escAttr(value) + '">' + esc(value) + '</span></div>';
}
function sideVerRow(label, value) {
  return '<div class="sc-ver"><span class="dim">' + esc(label) + '</span><b title="' + escAttr(value || '') + '">' + esc(value || '—') + '</b></div>';
}
function renderSideCard() {
  const box = $('#sideCard'); if (!box) return;
  const c = state.config || {};
  const paths = [
    [t('游戏'), c.gameDir], ['CDK', c.cdkDir], ['Blender', c.blenderExe], ['UE5', c.ueEditor],
    ['IDA', c.idaExe], ['x64dbg', c.x64dbgExe], ['Python', c.pythonExe], [t('输出'), c.lastOutputDir]
  ];
  const linked = paths.filter(function(p){ return !!p[1]; }).length;
  box.innerHTML = '<div class="sc-top">' + icon('link', 14) + '<span>' + t('已关联环境') + '</span><span class="sc-count">' + linked + '</span><button class="sc-github" id="sideGithub" type="button" title="GitHub · snowfish2871/warthunderddl" aria-label="GitHub">' + icon('github', 13, 'fill') + '</button></div>' +
    '<div class="sc-scroll">' + paths.map(function(p){ return sidePathRow(p[0], p[1]); }).join('') + '</div>' +
    '<div class="sc-sep"></div><div class="sc-vers">' +
    sideVerRow('.NET', state.dotnetVersion) + sideVerRow('Python', state.pythonVersion) +
    sideVerRow(t('游戏'), state.gameVersion) + sideVerRow('CDK', state.cdkVersion) +
    sideVerRow(t('语言'), state.lang === 'en' ? 'English' : '中文') + '</div>';
  const gh = $('#sideGithub');
  if (gh) gh.addEventListener('click', function(){ openExternal(state.github); });
}
function updateTitlebar() {
  const sub = $('#tbSub'); if (!sub) return;
  if (!state.dotnetVersion && !state.gameVersion) { sub.textContent = 'WAR THUNDER CDK · WORKBENCH ' + (state.version || '2.1.1'); return; }
  const bits = ['.NET ' + (state.dotnetVersion || '—'), 'Python ' + (state.pythonVersion || '…'), t('游戏') + ' ' + (state.gameVersion || '…')];
  sub.innerHTML = bits.map(function(b){ return '<span>' + esc(b) + '</span>'; }).join('<span class="tb-dot">·</span>');
  sub.title = 'CDK ' + (state.cdkVersion || '—') + ' · rev ' + (state.cdkRev || 'unknown');
}
function renderSideFoot() {
  const box = $('#sideFoot'); if (!box) return;
  box.innerHTML = '<button class="btn ghost sm" id="sideSetup" style="width:100%">' + icon('settings', 13) + t('首次使用设置') + '</button>';
  const b = $('#sideSetup'); if (b) b.addEventListener('click', function(){ showSetupWizard(false); });
}
function updateChrome() {
  const bt = $('#backendText'), pulse = $('#backendPulse');
  if (bt) bt.textContent = state.backendReady ? t('Python 后端已连接') : t('Python 后端加载中…');
  if (pulse) pulse.classList.toggle('bad', !state.backendReady);
  $$('.nav-item').forEach(function(el){ el.classList.toggle('active', el.dataset.page === state.page); });
  updateTitlebar();
  renderSideCard();
}
function renderCurrentPage() {
  const root = $('#pageRoot'); if (!root) return;
  const page = state.page || 'home';
  if (page !== 'home' && state.memeTimer) { clearInterval(state.memeTimer); state.memeTimer = null; }
  const def = PAGES[page];
  if (!def) { root.innerHTML = '<div class="page"><div class="empty">' + t('页面不存在') + '：' + esc(page) + '</div></div>'; return; }
  try {
    root.innerHTML = def.render();
    if (def.mount) def.mount();
    root.scrollTop = 0;
    const main = $('.main'); if (main) main.scrollTop = 0;
    updateChrome();
    applyStaticI18n(root);
  } catch (e) {
    console.error(e);
    root.innerHTML = '<div class="page"><div class="card card-pad"><div class="empty" style="padding:60px">' + icon('alert', 42) + '<div style="font-size:16px">' + t('页面渲染失败') + '</div><div class="hint mono">' + esc(e && e.message ? e.message : String(e)) + '</div><button class="btn primary" id="pageRetry">' + icon('refresh', 15) + t('重试') + '</button></div></div></div>';
    const b = $('#pageRetry'); if (b) b.addEventListener('click', renderCurrentPage);
  }
}
window.renderCurrentPage = renderCurrentPage;
window.renderSidebar = renderSidebar;
function setLanguage(lang, initial) {
  state.lang = lang === 'en' ? 'en' : 'zh';
  document.documentElement.lang = state.lang === 'en' ? 'en' : 'zh-CN';
  applyStaticI18n();
  renderSidebar(); renderSideFoot();
  if (!initial) { renderCurrentPage(); toast(state.lang === 'en' ? 'Language: English' : '语言：中文', 'ok'); }
  if (window.chrome && window.chrome.webview) { /* language is persisted by config.save */ }
}
window.setLanguage = setLanguage;

async function refreshCache() {
  try { const d = await call('app.init', {}); state.cache = d.cache || state.cache; return d; } catch (e) { return null; }
}
window.__bootErrors = [];
window.addEventListener('error', function(e){ window.__bootErrors.push(String(e.message || e) + ' @ ' + (e.filename || '') + ':' + (e.lineno || 0)); });
window.addEventListener('unhandledrejection', function(e){ var r = e.reason; window.__bootErrors.push('Promise: ' + (r && r.message ? r.message : String(r))); });
function bootDiag(label) {
  try {
    var root = document.getElementById('pageRoot');
    if (!root || root.children.length) return;
    var info = { label: label, url: location.href, ready: document.readyState, pages: typeof PAGES, bridge: !!(window.chrome && window.chrome.webview), backendReady: state.backendReady, page: state.page, errors: window.__bootErrors.slice(0, 10) };
    root.innerHTML = '<div style="padding:28px;font:13px/1.65 Consolas,monospace;color:#ffb4b4;background:#140d12;height:100%;white-space:pre-wrap;overflow:auto">' + esc(JSON.stringify(info, null, 2)) + '</div>';
  } catch (err) { }
}
async function boot() {
  bindWindowChrome();
  initTheme();
  on('navigate', function(e){ state.page = e.page; state.pageParams = e.params || {}; renderCurrentPage(); });
  on('backend', function(e){ state.backendReady = !!e.ready; updateChrome(); if (e.ready && state.page === 'home') { const h = PAGES.home; if (h && h.mount) { /* loadHome is idempotent */ } } });
  on('job:done', async function(msg){ await onJobDone(msg); });
  on('launch', function(msg){ toast((msg.ok ? t('已启动') : t('启动失败')) + '：' + (msg.label || ''), msg.ok ? 'ok' : 'err'); });
  on('job:error', function(msg){ toast(msg.message || t('任务启动失败'), 'err'); });

  bootDiag('boot start');
  setTimeout(function(){ bootDiag('6s watchdog'); }, 6000);
  let init = null;
  try { init = await call('app.init', {}, 8000); }
  catch (e) { window.__bootErrors.push('app.init: ' + e.message); toast(t('无法连接窗口桥接') + '：' + e.message, 'err'); }
  bootDiag(init ? 'after init ok' : 'after init fail');
  if (init) {
    state.config = init.config || {}; state.issues = init.issues || []; state.cache = init.cache || {};
    state.toolRoot = init.toolRoot || ''; state.assetDir = init.assetDir || ''; state.version = init.version || state.version;
    const rt = init.runtime || {};
    state.dotnetVersion = rt.dotnet || '';
    state.gameVersion = rt.game || '';
    state.cdkVersion = rt.cdk || '';
    state.cdkRev = rt.cdkRev || '';
  }
  applyConfigToState();
  setLanguage(state.config.language === 'en' ? 'en' : 'zh', true);
  renderSidebar(); renderSideFoot();
  navigate('home');
  if (!state.config.setupCompleted) setTimeout(function(){ if (!state.setupShown) { state.setupShown = true; showSetupWizard(false); } }, 420);
  ensureBackend().then(function(){ state.backendReady = true; updateChrome(); if (state.page === 'home') loadHome(); }).catch(function(e){ toast(e.message || 'Python 后端未就绪', 'err'); });
  setTimeout(refreshCache, 2500);
}
function applyConfigToState() {
  const c = state.config || {};
  if (c.language) state.lang = c.language === 'en' ? 'en' : 'zh';
  if (typeof c.injectChinese === 'undefined') c.injectChinese = true;
}
async function onJobDone(msg) {
  const ok = msg.code === 0 && !msg.canceled && !(msg.result && msg.result.ok === false);
  const label = msg.label || msg.kind || '任务';
  if (ok) toast(t('完成') + '：' + label, 'ok'); else if (!msg.canceled) toast(t('失败') + '：' + label + (msg.result && msg.result.error ? ' — ' + msg.result.error : ''), 'err');
  try { const st = document.querySelector('#assetJobStatus'); if (st) st.textContent = msg.canceled ? t('已取消') : (ok ? t('已完成') : t('导出失败')); } catch (e) {}
  await refreshCache();
  if (msg.kind === 'munitions' || (msg.result && msg.result.kind === 'munitions')) { state.munitions.loaded = false; state.munitions.rows = []; }
  if ((msg.kind || '').indexOf('catalog') >= 0) { state.catalog.facets = null; }
  if (state.page === 'home') loadHome();
  else if (state.page === 'munitions' && msg.kind === 'munitions') { state.munitions.loaded = false; renderCurrentPage(); }
  else if (state.page === 'assets' && (msg.kind || '').indexOf('catalog') >= 0) { state.catalog.page = 1; state.catalog.facets = null; renderCurrentPage(); }
  updateChrome();
}
function bindWindowChrome() {
  const drag = $('#tbDrag'); if (drag) drag.addEventListener('pointerdown', function(e){ if (e.button === 0) win.drag(); });
  const tb = $('#titlebar'); if (tb) tb.addEventListener('dblclick', function(e){ if (e.target.closest('.tb-btn')) return; win.maximize(); });
  const mn = $('#winMin'); if (mn) mn.addEventListener('click', function(){ win.minimize(); });
  const mx = $('#winMax'); if (mx) mx.addEventListener('click', function(){ win.maximize(); });
  const cl = $('#winClose'); if (cl) cl.addEventListener('click', function(){ win.close(); });
  window.addEventListener('beforeunload', function(){ /* noop */ });
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
else boot();
