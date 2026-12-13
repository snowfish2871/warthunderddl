'use strict';
/* War Thunder CDK Workbench — core runtime */
const $ = (sel, root) => (root || document).querySelector(sel);
const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const escAttr = esc;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

const state = {
  page: 'home', version: '2.1.1', toolRoot: '', assetDir: '', github: 'https://github.com/snowfish2871/warthunderddl',
  config: {}, issues: [], cache: {}, backendReady: false,
  dotnetVersion: '', pythonVersion: '', gameVersion: '', cdkVersion: '', cdkRev: '',
  memes: null, memeIndex: 0, memeFirst: false, memeTimer: null,
  lang: 'zh', setupShown: false, busy: {},
  catalog: { rows: [], total: 0, page: 1, pageSize: 100, facets: null, q: '', kind: '', country: '', type: '', loading: false },
  selected: null,
  levels: [], weather: [], levelsLoaded: false,
  lastOutput: '',
  statsAsset: null, stats: null, statsTab: 'vehicle', statsLoading: false,
  munitions: { rows: [], total: 0, page: 1, pageSize: 120, countries: [], counts: {}, loaded: false, loading: false, q: '', country: '', kind: '' },
  compare: null,
  logs: [], jobs: {}, jobSeq: 0,
  pageParams: {}
};
window.state = state;

const EN = {
  '总览':'Overview','GitHub 仓库':'GitHub repository','问题反馈':'Issue tracker','最新版本':'Latest release','资源与导出':'Assets & export','地图导出':'Map export','批量导出':'Batch export',
  '数值资料':'Game values','弹药库':'Munition library','设置':'Settings','关于与日志':'About & log',
  '工作台':'WORKBENCH','资料库':'LIBRARY','系统':'SYSTEM',
  '中文工作台':'Chinese workbench','游戏内资产浏览、模型与地图导出、武器数值查询':'Browse assets, export models and maps, inspect game data',
  '打开资产目录':'Open asset catalog','导出地图':'Export map','查看弹药':'Munitions','打开导出目录':'Open output',
  '环境正常':'Environment OK','需要检查':'Needs attention','后端就绪':'Backend ready','后端离线':'Backend offline',
  '游戏目录':'Game folder','资产目录':'Asset catalog','资产总数':'Total assets','弹药索引':'Munition index',
  '快速开始':'Quick start','查看与导出模型、地图和素材':'Browse and export models, maps and assets',
  '装甲、武器、导弹与雷达数据':'Armour, weapons, missiles and radar','按国家或名字查询炮弹、导弹、炸弹':'Query shells, missiles and bombs',
  '一次导出多个模型或地图':'Export multiple models or maps','地形、物件库与天气光照':'Terrain, props and weather',
  '路径、语言与中文注入':'Paths, language and injection','环境诊断':'Environment diagnostics','最近活动':'Recent activity',
  '资产构成':'Asset composition','全部资产':'All assets','搜索资产':'Search assets','关键字':'Keyword','类别':'Category','国家':'Country','类型':'Type','刷新':'Refresh',
  '资产目录：':'Catalog:','刷新资产目录':'Refresh catalog','建立资产目录':'Build catalog','正在加载资产目录…':'Loading catalog…',
  '未选择资产':'No asset selected','在左侧列表选择一项资产，即可查看详情并导出。':'Select an asset on the left to inspect and export it.',
  '导出设置':'Export options','导出到 Blender':'Export to Blender','导出 OBJ':'Export OBJ','查看游戏数值':'Game values','导入 UE5…':'Import to UE5…',
  '打开输出目录':'Open output folder','贴图':'Textures','完全体（内构 X-Ray）':'Complete (X-Ray internals)','同时生成关卡':'Also create a level',
  '天气':'Weather','自动（按关卡配置检测）':'Auto (from level config)','外部贴图目录':'External textures','UE5 工程':'UE5 project',
  '可选：PNG / TGA / JPG / DDS':'Optional: PNG / TGA / JPG / DDS','留空自动创建':'Empty = auto create',
  '关卡':'Level','物件数量':'Props mode','全部物件':'All props','每类实例上限':'Instances per kind','最少实例数':'Min instances',
  '导出地图到 Blender':'Export map to Blender','地图关卡':'Map level','输出目录':'Output folder','清空日志':'Clear log',
  '选择关卡':'Select a level','搜索关卡':'Search levels','导出日志':'Export log','导出参数':'Export options',
  '批量导出到 Blender':'Batch export to Blender','模型（可多选）':'Models (multi-select)','地图关卡（可多选）':'Map levels (multi-select)',
  '开始批量导出':'Start batch export','全选模型':'Select all models','清空勾选':'Clear selection','已选':'Selected',
  '载具与装甲':'Vehicle & armour','武器与炮弹':'Weapons & shells','导弹与炸弹':'Missiles & bombs','雷达与 RWR':'Radar & RWR',
  '主动防御 / APS':'Active protection / APS','挂载预设':'Loadouts','全部数据':'All data',
  '对比…':'Compare…','复制全部数值':'Copy all values','打开数值文件':'Open JSON','选择资产':'Choose asset','重新加载':'Reload',
  '选择用于查看数值的资产':'Choose an asset for game values','按名称搜索资产':'Search assets by name',
  '按国家筛选，或直接输入名称 / 武器名搜索':'Filter by country or search by name / weapon',
  '建立 / 重建索引':'Build / rebuild index','查看详情':'Details','首次建立索引约 2–4 分钟':'First index build takes about 2–4 minutes',
  '搜索弹药名称、武器或 BLK':'Search munition, weapon or BLK','全部国家':'All countries','全部类型':'All types',
  '弹药详情':'Munition details','导弹详情':'Missile details','炸弹详情':'Bomb details','炮弹详情':'Shell details','复制全部':'Copy all',
  '首次使用设置':'First-time setup','语言':'Language','中文':'Chinese','English':'English',
  '自动检测':'Auto-detect','检测 CDK':'Check CDK','保存并启动':'Save & start','取消':'Cancel','保存设置':'Save settings',
  'Blender 程序':'Blender executable','UE5 编辑器':'UE5 editor','IDA 程序':'IDA executable','x64dbg 程序':'x64dbg executable',
  'Python（可选）':'Python (optional)','中文界面注入':'Chinese UI injection','启用中文界面':'Enable Chinese UI',
  '检查环境':'Check environment','CDK 检查':'CDK check','环境检查通过':'Environment OK','检查发现问题':'Issues found',
  '关于 War Thunder CDK 中文工作台':'About War Thunder CDK Workbench','版本':'Version','运行时':'Runtime','路径':'Paths',
  '组件与致谢':'Components & credits','完整运行日志':'Full runtime log','导出日志文件':'Export log file',
  '启动资产查看器':'Launch Asset Viewer','启动关卡编辑器':'Launch Level Editor','启动任务编辑器':'Launch Mission Editor',
  '启动 IDA 8.3':'Launch IDA 8.3','启动 x64dbg':'Launch x64dbg','打开 Blender':'Open Blender',
  '工具启动':'Tool launcher','调用已配置的 CDK 与反编译工具':'Launch the configured CDK and reverse-engineering tools','浏览模型 / 贴图 / 特效':'Browse models / textures / effects','编辑地图与摆放物件':'Edit maps and place objects','编辑任务 / 触发器 / 目标':'Edit missions / triggers / objectives','直接用 Blender 打开 .blend':'Open .blend files directly in Blender','反汇编与静态分析':'Disassembly and static analysis','动态调试与断点':'Dynamic debugging and breakpoints',
  '正在导出':'Exporting','导出完成':'Export complete','导出失败':'Export failed',
  '运行中':'Running','已完成':'Done','失败':'Failed','待开始':'Pending',
  '确定':'OK','关闭':'Close','提示':'Notice','错误':'Error','成功':'Success','加载中…':'Loading…','就绪':'Ready',
  '暂无数据':'No data','暂无日志':'No log yet','选择一条记录查看详情。':'Select a row to inspect details.',
  '搜索':'Search','筛选':'Filter','重置':'Reset','更多':'More','上一页':'Prev','下一页':'Next','页':'Page',
  '名称':'Name','装甲部位':'Armour part','厚度 / 等效 / 质量':'Thickness / effective / quality','属性':'Attribute','数值':'Value',
  '武器':'Weapon','携弹量':'Capacity','射速参数':'Rate','弹种数':'Ammo','触发 / 分组':'Trigger / group','初速':'Speed','质量':'Mass',
  '口径':'Caliber','穿深 / 穿甲体':'Penetration','引信':'Fuse','后效 / 破片':'Effect','跳弹角':'Ricochet','二次破片':'Secondary',
  '制导':'Guidance','GNSS':'GNSS','人在回路':'MITL','抗干扰':'ECCM','加速度':'Accel','推重比':'T/W','推力':'Thrust','动力段':'Burn',
  '射程':'Range','导引头':'Seeker','视场':'FOV','最大速度':'Max speed','战斗部':'Warhead','装药':'Explosive','爆炸半径':'Blast radius',
  '建筑毁伤半径':'Rendinst radius','穿甲 近/中/远':'Armour near/mid/far','传感器':'Sensor','项目':'Item','分组':'Section','字段':'Field',
  '复制路径':'Copy path','刷新索引':'Refresh index','正在读取…':'Reading…',
  '重建索引完成':'Index rebuilt','资产目录已更新':'Catalog updated','未找到资产，请先建立资产目录':'Catalog not found. Build it first.',
  '任务已开始':'Job started','任务已取消':'Job canceled','已复制到剪贴板':'Copied to clipboard','复制失败':'Copy failed',
  '请先在设置中配置目录':'Configure paths in Settings first','未找到游戏目录':'Game folder not found','未找到 CDK':'CDK folder not found',
  '缓存':'Cache','状态':'Status','正常':'OK','缺失':'Missing','按国家或名字查询':'Filter by country or name','搜索资产名称或包路径':'Search asset name or package',
  '武器与弹药':'Weapons & ammo','装甲':'Armour','系统':'Systems','筛选全部字段':'Filter all fields',
  '已关联环境':'Linked environment','输出':'Output','游戏':'Game','运行时':'Runtime','换一批':'Shuffle','战雷梗图':'War Thunder memes',
  '社区表情包':'Community meme deck','每 10 秒自动换一张，鼠标悬停暂停':'Auto-advances every 10 s, pauses on hover',
  '上一张':'Previous','下一张':'Next','点击缩略图切换':'Click a thumbnail to switch','加载梗图中…':'Loading memes…',
  '项':'items','共':'Total','未标注':'Unmarked',
  '隐藏载具':'Hidden vehicles','未收录进科技树的载具与其他隐藏单位；可按名称、类型、国家筛选':'Vehicles and other hidden units that are not in the tech tree; filter by name, type or country',
  '搜索载具名称 / ID':'Search vehicle name / ID','正在读取未收录载具':'Loading hidden vehicles',
  '首次打开会扫描游戏单位文件与本地化名称，约需 1–3 秒':'The first open scans unit files and localized names (about 1–3 seconds)',
  '没有符合筛选条件的隐藏载具':'No hidden vehicles match these filters','未收录总数':'unlisted total',
  '这些单位存在于游戏数据中，但未出现在 config/shop.blk 科技树里；缩略图缺失时显示占位图标':'These units exist in game data but are not in the config/shop.blk tech tree; a placeholder icon is shown when no preview exists',
  '隐藏载具加载失败':'Failed to load hidden vehicles','有单位标签':'Tagged unit','未收录':'Unlisted'
};
function t(zh, vars) {
  let s = (state.lang === 'en' && EN[zh]) ? EN[zh] : zh;
  if (vars) { for (const k of Object.keys(vars)) s = s.split('{' + k + '}').join(vars[k]); }
  return s;
}
function applyStaticI18n(root) {
  $$('[data-i18n]', root || document).forEach(el => { if (el.dataset.i18nKeep === '1') return; el.textContent = t(el.getAttribute('data-i18n')); });
  $$('[data-i18n-ph]', root || document).forEach(el => el.setAttribute('placeholder', t(el.getAttribute('data-i18n-ph'))));
  $$('[data-i18n-title]', root || document).forEach(el => el.setAttribute('title', t(el.getAttribute('data-i18n-title'))));
}

/* ----------------------------- icons ----------------------------- */
const ICONS = {
  home: '<path d="M3.5 10.5 12 3l8.5 7.5"/><path d="M5.5 9.5V20h13V9.5"/><path d="M9.5 20v-6h5v6"/>',
  grid: '<rect x="3.5" y="3.5" width="7" height="7" rx="1.6"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.6"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.6"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.6"/>',
  box: '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z"/><path d="m4 7.5 8 4.5 8-4.5"/><path d="M12 12v9"/>',
  map: '<path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3V6Z"/><path d="M9 3v15M15 6v15"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5"/><path d="m3 16 9 5 9-5"/>',
  chart: '<path d="M4 20V4"/><path d="M4 20h16"/><rect x="7" y="12" width="3" height="5" rx="1"/><rect x="12" y="8" width="3" height="9" rx="1"/><rect x="17" y="5" width="3" height="12" rx="1"/>',
  target: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>',
  github: '<path d="M12 2.5a9.5 9.5 0 0 0-3 18.5c.5.1.7-.2.7-.5v-1.8c-2.8.6-3.4-1.2-3.4-1.2-.5-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 0 1.5 1 1.5 1 .9 1.5 2.3 1.1 2.9.8.1-.6.3-1.1.6-1.4-2.2-.2-4.6-1.1-4.6-5 0-1.1.4-2 1-2.7-.1-.3-.4-1.3.1-2.7 0 0 .8-.3 2.7 1a9.4 9.4 0 0 1 5 0c1.9-1.3 2.7-1 2.7-1 .5 1.4.2 2.4.1 2.7.6.7 1 1.6 1 2.7 0 3.9-2.4 4.8-4.6 5 .4.4.7 1 .7 2v3c0 .3.2.6.7.5A9.5 9.5 0 0 0 12 2.5Z"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.87l.06.06-2.12 2.12-.06-.06a1.7 1.7 0 0 0-1.87-.34 1.7 1.7 0 0 0-1 1.55V21h-3v-.09A1.7 1.7 0 0 0 10 19.36a1.7 1.7 0 0 0-1.87.34l-.06.06-2.12-2.12.06-.06A1.7 1.7 0 0 0 6.36 15a1.7 1.7 0 0 0-1.55-1H4.7v-3h.09A1.7 1.7 0 0 0 6.36 9a1.7 1.7 0 0 0-.34-1.87l-.06-.06 2.12-2.12.06.06A1.7 1.7 0 0 0 10 5.36 1.7 1.7 0 0 0 11 3.8V3.7h3v.09A1.7 1.7 0 0 0 15 5.36a1.7 1.7 0 0 0 1.87-.34l.06-.06 2.12 2.12-.06.06A1.7 1.7 0 0 0 18.64 9c.18.61.73 1.03 1.36 1.03h.1v3h-.09a1.7 1.7 0 0 0-1.55 1Z"/>',
  info: '<circle cx="12" cy="12" r="8.7"/><path d="M12 10.5v5.5M12 7.7v.1"/>',
  search: '<circle cx="10.8" cy="10.8" r="6.3"/><path d="m15.5 15.5 4.5 4.5"/>',
  refresh: '<path d="M20 6v5h-5"/><path d="M4 18v-5h5"/><path d="M6.1 9A7 7 0 0 1 18.7 7.2L20 11"/><path d="M17.9 15A7 7 0 0 1 5.3 16.8L4 13"/>',
  folder: '<path d="M3.5 6.5h6l2 2h9v10a1.5 1.5 0 0 1-1.5 1.5h-14A1.5 1.5 0 0 1 3.5 18.5v-12Z"/><path d="M3.5 10h17"/>',
  play: '<path d="M8 5.5 18 12 8 18.5v-13Z"/>',
  x: '<path d="m6 6 12 12M18 6 6 18"/>',
  minus: '<path d="M5 12h14"/>',
  square: '<rect x="6" y="6" width="12" height="12" rx="1.2"/>',
  restore: '<rect x="5" y="8" width="11" height="11" rx="1.2"/><path d="M9 8V6a1 1 0 0 1 1-1h8a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1h-2"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  left: '<path d="m15 5-7 7 7 7"/>',
  right: '<path d="m9 5 7 7-7 7"/>',
  check: '<path d="m4.5 12.5 5 5 10-11"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  download: '<path d="M12 3v12M7 11l5 5 5-5"/><path d="M4 20h16"/>',
  upload: '<path d="M12 16V4M7 8l5-5 5 5"/><path d="M4 20h16"/>',
  external: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
  alert: '<path d="M12 3.5 21.5 20h-19L12 3.5Z"/><path d="M12 9v5M12 17.2v.1"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trash: '<path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/><path d="M10 11v5M14 11v5"/>',
  save: '<path d="M4.5 4.5h13l2 2v13h-15v-15Z"/><path d="M8 4.5v5h8v-5M8 19.5v-6h8v6"/>',
  globe: '<circle cx="12" cy="12" r="8.7"/><path d="M3.5 12h17M12 3.3c2.3 2.5 3.4 5.5 3.4 8.7S14.3 18.2 12 20.7C9.7 18.2 8.6 15.2 8.6 12S9.7 5.8 12 3.3Z"/>',
  cpu: '<rect x="6.5" y="6.5" width="11" height="11" rx="1.5"/><path d="M10 2.5V6M14 2.5V6M10 18v3.5M14 18v3.5M2.5 10H6M2.5 14H6M18 10h3.5M18 14h3.5"/>',
  rocket: '<path d="M14 4.5c2.8 0 5.5 2.7 5.5 5.5l-4.5 5-6-6 5-4.5Z"/><path d="m9 9-4.5 1.5L3 12h4M15 15l-1.5 4.5L12 21v-4"/><circle cx="15.3" cy="8.7" r="1.4"/><path d="M5 19c1.2-1.2 1.2-2.8 0-4"/>',
  shield: '<path d="M12 3 20 6v5.5c0 4.6-3.2 7.8-8 9.5-4.8-1.7-8-4.9-8-9.5V6l8-3Z"/><path d="m8.5 12 2.4 2.4 4.6-5"/>',
  radar: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><path d="M12 12 18.5 5.5"/><path d="M12 3.5V6M20.5 12H18"/>',
  plane: '<path d="M21 15.5 13.6 12l.2-6.3c0-1-.8-2-1.8-2s-1.8 1-1.8 2l.2 6.3L3 15.5v2l7.4-2.2.3 4.2-2 1.5v1.5l3.3-.9 3.3.9V21l-2-1.5.3-4.2L21 17.5v-2Z"/>',
  tank: '<path d="M3 8.5h11v5H3z"/><path d="M5 13.5v3M12 13.5v3M2 17.5h14"/><path d="M14 10.5h6l2 3v2h-8"/><path d="M10 8.5V5.8h1.5V8.5M17 10.5V7h5M19 7v-2"/>',
  ship: '<path d="M3 14.5h18l-2.2 4.2a2 2 0 0 1-1.8 1H7a2 2 0 0 1-1.8-1L3 14.5Z"/><path d="M6 14.5V9h12v5.5M12 9V4M9 6h6"/>',
  file: '<path d="M6 3.5h8l4 4v13H6v-17Z"/><path d="M14 3.5v4h4M9 12h6M9 15.5h6"/>',
  terminal: '<rect x="3" y="4.5" width="18" height="15" rx="2"/><path d="m7 9 3 3-3 3M12.5 15H17"/>',
  arrowRight: '<path d="M4 12h16M14 6l6 6-6 6"/>',
  arrowUpRight: '<path d="M6 18 18 6M9 6h9v9"/>',
  database: '<ellipse cx="12" cy="5.5" rx="8" ry="3"/><path d="M4 5.5v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/><path d="M4 11.5v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
  sparkles: '<path d="m12 3 1.7 5.3L19 10l-5.3 1.7L12 17l-1.7-5.3L5 10l5.3-1.7L12 3Z"/><path d="m19 16 .8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z"/>',
  compare: '<path d="M4 7h7M4 17h7M17 4v16"/><path d="m14 9 3-3 3 3M14 15l3 3 3-3"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13"/><path d="M3.5 6h.1M3.5 12h.1M3.5 18h.1"/>',
  filter: '<path d="M3.5 5h17l-6.5 7.5V20l-4-2v-5.5L3.5 5Z"/>',
  zap: '<path d="M13 2 4 14h7l-1 8 9-12h-7l1-8Z"/>',
  clock: '<circle cx="12" cy="12" r="8.7"/><path d="M12 7v5.2l3.5 2"/>',
  broom: '<path d="m14 4 6 6M12.5 5.5 18 11"/><path d="M9 9 4 14l6 6 5-5"/><path d="M4 14 2.5 21.5 10 20"/>',
  beaker: '<path d="M9 3h6M10 3v6l-5 8.5A2.5 2.5 0 0 0 7.2 21h9.6a2.5 2.5 0 0 0 2.2-3.5L14 9V3"/><path d="M7.5 15h9"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="9" cy="9.5" r="1.5"/><path d="m3.5 16 5-4 4 3 3-2 5 4"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18c1.5 0 2.3-1.3 1.5-2.5-.8-1.3.1-2.5 1.5-2.5H18a3 3 0 0 0 3-3A9 9 0 0 0 12 3Z"/><circle cx="7.5" cy="11" r=".8"/><circle cx="10" cy="7" r=".8"/><circle cx="15" cy="7.5" r=".8"/>',
  link: '<path d="M9.5 14.5 14.5 9.5"/><path d="M7 17H5.5a4.5 4.5 0 0 1 0-9H8M17 7h1.5a4.5 4.5 0 0 1 0 9H16"/>',
  lock: '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
  mouse: '<rect x="6.5" y="3" width="11" height="18" rx="5.5"/><path d="M12 3v6"/>',
  bolt: '<path d="m13 2-8 12h7l-1 8 8-12h-7l1-8Z"/>',
  eye: '<path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z"/><circle cx="12" cy="12" r="2.8"/>'
};
function icon(name, size, cls) {
  const body = ICONS[name] || ICONS.info;
  return '<svg class="' + (cls || '') + '" width="' + (size || 18) + '" height="' + (size || 18) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + body + '</svg>';
}

/* ----------------------------- formatting ----------------------------- */
const nf = new Intl.NumberFormat('zh-CN');
const fmt = {
  int: function(v){ return v == null || v === '' || isNaN(Number(v)) ? '—' : nf.format(Math.round(Number(v))); },
  num: function(v, d){
    d = d == null ? 0 : d;
    if (v == null || v === '' || isNaN(Number(v))) return '—';
    const n = Number(v);
    if (d === 0 && Math.abs(n) >= 100) return nf.format(Math.round(n));
    return nf.format(Number(n.toFixed(d)));
  },
  fixed: function(v, d){ d = d == null ? 2 : d; return v == null || v === '' || isNaN(Number(v)) ? '—' : Number(v).toFixed(d); },
  m: function(v){ if (v == null || v === '' || isNaN(Number(v))) return '—'; const n = Number(v); if (Math.abs(n) >= 1000) return fmt.num(n / 1000, Math.abs(n) >= 100000 ? 0 : 1) + ' km'; return fmt.num(n, 0) + ' m'; },
  kg: function(v){ if (v == null || v === '' || isNaN(Number(v))) return '—'; const n = Number(v); return Math.abs(n) >= 1000 ? fmt.num(n / 1000, 1) + ' t' : fmt.num(n, 1) + ' kg'; },
  speed: function(v){ return v == null || v === '' || isNaN(Number(v)) ? '—' : fmt.num(v, 0) + ' m/s'; },
  pct: function(v){ return v == null || v === '' || isNaN(Number(v)) ? '—' : fmt.fixed(v * 100, 1) + '%'; },
  bytes: function(b){ if (b == null) return '—'; const u = ['B','KB','MB','GB']; let i = 0, n = Number(b); while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; } return n.toFixed(i ? 1 : 0) + ' ' + u[i]; },
  date: function(ts){ if (ts === null || ts === undefined || ts === '') return '—'; try { var s = String(ts); if (/^[0-9]+(\.[0-9]+)?$/.test(s)) { var n = Number(s); if (n < 1e12) n *= 1000; var d1 = new Date(n); if (!isNaN(d1.getTime())) return d1.toLocaleString('zh-CN', { hour12: false }); } var iso = s.indexOf('T') >= 0 ? s : s.replace(' ', 'T'); var d2 = new Date(iso); if (!isNaN(d2.getTime())) return d2.toLocaleString('zh-CN', { hour12: false }); return s; } catch (e) { return String(ts); } },
  ago: function(ms){ const s = Math.floor((Date.now() - ms) / 1000); if (s < 5) return '刚刚'; if (s < 60) return s + ' 秒前'; if (s < 3600) return Math.floor(s / 60) + ' 分钟前'; return Math.floor(s / 3600) + ' 小时前'; }
};
function countryFlag(c) {
  const map = {'美国':'🇺🇸','德国':'🇩🇪','苏联':'🇷🇺','俄罗斯':'🇷🇺','英国':'🇬🇧','日本':'🇯🇵','中国':'🇨🇳','法国':'🇫🇷','意大利':'🇮🇹','瑞典':'🇸🇪','以色列':'🇮🇱','韩国':'🇰🇷','南非':'🇿🇦','芬兰':'🇫🇮','挪威':'🇳🇴','荷兰':'🇳🇱','瑞士':'🇨🇭','罗马尼亚':'🇷🇴','匈牙利':'🇭🇺','巴西':'🇧🇷','阿根廷':'🇦🇷','希腊':'🇬🇷','加拿大':'🇨🇦','澳大利亚':'🇦🇺','多国':'🌐','通用':'🌐'};
  return map[c] || '🏳️';
}
function kindIcon(kind) {
  if (kind === '坦克') return 'tank';
  if (kind === '舰船') return 'ship';
  if (kind === '飞机' || kind === '直升机' || kind === '飞行器') return 'plane';
  return 'box';
}
function kindClass(kind) { return kind === '坦克' ? 'tank' : kind === '舰船' ? 'ship' : (kind === '飞机' || kind === '直升机' || kind === '飞行器') ? 'air' : ''; }

/* ------------------------------ theme ------------------------------ */
const THEME_KEY = 'wtddl-theme';
function currentTheme() {
  try { return localStorage.getItem(THEME_KEY) === 'firefly' ? 'firefly' : 'dark'; } catch (e) { return 'dark'; }
}
function applyTheme(theme, persist) {
  theme = theme === 'firefly' ? 'firefly' : 'dark';
  document.documentElement.dataset.theme = theme;
  if (persist) { try { localStorage.setItem(THEME_KEY, theme); } catch (e) {} }
  const btn = document.getElementById('themeToggle');
  if (btn) btn.title = theme === 'firefly' ? t('切换到暗色主题') : t('切换到 Firefly 亮色主题');
  document.documentElement.style.colorScheme = theme === 'firefly' ? 'light' : 'dark';
}
function toggleTheme() {
  applyTheme(currentTheme() === 'firefly' ? 'dark' : 'firefly', true);
  toast(currentTheme() === 'firefly' ? t('已切换到 Firefly 主题') : t('已切换到暗色主题'), 'ok');
}
function initTheme() {
  applyTheme(currentTheme(), false);
  const btn = document.getElementById('themeToggle');
  if (btn) btn.addEventListener('click', toggleTheme);
}

