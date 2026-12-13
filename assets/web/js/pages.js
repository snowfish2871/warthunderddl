'use strict';
/* ============================================================
   Pages — shared helpers, dashboard, asset browser
   ============================================================ */
const PAGES = {};
function joinPath() {
  const parts = Array.prototype.slice.call(arguments).filter(function(p){ return p != null && p !== ''; });
  let s = '';
  for (const p of parts) {
    const str = String(p).replace(/[\\/]+$/, '');
    if (!s) s = str;
    else s += '\\' + str.replace(/^[\\/]+/, '');
  }
  return s;
}
function pageHead(iconName, title, sub, actions) {
  return '<div class="page-head"><div><h1 style="display:flex;align-items:center;gap:11px">' + icon(iconName, 26) + esc(title) + '</h1><div class="sub">' + sub + '</div></div><div class="head-actions">' + (actions || '') + '</div></div>';
}
function badge(text, cls) { return '<span class="badge ' + (cls || '') + '">' + esc(text) + '</span>'; }
function typeChip(type, typeCn) { return '<span class="type-chip" title="' + escAttr(type || '') + '">' + icon('file', 12) + esc(typeCn || type || '—') + '</span>'; }
function jobConsoleCard(title, id) {
  return '<div class="card card-pad" style="margin-top:14px"><div class="card-head" style="padding:0 0 10px;border:0"><div class="card-title">' + icon('terminal', 16) + esc(title || t('导出日志')) + '</div><div class="row" style="gap:6px"><span class="badge" id="' + id + '-status">待开始</span></div></div><div class="logbox" id="' + id + '" style="height:190px"></div></div>';
}
function defaultOutputDir(sub) {
  const base = state.config.lastOutputDir || (state.toolRoot ? joinPath(state.toolRoot, 'exports') : (state.config.cdkDir ? joinPath(state.config.cdkDir, '导出模型') : ''));
  return sub && base ? joinPath(base, sub) : base;
}
function canExport(row) { return row && (row.type === 'DynModel' || row.type === 'RendInst' || row.exportable); }
async function pickFolder(start) {
  const r = await call('dialog.pickFolder', { title: '选择文件夹', path: start || state.config.lastOutputDir || '' });
  return r && r.path ? r.path : '';
}
async function openFolder(path) { if (!path) { toast('目录为空', 'warn'); return; } try { await call('shell.openFolder', { path: path }); } catch (e) { toast(e.message, 'err'); } }
async function openExternal(url) { if (!url) return; try { await call('shell.openUrl', { path: url }); pushLog('打开链接：' + url); } catch (e) { toast(e.message, 'err'); } }
async function saveConfig(patch) {
  const merged = Object.assign({}, state.config, patch || {});
  const data = await call('config.save', merged);
  state.config = data.config || merged;
  return state.config;
}
function startupReady() { return !!(state.config.cdkDir && state.config.gameDir); }

/* ============================ HOME ============================ */
PAGES.home = {
  render: function() {
    const cfg = state.config;
    const ready = startupReady();
    return '<div class="page">' +
      pageHead('home', t('总览'), t('游戏内资产浏览、模型与地图导出、武器数值查询'),
        '<button class="btn ghost sm" data-act="open-cdk">' + icon('folder', 15) + t('打开 CDK 目录') + '</button><button class="btn primary sm" data-act="open-assets">' + icon('grid', 15) + t('打开资产目录') + '</button>') +
      '<section class="meme-hero" id="memeHero"><div class="meme-loading">' + icon('image', 28) + '<div>' + t('加载梗图中…') + '</div></div></section>' +
      '<div class="status-grid" id="homeStatus">' + statusSkeletons() + '</div>' +
      '<div class="home-grid">' +
        '<div class="card"><div class="card-head"><div class="card-title">' + icon('zap', 16) + t('快速开始') + '</div><span class="muted">' + t('工作台') + '</span></div><div class="card-pad"><div class="quick-grid">' +
          quickTile('grid', '资源与导出', '浏览、筛选与导出资产', 'open-assets', 'blue') +
          quickTile('map', '地图导出', '地形 + 物件库 + 天气', 'open-maps', 'green') +
          quickTile('layers', '批量导出', '一次导出多个模型或地图', 'open-batch', 'purple') +
          quickTile('chart', '数值资料', '装甲、武器、导弹与雷达', 'open-stats', 'amber') +
          quickTile('rocket', '弹药库', '按国家或名字查询弹药', 'open-munitions', 'red') +
          quickTile('settings', '设置', '路径、语言与中文注入', 'open-settings', '') +
        '</div></div></div>' +
        '<div class="card"><div class="card-head"><div class="card-title">' + icon('cpu', 16) + t('环境诊断') + '</div><button class="btn ghost sm" data-act="check-env">' + icon('refresh', 13) + t('检查环境') + '</button></div>' +
          '<div class="card-pad" id="homeEnv" style="padding-top:12px"><div class="skeleton" style="height:120px"></div></div></div>' +
      '</div>' +
      '<div class="card" style="margin-top:16px"><div class="card-head"><div class="card-title">' + icon('play', 16) + t('工具启动') + '</div><span class="muted">' + t('调用已配置的 CDK 与反编译工具') + '</span></div><div class="card-pad"><div class="quick-grid launch-grid">' +
        quickTile('grid', '启动资产查看器', '浏览模型 / 贴图 / 特效', 'launch-asset', 'blue') +
        quickTile('layers', '启动关卡编辑器', '编辑地图与摆放物件', 'launch-level', 'green') +
        quickTile('list', '启动任务编辑器', '编辑任务 / 触发器 / 目标', 'launch-mission', 'purple') +
        quickTile('box', '打开 Blender', '直接用 Blender 打开 .blend', 'launch-blender', 'blue') +
        quickTile('terminal', '启动 IDA 8.3', '反汇编与静态分析', 'launch-ida', 'amber') +
        quickTile('cpu', '启动 x64dbg', '动态调试与断点', 'launch-x64dbg', 'red') +
      '</div></div></div>' +
      '<div class="home-grid">' +
        '<div class="card"><div class="card-head"><div class="card-title">' + icon('database', 16) + t('资产构成') + '</div><span class="muted" id="homeCatalogMeta">' + t('正在读取…') + '</span></div><div class="card-pad" id="homeComposition"><div class="skeleton" style="height:170px"></div></div></div>' +
        '<div class="card"><div class="card-head"><div class="card-title">' + icon('clock', 16) + t('最近活动') + '</div><button class="btn ghost sm" data-act="open-about">' + icon('list', 13) + t('关于与日志') + '</button></div><div class="card-pad" id="globalActivity" style="padding-top:8px"></div></div>' +
      '</div>' +
    '</div>';
  },
  mount: function() {
    const root = $('#pageRoot');
    $$('[data-act]', root).forEach(function(el){ el.addEventListener('click', function(){ homeAction(el.dataset.act); }); });
    renderActivity($('#globalActivity'));
    initMemeHero();
    loadHome();
  }
};
function memeUrl(m) { return 'memes/' + encodeURIComponent(m.file); }
function renderMemeHero() {
  const list = state.memes || []; if (!list.length) return;
  let i = Number(state.memeIndex) || 0;
  i = ((i % list.length) + list.length) % list.length;
  state.memeIndex = i;
  const cur = list[i];
  const img = $('#memeImg'); if (!img) return;
  const url = memeUrl(cur);
  img.src = url;
  img.alt = 'War Thunder meme' + (cur.i ? (' #' + cur.i) : '');
  const bg = $('#memeBg'); if (bg) bg.style.backgroundImage = 'url("' + url + '")';
  try {
    const n = list[(i + 1) % list.length];
    if (n && Number(n.bytes) < 12000000) { const pre = new Image(); pre.src = memeUrl(n); }
  } catch (e) {}
}
async function initMemeHero() {
  if (state.memeTimer) { clearInterval(state.memeTimer); state.memeTimer = null; }
  const hero = $('#memeHero'); if (!hero) return;
  try {
    if (!state.memes) {
      const res = await fetch('memes/manifest.json', { cache: 'force-cache' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      state.memes = await res.json();
    }
    if (!Array.isArray(state.memes) || !state.memes.length) throw new Error('empty manifest');
  } catch (e) {
    hero.innerHTML = '<div class="meme-loading err">' + icon('alert', 26) + '<div>梗图加载失败：' + esc(e.message) + '</div></div>';
    return;
  }
  if (!state.memeFirst) { const gi = state.memes.findIndex(function(m){ return m.ext === 'gif'; }); if (gi >= 0) state.memeIndex = gi; state.memeFirst = true; }
  hero.innerHTML = '<div class="meme-stage" id="memeStage" title="' + escAttr(t('下一张')) + '"><div class="meme-bg" id="memeBg"></div><img class="meme-img" id="memeImg" alt="" decoding="async"></div>';
  renderMemeHero();
  const stage = $('#memeStage');
  if (stage) stage.addEventListener('click', function(){ memeStep(1); restartMemeTimer(); });
  restartMemeTimer();
}
function restartMemeTimer() {
  if (state.memeTimer) { clearInterval(state.memeTimer); state.memeTimer = null; }
  state.memeTimer = setInterval(function(){
    if (state.page !== 'home' || !$('#memeHero')) { clearInterval(state.memeTimer); state.memeTimer = null; return; }
    memeStep(1);
  }, 15000);
}
function memeStep(dir) {
  const list = state.memes || []; if (!list.length) return;
  state.memeIndex = ((Number(state.memeIndex) || 0) + (dir || 1) + list.length) % list.length;
  renderMemeHero();
}

function radarArt() {
  return '<div class="radar"><div class="cross"></div><div class="sweep"></div></div><div class="hero-plane">' + icon('plane', 170) + '</div>' +
    '<div class="float-chip c1">' + icon('box', 13) + ' 188,122 assets</div>' +
    '<div class="float-chip c2">' + icon('map', 13) + ' 162 maps</div>' +
    '<div class="float-chip c3">' + icon('rocket', 13) + ' 2,441 munitions</div>';
}
function quickTile(ic, title, sub, act, color) {
  return '<button class="quick ' + (color || '') + '" data-act="' + act + '"><div class="qi">' + icon(ic, 20) + '</div><div style="min-width:0;text-align:left"><div class="qt">' + esc(t(title)) + '</div><div class="qs">' + esc(t(sub)) + '</div></div><div class="arrow">' + icon('arrowRight', 14) + '</div></button>';
}
function statusSkeletons() {
  let h = '';
  for (let i = 0; i < 4; i++) h += '<div class="status-card"><div class="skeleton" style="height:46px"></div></div>';
  return h;
}
function homeAction(act) {
  if (act === 'open-assets') navigate('assets');
  else if (act === 'open-maps') navigate('maps');
  else if (act === 'open-batch') navigate('batch');
  else if (act === 'open-stats') navigate('stats');
  else if (act === 'open-munitions') navigate('munitions');
  else if (act === 'open-settings') navigate('settings');
  else if (act === 'open-about') navigate('about');
  else if (act === 'open-cdk') openFolder(state.config.cdkDir);
  else if (act === 'check-env') runEnvCheck();
  else if (act === 'launch-asset') launchTool('assetViewer');
  else if (act === 'launch-level') launchTool('levelEditor');
  else if (act === 'launch-mission') launchTool('missionEditor');
  else if (act === 'launch-blender') launchTool('blender');
  else if (act === 'launch-ida') launchTool('ida');
  else if (act === 'launch-x64dbg') launchTool('x64dbg');
}
async function launchTool(kind) {
  const labels = { assetViewer: '资产查看器', levelEditor: '关卡编辑器', missionEditor: '任务编辑器', blender: 'Blender', ida: 'IDA 8.3', x64dbg: 'x64dbg' };
  const label = labels[kind] || kind;
  try {
    const r = await call('launch.' + kind, {}, 60000);
    toast('已启动 ' + label, 'ok');
    pushLog('info', '启动 ' + label + (r && r.mode === 'injected' ? '（中文注入）' : ''));
  } catch (e) { toast(e.message, 'err'); }
}
async function loadHome() {
  const box = $('#homeStatus'); if (!box) return;
  let ci = null;
  try { ci = await bq('cache.info', {}, 30000); } catch (e) {}
  let facets = null;
  try { facets = await bq('catalog.facets', {}, 60000); } catch (e) {}
  if (facets) state.catalog.facets = facets;
  const catalog = ci && ci.catalog ? ci.catalog : null;
  const mun = ci && ci.munitions ? ci.munitions : null;
  const count = (facets && facets.count) || (catalog && catalog.count) || 0;
  const munCount = mun && mun.count || 0;
  $('#homeStatus').innerHTML = [
    statusCard('box', t('资产总数'), count ? fmt.int(count) : '—', catalog && catalog.exists ? (t('缓存') + ' ' + fmt.date(catalog.mtime)) : t('未建立'), 'blue'),
    statusCard('rocket', t('弹药索引'), munCount ? fmt.int(munCount) : '—', mun && mun.exists ? (t('缓存') + ' ' + fmt.date(mun.mtime)) : t('未建立'), 'purple'),
    statusCard('cpu', t('后端就绪'), state.backendReady ? t('正常') : t('加载中…'), 'Python JSON-line IPC', 'green'),
    statusCard('target', t('环境'), startupReady() ? t('环境正常') : t('需要检查'), startupReady() ? (state.config.cdkDir || '') : t('请先在设置中配置目录'), startupReady() ? 'ok' : 'warn')
  ].join('');
  const env = $('#homeEnv');
  if (env) {
    const issues = state.issues || [];
    env.innerHTML = '<div class="meta-list" style="margin-bottom:12px">' +
      metaRow(t('游戏目录'), state.config.gameDir || '—') +
      metaRow(t('CDK 目录'), state.config.cdkDir || '—') +
      metaRow(t('Blender 程序'), state.config.blenderExe || '—') +
      metaRow(t('UE5 编辑器'), state.config.ueEditor || '—') +
    '</div>' + (issues.length ? '<div class="issue-box"><div style="font-weight:600;margin-bottom:6px">' + icon('alert',14) + ' ' + t('检查发现问题') + '</div>' + issues.slice(0,6).map(function(x){ return '<div class="issue">' + esc(x) + '</div>'; }).join('') + '</div>' : '<div class="tip-card">' + icon('check',14) + '<div>' + t('环境检查通过') + '，可以启动。</div></div>');
  }
  const comp = $('#homeComposition');
  if (comp && facets) {
    const kinds = facets.kinds || {};
    const entries = Object.entries(kinds).sort(function(a,b){ return Number(b[1]) - Number(a[1]); }).slice(0, 7);
    const max = entries.length ? Number(entries[0][1]) : 1;
    comp.innerHTML = entries.map(function(e){
      const pct = Math.max(2, Math.round(Number(e[1]) / max * 100));
      return '<div class="bar-row"><div class="bn" style="width:64px">' + icon(kindIcon(e[0]), 13) + ' ' + esc(e[0]) + '</div><div class="bt"><i style="width:' + pct + '%"></i></div><div class="bl">' + fmt.int(e[1]) + '</div></div>';
    }).join('') || '<div class="empty">' + t('暂无数据') + '</div>';
    if ($('#homeCatalogMeta')) $('#homeCatalogMeta').textContent = t('资产目录：') + ' ' + fmt.int(count) + ' · ' + (facets.generated ? fmt.date(facets.generated) : '');
  }
  renderActivity($('#globalActivity'));
}
function statusCard(ic, label, value, sub, tone) {
  return '<div class="status-card"><div class="si ' + (tone || '') + '">' + icon(ic, 19) + '</div><div style="min-width:0"><div class="sl">' + esc(label) + '</div><div class="sv">' + esc(value) + '</div><div class="sp" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + esc(sub) + '</div></div></div>';
}
function metaRow(k, v) { return '<div class="meta"><span class="k">' + esc(k) + '</span><span class="v">' + esc(v) + '</span></div>'; }
async function runEnvCheck() {
  try {
    const data = await call('cdk.check');
    state.issues = data.issues || [];
    if (state.issues.length) toast(t('检查发现问题') + '：' + state.issues.length, 'warn');
    else toast(t('环境检查通过'), 'ok');
    if (state.page === 'home') loadHome();
    else if (PAGES.settings && state.page === 'settings') renderSettingsIssues();
  } catch (e) { toast(e.message, 'err'); }
}

/* ============================ ASSETS ============================ */
PAGES.assets = {
  render: function() {
    return '<div class="page">' +
      pageHead('grid', t('资源与导出'), t('查看与导出模型、地图和素材') + ' · ' + t('按国家 / 机种筛选资产'),
        '<button class="btn ghost sm" data-act="refresh-catalog">' + icon('refresh', 14) + t('刷新资产目录') + '</button><button class="btn ghost sm" data-act="build-catalog">' + icon('database', 14) + t('建立资产目录') + '</button>') +
      '<div class="assets-layout"><div class="card table-card">' +
        '<div class="toolbar" style="padding:13px 14px;border-bottom:1px solid var(--stroke)">' +
          '<div class="search" style="width:260px"><span>' + icon('search', 15) + '</span><input class="input" id="assetSearch" placeholder="' + t('搜索资产名称或包路径') + '"></div>' +
          '<select class="select" id="assetKind" style="width:118px"><option value="">' + t('全部类别') + '</option></select>' +
          '<select class="select" id="assetCountry" style="width:122px"><option value="">' + t('全国') + '</option></select>' +
          '<select class="select" id="assetType" style="width:136px"><option value="">' + t('全部类型') + '</option></select>' +
          '<div class="spacer"></div><span class="result-count" id="assetCount">0</span>' +
        '</div>' +
        '<div class="asset-head"><div>' + t('名称') + '</div><div>' + t('类型') + '</div><div>' + t('类别') + '</div><div>' + t('国家') + '</div><div>' + t('所在包') + '</div></div>' +
        '<div class="asset-table" id="assetTable"><div class="empty" style="padding:60px">' + icon('search', 30) + '<div>' + t('加载中…') + '</div></div></div>' +
        '<div class="pager"><span class="pinfo" id="assetPageInfo">—</span><button class="pbtn" id="assetPrev">' + icon('left',14) + '</button><span class="pnum" id="assetPageNum">1</span><button class="pbtn" id="assetNext">' + icon('right',14) + '</button></div>' +
      '</div><aside class="card inspector" id="assetInspector">' + inspectorEmpty() + '</aside></div>' +
      jobConsoleCard(t('导出日志'), 'assetJobLog') +
    '</div>';
  },
  mount: function() {
    const root = $('#pageRoot');
    $$('[data-act]', root).forEach(function(el){ el.addEventListener('click', function(){ assetsAction(el.dataset.act); }); });
    const debounced = debounce(function(){ state.catalog.page = 1; loadAssets(); }, 280);
    $('#assetSearch').addEventListener('input', function(e){ state.catalog.q = e.target.value.trim(); debounced(); });
    ['assetKind','assetCountry','assetType'].forEach(function(id){
      $('#' + id).addEventListener('change', function(e){
        if (id === 'assetKind') state.catalog.kind = e.target.value;
        else if (id === 'assetCountry') state.catalog.country = e.target.value;
        else state.catalog.type = e.target.value;
        state.catalog.page = 1; loadAssets();
      });
    });
    $('#assetPrev').addEventListener('click', function(){ if (state.catalog.page > 1) { state.catalog.page--; loadAssets(); } });
    $('#assetNext').addEventListener('click', function(){ const pages = Math.ceil(state.catalog.total / state.catalog.pageSize); if (state.catalog.page < pages) { state.catalog.page++; loadAssets(); } });
    loadAssetFacets().then(loadAssets);
    renderInspector();
    bindAssetJobConsole(state.assetJobId);
  }
};
function inspectorEmpty() {
  return '<div class="insp-empty">' + icon('box', 44) + '<div>' + t('未选择资产') + '</div><div class="hint">' + t('在左侧列表选择一项资产，即可查看详情并导出。') + '</div></div>';
}
async function loadAssetFacets() {
  if (state.catalog.facets) { fillAssetFacets(); return; }
  try {
    const f = await bq('catalog.facets', {}, 60000);
    state.catalog.facets = f; fillAssetFacets();
  } catch (e) {
    toast(e.message, 'err');
  }
}
function fillAssetFacets() {
  const f = state.catalog.facets; if (!f) return;
  const kinds = f.kinds || {};
  const countries = f.countries || {};
  const ksel = $('#assetKind'), csel = $('#assetCountry');
  if (ksel) ksel.innerHTML = '<option value="">' + t('全部类别') + '</option>' + optionsHTML(kinds, state.catalog.kind, '');
  if (csel) csel.innerHTML = '<option value="">' + t('全国') + '</option>' + optionsHTML(countries, state.catalog.country, '');
  const tsel = $('#assetType');
  if (tsel && tsel.options.length <= 1) {
    const types = {DynModel:'动态模型', RendInst:'实例模型', CollisionGeom:'碰撞体', AnimChar:'动画角色', Char:'角色定义', Anim2Data:'动画数据', GeomNodeTree:'骨骼节点', FastPhys:'断件物理', Texture:'贴图', Skeleton:'骨骼'};
    tsel.innerHTML = '<option value="">' + t('全部类型') + '</option>' + Object.entries(types).map(function(e){ return '<option value="' + e[0] + '">' + e[1] + '</option>'; }).join('');
  }
}
async function loadAssets() {
  const c = state.catalog;
  if (!startupReady()) { renderCatalogError(t('请先在设置中配置目录')); return; }
  c.loading = true;
  const table = $('#assetTable');
  if (table && !c.rows.length) table.innerHTML = '<div class="empty" style="padding:60px">' + icon('refresh', 28) + '<div>' + t('正在加载资产目录…') + '</div></div>';
  const countEl = $('#assetCount'); if (countEl) countEl.textContent = '…';
  try {
    const data = await bq('catalog.query', { q: c.q, kind: c.kind, country: c.country, type: c.type, page: c.page, page_size: c.pageSize }, 90000);
    c.rows = data.rows || []; c.total = data.total || 0; c.page = data.page || c.page; c.exportableCount = 0;
    if (countEl) countEl.textContent = fmt.int(c.total) + ' ' + t('项');
    renderAssetRows();
    renderAssetPager();
    if (!c.rows.length && c.total === 0) {
      $('#assetTable').innerHTML = '<div class="empty" style="padding:60px">' + icon('database', 34) + '<div>' + t('未找到资产，请先建立资产目录') + '</div><button class="btn primary sm" data-act="build-catalog">' + icon('database',14) + t('建立资产目录') + '</button></div>';
      const b = $('#assetTable [data-act="build-catalog"]'); if (b) b.addEventListener('click', function(){ assetsAction('build-catalog'); });
    }
  } catch (e) {
    renderCatalogError(e.message);
  }
}
function renderCatalogError(msg) {
  const table = $('#assetTable');
  if (table) table.innerHTML = '<div class="empty" style="padding:50px">' + icon('alert', 30) + '<div>' + esc(msg) + '</div></div>';
  const countEl = $('#assetCount'); if (countEl) countEl.textContent = '0';
}
function renderAssetRows() {
  const table = $('#assetTable'); if (!table) return;
  if (!state.catalog.rows.length) { table.innerHTML = '<div class="empty" style="padding:50px">' + icon('search', 30) + '<div>' + t('暂无数据') + '</div></div>'; return; }
  table.innerHTML = state.catalog.rows.map(function(r, i){
    const sel = state.selected && state.selected.name === r.name && state.selected.pack === r.pack ? ' sel' : '';
    return '<div class="asset-row' + sel + '" data-idx="' + i + '"><div class="an">' + esc(r.name) + '</div><div>' + typeChip(r.type, r.type_cn) + '</div><div>' + (r.kind ? badge(r.kind, kindClass(r.kind)) : '—') + '</div><div>' + (r.country ? countryFlag(r.country) + ' ' + esc(r.country) : '—') + '</div><div class="ap">' + esc(r.pack || '') + '</div></div>';
  }).join('');
  $$('.asset-row', table).forEach(function(el){ el.addEventListener('click', function(){ selectAsset(Number(el.dataset.idx)); }); });
}
function renderAssetPager() {
  const c = state.catalog;
  const pages = Math.max(1, Math.ceil(c.total / c.pageSize));
  const info = $('#assetPageInfo'), num = $('#assetPageNum'), prev = $('#assetPrev'), next = $('#assetNext');
  if (info) info.textContent = (c.total ? ('第 ' + (c.page - 1) * c.pageSize + 1 + '–' + Math.min(c.total, c.page * c.pageSize) + ' 项 / 共 ' + fmt.int(c.total) + ' 项') : '0 项') + (c.loading ? ' · ' + t('加载中…') : '');
  if (num) num.textContent = c.page + ' / ' + pages;
  if (prev) prev.disabled = c.page <= 1;
  if (next) next.disabled = c.page >= pages;
}
function selectAsset(idx) {
  const row = state.catalog.rows[idx]; if (!row) return;
  state.selected = row;
  $$('.asset-row').forEach(function(el){ el.classList.toggle('sel', Number(el.dataset.idx) === idx); });
  renderInspector();
}
function renderInspector() {
  const box = $('#assetInspector'); if (!box) return;
  const r = state.selected;
  if (!r) { box.innerHTML = inspectorEmpty(); return; }
  const output = state.assetOutDir || defaultOutputDir();
  box.innerHTML = '<div class="insp-head"><div class="insp-icon ' + kindClass(r.kind) + '">' + icon(kindIcon(r.kind), 21) + '</div><div class="insp-title"><h3>' + esc(r.name) + '</h3><div class="isub">' + esc(r.type_cn || r.type || '') + ' · ' + esc(r.kind || '') + (r.country ? ' · ' + countryFlag(r.country) + ' ' + esc(r.country) : '') + '</div></div>' + (canExport(r) ? badge('可导出', 'green') : badge('不可导出', 'amber')) + '</div>' +
    '<div class="insp-body">' +
      '<div class="meta-list">' + metaRow(t('类型'), (r.type || '') + ' / ' + (r.type_cn || '')) + metaRow(t('类别'), r.kind || '—') + metaRow(t('国家'), r.country || '—') + metaRow(t('所在包'), r.pack || '—') + '</div>' +
      (canExport(r) ? '<div class="form-section"><div class="fs-title">' + t('导出设置') + '</div>' +
        '<div class="two">' + field('LOD', selectControl('expLod', ['0','1','2','3','4','5'], '0')) + field(t('贴图'), '<div style="padding-top:7px">' + switchControl('expTex', true, t('导出贴图')) + '</div>') + '</div>' +
        field(t('外部贴图目录'), '<div class="row" style="gap:6px"><input class="input" id="expTexDir" value="' + escAttr(state.expTexDir || '') + '" placeholder="' + t('可选：PNG / TGA / JPG / DDS') + '"><button class="btn sm ghost" id="expTexDirBtn">' + icon('folder',14) + '</button></div>') +
        field(t('输出目录'), '<div class="row" style="gap:6px"><input class="input" id="expOut" value="' + escAttr(output) + '"><button class="btn sm ghost" id="expOutBtn">' + icon('folder',14) + '</button></div>') +
        '<div class="two" style="margin-top:9px">' + switchControl('expComplete', false, t('完全体（内构 X-Ray）')) + switchControl('expLevel', false, t('同时生成关卡')) + '</div>' +
        field(t('天气'), selectControl('expWeather', [{v:'',l:t('自动（按关卡配置检测）')}].concat(state.weather.length ? state.weather.map(function(w){ return {v:w.name, l:w.label || w.cn || w.name}; }) : []), state.expWeather || '')) +
        '<div class="insp-actions">' +
          '<button class="btn primary" id="btnExportBlender" ' + (r.type === 'DynModel' || r.type === 'RendInst' ? '' : 'disabled') + '>' + icon('box', 15) + t('导出到 Blender') + '</button>' +
          '<div class="split2"><button class="btn" id="btnExportObj">' + icon('download', 14) + t('导出 OBJ') + '</button><button class="btn" id="btnStats">' + icon('chart', 14) + t('查看游戏数值') + '</button></div>' +
          '<button class="btn purple" id="btnUe5">' + icon('rocket', 15) + t('导入 UE5…') + '</button>' +
          '<button class="btn ghost" id="btnOpenOut">' + icon('folder', 14) + t('打开输出目录') + '</button>' +
        '</div></div>' : '<div class="tip-card" style="margin-top:12px">' + icon('info',14) + '<div>该资产类型仅用于参考，不能在 Blender 中导出。请选择 DynModel 或 RendInst。</div></div>') +
      '<div class="mini-console"><div class="lc-head"><span>' + t('导出日志') + '</span><span id="assetJobStatus">' + t('就绪') + '</span></div><div class="logbox" id="assetJobLog2" data-job-console="auto" style="height:132px">' + '<div class="log-empty">' + t('暂无日志') + '</div></div></div>' +
    '</div>';
  bindInspector(r);
  bindAssetJobConsole(state.assetJobId);
}
function bindInspector(r) {
  const outBtn = $('#expOutBtn'); if (outBtn) outBtn.addEventListener('click', async function(){ const p = await pickFolder(readInput('expOut')); if (p) { $('#expOut').value = p; state.assetOutDir = p; } });
  const texBtn = $('#expTexDirBtn'); if (texBtn) texBtn.addEventListener('click', async function(){ const p = await pickFolder(readInput('expTexDir')); if (p) { $('#expTexDir').value = p; state.expTexDir = p; } });
  const b1 = $('#btnExportBlender'); if (b1) b1.addEventListener('click', function(){ exportModel(r, 'blender'); });
  const b2 = $('#btnExportObj'); if (b2) b2.addEventListener('click', function(){ exportModel(r, 'obj'); });
  const b3 = $('#btnStats'); if (b3) b3.addEventListener('click', function(){ navigate('stats', { asset: r }); });
  const b4 = $('#btnUe5'); if (b4) b4.addEventListener('click', function(){ exportModel(r, 'ue5'); });
  const b5 = $('#btnOpenOut'); if (b5) b5.addEventListener('click', function(){ openFolder(readInput('expOut') || defaultOutputDir()); });
  $$('#expLod, #expTex, #expComplete, #expLevel, #expWeather', document).forEach(function(el){ el.addEventListener('change', snapshotAssetOptions); });
}
function updateAssetJobStatus(text) {
  const st = $('#assetJobStatus'); if (st) st.textContent = t(text);
  const badge = $('#assetJobLog-status'); if (badge) badge.textContent = t(text);
}
function bindAssetJobConsole(id) {
  if (!id) return;
  state.assetJobId = id;
  ['#assetJobLog2', '#assetJobLog'].forEach(function(sel) {
    const box = $(sel);
    if (box) attachJobConsole(id, box);
  });
  const job = state.jobs[id];
  if (job && job.done) updateAssetJobStatus(job.code === 0 ? '已完成' : '失败');
  else updateAssetJobStatus('运行中');
}
function prepareAssetJobConsole() {
  ['#assetJobLog2', '#assetJobLog'].forEach(function(sel) {
    const box = $(sel);
    if (box) mountLogBox(box, []);
  });
  updateAssetJobStatus('运行中');
}
function watchAssetJob(id) {
  const off = on('job:done', function(ev) {
    if (ev.jobId !== id) return;
    off();
    updateAssetJobStatus(ev.ok ? '已完成' : '失败');
  });
}
function snapshotAssetOptions() {
  state.expLod = readInput('expLod'); state.expTex = readChecked('expTex'); state.expComplete = readChecked('expComplete'); state.expLevel = readChecked('expLevel'); state.expWeather = readInput('expWeather'); state.expTexDir = readInput('expTexDir'); state.assetOutDir = readInput('expOut');
}
async function exportModel(r, mode) {
  snapshotAssetOptions();
  if (!startupReady()) { toast(t('请先在设置中配置目录'), 'warn'); return; }
  const out = state.assetOutDir || defaultOutputDir();
  if (!out) { toast('请选择输出目录', 'warn'); return; }
  const lod = readInput('expLod') || '0';
  const common = ['--cdk', state.config.cdkDir, '--asset', r.name, '--lod', lod, '--out', out];
  let args, label;
  if (mode === 'blender' || mode === 'ue5') {
    args = ['blender-model'].concat(common);
    if (!readChecked('expTex')) args.push('--no-textures');
    if (readChecked('expComplete')) args.push('--complete');
    const texDir = readInput('expTexDir'); if (texDir) args.push('--tex-dir', texDir);
    const weather = readInput('expWeather'); if (weather) args.push('--weather', weather);
    if (state.config.gameDir) args.push('--game-dir', state.config.gameDir);
    if (state.config.blenderExe) args.push('--blender', state.config.blenderExe);
    if (mode === 'ue5') {
      if (!state.config.ueEditor) { toast('请先在设置中配置 UE5 编辑器', 'warn'); return; }
      args.push('--ue5', '--ue-editor', state.config.ueEditor);
      if (state.config.ueProject) args.push('--ue-project', state.config.ueProject);
      args.push('--ue-level', readChecked('expLevel') ? 'auto' : 'none');
      label = 'UE5 导入：' + r.name;
    } else label = '导出模型：' + r.name;
  } else {
    args = ['export'].concat(common);
    if (readChecked('expTex')) args.push('--textures');
    label = '导出 OBJ：' + r.name;
  }
  try {
    prepareAssetJobConsole();
    const id = await startJob({ kind: mode, label: label, args: args });
    bindAssetJobConsole(id);
    watchAssetJob(id);
    pushLog('hint', label);
    toast(t('任务已开始'), 'ok');
    emit('job:started', { id: id, label: label });
  } catch (e) { toast(e.message, 'err'); }
}
async function assetsAction(act) {
  if (act === 'refresh-catalog') {
    try { await bq('catalog.facets', {}, 60000); } catch (e) {}
    loadAssets();
  } else if (act === 'build-catalog') {
    if (!startupReady()) { toast(t('请先在设置中配置目录'), 'warn'); return; }
    try {
      prepareAssetJobConsole();
      const id = await startJob({ kind: 'catalog', label: '建立资产目录', args: ['catalog', '--cdk', state.config.cdkDir] });
      bindAssetJobConsole(id);
      watchAssetJob(id);
      toast(t('任务已开始') + '：建立资产目录', 'ok');
      on('job:done', function h(ev){
        if (ev.jobId === id) { loadAssetFacets(); loadAssets(); }
      });
    } catch (e) { toast(e.message, 'err'); }
  }
}

/* ============================ MAPS ============================ */
PAGES.maps = {
  render: function() {
    return '<div class="page">' +
      pageHead('map', t('地图导出'), t('地形、物件库与天气光照') + ' · ' + t('关卡 → Blender'),
        '<button class="btn ghost sm" data-act="refresh-levels">' + icon('refresh', 14) + t('刷新') + '</button><button class="btn ghost sm" data-act="open-cdk">' + icon('folder', 14) + t('打开 CDK 目录') + '</button>') +
      '<div class="map-layout">' +
        '<div class="card card-pad">' +
          '<div class="form-section" style="margin-top:0"><div class="fs-title">' + t('地图关卡') + '</div>' +
            '<div class="row" style="gap:8px"><select class="select level-select" id="mapLevel" style="flex:1"><option value="">' + t('选择关卡') + '</option></select><button class="btn ghost" id="mapRefresh" style="flex:none">' + icon('refresh', 14) + '</button></div>' +
            '<div class="weather-strip" id="mapWeatherChips"></div>' +
          '</div>' +
          '<div class="map-art"><div class="ma-badge">' + badge('LEVEL', 'blue') + '</div><div class="ma-label">' + icon('map', 14) + '<span id="mapArtLabel">—</span></div></div>' +
          '<div class="info-tiles"><div class="info-tile"><div class="it-k">' + t('关卡') + '</div><div class="it-v" id="mapStatLevel">—</div></div><div class="info-tile"><div class="it-k">' + t('地图关卡') + '</div><div class="it-v" id="mapStatCount">—</div></div><div class="info-tile"><div class="it-k">' + t('天气') + '</div><div class="it-v" id="mapStatWeather">—</div></div></div>' +
          '<div class="form-section"><div class="fs-title">' + t('导出参数') + '</div><div class="form-grid">' +
            field(t('天气'), selectControl('mapWeather', [{v:'',l:t('自动（按关卡配置检测）')}].concat(state.weather.map(function(w){ return {v:w.name, l:w.label || w.cn || w.name}; })), '')) +
            field(t('物件数量'), selectControl('mapPropsMode', [{v:'all',l:t('全部物件')},{v:'120',l:'前 120 种'},{v:'300',l:'前 300 种'}], 'all')) +
            field(t('每类实例上限'), '<input class="input" id="mapInstances" type="number" value="200" min="0">') +
            field(t('最少实例数'), '<input class="input" id="mapMin" type="number" value="1" min="0">') +
          '</div></div>' +
          '<div class="form-section"><div class="fs-title">' + t('输出目录') + '</div>' +
            '<div class="row" style="gap:7px"><input class="input" id="mapOut" value="' + escAttr(state.mapOutDir || defaultOutputDir('地图')) + '"><button class="btn ghost" id="mapOutBtn" style="flex:none">' + icon('folder', 15) + '</button></div>' +
            '<div class="row" style="gap:8px;margin-top:9px"><button class="btn primary" id="mapExportBtn" style="flex:1">' + icon('map', 16) + t('导出地图到 Blender') + '</button><button class="btn" id="mapOpenBtn">' + icon('folder', 15) + t('打开输出目录') + '</button></div>' +
          '</div>' +
        '</div>' +
        '<div class="card card-pad">' +
          '<div class="card-title" style="margin-bottom:10px">' + icon('map', 16) + t('导出日志') + '</div>' +
          '<div class="logbox" id="mapJobLog" data-job-console="auto" style="height:calc(100vh - 370px);min-height:280px"><div class="log-empty">' + t('暂无日志') + '</div></div>' +
          '<div class="tip-card" style="margin-top:12px">' + icon('info',14) + '<div>首次导出会解析关卡资源，约需 1–2 分钟；地形、物件库、天气光照会写入同一个 .blend。</div></div>' +
        '</div>' +
      '</div></div>';
  },
  mount: function() {
    const root = $('#pageRoot');
    $$('[data-act]', root).forEach(function(el){ el.addEventListener('click', function(){ mapsAction(el.dataset.act); }); });
    $('#mapRefresh').addEventListener('click', function(){ loadLevels(true); });
    $('#mapOutBtn').addEventListener('click', async function(){ const p = await pickFolder(readInput('mapOut')); if (p) { $('#mapOut').value = p; state.mapOutDir = p; } });
    $('#mapOpenBtn').addEventListener('click', function(){ openFolder(readInput('mapOut')); });
    $('#mapExportBtn').addEventListener('click', startMapExport);
    $('#mapLevel').addEventListener('change', updateMapArt);
    $('#mapWeather').addEventListener('change', updateMapArt);
    loadLevels().then(loadWeatherForMaps);
  }
};
async function loadLevels(force) {
  const sel = $('#mapLevel'); if (!sel) return;
  if (state.levelsLoaded && !force) {
    sel.innerHTML = '<option value="">' + t('选择关卡') + '</option>' + state.levels.map(function(l){ return '<option value="' + escAttr(l.name) + '">' + esc(l.name) + '.bin</option>'; }).join('');
    const sc = $('#mapStatCount'); if (sc) sc.textContent = fmt.int(state.levels.length);
    updateMapArt();
    return;
  }
  if (force) sel.innerHTML = '<option value="">' + t('加载中…') + '</option>';
  try {
    const data = await bq('levels.list', {}, 60000);
    state.levels = data.levels || []; state.levelsLoaded = true;
    sel.innerHTML = '<option value="">' + t('选择关卡') + '</option>' + state.levels.map(function(l){ return '<option value="' + escAttr(l.name) + '">' + esc(l.name) + '.bin</option>'; }).join('');
    const s = $('#mapStatCount'); if (s) s.textContent = fmt.int(state.levels.length);
    const tset = state.pageParams && state.pageParams.level;
    if (tset) sel.value = tset;
    updateMapArt();
  } catch (e) { toast(e.message, 'err'); sel.innerHTML = '<option value="">' + t('选择关卡') + '</option>'; }
}
async function loadWeatherForMaps() {
  if (state.weather.length) { fillMapWeather(); return; }
  try {
    const data = await bq('weather.list', {}, 60000);
    state.weather = data.presets || [];
    fillMapWeather();
  } catch (e) {}
}
function fillMapWeather() {
  const sel = $('#mapWeather'); if (!sel) return;
  const cur = sel.value;
  sel.innerHTML = '<option value="">' + t('自动（按关卡配置检测）') + '</option>' + state.weather.map(function(w){ return '<option value="' + escAttr(w.name) + '">' + esc(w.label || w.cn || w.name) + '</option>'; }).join('');
  sel.value = cur;
  const chips = $('#mapWeatherChips');
  if (chips) chips.innerHTML = state.weather.slice(0, 6).map(function(w){ return '<span class="weather-chip">' + esc(w.cn || w.label || w.name) + '</span>'; }).join('');
}
function updateMapArt() {
  const lv = readInput('mapLevel');
  const w = readInput('mapWeather');
  $('#mapArtLabel').textContent = lv ? (lv + '.bin' + (w ? ' · ' + w : '')) : '—';
  $('#mapStatLevel').textContent = lv || '—';
  const wsel = state.weather.find(function(x){ return x.name === w; });
  $('#mapStatWeather').textContent = wsel ? (wsel.cn || wsel.label || wsel.name) : t('自动（按关卡配置检测）');
  const opt = $('#mapLevel').selectedOptions[0];
  if (opt) $('#mapStatLevel').title = opt.textContent;
}
async function startMapExport() {
  if (!startupReady()) { toast(t('请先在设置中配置目录'), 'warn'); return; }
  const level = readInput('mapLevel');
  if (!level) { toast(t('选择关卡'), 'warn'); return; }
  const out = readInput('mapOut');
  if (!out) { toast('请选择输出目录', 'warn'); return; }
  const mode = readInput('mapPropsMode');
  const args = ['blender-map', '--cdk', state.config.cdkDir, '--level', level, '--out', out, '--props-limit', mode === 'all' ? '0' : mode, '--props-instances', readInput('mapInstances') || '200', '--props-min-instances', readInput('mapMin') || '1'];
  const weather = readInput('mapWeather'); if (weather) args.push('--weather', weather);
  if (state.config.gameDir) args.push('--game-dir', state.config.gameDir);
  if (state.config.blenderExe) args.push('--blender', state.config.blenderExe);
  try {
    const log = $('#mapJobLog'); mountLogBox(log, []);
    const id = await startJob({ kind: 'map', label: '导出地图：' + level, args: args });
    attachJobConsole(id, log);
    toast(t('任务已开始'), 'ok');
  } catch (e) { toast(e.message, 'err'); }
}
function mapsAction(act) {
  if (act === 'refresh-levels') loadLevels(true);
  else if (act === 'open-cdk') openFolder(state.config.cdkDir);
}

/* ============================ BATCH ============================ */
PAGES.batch = {
  render: function() {
    return '<div class="page">' +
      pageHead('layers', t('批量导出到 Blender'), t('一次导出多个模型或地图') + ' · ' + t('模型（可多选）') + ' / ' + t('地图关卡（可多选）'),
        '<button class="btn primary sm" id="batchStart">' + icon('play', 14) + t('开始批量导出') + '</button>') +
      '<div class="batch-grid">' +
        '<div class="card list-card"><div class="card-head"><div class="card-title">' + icon('box', 16) + t('模型（可多选）') + '</div><span class="muted" id="batchAssetCount">0 ' + t('已选') + '</span></div>' +
          '<div class="toolbar" style="padding:10px 12px;border-bottom:1px solid var(--stroke)"><div class="search" style="flex:1"><span>' + icon('search',14) + '</span><input class="input" id="batchSearch" placeholder="' + t('按名称搜索资产') + '"></div><select class="select" id="batchKind" style="width:118px"><option value="">' + t('全部类别') + '</option><option>坦克</option><option>飞机</option><option>直升机</option><option>舰船</option></select><button class="btn sm" id="batchSearchBtn">' + t('搜索') + '</button></div>' +
          '<div class="list-body" id="batchAssetList" style="height:300px"><div class="empty" style="padding:40px">' + t('搜索并勾选模型') + '</div></div>' +
          '<div class="card-pad" style="padding:10px 12px;border-top:1px solid var(--stroke)"><div class="chips" id="batchSelectedAssets"></div></div>' +
        '</div>' +
        '<div class="card list-card"><div class="card-head"><div class="card-title">' + icon('map', 16) + t('地图关卡（可多选）') + '</div><span class="muted" id="batchLevelCount">0 ' + t('已选') + '</span></div>' +
          '<div class="list-body" id="batchLevelList" style="height:372px"><div class="empty" style="padding:40px">' + t('加载中…') + '</div></div>' +
        '</div>' +
      '</div>' +
      '<div class="card card-pad" style="margin-top:14px"><div class="form-grid">' +
        field('LOD', selectControl('batchLod', ['0','1','2','3','4'], '0')) +
        field(t('输出目录'), '<div class="row" style="gap:6px"><input class="input" id="batchOut" value="' + escAttr(state.batchOutDir || defaultOutputDir('批量导出')) + '"><button class="btn ghost sm" id="batchOutBtn">' + icon('folder',14) + '</button></div>') +
        field(t('天气'), selectControl('batchWeather', [{v:'',l:t('自动（按关卡配置检测）')}].concat(state.weather.map(function(w){ return {v:w.name, l:w.label || w.cn || w.name}; })), '')) +
        field(t('导出参数'), '<div class="row" style="gap:8px;padding-top:4px">' + switchControl('batchTex', true, t('贴图')) + switchControl('batchComplete', false, t('完全体（内构 X-Ray）')) + '</div>') +
      '</div>' +
      '<div class="batch-footer" style="margin-top:14px"><div class="row" style="gap:8px"><button class="btn primary" id="batchStart2">' + icon('play',15) + t('开始批量导出') + '</button><button class="btn ghost" id="batchOpenOut">' + icon('folder',14) + t('打开输出目录') + '</button><button class="btn ghost" id="batchClear">' + icon('trash',14) + t('清空勾选') + '</button></div><div class="batch-status" id="batchStatus">' + t('就绪') + '</div></div>' +
      '<div class="progress indeterminate" id="batchProgress" style="display:none"><i></i></div>' +
      '<div class="logbox" id="batchJobLog" data-job-console="auto" style="height:210px;margin-top:12px"><div class="log-empty">' + t('暂无日志') + '</div></div>' +
      '</div></div>';
  },
  mount: function() {
    state.batch = state.batch || { assets: new Map(), levels: new Map(), searchRows: [] };
    const root = $('#pageRoot');
    $('#batchSearchBtn').addEventListener('click', searchBatchAssets);
    $('#batchSearch').addEventListener('keydown', function(e){ if (e.key === 'Enter') searchBatchAssets(); });
    $('#batchStart').addEventListener('click', startBatch);
    $('#batchStart2').addEventListener('click', startBatch);
    $('#batchOpenOut').addEventListener('click', function(){ openFolder(readInput('batchOut')); });
    $('#batchClear').addEventListener('click', function(){ state.batch.assets.clear(); state.batch.levels.clear(); renderBatchSelected(); renderBatchLevels(); });
    $('#batchOutBtn').addEventListener('click', async function(){ const p = await pickFolder(readInput('batchOut')); if (p) { $('#batchOut').value = p; state.batchOutDir = p; } });
    loadBatchLevels();
    fillBatchWeather();
    searchBatchAssets();
    renderBatchSelected();
  }
};
async function fillBatchWeather() {
  if (!state.weather.length) { try { const d = await bq('weather.list', {}, 60000); state.weather = d.presets || []; } catch (e) {} }
  const sel = $('#batchWeather'); if (!sel) return;
  const cur = sel.value;
  sel.innerHTML = '<option value="">' + t('自动（按关卡配置检测）') + '</option>' + state.weather.map(function(w){ return '<option value="' + escAttr(w.name) + '">' + esc(w.label || w.cn || w.name) + '</option>'; }).join('');
  sel.value = cur;
}
async function searchBatchAssets() {
  const q = readInput('batchSearch'); const kind = readInput('batchKind');
  const box = $('#batchAssetList'); if (!box) return;
  box.innerHTML = '<div class="empty" style="padding:40px">' + t('加载中…') + '</div>';
  try {
    const data = await bq('catalog.query', { q: q, kind: kind, page: 1, page_size: 200 }, 90000);
    state.batch.searchRows = (data.rows || []).filter(function(r){ return r.type === 'DynModel' || r.type === 'RendInst'; });
    renderBatchAssetResults();
  } catch (e) { box.innerHTML = '<div class="empty" style="padding:40px">' + esc(e.message) + '</div>'; }
}
function renderBatchAssetResults() {
  const box = $('#batchAssetList'); if (!box) return;
  const rows = state.batch.searchRows;
  if (!rows.length) { box.innerHTML = '<div class="empty" style="padding:40px">' + t('暂无数据') + '</div>'; return; }
  box.innerHTML = rows.map(function(r){
    const on = state.batch.assets.has(r.name);
    return '<label class="check-row' + (on ? ' on' : '') + '"><span class="check-box">' + (on ? icon('check', 12) : '') + '</span><div style="min-width:0"><div class="cr-name">' + esc(r.name) + '</div><div class="cr-meta">' + esc(r.type_cn || r.type) + ' · ' + countryFlag(r.country) + ' ' + esc(r.country || '') + '</div></div></label>';
  }).join('');
  $$('.check-row', box).forEach(function(el, i){
    el.addEventListener('click', function(e){
      e.preventDefault();
      const r = rows[i];
      if (state.batch.assets.has(r.name)) state.batch.assets.delete(r.name); else state.batch.assets.set(r.name, r);
      renderBatchAssetResults(); renderBatchSelected();
    });
  });
}
function renderBatchSelected() {
  const box = $('#batchSelectedAssets'); if (!box) return;
  const arr = Array.from(state.batch.assets.keys());
  box.innerHTML = arr.length ? arr.map(function(n){ return '<span class="chip">' + esc(n) + '<button data-x="' + escAttr(n) + '">' + icon('x', 11) + '</button></span>'; }).join('') : '<span class="hint">' + t('尚未选择模型') + '</span>';
  $$('button[data-x]', box).forEach(function(b){ b.addEventListener('click', function(){ state.batch.assets.delete(b.dataset.x); renderBatchSelected(); renderBatchAssetResults(); }); });
  const c = $('#batchAssetCount'); if (c) c.textContent = arr.length + ' ' + t('已选');
}
async function loadBatchLevels() {
  const box = $('#batchLevelList'); if (!box) return;
  try {
    const data = await bq('levels.list', {}, 60000);
    state.levels = data.levels || []; state.levelsLoaded = true;
    renderBatchLevels();
  } catch (e) { box.innerHTML = '<div class="empty" style="padding:40px">' + esc(e.message) + '</div>'; }
}
function renderBatchLevels() {
  const box = $('#batchLevelList'); if (!box) return;
  box.innerHTML = state.levels.map(function(l){
    const on = state.batch.levels.has(l.name);
    return '<label class="check-row' + (on ? ' on' : '') + '" data-name="' + escAttr(l.name) + '"><span class="check-box">' + (on ? icon('check', 12) : '') + '</span><div style="min-width:0"><div class="cr-name">' + esc(l.name) + '.bin</div><div class="cr-meta">' + fmt.bytes(l.size) + '</div></div></label>';
  }).join('');
  $$('.check-row', box).forEach(function(el){
    el.addEventListener('click', function(e){
      e.preventDefault();
      const n = el.dataset.name;
      if (state.batch.levels.has(n)) state.batch.levels.delete(n); else state.batch.levels.set(n, true);
      renderBatchLevels();
    });
  });
  const c = $('#batchLevelCount'); if (c) c.textContent = state.batch.levels.size + ' ' + t('已选');
}
async function startBatch() {
  if (!startupReady()) { toast(t('请先在设置中配置目录'), 'warn'); return; }
  const assets = Array.from(state.batch.assets.keys());
  const levels = Array.from(state.batch.levels.keys());
  if (!assets.length && !levels.length) { toast('请至少选择一个模型或关卡', 'warn'); return; }
  const out = readInput('batchOut'); if (!out) { toast('请选择输出目录', 'warn'); return; }
  if (assets.length + levels.length > 20) {
    const ok = await confirmModal('批量导出确认', '本次将导出 ' + assets.length + ' 个模型和 ' + levels.length + ' 个关卡，可能耗时较长。继续吗？', '开始导出');
    if (!ok) return;
  }
  try {
    const prep = await bq('batch.prepare', { assets: assets, levels: levels }, 30000);
    const args = ['batch', '--cdk', state.config.cdkDir, '--out', out, '--lod', readInput('batchLod') || '0', '--assets-file', prep.assets_file, '--levels-file', prep.levels_file];
    if (!readChecked('batchTex')) args.push('--no-textures');
    if (readChecked('batchComplete')) args.push('--complete');
    const w = readInput('batchWeather'); if (w) args.push('--weather', w);
    if (state.config.gameDir) args.push('--game-dir', state.config.gameDir);
    if (state.config.blenderExe) args.push('--blender', state.config.blenderExe);
    const log = $('#batchJobLog'); mountLogBox(log, []);
    const id = await startJob({ kind: 'batch', label: '批量导出', args: args });
    attachJobConsole(id, log);
    $('#batchProgress').style.display = 'block';
    $('#batchStatus').textContent = t('正在导出');
    on('job:done', function h(ev){
      if (ev.jobId !== id) return;
      $('#batchProgress').style.display = 'none';
      $('#batchStatus').textContent = ev.ok ? t('导出完成') : t('导出失败');
      if (ev.ok && ev.parsed && ev.parsed.out) setTimeout(function(){ openFolder(ev.parsed.out); }, 800);
    });
    toast(t('任务已开始'), 'ok');
  } catch (e) { toast(e.message, 'err'); }
}

/* ============================ MUNITIONS ============================ */
PAGES.munitions = {
  render: function() {
    const m = state.munitions;
    return '<div class="page">' +
      pageHead('rocket', t('弹药库'), t('按国家筛选，或直接输入名称 / 武器名搜索'),
        '<button class="btn ghost sm" id="munRefresh">' + icon('refresh', 14) + t('刷新索引') + '</button><button class="btn primary sm" id="munBuild">' + icon('database', 14) + t('建立 / 重建索引') + '</button>') +
      '<div class="mun-layout"><div class="card table-card">' +
        '<div class="toolbar" style="padding:13px 14px;border-bottom:1px solid var(--stroke)">' +
          '<div class="search" style="width:300px"><span>' + icon('search',15) + '</span><input class="input" id="munSearch" placeholder="' + t('搜索弹药名称、武器或 BLK') + '"></div>' +
          '<select class="select" id="munCountry" style="width:135px"><option value="">' + t('全部国家') + '</option></select>' +
          '<select class="select" id="munKind" style="width:120px"><option value="">' + t('全部类型') + '</option><option>炮弹</option><option>导弹</option><option>炸弹</option></select>' +
          '<div class="spacer"></div><span class="result-count" id="munCount">0</span>' +
        '</div>' +
        '<div class="asset-head" style="grid-template-columns:minmax(160px,1.3fr) 80px 90px minmax(260px,2.4fr)"><div>' + t('名称') + '</div><div>' + t('类型') + '</div><div>' + t('国家') + '</div><div>' + t('属性') + '</div></div>' +
        '<div class="asset-table" id="munTable" style="height:calc(100vh - 330px)"><div class="empty" style="padding:60px">' + icon('rocket', 30) + '<div>' + t('加载中…') + '</div></div></div>' +
        '<div class="pager"><span class="pinfo" id="munPageInfo">—</span><button class="pbtn" id="munPrev">' + icon('left',14) + '</button><span class="pnum" id="munPageNum">1</span><button class="pbtn" id="munNext">' + icon('right',14) + '</button></div>' +
      '</div>' +
      '<aside class="card inspector" id="munSide"><div class="insp-empty">' + icon('rocket', 44) + '<div>' + t('选择一条记录查看详情。') + '</div><div class="hint">' + t('双击打开完整字段') + '</div></div></aside></div>' +
      '<div class="logbox" id="munJobLog" data-job-console="auto" style="height:120px;margin-top:12px"><div class="log-empty">' + t('暂无日志') + '</div></div>' +
      '</div>';
  },
  mount: function() {
    const m = state.munitions;
    const debounced = debounce(function(){ m.page = 1; loadMunitions(); }, 280);
    $('#munSearch').addEventListener('input', function(e){ m.q = e.target.value.trim(); debounced(); });
    $('#munCountry').addEventListener('change', function(e){ m.country = e.target.value; m.page = 1; loadMunitions(); });
    $('#munKind').addEventListener('change', function(e){ m.kind = e.target.value; m.page = 1; loadMunitions(); });
    $('#munPrev').addEventListener('click', function(){ if (m.page > 1) { m.page--; loadMunitions(); } });
    $('#munNext').addEventListener('click', function(){ const pages = Math.ceil(m.total / m.pageSize); if (m.page < pages) { m.page++; loadMunitions(); } });
    $('#munRefresh').addEventListener('click', function(){ loadMunitions(); });
    $('#munBuild').addEventListener('click', buildMunitionIndex);
    loadMunitions();
  }
};
async function loadMunitions() {
  const m = state.munitions;
  const box = $('#munTable'); if (!box) return;
  if (!startupReady()) { box.innerHTML = '<div class="empty" style="padding:50px">' + t('请先在设置中配置目录') + '</div>'; return; }
  m.loading = true;
  if (!m.rows.length) box.innerHTML = '<div class="empty" style="padding:50px">' + icon('refresh', 28) + '<div>' + t('加载中…') + '</div></div>';
  try {
    const data = await bq('munitions.query', { q: m.q, country: m.country, kind: m.kind, page: m.page, page_size: m.pageSize }, 90000);
    m.rows = data.rows || []; m.total = data.total || 0; m.page = data.page || m.page; m.counts = data.counts || {}; m.countries = data.countries || m.countries;
    m.loaded = true;
    fillMunitionCountries();
    renderMunitionRows();
    renderMunitionPager();
    if (!m.total) box.innerHTML = '<div class="empty" style="padding:50px">' + icon('rocket', 32) + '<div>' + t('暂无数据') + '</div><div class="hint">' + t('首次建立索引约 2–4 分钟') + '</div></div>';
    $('#munCount').textContent = fmt.int(m.total) + ' 项';
  } catch (e) {
    box.innerHTML = '<div class="empty" style="padding:50px">' + icon('alert', 30) + '<div>' + esc(e.message) + '</div><button class="btn primary sm" id="munBuild2">' + icon('database',14) + t('建立 / 重建索引') + '</button></div>';
    const b = $('#munBuild2'); if (b) b.addEventListener('click', buildMunitionIndex);
    $('#munCount').textContent = '0';
  }
}
function fillMunitionCountries() {
  const sel = $('#munCountry'); if (!sel) return;
  const cur = state.munitions.country;
  sel.innerHTML = '<option value="">' + t('全部国家') + '</option>' + state.munitions.countries.map(function(c){ return '<option value="' + escAttr(c) + '">' + countryFlag(c) + ' ' + esc(c) + '</option>'; }).join('');
  sel.value = cur;
}
function munitionSummary(r) {
  const parts = [];
  if (r.type_cn) parts.push(r.type_cn);
  if (r.guidance) parts.push('制导 ' + r.guidance);
  if (r.range_max_m) parts.push('射程 ' + fmt.m(r.range_max_m));
  if (r.warhead_kg) parts.push('战斗部 ' + fmt.kg(r.warhead_kg));
  if (r.mass_kg) parts.push('质量 ' + fmt.kg(r.mass_kg));
  if (r.caliber_mm) parts.push('口径 ' + fmt.int(r.caliber_mm) + ' mm');
  if (r.penetration_text) parts.push('穿深 ' + r.penetration_text);
  if (r.explosive_kg) parts.push('装药 ' + fmt.kg(r.explosive_kg));
  return parts.join(' · ') || (r.weapon || '—');
}
function renderMunitionRows() {
  const box = $('#munTable'); if (!box) return;
  const m = state.munitions;
  if (!m.rows.length) { box.innerHTML = '<div class="empty" style="padding:40px">' + t('暂无数据') + '</div>'; return; }
  box.innerHTML = m.rows.map(function(r, i){
    return '<div class="asset-row" data-idx="' + i + '" style="grid-template-columns:minmax(160px,1.3fr) 80px 90px minmax(260px,2.4fr);height:44px"><div class="an">' + esc(r.name) + '</div><div>' + badge(r.kind, r.kind === '导弹' ? 'red' : r.kind === '炸弹' ? 'amber' : 'blue') + '</div><div>' + countryFlag(r.country) + ' ' + esc(r.country || '—') + '</div><div style="color:var(--dim);font-size:10.5px">' + esc(munitionSummary(r)) + '</div></div>';
  }).join('');
  $$('.asset-row', box).forEach(function(el){
    el.addEventListener('click', function(){ showMunitionSide(Number(el.dataset.idx)); });
    el.addEventListener('dblclick', function(){ openMunitionDetail(Number(el.dataset.idx)); });
  });
  if (m.rows.length) { showMunitionSide(0); }
}
function renderMunitionPager() {
  const m = state.munitions;
  const pages = Math.max(1, Math.ceil(m.total / m.pageSize));
  const info = $('#munPageInfo'), num = $('#munPageNum');
  if (info) info.textContent = (m.total ? ('第 ' + (m.page - 1) * m.pageSize + 1 + '–' + Math.min(m.total, m.page * m.pageSize) + ' 项 / 共 ' + fmt.int(m.total) + ' 项') : '0 项') + (m.loaded ? ' · 索引已加载' : '');
  if (num) num.textContent = m.page + ' / ' + pages;
  $('#munPrev').disabled = m.page <= 1;
  $('#munNext').disabled = m.page >= pages;
}
function showMunitionSide(idx) {
  const r = state.munitions.rows[idx]; if (!r) return;
  state.munitionSel = r;
  const side = $('#munSide'); if (!side) return;
  side.innerHTML = '<div class="insp-head"><div class="insp-icon">' + icon(r.kind === '导弹' ? 'rocket' : r.kind === '炸弹' ? 'target' : 'bolt', 21) + '</div><div class="insp-title"><h3>' + esc(r.name) + '</h3><div class="isub">' + esc(r.kind) + ' · ' + countryFlag(r.country) + ' ' + esc(r.country || '') + ' · ' + esc(r.weapon || '') + '</div></div></div>' +
    '<div class="insp-body"><div class="summary" style="padding:0;border:0"><div class="sum-name">' + esc(r.name) + '</div><div class="sum-meta">' + esc(munitionSummary(r)) + '</div></div>' +
    '<div class="meta-list" style="margin-top:14px">' +
      metaRow(t('类型'), r.kind + (r.type_cn ? ' · ' + r.type_cn : '')) +
      (r.gnss_text ? metaRow('GNSS', r.gnss_text) : '') +
      (r.irccm_text ? metaRow(t('抗干扰'), r.irccm_text) : '') +
      (r.mitl_text ? metaRow(t('人在回路'), r.mitl_text) : '') +
      (r.guidance ? metaRow(t('制导'), r.guidance) : '') +
      (r.range_max_m ? metaRow(t('射程'), fmt.m(r.range_min_m || 0) + ' – ' + fmt.m(r.range_max_m)) : '') +
      (r.speed_ms ? metaRow(t('初速'), fmt.speed(r.speed_ms)) : '') +
      (r.mass_kg ? metaRow(t('质量'), fmt.kg(r.mass_kg)) : '') +
      (r.warhead_kg ? metaRow(t('战斗部'), fmt.kg(r.warhead_kg)) : '') +
      (r.explosive_kg ? metaRow(t('装药'), fmt.kg(r.explosive_kg)) : '') +
      (r.penetration_text ? metaRow(t('穿深 / 穿甲体'), r.penetration_text) : '') +
      (r.weapon_blk ? metaRow('BLK', r.weapon_blk) : '') +
    '</div>' +
    '<button class="btn primary" style="width:100%" id="munDetailBtn">' + icon('list',15) + t('查看详情') + '</button>' +
    '<div class="tip-card" style="margin-top:10px">' + icon('info',14) + '<div>' + t('双击整行或点【查看详情】打开完整字段。') + '</div></div>' +
    '</div>';
  const b = $('#munDetailBtn'); if (b) b.addEventListener('click', function(){ openMunitionDetail(idx); });
}
async function openMunitionDetail(idx) {
  const r = state.munitions.rows[idx]; if (!r) return;
  if (!r.weapon_blk) { toast('缺少 weapon BLK，无法加载弹药详情', 'warn'); return; }
  const modal = openModal({ title: t('弹药详情') + ' · ' + r.name, icon: 'rocket', width: 'wide', subtitle: esc(r.kind) + ' · ' + esc(r.country || '') + ' · ' + esc(munitionSummary(r)), body: '<div class="empty" style="padding:50px">' + t('加载中…') + '</div>' });
  try {
    const data = await bq('munitions.detail', { name: r.name, kind: r.kind, weapon_blk: r.weapon_blk }, 180000);
    const row = data.stats && data.stats.row ? data.stats.row : data.row;
    const details = (row && row.details) || [];
    const body = modal.body;
    body.innerHTML = '<div class="detail-filter"><input class="input" id="munDetailFilter" placeholder="' + t('筛选全部字段') + '"></div><div class="table-wrap" style="max-height:64vh"><table class="tbl detail-table"><thead><tr><th style="width:34%">' + t('分组') + '</th><th style="width:36%">' + t('字段') + '</th><th>' + t('数值') + '</th></tr></thead><tbody id="munDetailBody">' + details.map(function(d){ return '<tr><td class="dim">' + esc(d.section || '') + '</td><td>' + esc(d.label || '') + '</td><td class="mono">' + esc(String(d.value == null ? '' : d.value)) + '</td></tr>'; }).join('') + '</tbody></table></div><div class="copy-bar"><button class="btn" id="munCopy">' + icon('copy',14) + t('复制全部') + '</button><span class="hint" id="munDetailCount">' + details.length + ' ' + t('项') + '</span></div>';
    const filter = $('#munDetailFilter');
    if (filter) filter.addEventListener('input', function(){
      const q = filter.value.trim().toLowerCase();
      $$('#munDetailBody tr').forEach(function(tr){ tr.style.display = !q || tr.textContent.toLowerCase().indexOf(q) >= 0 ? '' : 'none'; });
    });
    const copy = $('#munCopy'); if (copy) copy.addEventListener('click', function(){ copyText(details.map(function(d){ return (d.section || '') + '\t' + (d.label || '') + '\t' + (d.value == null ? '' : d.value); }).join('\n')); });
  } catch (e) { modal.body.innerHTML = '<div class="empty" style="padding:40px">' + esc(e.message) + '</div>'; }
}
async function buildMunitionIndex() {
  if (!startupReady()) { toast(t('请先在设置中配置目录'), 'warn'); return; }
  try {
    const log = $('#munJobLog'); mountLogBox(log, []);
    const id = await startJob({ kind: 'munitions', label: '建立弹药索引', args: ['munitions', '--cdk', state.config.cdkDir, '--force'] });
    attachJobConsole(id, log);
    toast(t('任务已开始') + '：' + t('首次建立索引约 2–4 分钟'), 'ok');
    on('job:done', function h(ev){ if (ev.jobId === id && ev.ok) loadMunitions(); });
  } catch (e) { toast(e.message, 'err'); }
}

/* ============================ STATS ============================ */
PAGES.stats = {
  render: function() {
    if (state.pageParams && state.pageParams.asset && state.statsAsset !== state.pageParams.asset) { state.statsAsset = state.pageParams.asset; state.stats = null; }
    if (!state.statsAsset) {
      return '<div class="page">' + pageHead('chart', t('数值资料'), t('装甲、武器、导弹与雷达数据') + ' · ' + t('选择用于查看数值的资产'), '') +
        '<div class="card card-pad" style="padding:64px 24px"><div class="empty" style="gap:14px">' + icon('chart', 48) + '<div style="font-size:16px;color:var(--text)">' + t('未选择资产') + '</div><div class="hint">' + t('选择用于查看数值的资产') + '</div><button class="btn primary" id="statsChoose">' + icon('search', 15) + t('选择资产') + '</button></div></div></div>';
    }
    const r = state.statsAsset;
    return '<div class="page">' + pageHead('chart', t('数值资料'), t('载具 / 装甲 / 弹药 / 导弹 / 炸弹 / 雷达 / APS'),
      '<button class="btn ghost sm" id="statsChoose">' + icon('search', 14) + t('选择资产') + '</button><button class="btn ghost sm" id="statsReload">' + icon('refresh', 14) + t('重新加载') + '</button>') +
      '<div class="card stats-hero"><div class="big-icon">' + icon(kindIcon(r.kind), 28) + '</div><div class="sh-title" style="flex:1;min-width:0"><h2>' + esc(r.name) + '</h2><div class="sh-meta" id="statsMeta"><span class="badge blue">' + esc(r.type_cn || r.type || '') + '</span><span class="badge">' + esc(r.kind || '') + '</span><span>' + countryFlag(r.country) + ' ' + esc(r.country || '') + '</span><span id="statsUnitFile">' + t('加载中…') + '</span></div></div><div class="sh-actions"><button class="btn sm" id="statsCopy">' + icon('copy', 14) + t('复制全部数值') + '</button><button class="btn sm" id="statsJson">' + icon('file', 14) + t('打开数值文件') + '</button><button class="btn sm purple" id="statsCompare">' + icon('compare', 14) + t('对比…') + '</button></div></div>' +
      '<div class="stats-body"><div class="tabs" id="statsTabs" style="flex-wrap:wrap"></div><div id="statsBody"><div class="skeleton" style="height:360px"></div></div></div></div>';
  },
  mount: function() {
    const root = $('#pageRoot');
    const choose = $('#statsChoose'); if (choose) choose.addEventListener('click', chooseStatsAsset);
    const reload = $('#statsReload'); if (reload) reload.addEventListener('click', function(){ if (state.statsAsset) loadStats(state.statsAsset, true); });
    const copy = $('#statsCopy'); if (copy) copy.addEventListener('click', copyStatsAll);
    const json = $('#statsJson'); if (json) json.addEventListener('click', function(){ if (state.statsFile) call('shell.openFile', { path: state.statsFile }).catch(function(e){ toast(e.message, 'err'); }); });
    const cmp = $('#statsCompare'); if (cmp) cmp.addEventListener('click', chooseCompareAsset);
    if (state.pageParams && state.pageParams.asset) {
      state.statsAsset = state.pageParams.asset;
      state.stats = null;
      loadStats(state.statsAsset);
    } else if (state.statsAsset && !state.stats) loadStats(state.statsAsset);
    else if (state.statsAsset && state.stats) renderStatsContent();
  }
};
function openAssetPicker(title, cb) {
  const body = document.createElement('div');
  body.innerHTML = '<div class="toolbar" style="padding:0 0 10px"><div class="search" style="flex:1"><span>' + icon('search',14) + '</span><input class="input" id="pickQ" placeholder="' + t('按名称搜索资产') + '"></div><select class="select" id="pickKind" style="width:120px"><option value="">' + t('全部类别') + '</option><option>坦克</option><option>飞机</option><option>直升机</option><option>舰船</option><option>其他</option></select><button class="btn sm" id="pickGo">' + t('搜索') + '</button></div><div class="table-wrap" style="max-height:50vh;border:1px solid var(--stroke);border-radius:10px"><table class="grid"><thead><tr><th>' + t('名称') + '</th><th>' + t('类型') + '</th><th>' + t('类别') + '</th><th>' + t('国家') + '</th></tr></thead><tbody id="pickBody"><tr><td colspan="4" class="stat-empty">' + t('输入关键字后搜索') + '</td></tr></tbody></table></div>';
  const modal = openModal({ title: title, icon: 'search', width: 'wide', bodyNode: body });
  const doSearch = async function(){
    const q = $('#pickQ').value.trim(); const kind = $('#pickKind').value;
    const tb = $('#pickBody'); tb.innerHTML = '<tr><td colspan="4" class="stat-empty">' + t('加载中…') + '</td></tr>';
    try {
      const data = await bq('catalog.query', { q: q, kind: kind, page: 1, page_size: 80 }, 60000);
      const rows = data.rows || [];
      if (!rows.length) { tb.innerHTML = '<tr><td colspan="4" class="stat-empty">' + t('暂无数据') + '</td></tr>'; return; }
      tb.innerHTML = rows.map(function(r, i){ return '<tr class="clickable" data-i="' + i + '"><td class="name">' + esc(r.name) + '</td><td>' + esc(r.type_cn || r.type) + '</td><td>' + esc(r.kind) + '</td><td>' + countryFlag(r.country) + ' ' + esc(r.country || '') + '</td></tr>'; }).join('');
      $$('tr[data-i]', tb).forEach(function(tr){ tr.addEventListener('click', function(){ modal.close(); cb(rows[Number(tr.dataset.i)]); }); });
    } catch (e) { tb.innerHTML = '<tr><td colspan="4" class="stat-empty">' + esc(e.message) + '</td></tr>'; }
  };
  $('#pickGo').addEventListener('click', doSearch);
  $('#pickQ').addEventListener('keydown', function(e){ if (e.key === 'Enter') doSearch(); });
  setTimeout(function(){ $('#pickQ').focus(); doSearch(); }, 60);
}
function chooseStatsAsset() { openAssetPicker(t('选择用于查看数值的资产'), function(row){ state.statsAsset = row; state.stats = null; state.statsTab = 'vehicle'; navigate('stats'); }); }
async function loadStats(asset, force) {
  const body = $('#statsBody'); if (body) body.innerHTML = '<div class="skeleton" style="height:360px"></div>';
  try {
    const data = await bq('stats.get', { asset: asset.name, kind: asset.kind, pack: asset.pack, country: asset.country }, 300000);
    state.stats = data; state.statsFile = data.out || ''; state.statsLoading = false;
    if (state.statsAsset !== asset) state.statsAsset = asset;
    const uf = $('#statsUnitFile'); if (uf) uf.textContent = data.unit_file || '';
    renderStatsTabs(); renderStatsContent();
  } catch (e) {
    state.statsLoading = false;
    if (body) body.innerHTML = '<div class="card card-pad"><div class="empty" style="padding:36px">' + icon('alert', 34) + '<div>' + esc(e.message) + '</div><button class="btn primary sm" id="statsRetry">' + icon('refresh',14) + t('重新加载') + '</button></div></div>';
    const b = $('#statsRetry'); if (b) b.addEventListener('click', function(){ loadStats(asset, true); });
  }
}
function statsCounts() {
  const s = state.stats || {};
  return { vehicle: (s.vehicle || []).length, weapons: (s.weapons || []).length, missiles: (s.missiles || []).length, sensors: (s.sensors || []).length, aps: (s.aps && s.aps.present) ? 1 : 0, loadouts: (s.loadouts || []).length };
}
function renderStatsTabs() {
  const box = $('#statsTabs'); if (!box) return;
  const c = statsCounts();
  const tabs = [['vehicle','载具与装甲',c.vehicle],['weapons','武器与炮弹',c.weapons],['missiles','导弹与炸弹',c.missiles],['sensors','雷达与 RWR',c.sensors],['aps','主动防御 / APS',c.aps],['loadouts','挂载预设',c.loadouts],['all','全部数据','']];
  box.innerHTML = tabs.map(function(tb){
    return '<button class="tab' + (state.statsTab === tb[0] ? ' active' : '') + '" data-tab="' + tb[0] + '">' + t(tb[1]) + (tb[2] !== '' ? ' <span class="cnt">' + tb[2] + '</span>' : '') + '</button>';
  }).join('');
  $$('.tab', box).forEach(function(b){ b.addEventListener('click', function(){ state.statsTab = b.dataset.tab; renderStatsTabs(); renderStatsContent(); }); });
}
function statsCard(title, ic, inner, extra) {
  return '<div class="card data-card"><div class="card-head"><div class="card-title">' + icon(ic, 16) + esc(title) + '</div>' + (extra || '') + '</div>' + inner + '</div>';
}
function gridTable(cols, rows) {
  return '<div class="table-wrap"><table class="grid"><thead><tr>' + cols.map(function(c){ return '<th' + (c.w ? ' style="width:' + c.w + '"' : '') + '>' + esc(c.label) + '</th>'; }).join('') + '</tr></thead><tbody>' + rows.join('') + '</tbody></table></div>';
}
function renderStatsContent() {
  const box = $('#statsBody'); if (!box) return;
  const s = state.stats;
  if (!s) { box.innerHTML = '<div class="skeleton" style="height:300px"></div>'; return; }
  const tab = state.statsTab;
  if (tab === 'vehicle') box.innerHTML = renderVehicleTab(s);
  else if (tab === 'weapons') box.innerHTML = renderWeaponsTab(s);
  else if (tab === 'missiles') box.innerHTML = renderMissilesTab(s);
  else if (tab === 'sensors') box.innerHTML = renderSensorsTab(s);
  else if (tab === 'aps') box.innerHTML = renderApsTab(s);
  else if (tab === 'loadouts') box.innerHTML = renderLoadoutsTab(s);
  else box.innerHTML = renderAllStatsTab(s);
  bindStatsDetailLinks();
}
function renderVehicleTab(s) {
  const vrows = (s.vehicle || []).map(function(v){ return '<tr><td class="key">' + esc(v.label) + '</td><td class="num" style="text-align:left">' + esc(v.value) + (v.unit ? ' ' + esc(v.unit) : '') + '</td></tr>'; });
  const arows = (s.armour || []).map(function(a, i){
    const val = [a.value, a.value_en].filter(Boolean).join(' · ');
    return '<tr class="clickable" data-armour="' + i + '"><td class="name">' + esc(a.label || a.class_cn || a.class_name) + '</td><td style="text-align:left;white-space:normal;word-break:break-word">' + esc(val) + '</td></tr>';
  });
  return '<div class="data-split">' +
    statsCard(t('载具与装甲'), 'tank', gridTable([{label:t('属性'),w:'42%'},{label:t('数值')}], vrows.length ? vrows : ['<tr><td colspan="2" class="stat-empty">' + t('暂无数据') + '</td></tr>'])) +
    statsCard(t('装甲部位'), 'shield', gridTable([{label:t('装甲部位'),w:'52%'},{label:t('厚度 / 等效 / 质量')}], arows.length ? arows : ['<tr><td colspan="2" class="stat-empty">' + t('暂无数据') + '</td></tr>'])) +
  '</div>';
}
function renderWeaponsTab(s) {
  const wrows = (s.weapons || []).map(function(w){ return '<tr><td class="name">' + esc(w.name) + '</td><td class="num">' + esc(w.capacity == null ? '—' : fmt.int(w.capacity)) + '</td><td class="num">' + esc(w.shot_freq == null ? '—' : fmt.fixed(w.shot_freq, 3)) + '</td><td>' + esc(w.ammo_count == null ? '' : w.ammo_count) + '</td><td>' + esc((w.trigger || '') + (w.trigger_group ? ' / ' + w.trigger_group : '')) + '</td><td>' + (w.preset ? badge(w.preset, 'blue') : '') + '</td></tr>'; });
  const arows = (s.ammo || []).map(function(a, i){ return '<tr class="clickable" data-ammo="' + i + '"><td class="name">' + esc(a.name) + '</td><td>' + esc(a.type_cn || a.type || '') + '</td><td class="num">' + esc(a.speed_ms) + '</td><td class="num">' + esc(a.mass_kg) + '</td><td class="num">' + esc(a.caliber_mm) + '</td><td class="num" style="text-align:left">' + esc(a.penetration_text || '') + '</td><td>' + esc(a.fuse_text || '') + '</td></tr>'; });
  return statsCard(t('武器与炮弹'), 'target', gridTable([{label:t('武器'),w:'30%'},{label:t('携弹量')},{label:t('射速参数')},{label:t('弹种数')},{label:t('触发 / 分组')},{label:'Preset'}], wrows.length ? wrows : ['<tr><td colspan="6" class="stat-empty">' + t('暂无数据') + '</td></tr>'])) +
    '<div style="height:13px"></div>' + statsCard(t('弹药参数'), 'bolt', gridTable([{label:t('名称'),w:'22%'},{label:t('弹种')},{label:t('初速')},{label:t('质量')},{label:t('口径')},{label:t('穿深 / 穿甲体'),w:'20%'},{label:t('引信'),w:'18%'}], arows.length ? arows : ['<tr><td colspan="7" class="stat-empty">' + t('暂无数据') + '</td></tr>']));
}
function renderMissilesTab(s) {
  const mrows = (s.missiles || []).map(function(m, i){ return '<tr class="clickable" data-missile="' + i + '"><td class="name">' + esc(m.name) + '</td><td>' + esc(m.guidance || '') + '</td><td>' + esc(m.gnss_text || '') + '</td><td>' + esc(m.irccm_text || '') + '</td><td class="num">' + esc(m.mass_kg) + '</td><td class="num">' + esc(m.accel_ms2) + '</td><td class="num">' + esc(m.thrust_n) + '</td><td class="num">' + esc(m.burn_s) + '</td><td>' + esc(fmt.m(m.range_max_m)) + '</td><td>' + esc(m.seeker || '') + '</td><td class="num">' + esc(m.warhead_kg) + '</td></tr>'; });
  const brows = (s.bombs || []).map(function(b, i){ return '<tr class="clickable" data-bomb="' + i + '"><td class="name">' + esc(b.name) + '</td><td>' + esc(b.guidance || '') + '</td><td>' + esc(b.gnss_text || '') + '</td><td class="num">' + esc(b.mass_kg) + '</td><td class="num">' + esc(b.explosive_kg) + '</td><td>' + esc(fmt.m(b.blast_radius)) + '</td><td>' + esc(b.armor_near || '') + '</td></tr>'; });
  return statsCard(t('导弹与炸弹'), 'rocket', gridTable([{label:t('名称'),w:'17%'},{label:t('制导')},{label:'GNSS'},{label:t('抗干扰'),w:'12%'},{label:t('质量')},{label:t('加速度')},{label:t('推力')},{label:t('动力段')},{label:t('射程')},{label:t('导引头')},{label:t('战斗部')}], mrows.length ? mrows : ['<tr><td colspan="11" class="stat-empty">' + t('暂无数据') + '</td></tr>'])) +
    '<div style="height:13px"></div>' + statsCard(t('炸弹参数'), 'target', gridTable([{label:t('名称'),w:'26%'},{label:t('制导')},{label:'GNSS'},{label:t('质量')},{label:t('装药')},{label:t('爆炸半径')},{label:t('穿甲 近/中/远')}], brows.length ? brows : ['<tr><td colspan="7" class="stat-empty">' + t('暂无数据') + '</td></tr>']));
}
function renderSensorsTab(s) {
  const sensors = s.sensors || [];
  if (!sensors.length) return statsCard(t('雷达与 RWR'), 'radar', '<div class="stat-empty">' + t('暂无数据') + '</div>');
  return sensors.map(function(se){
    const rows = (se.rows || []).map(function(r){ return '<tr><td class="key" style="width:34%">' + esc(r.label) + '</td><td>' + esc(r.value) + '</td></tr>'; });
    return statsCard(se.role === '告警汇总' ? '总览 / Summary' : (se.name || se.role || 'Sensor'), se.role === '告警汇总' ? 'shield' : 'radar', gridTable([{label:t('项目'),w:'34%'},{label:t('数值')}], rows));
  }).join('<div style="height:13px"></div>');
}
function renderApsTab(s) {
  const a = s.aps || {};
  if (!a.present) return statsCard(t('主动防御 / APS'), 'shield', '<div class="stat-empty">' + t('暂无数据') + '</div>');
  const rows = (a.rows || []).map(function(r){ return '<tr><td class="key">' + esc(r.system || '') + '</td><td>' + esc(r.label) + '</td><td>' + esc(r.value) + '</td></tr>'; });
  return statsCard(t('主动防御 / APS'), 'shield', gridTable([{label:t('系统'),w:'20%'},{label:t('项目')},{label:t('数值')}], rows));
}
function renderLoadoutsTab(s) {
  const rows = (s.loadouts || []).map(function(l){ return '<tr><td class="name">' + esc(l.name) + '</td><td>' + (l.items || []).map(function(it){ return '<span class="chip" style="margin:2px">' + esc((it.weapon || '') + (it.preset ? ' [' + it.preset + ']' : '')) + '</span>'; }).join('') + '</td></tr>'; });
  return statsCard(t('挂载预设'), 'layers', gridTable([{label:t('名称'),w:'24%'},{label:t('武器')}], rows.length ? rows : ['<tr><td colspan="2" class="stat-empty">' + t('暂无数据') + '</td></tr>']));
}
function renderAllStatsTab(s) {
  const details = s.details || [];
  return statsCard(t('全部数据'), 'list', '<div class="detail-filter" style="padding:12px 14px 0"><input class="input" id="allStatsFilter" placeholder="' + t('筛选全部字段') + '"></div><div class="table-wrap" style="max-height:calc(100vh - 420px)"><table class="grid"><thead><tr><th style="width:30%">' + t('分组') + '</th><th style="width:36%">' + t('字段') + '</th><th>' + t('数值') + '</th></tr></thead><tbody id="allStatsBody">' + details.map(function(d){ return '<tr><td class="key">' + esc(d.section || '') + '</td><td>' + esc(d.label || '') + '</td><td>' + esc(String(d.value == null ? '' : d.value)) + '</td></tr>'; }).join('') + '</tbody></table></div>');
}
function bindStatsDetailLinks() {
  const s = state.stats; if (!s) return;
  $$('[data-armour]').forEach(function(el){ el.addEventListener('click', function(){ const a = (s.armour || [])[Number(el.dataset.armour)]; if (a) openDetailModal(t('装甲详情') + ' · ' + (a.label || a.class_cn || ''), (a.class_cn || '') + ' · ' + (a.value || ''), a.details || []); }); });
  $$('[data-ammo]').forEach(function(el){ el.addEventListener('click', function(){ const a = (s.ammo || [])[Number(el.dataset.ammo)]; if (a) openDetailModal(t('弹药详情') + ' · ' + a.name, (a.type_cn || '') + ' · ' + (a.penetration_text || ''), a.details || []); }); });
  $$('[data-missile]').forEach(function(el){ el.addEventListener('click', function(){ const m = (s.missiles || [])[Number(el.dataset.missile)]; if (m) openDetailModal(t('导弹详情') + ' · ' + m.name, (m.guidance || '') + ' · ' + (m.range_max_m ? fmt.m(m.range_max_m) : ''), m.details || []); }); });
  $$('[data-bomb]').forEach(function(el){ el.addEventListener('click', function(){ const b = (s.bombs || [])[Number(el.dataset.bomb)]; if (b) openDetailModal(t('炸弹详情') + ' · ' + b.name, (b.guidance || '') + ' · ' + (b.explosive_kg ? fmt.kg(b.explosive_kg) : ''), b.details || []); }); });
  const f = $('#allStatsFilter');
  if (f) f.addEventListener('input', function(){ const q = f.value.trim().toLowerCase(); $$('#allStatsBody tr').forEach(function(tr){ tr.style.display = !q || tr.textContent.toLowerCase().indexOf(q) >= 0 ? '' : 'none'; }); });
}
function openDetailModal(title, subtitle, details) {
  const body = '<div class="detail-filter"><input class="input" id="detailFilter" placeholder="' + t('筛选全部字段') + '"></div><div class="detail-table-wrap"><table class="grid"><thead><tr><th style="width:32%">' + t('分组') + '</th><th style="width:38%">' + t('字段') + '</th><th>' + t('数值') + '</th></tr></thead><tbody>' + (details || []).map(function(d){ return '<tr><td class="key">' + esc(d.section || '') + '</td><td>' + esc(d.label || '') + '</td><td class="mono">' + esc(String(d.value == null ? '' : d.value)) + '</td></tr>'; }).join('') + '</tbody></table></div><div class="copy-bar"><button class="btn" id="detailCopy">' + icon('copy',14) + t('复制全部') + '</button><span class="hint">' + (details || []).length + ' ' + t('项') + '</span></div>';
  const modal = openModal({ title: title, icon: 'list', subtitle: esc(subtitle || ''), width: 'wide', body: body, actions: [{ label: t('关闭') }] });
  const filter = $('#detailFilter', modal.el); if (filter) filter.addEventListener('input', function(){ const q = filter.value.trim().toLowerCase(); $$('tbody tr', modal.el).forEach(function(tr){ tr.style.display = !q || tr.textContent.toLowerCase().indexOf(q) >= 0 ? '' : 'none'; }); });
  const cp = $('#detailCopy', modal.el); if (cp) cp.addEventListener('click', function(){ copyText((details || []).map(function(d){ return (d.section || '') + '\t' + (d.label || '') + '\t' + (d.value == null ? '' : d.value); }).join('\n')); });
}
function copyStatsAll() {
  const s = state.stats; if (!s) return;
  const lines = [];
  (s.vehicle || []).forEach(function(v){ lines.push([t('载具'), v.label, v.value, v.unit || ''].join('\t')); });
  (s.weapons || []).forEach(function(w){ lines.push([t('武器'), w.name, w.capacity, w.shot_freq, w.trigger || ''].join('\t')); });
  (s.ammo || []).forEach(function(a){ lines.push([t('弹药'), a.name, a.type_cn || '', a.speed_ms, a.mass_kg, a.penetration_text || ''].join('\t')); });
  (s.missiles || []).forEach(function(m){ lines.push([t('导弹'), m.name, m.guidance || '', m.range_max_m, m.warhead_kg].join('\t')); });
  (s.bombs || []).forEach(function(b){ lines.push([t('炸弹'), b.name, b.guidance || '', b.mass_kg, b.explosive_kg].join('\t')); });
  copyText(lines.join('\n'));
}

/* ---------------------------- compare ---------------------------- */
function chooseCompareAsset() {
  openAssetPicker('选择对比资产', async function(row){
    if (!state.stats) return;
    try {
      const right = await bq('stats.get', { asset: row.name, kind: row.kind, pack: row.pack, country: row.country }, 300000);
      openCompareModal(state.stats, right, state.statsAsset, row);
    } catch (e) { toast(e.message, 'err'); }
  });
}
function openCompareModal(left, right, la, ra) {
  const tabs = [['vehicle','载具参数'],['ammo','弹药对比'],['missile','导弹对比'],['bomb','炸弹对比'],['weapon','武器对比']];
  const body = '<div class="cmp-legend"><span><i class="cmp-dot" style="background:#86efac"></i>绿色 = 右侧数值更高</span><span><i class="cmp-dot" style="background:#ff9bab"></i>红色 = 右侧数值更低</span><span><i class="cmp-dot" style="background:#93c5fd"></i>蓝色 = 类型/文本不同或只在一侧存在</span></div><div class="tabs" id="cmpTabs" style="margin-top:10px">' + tabs.map(function(tb, i){ return '<button class="tab' + (i === 0 ? ' active' : '') + '" data-tab="' + tb[0] + '">' + t(tb[1]) + '</button>'; }).join('') + '</div><div id="cmpBody" style="margin-top:12px"></div>';
  const modal = openModal({ title: t('数值对比') + ' · ' + (la ? la.name : '') + ' ↔ ' + (ra ? ra.name : ''), icon: 'compare', width: 'wide', body: body, actions: [{ label: t('关闭') }] });
  const renderTab = function(tab){
    const box = $('#cmpBody', modal.el); if (!box) return;
    box.innerHTML = compareTable(tab, left, right);
  };
  $$('.tab', modal.el).forEach(function(b){ b.addEventListener('click', function(){ $$('.tab', modal.el).forEach(function(x){ x.classList.remove('active'); }); b.classList.add('active'); renderTab(b.dataset.tab); }); });
  renderTab('vehicle');
}
function cmpDiff(a, b, kind) {
  if (a == null && b == null) return ['—', ''];
  if (a == null) return ['只在一侧存在', 'cmp-diff'];
  if (b == null) return ['只在一侧存在', 'cmp-diff'];
  const na = parseFloat(String(a).replace(/[^0-9.+-]/g, ''));
  const nb = parseFloat(String(b).replace(/[^0-9.+-]/g, ''));
  const plainA = String(a), plainB = String(b);
  if (!isNaN(na) && !isNaN(nb) && plainA.replace(/[0-9.,+\- ]/g, '') === plainB.replace(/[0-9.,+\- ]/g, '')) {
    const d = nb - na;
    if (Math.abs(d) < 1e-9) return ['相同', ''];
    const txt = (d > 0 ? '+' : '') + fmt.num(d, Math.abs(d) >= 100 ? 0 : Math.abs(d) >= 1 ? 2 : 3);
    return [txt, d > 0 ? 'cmp-up' : 'cmp-down'];
  }
  if (kind === 'text') { if (plainA === plainB) return ['相同', '']; return ['类型/文本不同', 'cmp-diff']; }
  return ['相同', ''];
}
function compareTable(tab, L, R) {
  let cols = [], rows = [];
  const pick = function(arr, key, valFn){ const m = new Map(); (arr || []).forEach(function(x){ m.set(String(x[key] == null ? '' : x[key]), x); }); return m; };
  if (tab === 'vehicle') {
    cols = [t('属性'), t('左侧'), t('右侧'), t('差异')];
    const lm = pick(L.vehicle, 'label', function(v){ return v.value; }); const rm = pick(R.vehicle, 'label', function(v){ return v.value; });
    const keys = Array.from(new Set(Array.from(lm.keys()).concat(Array.from(rm.keys()))));
    rows = keys.map(function(k){ const a = lm.get(k), b = rm.get(k); const av = a ? a.value : null, bv = b ? b.value : null; const d = cmpDiff(av, bv, 'text'); return '<tr><td class="key">' + esc(k) + '</td><td>' + esc(av == null ? '—' : av) + '</td><td>' + esc(bv == null ? '—' : bv) + '</td><td class="' + d[1] + '">' + esc(d[0]) + '</td></tr>'; });
  } else if (tab === 'ammo') {
    cols = [t('名称'), t('左侧'), t('右侧'), t('差异')];
    const lm = pick(L.ammo, 'name'), rm = pick(R.ammo, 'name');
    const keys = Array.from(new Set(Array.from(lm.keys()).concat(Array.from(rm.keys()))));
    rows = keys.map(function(k){ const a = lm.get(k), b = rm.get(k);
      const af = function(x){ return x ? [(x.penetration_text || ''), (x.speed_ms ? x.speed_ms + ' m/s' : '')].filter(Boolean).join(' · ') : '—'; };
      const d = cmpDiff(a ? a.speed_ms : null, b ? b.speed_ms : null, 'num');
      return '<tr><td class="name">' + esc(k) + '</td><td>' + esc(af(a)) + '</td><td>' + esc(af(b)) + '</td><td class="' + d[1] + '">' + esc(d[0] === '相同' ? '相同' : d[0] + ' (初速)') + '</td></tr>'; });
  } else if (tab === 'missile') {
    cols = [t('名称'), t('左侧'), t('右侧'), t('射程差异')];
    const lm = pick(L.missiles, 'name'), rm = pick(R.missiles, 'name');
    const keys = Array.from(new Set(Array.from(lm.keys()).concat(Array.from(rm.keys()))));
    rows = keys.map(function(k){ const a = lm.get(k), b = rm.get(k);
      const af = function(x){ return x ? [x.guidance, fmt.m(x.range_max_m), x.warhead_kg ? fmt.kg(x.warhead_kg) : ''].filter(Boolean).join(' · ') : '—'; };
      const d = cmpDiff(a ? a.range_max_m : null, b ? b.range_max_m : null);
      return '<tr><td class="name">' + esc(k) + '</td><td>' + esc(af(a)) + '</td><td>' + esc(af(b)) + '</td><td class="' + d[1] + '">' + esc(d[0]) + '</td></tr>'; });
  } else if (tab === 'bomb') {
    cols = [t('名称'), t('左侧'), t('右侧'), t('装药差异')];
    const lm = pick(L.bombs, 'name'), rm = pick(R.bombs, 'name');
    const keys = Array.from(new Set(Array.from(lm.keys()).concat(Array.from(rm.keys()))));
    rows = keys.map(function(k){ const a = lm.get(k), b = rm.get(k);
      const af = function(x){ return x ? [x.guidance, fmt.kg(x.mass_kg), x.explosive_kg ? fmt.kg(x.explosive_kg) : ''].filter(Boolean).join(' · ') : '—'; };
      const d = cmpDiff(a ? a.explosive_kg : null, b ? b.explosive_kg : null);
      return '<tr><td class="name">' + esc(k) + '</td><td>' + esc(af(a)) + '</td><td>' + esc(af(b)) + '</td><td class="' + d[1] + '">' + esc(d[0]) + '</td></tr>'; });
  } else {
    cols = [t('武器'), t('左侧'), t('右侧'), t('携弹量差异')];
    const lm = pick(L.weapons, 'name'), rm = pick(R.weapons, 'name');
    const keys = Array.from(new Set(Array.from(lm.keys()).concat(Array.from(rm.keys()))));
    rows = keys.map(function(k){ const a = lm.get(k), b = rm.get(k);
      const af = function(x){ return x ? [x.capacity, x.shot_freq].filter(function(v){ return v != null && v !== ''; }).join(' / ') : '—'; };
      const d = cmpDiff(a ? a.capacity : null, b ? b.capacity : null);
      return '<tr><td class="name">' + esc(k) + '</td><td>' + esc(af(a)) + '</td><td>' + esc(af(b)) + '</td><td class="' + d[1] + '">' + esc(d[0]) + '</td></tr>'; });
  }
  if (!rows.length) rows = ['<tr><td colspan="4" class="stat-empty">' + t('暂无数据') + '</td></tr>'];
  return '<div class="table-wrap" style="max-height:60vh;border:1px solid var(--stroke);border-radius:10px"><table class="grid"><thead><tr>' + cols.map(function(c){ return '<th>' + esc(c) + '</th>'; }).join('') + '</tr></thead><tbody>' + rows.join('') + '</tbody></table></div>';
}

/* ============================ SETTINGS ============================ */
function cfgVal(key) { return state.config && state.config[key] ? String(state.config[key]) : ''; }
function pathRow(key, label, en, isFile, filter, placeholder) {
  const v = cfgVal(key);
  return '<div class="setting-row"><label>' + esc(label) + '<span class="en">' + esc(en || '') + '</span></label>' +
    '<input class="input" id="cfg_' + key + '" value="' + escAttr(v) + '" placeholder="' + escAttr(placeholder || '') + '">' +
    '<button class="btn icon" data-browse="' + key + '" data-kind="' + (isFile ? 'file' : 'dir') + '" data-filter="' + escAttr(filter || '') + '" title="' + t('浏览…') + '">' + icon('folder', 15) + '</button></div>';
}
function settingsRows(includeLang) {
  const rows = [];
  if (includeLang !== false) rows.push('<div class="setting-row"><label>' + t('语言 / Language') + '<span class="en">UI language</span></label><select class="select" id="cfg_language"><option value="zh"' + (state.lang !== 'en' ? ' selected' : '') + '>中文 (Chinese)</option><option value="en"' + (state.lang === 'en' ? ' selected' : '') + '>English</option></select><span></span></div>');
  rows.push(pathRow('gameDir', t('游戏目录'), 'Game folder', false, '', 'D:\\SteamLibrary\\steamapps\\common\\War Thunder'));
  rows.push(pathRow('cdkDir', t('CDK 目录'), 'WarThunderCDK folder', false, '', '…\\War Thunder\\WarThunderCDK'));
  rows.push(pathRow('blenderExe', t('Blender 程序'), 'blender.exe', true, 'Blender|blender.exe|所有文件|*.*', 'D:\\blander\\blender.exe'));
  rows.push(pathRow('ueEditor', t('UE 编辑器'), 'UnrealEditor-Cmd.exe', true, 'UnrealEditor-Cmd|UnrealEditor-Cmd.exe|所有文件|*.*', '…\\Engine\\Binaries\\Win64\\UnrealEditor-Cmd.exe'));
  rows.push(pathRow('idaExe', t('IDA 程序'), 'ida64.exe', true, 'IDA|ida64.exe;ida.exe|所有文件|*.*', '…\\IDA_Pro\\ida64.exe'));
  rows.push(pathRow('x64dbgExe', t('x64dbg 程序'), 'x64dbg.exe', true, 'x64dbg|x64dbg.exe|所有文件|*.*', '…\\x64dbg\\release\\x64\\x64dbg.exe'));
  rows.push(pathRow('pythonExe', t('Python 运行时'), 'python.exe (后端)', true, 'Python|python.exe|所有文件|*.*', '…\\tools\\python\\python.exe'));
  rows.push(pathRow('lastOutputDir', t('默认输出目录'), 'Default output folder', false, '', 'D:\\WarThunderExport'));
  rows.push(pathRow('ueProject', t('UE5 工程'), '*.uproject (optional)', true, 'UE project|*.uproject|所有文件|*.*', ''));
  rows.push('<div class="setting-row"><label>' + t('中文注入') + '<span class="en">Inject Chinese DLL</span></label><div class="switch-row" style="padding:0"><label class="switch"><input type="checkbox" id="cfg_injectChinese"' + (state.config.injectChinese !== false ? ' checked' : '') + '><span class="track"></span></label><span class="hint">' + t('启动 CDK 时注入 cdktrans.dll（不改原程序）') + '</span></div><span></span></div>');
  return rows.join('');
}
PAGES.settings = {
  render: function() {
    const cache = state.cache || {};
    const cat = cache.catalog || {}, mun = cache.munitions || {};
    return '<div class="page">' + pageHead('settings', t('设置'), t('路径、语言、中文注入与组件检查'),
      '<button class="btn ghost sm" id="setAuto">' + icon('sparkles', 14) + t('自动检测') + '</button><button class="btn primary sm" id="setSaveTop">' + icon('check', 15) + t('保存设置') + '</button>') +
      '<div class="settings-layout"><div><div class="card card-pad"><div class="card-head" style="padding:0 0 12px"><div class="card-title">' + icon('sliders', 16) + t('路径与偏好') + '</div><span class="hint">' + t('游戏目录只读，不会被修改') + '</span></div>' + settingsRows() +
      '<div class="settings-foot"><button class="btn primary" id="setSave">' + icon('check', 15) + t('保存设置') + '</button><button class="btn" id="setCheck">' + icon('shield', 15) + t('检测 CDK') + '</button><button class="btn ghost" id="setDefaultOutput">' + icon('folder', 14) + t('打开输出目录') + '</button><span class="hint" id="setPathHint">' + esc(state.config.configPath || '') + '</span></div></div>' +
      '<div class="card card-pad" style="margin-top:14px"><div class="card-head" style="padding:0 0 10px"><div class="card-title">' + icon('info', 16) + t('环境信息') + '</div><button class="btn ghost sm" id="setRefreshCache">' + icon('refresh', 13) + t('刷新') + '</button></div>' +
      '<div class="kv"><span class="k">' + t('工具根目录') + '</span><span class="v">' + esc(state.toolRoot || '') + '</span></div>' +
      '<div class="kv"><span class="k">' + t('资产目录') + '</span><span class="v">' + esc(state.assetDir || '') + '</span></div>' +
      '<div class="kv"><span class="k">' + t('资产索引') + '</span><span class="v">' + (cat.exists ? esc(fmt.bytes(cat.size) + ' · ' + fmt.date(cat.mtime)) : t('未建立')) + '</span></div>' +
      '<div class="kv"><span class="k">' + t('弹药索引') + '</span><span class="v">' + (mun.exists ? esc(fmt.bytes(mun.size) + ' · ' + fmt.date(mun.mtime)) : t('未建立')) + '</span></div>' +
      '<div class="kv"><span class="k">' + t('配置版本') + '</span><span class="v">' + esc(state.version || '') + '</span></div></div></div>' +
      '<div class="card card-pad"><div class="card-head" style="padding:0 0 10px"><div class="card-title">' + icon('shield', 16) + t('环境检查') + '</div><button class="btn ghost sm" id="setCheck2">' + icon('shield', 13) + t('检测 CDK') + '</button></div><div id="settingsIssues" class="issue-list"></div>' +
      '<div class="tip-card" style="margin-top:14px">' + icon('info', 15) + '<div>' + t('游戏目录是 War Thunder 本体（只读）；CDK 目录是 WarThunderCDK，需要包含 assetViewer2-dev.exe 与 application.blk。中文注入需要 tools/inject 下的 cdktrans.dll、injector.exe 与 dict.tsv。') + '</div></div></div></div></div>';
  },
  mount: function() {
    renderSettingsIssues();
    const save = async function() {
      try {
        const patch = {
          gameDir: $('#cfg_gameDir').value.trim(), cdkDir: $('#cfg_cdkDir').value.trim(),
          blenderExe: $('#cfg_blenderExe').value.trim(), ueEditor: $('#cfg_ueEditor').value.trim(),
          idaExe: $('#cfg_idaExe').value.trim(), x64dbgExe: $('#cfg_x64dbgExe').value.trim(),
          pythonExe: $('#cfg_pythonExe').value.trim(), lastOutputDir: $('#cfg_lastOutputDir').value.trim(),
          ueProject: $('#cfg_ueProject').value.trim(), language: $('#cfg_language').value,
          injectChinese: $('#cfg_injectChinese').checked
        };
        const data = await call('config.save', patch);
        state.config = data.config || Object.assign({}, state.config, patch);
        state.issues = data.issues || [];
        renderSettingsIssues();
        const lang = cfgVal('language') || patch.language;
        if (lang !== state.lang) { if (window.setLanguage) window.setLanguage(lang); else state.lang = lang; }
        toast(t('设置已保存'), 'ok');
      } catch (e) { toast(e.message, 'err'); }
    };
    ['#setSave', '#setSaveTop'].forEach(function(sel){ const b = $(sel); if (b) b.addEventListener('click', save); });
    const auto = $('#setAuto'); if (auto) auto.addEventListener('click', async function(){
      try { const data = await call('config.autofill', {}); state.config = data.config || state.config; state.issues = data.issues || []; toast(t('自动检测完成'), 'ok'); renderCurrentPage(); }
      catch (e) { toast(e.message, 'err'); }
    });
    const check = async function(){
      try { const data = await call('cdk.check', { cdkDir: $('#cfg_cdkDir').value.trim(), gameDir: $('#cfg_gameDir').value.trim() }); state.issues = data.issues || []; renderSettingsIssues(); toast(state.issues.length ? t('发现') + ' ' + state.issues.length + ' ' + t('个问题') : t('环境检查通过'), state.issues.length ? 'warn' : 'ok'); }
      catch (e) { toast(e.message, 'err'); }
    };
    ['#setCheck', '#setCheck2'].forEach(function(sel){ const b = $(sel); if (b) b.addEventListener('click', check); });
    const od = $('#setDefaultOutput'); if (od) od.addEventListener('click', function(){ openFolder(cfgVal('lastOutputDir') || defaultOutputDir()); });
    const rc = $('#setRefreshCache'); if (rc) rc.addEventListener('click', async function(){
      try { const data = await call('app.init', {}); state.cache = data.cache || {}; renderCurrentPage(); toast(t('已刷新'), 'ok'); } catch (e) { toast(e.message, 'err'); }
    });
    $$('[data-browse]').forEach(function(b){ b.addEventListener('click', async function(){
      const key = b.dataset.browse, isFile = b.dataset.kind === 'file';
      try {
        const r = isFile ? await call('dialog.pickFile', { path: cfgVal(key), filter: b.dataset.filter || '所有文件|*.*' }) : await call('dialog.pickFolder', { path: cfgVal(key) });
        if (r && r.path) { const input = $('#cfg_' + key); if (input) input.value = r.path; }
      } catch (e) { toast(e.message, 'err'); }
    }); });
  }
};
function renderSettingsIssues() {
  const box = $('#settingsIssues'); if (!box) return;
  const issues = state.issues || [];
  if (!issues.length) { box.innerHTML = '<div class="issue"><span class="ok-dot">' + icon('check', 14) + '</span><div>' + t('环境检查通过：CDK 目录与组件齐全。') + '</div></div>'; return; }
  box.innerHTML = issues.map(function(x){ return '<div class="issue"><span class="bad-dot">' + icon('alert', 14) + '</span><div>' + esc(x) + '</div></div>'; }).join('');
}


/* ============================ TECH TREE ============================ */
const TECH_COUNTRIES = ['美国','德国','苏联','英国','日本','中国','意大利','法国','瑞典','以色列'];
const TECH_MODES = ['陆军','直升机','航空','海军','海防艇'];
const TECH_MODE_KIND = {'陆军':'坦克','直升机':'直升机','航空':'飞机','海军':'舰船','海防艇':'舰船'};
function techState() {
  if (!state.tech) state.tech = { country: '德国', mode: '陆军', data: null, loading: false, rank: 0, q: '', selected: null };
  return state.tech;
}
function techRoman(n) { return ['','I','II','III','IV','V','VI','VII','VIII','IX','X'][n] || ''; }
function techModesFor(country) {
  const d = (techState().data || {}).countries || [];
  const hit = d.find(function(x){ return x.name === country; });
  return hit && hit.modes && hit.modes.length ? hit.modes : TECH_MODES;
}
function syncTechModes() {
  const modes = techModesFor(techState().country);
  $$('#techModes .tab').forEach(function(b){
    const on = modes.indexOf(b.dataset.mode) >= 0;
    b.disabled = !on;
    b.style.opacity = on ? '' : '.35';
    b.style.pointerEvents = on ? '' : 'none';
  });
}
function techNodeGrid(nodes, depth) {
  return '<div class="tree-nodes' + (depth ? ' depth-2' : '') + '">' + nodes.map(techNodeCard).join('') + '</div>';
}
function techNodeCard(n) {
  const has = !!n.preview;
  const art = has ? '<img loading="lazy" src="' + escAttr(n.preview) + '" alt="">' : icon(n.group ? 'layers' : 'box', 27);
  return '<button type="button" class="tree-node' + (n.group ? ' group' : '') + (n.premium ? ' premium' : '') + '" data-unit="' + escAttr(n.id) + '">' +
    '<span class="tn-art">' + art + (n.rank ? '<i class="tn-rank">' + esc(n.rank_label || techRoman(n.rank)) + '</i>' : '') + (n.group ? '<i class="tn-count">' + (n.child_count || 0) + '</i>' : '') + '</span>' +
    '<span class="tn-txt"><b>' + esc(n.name) + '</b><small>' + esc(n.name_en || n.id) + '</small></span></button>';
}
function techFilterNodes(nodes, rank, q) {
  const qn = String(q || '').toLowerCase();
  return (nodes || []).map(function(n){
    if (n.group) {
      const kids = techFilterNodes(n.children || [], rank, q);
      if (!kids.length) return null;
      return Object.assign({}, n, { children: kids, child_count: kids.length, preview: kids[0].preview || n.preview });
    }
    if (rank && Number(n.rank) !== Number(rank)) return null;
    if (qn && ((n.name || '') + ' ' + (n.name_en || '') + ' ' + n.id).toLowerCase().indexOf(qn) < 0) return null;
    return n;
  }).filter(Boolean);
}
function renderTechBody() {
  const box = $('#techBody'); if (!box) return;
  const s = techState();
  if (s.loading) { box.innerHTML = '<div class="tree-loading"><span class="spin"></span><b>' + t('正在读取科技树与载具预览图') + '</b><div class="hint">' + t('首次打开会从 ui/tex.vromfs.bin 提取缩略图，可能需要几秒') + '</div></div>'; return; }
  if (!s.data) { box.innerHTML = '<div class="empty">' + icon('alert', 34) + '<div>' + t('科技树加载失败') + '</div><button class="btn primary sm" id="techRetry">' + icon('refresh', 14) + t('重试') + '</button></div>'; const b = $('#techRetry'); if (b) b.addEventListener('click', loadTech); return; }
  const cols = (s.data.columns || []).map(function(col){
    const nodes = techFilterNodes(col.nodes || [], s.rank, s.q);
    if (!nodes.length) return '';
    return '<div class="tree-col" data-col="' + col.index + '"><div class="tree-col-head"><span>' + t('研发线') + ' ' + (col.index + 1) + '</span><small>' + nodes.length + '</small></div>' + techNodeGrid(nodes) + '</div>';
  }).filter(Boolean);
  const shown = techFilterNodes([].concat.apply([], (s.data.columns || []).map(function(c){ return c.nodes || []; })), s.rank, s.q).length;
  box.innerHTML = (shown ? '<div class="tree-board">' + cols.join('') + '</div>' : '<div class="empty">' + icon('search', 36) + '<div>' + t('没有符合筛选条件的载具') + '</div></div>') +
    '<div class="tree-foot"><span>' + countryFlag(s.country) + ' ' + esc(s.country) + ' · ' + esc(s.mode) + ' · ' + t('共') + ' ' + fmt.int(s.data.total) + ' ' + t('项') + '</span><span class="hint">' + t('缩略图来自游戏内 ui/tex.vromfs.bin；游戏数据不含 BR，徽标显示等级') + '</span></div>';
  $$('.tree-node', box).forEach(function(el){ el.addEventListener('click', function(){ techOpenUnit(el.dataset.unit); }); });
}
async function loadTech() {
  const s = techState();
  s.loading = true; s.data = null;
  renderTechBody();
  try {
    const d = await bq('tree.get', { country: s.country, mode: s.mode }, 300000);
    s.data = d; s.loading = false;
    syncTechModes();
    renderTechBody();
  } catch (e) {
    s.loading = false;
    toast(t('科技树加载失败') + '：' + e.message, 'err');
    renderTechBody();
    const box = $('#techBody'); if (box) box.innerHTML = '<div class="empty">' + icon('alert', 34) + '<div>' + esc(e.message) + '</div><button class="btn primary sm" id="techRetry">' + icon('refresh', 14) + t('重试') + '</button></div>';
    const b = $('#techRetry'); if (b) b.addEventListener('click', loadTech);
  }
}
function techFindNode(id, nodes) {
  nodes = nodes || [].concat.apply([], ((techState().data || {}).columns || []).map(function(c){ return c.nodes || []; }));
  for (const n of nodes) {
    if (n.id === id) return n;
    if (n.group) { const hit = techFindNode(id, n.children || []); if (hit) return hit; }
  }
  return null;
}
function techOpenUnit(id) {
  const n = techFindNode(id); if (!n) return;
  const s = techState();
  const kids = n.group ? (n.children || []) : [];
  let body = '<div class="tech-detail">' +
    '<div class="td-preview">' + (n.preview ? '<img src="' + escAttr(n.preview) + '" alt="">' : icon('box', 60)) + '</div>' +
    '<div class="td-meta"><h3>' + esc(n.name) + '</h3><div class="td-en">' + esc(n.name_en || '') + '</div>' +
    '<div class="td-badges">' + (n.rank ? '<span class="badge blue">' + t('等级') + ' ' + esc(n.rank_label || techRoman(n.rank)) + '</span>' : '') + '<span class="badge">' + esc(s.country) + '</span><span class="badge">' + esc(s.mode) + '</span>' + (n.premium ? '<span class="badge amber">' + t('特殊载具') + '</span>' : '') + '</div>' +
    '<div class="td-id mono">' + esc(n.id) + '</div>' +
    '<div class="row mt12" style="flex-wrap:wrap"><button class="btn primary sm" id="techStats">' + icon('chart', 14) + t('查看数值资料') + '</button><button class="btn sm" id="techSkin">' + icon('palette', 14) + t('导出涂装模板') + '</button></div></div></div>';
  if (kids.length) body += '<div class="hr"></div><div class="section-title" style="margin-top:4px"><h3>' + icon('layers', 16) + t('文件夹内载具') + '</h3></div>' + '<div class="tree-children">' + kids.map(techNodeCard).join('') + '</div>';
  const modal = openModal({ title: n.group ? t('载具文件夹') : t('载具预览'), icon: n.group ? 'layers' : 'box', subtitle: n.id, width: 'wide', body: body, actions: [{ label: t('关闭') }] });
  $$('.tree-node', modal.el).forEach(function(el){ el.addEventListener('click', function(){ modal.close(); techOpenUnit(el.dataset.unit); }); });
  const st = $('#techStats', modal.el); if (st) st.addEventListener('click', function(){
    state.statsAsset = { name: n.id, kind: TECH_MODE_KIND[s.mode] || '', country: s.country, pack: '' };
    state.stats = null; state.statsTab = 'vehicle'; modal.close(); navigate('stats');
  });
  const sk = $('#techSkin', modal.el); if (sk) sk.addEventListener('click', function(){ modal.close(); exportSkinTemplate(n.id); });
}
async function exportSkinTemplate(unit) {
  if (!unit) { toast(t('请先选择载具'), 'warn'); return; }
  let outDir = '';
  try { outDir = await pickFolder(defaultOutputDir('涂装模板')); } catch (e) {}
  if (!outDir) return;
  const btn = $('#skinTemplateBtn'); if (btn) btn.disabled = true;
  toast(t('正在导出默认贴图与涂装模板，请稍候…'), 'ok');
  try {
    const d = await bq('skins.template', { unit: unit, out_dir: joinPath(outDir, unit) }, 600000);
    pushLog('涂装模板：' + d.blk + '（' + d.textures + ' 张贴图）');
    toast(t('涂装模板已导出') + '：' + d.out_dir, 'ok');
    await call('shell.openFolder', { path: d.out_dir });
  } catch (e) { toast(t('导出涂装模板失败') + '：' + e.message, 'err'); }
  finally { if (btn) btn.disabled = false; }
}
PAGES.tech = {
  render: function() {
    const s = techState();
    return '<div class="page">' + pageHead('list', t('科技树'), t('按国家与机种还原官方研发树，载具图标来自游戏内预览图'),
      '<button class="btn ghost sm" id="techTheme">' + icon('palette', 14) + t('切换主题') + '</button><button class="btn sm" id="techRefresh">' + icon('refresh', 14) + t('刷新') + '</button>') +
      '<div class="card tree-shell"><div class="toolbar tech-toolbar">' +
      '<div class="field"><span>' + t('国家') + '</span><select class="select" id="techCountry">' + TECH_COUNTRIES.map(function(c){ return '<option' + (s.country === c ? ' selected' : '') + '>' + c + '</option>'; }).join('') + '</select></div>' +
      '<div class="tabs" id="techModes">' + TECH_MODES.map(function(m){ return '<button class="tab' + (s.mode === m ? ' active' : '') + '" data-mode="' + m + '">' + t(m) + '</button>'; }).join('') + '</div>' +
      '<div class="field"><span>' + t('等级') + '</span><select class="select" id="techRank"><option value="0">' + t('全部等级') + '</option>' + [1,2,3,4,5,6,7,8].map(function(r){ return '<option value="' + r + '"' + (Number(s.rank) === r ? ' selected' : '') + '>' + techRoman(r) + '</option>'; }).join('') + '</select></div>' +
      '<div class="spacer"></div><div class="search" style="max-width:260px"><span>' + icon('search', 14) + '</span><input class="input" id="techQ" placeholder="' + t('搜索载具名称 / ID') + '" value="' + escAttr(s.q) + '"></div></div>' +
      '<div id="techBody"><div class="tree-loading"><span class="spin"></span><b>' + t('正在读取科技树') + '</b></div></div></div></div>';
  },
  mount: function() {
    const s = techState();
    $('#techCountry').addEventListener('change', function(){
      s.country = this.value;
      const modes = techModesFor(s.country);
      if (modes.indexOf(s.mode) < 0) s.mode = modes[0] || '陆军';
      syncTechModes();
      loadTech();
    });
    $$('#techModes .tab').forEach(function(b){ b.addEventListener('click', function(){ s.mode = b.dataset.mode; $$('#techModes .tab').forEach(function(x){ x.classList.remove('active'); }); b.classList.add('active'); loadTech(); }); });
    $('#techRank').addEventListener('change', function(){ s.rank = Number(this.value) || 0; renderTechBody(); });
    $('#techQ').addEventListener('input', debounce(function(){ s.q = this.value.trim(); renderTechBody(); }, 220));
    $('#techRefresh').addEventListener('click', loadTech);
    $('#techTheme').addEventListener('click', toggleTheme);
    loadTech();
  }
};

/* ============================ HIDDEN VEHICLES ============================ */
const HIDDEN_KINDS = ['全部', '坦克', '飞机', '直升机', '舰船', '其他'];
function hiddenState() {
  if (!state.hidden) state.hidden = { rows: [], loading: false, q: '', kind: '全部', country: '全部', page: 1, pageSize: 36, total: 0, allTotal: 0, pages: 1, error: '' };
  return state.hidden;
}
function hiddenKindIcon(kind) {
  if (kind === '坦克') return 'tank';
  if (kind === '舰船') return 'ship';
  if (kind === '飞机' || kind === '直升机') return 'plane';
  return 'box';
}
function hiddenCard(r) {
  const art = r.preview ? '<img loading="lazy" src="' + escAttr(r.preview) + '" alt="">' : icon(hiddenKindIcon(r.kind), 34);
  const sub = (r.country ? r.country + ' · ' : '') + (r.name_en && r.name_en !== r.name ? r.name_en : r.id);
  return '<button type="button" class="tree-node hidden-card" data-unit="' + escAttr(r.id) + '">' +
    '<span class="tn-art">' + art + '<span class="tn-kind">' + icon(hiddenKindIcon(r.kind), 11) + esc(r.kind) + '</span></span>' +
    '<span class="tn-txt"><b>' + esc(r.name) + '</b><small>' + esc(sub) + '</small></span></button>';
}
function renderHiddenPager() {
  const s = hiddenState();
  const pages = Math.max(1, s.pages || 1);
  const info = $('#hiddenInfo'), num = $('#hiddenPageNum'), prev = $('#hiddenPrev'), next = $('#hiddenNext');
  if (info) info.textContent = s.total ? ('第 ' + ((s.page - 1) * s.pageSize + 1) + '–' + Math.min(s.total, s.page * s.pageSize) + ' 项 / 共 ' + fmt.int(s.total) + ' 项') : '0 项';
  if (num) num.textContent = s.page + ' / ' + pages;
  if (prev) prev.disabled = s.page <= 1;
  if (next) next.disabled = s.page >= pages;
}
function renderHidden() {
  const s = hiddenState();
  const box = $('#hiddenBody'); if (!box) return;
  const count = $('#hiddenCount'); if (count) count.textContent = fmt.int(s.total || 0) + ' ' + t('项');
  if (s.loading) { box.innerHTML = '<div class="tree-loading"><span class="spin"></span><b>' + t('正在读取未收录载具') + '</b><div class="hint">' + t('首次打开会扫描游戏单位文件与本地化名称，约需 1–3 秒') + '</div></div>'; renderHiddenPager(); return; }
  if (s.error) {
    box.innerHTML = '<div class="empty" style="padding:52px">' + icon('alert', 34) + '<div>' + esc(s.error) + '</div><button class="btn primary sm mt12" id="hiddenRetry">' + icon('refresh', 14) + t('重试') + '</button></div>';
    const b = $('#hiddenRetry'); if (b) b.addEventListener('click', loadHidden);
    renderHiddenPager(); return;
  }
  if (!s.rows.length) {
    box.innerHTML = '<div class="empty" style="padding:52px">' + icon('eye', 36) + '<div>' + t('没有符合筛选条件的隐藏载具') + '</div></div>';
    renderHiddenPager(); return;
  }
  box.innerHTML = '<div class="hidden-grid">' + s.rows.map(hiddenCard).join('') + '</div>' +
    '<div class="tree-foot"><span>' + t('共') + ' ' + fmt.int(s.total) + ' ' + t('项') + ' · ' + t('未收录总数') + ' ' + fmt.int(s.allTotal) + '</span><span class="hint">' + t('这些单位存在于游戏数据中，但未出现在 config/shop.blk 科技树里；缩略图缺失时显示占位图标') + '</span></div>';
  $$('.hidden-card', box).forEach(function(el){ el.addEventListener('click', function(){ hiddenOpen(el.dataset.unit); }); });
  renderHiddenPager();
}
async function loadHidden() {
  const s = hiddenState();
  s.loading = true; s.error = ''; renderHidden();
  try {
    const d = await bq('hidden.get', { q: s.q, kind: s.kind, country: s.country, page: s.page, page_size: s.pageSize }, 180000);
    s.rows = d.rows || []; s.total = d.total || 0; s.allTotal = d.all_total || 0;
    s.page = d.page || 1; s.pages = d.pages || 1;
  } catch (e) {
    s.rows = []; s.total = 0; s.allTotal = 0; s.error = e.message || String(e);
    toast(t('隐藏载具加载失败') + '：' + s.error, 'err');
  }
  s.loading = false; renderHidden();
}
function hiddenOpen(id) {
  const s = hiddenState();
  const n = (s.rows || []).find(function(x){ return x.id === id; }); if (!n) return;
  const body = '<div class="tech-detail">' +
    '<div class="td-preview">' + (n.preview ? '<img src="' + escAttr(n.preview) + '" alt="">' : icon(hiddenKindIcon(n.kind), 60)) + '</div>' +
    '<div class="td-meta"><h3>' + esc(n.name) + '</h3><div class="td-en">' + esc(n.name_en || '') + '</div>' +
    '<div class="td-badges"><span class="badge">' + esc(n.kind) + '</span>' + (n.country ? '<span class="badge">' + esc(n.country) + '</span>' : '') + (n.tagged ? '<span class="badge blue">' + t('有单位标签') + '</span>' : '<span class="badge amber">' + t('未收录') + '</span>') + '</div>' +
    '<div class="td-id mono">' + esc(n.id) + '</div>' +
    '<div class="row mt12" style="flex-wrap:wrap"><button class="btn primary sm" id="hiddenStats">' + icon('chart', 14) + t('查看数值资料') + '</button><button class="btn sm" id="hiddenSkin">' + icon('palette', 14) + t('导出涂装模板') + '</button></div></div></div>';
  const modal = openModal({ title: t('隐藏载具'), icon: 'eye', subtitle: n.id, width: 'wide', body: body, actions: [{ label: t('关闭') }] });
  const st = $('#hiddenStats', modal.el); if (st) st.addEventListener('click', function(){
    state.statsAsset = { name: n.id, kind: n.kind, country: n.country, pack: '' };
    state.stats = null; state.statsTab = 'vehicle'; modal.close(); navigate('stats');
  });
  const sk = $('#hiddenSkin', modal.el); if (sk) sk.addEventListener('click', function(){ modal.close(); exportSkinTemplate(n.id); });
}
PAGES.hidden = {
  render: function() {
    const s = hiddenState();
    const countries = ['全部', '未标注'].concat(TECH_COUNTRIES);
    return '<div class="page">' + pageHead('eye', t('隐藏载具'), t('未收录进科技树的载具与其他隐藏单位；可按名称、类型、国家筛选'),
      '<button class="btn ghost sm" id="hiddenRefresh">' + icon('refresh', 14) + t('刷新') + '</button>') +
      '<div class="card tree-shell hidden-shell"><div class="toolbar tech-toolbar">' +
      '<div class="search" style="flex:1;max-width:360px"><span>' + icon('search', 14) + '</span><input class="input" id="hiddenQ" placeholder="' + t('搜索载具名称 / ID') + '" value="' + escAttr(s.q) + '"></div>' +
      '<div class="field"><span>' + t('类型') + '</span><select class="select" id="hiddenKind">' + HIDDEN_KINDS.map(function(k){ return '<option' + (s.kind === k ? ' selected' : '') + '>' + k + '</option>'; }).join('') + '</select></div>' +
      '<div class="field"><span>' + t('国家') + '</span><select class="select" id="hiddenCountry">' + countries.map(function(c){ return '<option' + (s.country === c ? ' selected' : '') + '>' + c + '</option>'; }).join('') + '</select></div>' +
      '<div class="spacer"></div><div class="result-count" id="hiddenCount"></div></div>' +
      '<div id="hiddenBody"><div class="tree-loading"><span class="spin"></span><b>' + t('正在读取未收录载具') + '</b></div></div>' +
      '<div class="pager"><span class="pinfo" id="hiddenInfo">—</span><button class="pbtn" id="hiddenPrev">' + icon('left', 14) + '</button><span class="pnum" id="hiddenPageNum">1</span><button class="pbtn" id="hiddenNext">' + icon('right', 14) + '</button></div></div></div>';
  },
  mount: function() {
    const s = hiddenState();
    $('#hiddenRefresh').addEventListener('click', loadHidden);
    $('#hiddenQ').addEventListener('input', debounce(function(e){ s.q = e.target.value.trim(); s.page = 1; loadHidden(); }, 220));
    $('#hiddenKind').addEventListener('change', function(){ s.kind = this.value; s.page = 1; loadHidden(); });
    $('#hiddenCountry').addEventListener('change', function(){ s.country = this.value; s.page = 1; loadHidden(); });
    $('#hiddenPrev').addEventListener('click', function(){ if (s.page > 1) { s.page--; loadHidden(); } });
    $('#hiddenNext').addEventListener('click', function(){ if (s.page < s.pages) { s.page++; loadHidden(); } });
    loadHidden();
  }
};

/* ============================ SKIN WORKSHOP ============================ */
function skinsState() {
  if (!state.skins) state.skins = { rows: [], root: '', count: 0, loading: false, q: '', selected: null, totalTextures: 0 };
  return state.skins;
}
function skinCard(r) {
  const art = r.preview ? '<img loading="lazy" src="' + escAttr(r.preview) + '" alt="">' : icon('palette', 24);
  return '<button type="button" class="skin-card" data-path="' + escAttr(r.path) + '"><span class="sk-art">' + art + '</span><span class="sk-txt"><b>' + esc(r.name) + '</b><small>' + esc(r.unit) + ' · ' + r.textures + ' ' + t('张贴图') + ' · ' + fmt.bytes(r.size) + '</small><em>' + esc(r.folder || t('UserSkins 根目录')) + '</em></span></button>';
}
function renderSkins() {
  const s = skinsState();
  const box = $('#skinsBody'); if (!box) return;
  if (s.loading) { box.innerHTML = '<div class="tree-loading"><span class="spin"></span><b>' + t('正在扫描 UserSkins') + '</b></div>'; return; }
  const qn = s.q.toLowerCase();
  const rows = (s.rows || []).filter(function(r){ return !qn || ((r.name || '') + ' ' + (r.unit || '') + ' ' + (r.folder || '')).toLowerCase().indexOf(qn) >= 0; });
  if (!rows.length) { box.innerHTML = '<div class="empty">' + icon('palette', 38) + '<b>' + t('还没有自定义涂装') + '</b><div>' + t('可以把现成涂装文件夹导入 UserSkins，也可以从科技树导出默认涂装模板') + '</div><button class="btn primary sm mt12" id="skinsImportEmpty">' + icon('upload', 14) + t('导入涂装文件夹') + '</button></div>'; const b = $('#skinsImportEmpty'); if (b) b.addEventListener('click', skinsImport); return; }
  box.innerHTML = '<div class="skin-grid">' + rows.map(skinCard).join('') + '</div>' +
    '<div class="tree-foot"><span>' + t('共') + ' ' + rows.length + ' ' + t('套涂装') + ' · ' + fmt.int(s.totalTextures) + ' ' + t('张贴图') + '</span><span class="hint mono">' + esc(s.root) + '</span></div>';
  $$('.skin-card', box).forEach(function(el){ el.addEventListener('click', function(){ skinsOpen(el.dataset.path); }); });
}
async function loadSkins() {
  const s = skinsState(); s.loading = true; renderSkins();
  try {
    const d = await bq('skins.list', {}, 300000);
    s.rows = d.skins || []; s.root = d.root || ''; s.count = d.count || 0; s.totalTextures = d.total_textures || 0;
  } catch (e) { toast(t('读取涂装失败') + '：' + e.message, 'err'); s.rows = []; }
  s.loading = false; renderSkins();
}
async function skinsImport() {
  let src = '';
  try { src = await pickFolder(state.config.gameDir ? joinPath(state.config.gameDir, 'UserSkins') : ''); } catch (e) {}
  if (!src) return;
  const body = '<div class="field"><label>' + t('皮肤名称') + '</label><input class="input" id="skinImportName" value="' + escAttr(src.split(/[\\/]/).pop() || 'custom_skin') + '"><div class="hint mt8">' + t('会把整个文件夹复制到游戏目录的 UserSkins 下，不会修改游戏本体。') + '</div></div>';
  const modal = openModal({ title: t('导入自定义涂装'), icon: 'upload', width: 'narrow', body: body, actions: [{ label: t('取消'), kind: 'ghost' }, { label: t('导入'), kind: 'primary', onClick: async function(){
    const name = $('#skinImportName').value.trim();
    try {
      const d = await bq('skins.import', { source: src, name: name }, 120000);
      modal.close(); toast(t('已导入到 UserSkins') + '：' + d.name, 'ok'); pushLog('导入涂装：' + d.dest); await loadSkins();
    } catch (e) { toast(t('导入失败') + '：' + e.message, 'err'); }
  } }] });
}
async function skinsOpen(path) {
  try {
    const d = await bq('skins.detail', { path: path }, 120000);
    const entries = (d.entries || []).map(function(e){ return '<tr><td>' + esc(e._kind || '') + '</td><td class="mono">' + esc(e.from || '') + '</td><td class="mono">' + esc(e.to || '') + '</td><td>' + esc(e.param || '') + '</td></tr>'; }).join('');
    const files = (d.files || []).map(function(f){ return '<tr><td class="mono">' + esc(f.name) + '</td><td>' + esc(f.ext) + '</td><td>' + fmt.bytes(f.size) + '</td></tr>'; }).join('');
    const body = '<div class="row" style="align-items:flex-start;gap:18px;flex-wrap:wrap"><div style="flex:1;min-width:260px"><div class="td-meta"><h3>' + esc(d.name) + '</h3><div class="mono" style="font-size:11px;color:var(--dim);margin-top:4px">' + esc(d.unit) + '</div><div class="td-badges"><span class="badge blue">' + (d.textures || 0) + ' ' + t('张贴图') + '</span><span class="badge">' + fmt.bytes(d.size) + '</span></div><div class="row mt12"><button class="btn sm" id="skinOpenFolder">' + icon('folder', 14) + t('打开文件夹') + '</button><button class="btn primary sm" id="skinDetailTemplateBtn">' + icon('download', 14) + t('导出该载具默认模板') + '</button></div></div></div></div>' +
      '<div class="hr"></div><div class="section-title"><h3>' + icon('file', 16) + t('replace_tex 映射') + '</h3></div><div class="table-wrap"><table class="grid"><thead><tr><th>' + t('类型') + '</th><th>from</th><th>to</th><th>param</th></tr></thead><tbody>' + (entries || '<tr><td colspan="4" class="stat-empty">' + t('没有映射条目') + '</td></tr>') + '</tbody></table></div>' +
      '<div class="section-title"><h3>' + icon('image', 16) + t('文件') + '</h3></div><div class="table-wrap" style="max-height:42vh"><table class="grid"><thead><tr><th>' + t('文件名') + '</th><th>' + t('格式') + '</th><th>' + t('大小') + '</th></tr></thead><tbody>' + files + '</tbody></table></div>';
    const modal = openModal({ title: t('涂装详情'), icon: 'palette', subtitle: d.path, width: 'wide', body: body, actions: [{ label: t('关闭') }] });
    $('#skinOpenFolder', modal.el).addEventListener('click', function(){ call('shell.openFolder', { path: d.dir }); });
    $('#skinDetailTemplateBtn', modal.el).addEventListener('click', function(){ modal.close(); exportSkinTemplate(d.unit); });
  } catch (e) { toast(e.message, 'err'); }
}
PAGES.skins = {
  render: function() {
    return '<div class="page">' + pageHead('palette', t('涂装工坊'), t('浏览 UserSkins、导入自定义涂装、导出可编辑的默认涂装模板'),
      '<button class="btn ghost sm" id="skinsOpenDir">' + icon('folder', 14) + t('打开 UserSkins') + '</button><button class="btn sm" id="skinsRefresh">' + icon('refresh', 14) + t('刷新') + '</button><button class="btn primary sm" id="skinsImport">' + icon('upload', 14) + t('导入涂装文件夹') + '</button>') +
      '<div class="card card-pad skin-template-bar"><div class="row" style="gap:10px;flex-wrap:wrap"><div class="stb-ic">' + icon('download', 20) + '</div><div style="flex:1;min-width:220px"><b>' + t('从载具导出默认涂装模板') + '</b><div class="hint">' + t('输入载具 ID（例如 germ_leopard_2av），工具会导出全部贴图并生成可编辑的 .blk 模板') + '</div></div><input class="input" id="skinUnitInput" placeholder="germ_leopard_2av" style="max-width:240px"><button class="btn primary sm" id="skinTemplateBtn">' + icon('download', 14) + t('导出模板') + '</button></div></div>' +
      '<div class="toolbar" style="margin-top:14px;border:1px solid var(--stroke);border-radius:14px;background:var(--panel)"><div class="search" style="flex:1;max-width:360px"><span>' + icon('search', 14) + '</span><input class="input" id="skinsQ" placeholder="' + t('搜索皮肤名 / 载具 ID / 文件夹') + '"></div><div class="spacer"></div><div class="result-count" id="skinsCount"></div></div>' +
      '<div id="skinsBody"></div></div>';
  },
  mount: function() {
    loadSkins();
    $('#skinsImport').addEventListener('click', skinsImport);
    $('#skinsRefresh').addEventListener('click', loadSkins);
    $('#skinsOpenDir').addEventListener('click', function(){ call('shell.openFolder', { path: skinsState().root || joinPath(state.config.gameDir, 'UserSkins') }); });
    $('#skinsQ').addEventListener('input', debounce(function(){ skinsState().q = this.value.trim(); renderSkins(); }, 180));
    const go = function(){ const u = $('#skinUnitInput').value.trim(); if (!u) { toast(t('请输入载具 ID'), 'warn'); return; } exportSkinTemplate(u); };
    $('#skinTemplateBtn').addEventListener('click', go);
    $('#skinUnitInput').addEventListener('keydown', function(e){ if (e.key === 'Enter') go(); });
  }
};

/* ============================ ABOUT ============================ */
PAGES.about = {
  render: function() {
    const cfg = state.config || {};
    return '<div class="page">' + pageHead('info', t('关于与日志'), t('版本信息、组件、运行环境与完整日志'),
      '<button class="btn ghost sm" id="aboutGithub">' + icon('github', 14, 'fill') + 'GitHub</button><button class="btn ghost sm" id="aboutClear">' + icon('trash', 14) + t('清空日志') + '</button><button class="btn sm" id="aboutCopy">' + icon('copy', 14) + t('复制日志') + '</button>') +
      '<div class="card about-hero"><div class="about-logo">WT</div><div style="flex:1;min-width:0"><h2>War Thunder CDK Workbench</h2><p>' + t('中文工作台 · 资产浏览 / 关卡与任务编辑器 / Blender 与 UE5 导出 / 游戏数值查询') + '</p><div class="verline"><span class="badge blue">v' + esc(state.version || '') + '</span><span class="badge">C++/CLI · WebView2</span><span class="badge green">C++ .NET</span><span class="badge">' + (state.lang === 'en' ? 'English' : '中文') + '</span></div></div></div>' +
      '<div class="about-links">' +
      '<button class="about-link" data-open-url="' + escAttr(state.github) + '"><span class="al-ic">' + icon('github', 18, 'fill') + '</span><span class="al-txt"><b>' + t('GitHub 仓库') + '</b><span>snowfish2871/warthunderddl</span></span>' + icon('external', 14) + '</button>' +
      '<button class="about-link" data-open-url="' + escAttr(state.github + '/issues') + '"><span class="al-ic">' + icon('alert', 17) + '</span><span class="al-txt"><b>' + t('问题反馈') + '</b><span>Issues · 报告问题与建议</span></span>' + icon('external', 14) + '</button>' +
      '<button class="about-link" data-open-url="' + escAttr(state.github + '/releases') + '"><span class="al-ic">' + icon('download', 17) + '</span><span class="al-txt"><b>' + t('最新版本') + '</b><span>Releases · 下载更新</span></span>' + icon('external', 14) + '</button>' +
      '</div>' +
      '<div class="about-grid"><div><div class="card card-pad"><div class="card-head" style="padding:0 0 10px"><div class="card-title">' + icon('cpu', 16) + t('运行环境') + '</div></div>' +
      '<div class="kv"><span class="k">' + t('运行时') + '</span><span class="v">' + esc(navigator.userAgent) + '</span></div>' +
      '<div class="kv"><span class="k">' + t('工具根目录') + '</span><span class="v">' + esc(state.toolRoot || '') + '</span></div>' +
      '<div class="kv"><span class="k">' + t('配置路径') + '</span><span class="v">' + esc(cfg.configPath || '') + '</span></div>' +
      '<div class="kv"><span class="k">' + t('游戏目录') + '</span><span class="v">' + esc(cfg.gameDir || '') + '</span></div>' +
      '<div class="kv"><span class="k">' + t('CDK 目录') + '</span><span class="v">' + esc(cfg.cdkDir || '') + '</span></div>' +
      '<div class="kv"><span class="k">Blender</span><span class="v">' + esc(cfg.blenderExe || '') + '</span></div>' +
      '<div class="kv"><span class="k">UnrealEditor-Cmd</span><span class="v">' + esc(cfg.ueEditor || '') + '</span></div>' +
      '<div class="kv"><span class="k">Python</span><span class="v">' + esc(cfg.pythonExe || '') + '</span></div></div>' +
      '<div class="card card-pad" style="margin-top:14px"><div class="card-head" style="padding:0 0 10px"><div class="card-title">' + icon('layers', 16) + t('组件') + '</div></div>' +
      '<div class="kv"><span class="k">assets/web</span><span class="v">HTML / CSS / JS · WinUI3 风格</span></div>' +
      '<div class="kv"><span class="k">backend</span><span class="v">ddl_backend.py · 资产目录 / 数值 / 弹药 / 关卡 / 天气</span></div>' +
      '<div class="kv"><span class="k">exporter</span><span class="v">export_dag.py · Blender / UE5 / batch</span></div>' +
      '<div class="kv"><span class="k">inject</span><span class="v">cdktrans.dll + injector.exe · 中文界面注入</span></div>' +
      '<div class="kv"><span class="k">third_party</span><span class="v">WebView2 · Microsoft Edge</span></div>' +
      '<div class="credit">' + t('字体：有爱魔兽圆体-M。WebView2 与 Dagor 资产解析遵循各自许可证；War Thunder 与 WarThunderCDK 版权归 Gaijin Entertainment 所有。本工具不修改游戏本体。') + '</div></div></div>' +
      '<div class="card"><div class="log-toolbar"><div class="card-title" style="flex:1">' + icon('terminal', 16) + t('运行日志') + '</div><span class="hint" id="aboutLogCount">' + (state.logs || []).length + '</span><button class="btn ghost sm" id="aboutOpenLog">' + icon('folder', 13) + t('日志目录') + '</button></div><div class="logbox log-full" id="aboutLog"></div></div></div></div>';
  },
  mount: function() {
    const box = $('#aboutLog'); if (box) { mountLogBox(box, state.logs); box.scrollTop = box.scrollHeight; }
    const copy = $('#aboutCopy'); if (copy) copy.addEventListener('click', function(){ copyText((state.logs || []).map(function(l){ return l.text; }).join('\n')); });
    const clear = $('#aboutClear'); if (clear) clear.addEventListener('click', function(){ state.logs = []; const b = $('#aboutLog'); if (b) mountLogBox(b, []); toast(t('日志已清空'), 'ok'); });
    const ol = $('#aboutOpenLog'); if (ol) ol.addEventListener('click', function(){ openFolder(state.toolRoot); });
    const gh = $('#aboutGithub'); if (gh) gh.addEventListener('click', function(){ openExternal(state.github); });
    $$('[data-open-url]').forEach(function(el){ el.addEventListener('click', function(){ openExternal(el.dataset.openUrl); }); });
  }
};

/* ============================ SETUP WIZARD ============================ */
function showSetupWizard(force) {
  const body = '<div class="setup-intro">' + t('每个人的 Blender / UE5 / IDA 与 x64dbg 位置都不同。可以点「自动检测」，也可以逐个浏览选择。游戏目录只读，不会被修改。') + '</div>' +
    '<div class="setup-lang"><span>' + t('语言 / Language') + '</span><select class="select" id="setupLanguage"><option value="zh"' + (state.lang !== 'en' ? ' selected' : '') + '>中文 (Chinese)</option><option value="en"' + (state.lang === 'en' ? ' selected' : '') + '>English</option></select></div>' +
    '<div class="setup-list">' + settingsRows(false) + '</div><div class="issue-box" style="padding:12px 0 0"><h4>' + t('CDK 检查') + '</h4><div id="setupIssues" class="issue-list"></div></div>';
  const modal = openModal({ title: t('首次使用设置'), icon: 'settings', subtitle: 'First-time setup · War Thunder CDK Workbench', width: 'wide', body: body, closable: !force });
  renderSetupIssues();
  const applyIssues = function(list) { state.issues = list || []; renderSetupIssues(); };
  const collect = function() {
    return { gameDir: $('#cfg_gameDir', modal.el).value.trim(), cdkDir: $('#cfg_cdkDir', modal.el).value.trim(), blenderExe: $('#cfg_blenderExe', modal.el).value.trim(), ueEditor: $('#cfg_ueEditor', modal.el).value.trim(), idaExe: $('#cfg_idaExe', modal.el).value.trim(), x64dbgExe: $('#cfg_x64dbgExe', modal.el).value.trim(), pythonExe: $('#cfg_pythonExe', modal.el).value.trim(), lastOutputDir: $('#cfg_lastOutputDir', modal.el).value.trim(), ueProject: $('#cfg_ueProject', modal.el).value.trim(), language: $('#setupLanguage', modal.el).value, injectChinese: $('#cfg_injectChinese', modal.el).checked };
  };
  const save = async function() {
    try {
      const patch = collect(); patch.setupCompleted = true;
      const data = await call('config.save', patch);
      state.config = data.config || patch; state.issues = data.issues || [];
      state.lang = patch.language; state.setupShown = true;
      if (window.setLanguage) window.setLanguage(patch.language);
      modal.close();
      toast(t('设置已保存，工作台就绪'), 'ok');
      renderSidebar();
    } catch (e) { toast(e.message, 'err'); }
  };
  const foot = document.createElement('div');
  foot.className = 'settings-foot';
  foot.style.padding = '0';
  foot.innerHTML = '<button class="btn" id="setupAuto">' + icon('sparkles', 14) + t('自动检测') + '</button><button class="btn" id="setupCheck">' + icon('shield', 14) + t('检测 CDK') + '</button><span class="grow"></span><button class="btn ghost" id="setupCancel">' + t('稍后再说') + '</button><button class="btn primary" id="setupSave">' + icon('check', 15) + t('保存并启动') + '</button>';
  modal.body.appendChild(foot);
  $('#setupAuto', modal.el).addEventListener('click', async function(){ try { const d = await call('config.autofill', {}); state.config = d.config || state.config; applyIssues(d.issues); modal.close(); showSetupWizard(force); } catch (e) { toast(e.message, 'err'); } });
  $('#setupCheck', modal.el).addEventListener('click', async function(){ try { const d = await call('cdk.check', { cdkDir: collect().cdkDir, gameDir: collect().gameDir }); applyIssues(d.issues); } catch (e) { toast(e.message, 'err'); } });
  $('#setupCancel', modal.el).addEventListener('click', function(){ modal.close(); });
  $('#setupSave', modal.el).addEventListener('click', save);
  $$('[data-browse]', modal.el).forEach(function(b){ b.addEventListener('click', async function(){
    const key = b.dataset.browse, isFile = b.dataset.kind === 'file';
    try { const r = isFile ? await call('dialog.pickFile', { path: $('#cfg_' + key, modal.el).value, filter: b.dataset.filter || '所有文件|*.*' }) : await call('dialog.pickFolder', { path: $('#cfg_' + key, modal.el).value }); if (r && r.path) { const inp = $('#cfg_' + key, modal.el); if (inp) inp.value = r.path; } } catch (e) { toast(e.message, 'err'); }
  }); });
  $('#setupLanguage', modal.el).addEventListener('change', function(){ if (window.setLanguage) window.setLanguage(this.value); });
}
function renderSetupIssues() {
  const box = $('#setupIssues'); if (!box) return;
  const issues = state.issues || [];
  if (!issues.length) { box.innerHTML = '<div class="issue"><span class="ok-dot">' + icon('check', 14) + '</span><div>' + t('环境检查通过：CDK 目录与组件齐全。') + '</div></div>'; return; }
  box.innerHTML = issues.map(function(x){ return '<div class="issue"><span class="bad-dot">' + icon('alert', 14) + '</span><div>' + esc(x) + '</div></div>'; }).join('');
}
