# War Thunder CDK 中文工作台 · WarThunderDDL

> 用 **C++/CLI + WebView2** 重写的 War Thunder CDK 中文工作台。  
> 界面参考 **WinUI 3 / Fluent Design**，默认字体为「有爱魔兽圆体-M」。

[![GitHub](https://img.shields.io/badge/GitHub-snowfish2871%2Fwarthunderddl-181717?logo=github)](https://github.com/snowfish2871/warthunderddl)
[![Release](https://img.shields.io/badge/Release-v2.1.2-4f8cff)](https://github.com/snowfish2871/warthunderddl/releases)
[![License: GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-3da639)](LICENSE)
[![.NET](https://img.shields.io/badge/.NET-10.0-512BD4?logo=dotnet)](https://dotnet.microsoft.com/)
[![WebView2](https://img.shields.io/badge/WebView2-Edge-0f6cbd?logo=microsoftedge)](https://developer.microsoft.com/microsoft-edge/webview2/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4?logo=windows)](https://www.microsoft.com/windows)

**仓库地址**：<https://github.com/snowfish2871/warthunderddl>  
**问题反馈**：<https://github.com/snowfish2871/warthunderddl/issues>  
**下载发布**：<https://github.com/snowfish2871/warthunderddl/releases>

---

## 目录

- [项目简介](#项目简介)
- [界面预览](#界面预览)
- [功能特性](#功能特性)
- [数据覆盖](#数据覆盖)
- [系统要求](#系统要求)
- [下载与安装](#下载与安装)
- [首次使用](#首次使用)
- [页面说明](#页面说明)
- [导出格式与目录](#导出格式与目录)
- [游戏数值与弹药库](#游戏数值与弹药库)
- [中文注入](#中文注入)
- [配置与缓存](#配置与缓存)
- [从源码构建](#从源码构建)
- [打包](#打包)
- [项目架构](#项目架构)
- [目录结构](#目录结构)
- [数据安全与免责声明](#数据安全与免责声明)
- [账号安全与官方沟通记录](#账号安全与官方沟通记录)
- [常见问题](#常见问题)
- [版本历史](#版本历史)
- [参与贡献](#参与贡献)
- [许可证与致谢](#许可证与致谢)

---

## 项目简介

WarThunderDDL（War Thunder CDK 中文工作台）是一个面向 **War Thunder CDK** 的现代化中文前端。它把旧版 C# 工作台的全部能力用 **C++/CLI + .NET 10 + WebView2** 重新实现，并把资产浏览、模型/地图导出、UE5 导入、游戏内数值查询整合到一个界面中；2.1 起还加入官方风格载具科技树、涂装工坊与主题切换。

主要目标：

- **全中文**：界面、资产类型、载具分类、弹药/装甲字段均提供中文标签。
- **现代 UI**：Fluent / WinUI 3 风格暗色界面，自绘标题栏、圆角卡片、流畅动效。
- **真实数据**：资产目录、弹药索引、载具数值全部直接解析游戏与 CDK 文件。
- **不修改游戏本体**：只读游戏客户端；中文注入只作用于 CDK 查看器/编辑器进程。首次注入会在 CDK 字体目录部署中文字体（原字体备份为 `*.ttf.orig`）。
- **开箱即用**：内置 Python 运行时、导出器、Blender 插件与中文注入组件。

---

## 界面预览

### 总览


![总览](docs/screenshots/home.png)

### 资源与导出

浏览约 18.8 万条 Dagor 资产，按关键字、类别、国家、类型筛选，右侧查看详情并导出。

![资源与导出](docs/screenshots/assets.png)

### 数值资料

载具、装甲、武器、弹药、导弹、炸弹、雷达、APS 等 7 个页签。

![数值资料](docs/screenshots/stats.png)

### 地图导出

选择 162 张关卡之一，导出的地形、全部物件库与天气光照。

![地图导出](docs/screenshots/maps.png)

### 弹药库

2,441 条炮弹/导弹/炸弹，可按国家筛选或直接搜索名称、武器、BLK。

![弹药库](docs/screenshots/munitions.png)

### 科技树

按国家与机种还原官方研发树，载具图标直接使用游戏内预览图。

![科技树](docs/screenshots/tech-tree.png)

### 载具详情

点击科技树卡片查看大图预览、等级/国家/机种信息，并可跳转数值资料或导出涂装模板。

![载具详情](docs/screenshots/tech-detail.png)

### 涂装工坊

浏览 `UserSkins` 中的全部涂装，导入自定义涂装文件夹，或从任意载具导出带贴图的可编辑涂装模板。

![涂装工坊](docs/screenshots/skins.png)

### Firefly 主题

标题栏可一键切换暗色 WinUI 3 与 Firefly 亮色主题，选择会保存在本地。

![Firefly 主题](docs/screenshots/theme-firefly.png)

### 设置

路径、语言、中文注入、环境检查与缓存状态。

![设置](docs/screenshots/settings.png)

### 关于与日志

版本、运行环境、组件、完整日志，以及 GitHub 仓库 / Issues / Releases 入口。

![关于与日志](docs/screenshots/about.png)

---

## 功能特性

### 工作台

- **总览**：资产与弹药索引状态、Python 后端状态、环境检查、快速入口、工具启动、资产构成统计。
- **资源与导出**：18.8 万资产目录；关键字/类别/国家/类型组合筛选；分页表；右侧详情；导出 Blender / OBJ / UE5。
- **地图导出**：162 张关卡；地形粗网格 + 全部物件库 + 天气光照；可调物件模式、每类实例上限、最少实例数；支持导出天气 JSON。
- **批量导出**：多选模型、多选关卡；统一 LOD/贴图/完全体/天气/输出目录；实时进度、逐项日志、可取消。
- **数值资料**：载具与装甲、武器与炮弹、导弹与炸弹、雷达与 RWR、主动防御 APS、挂载预设、全部原始数据。
- **弹药库**：2,441 条弹药；国家/类型筛选；名称/武器/BLK 搜索；完整字段详情弹窗。
- **科技树**：按国家与机种（陆军、直升机、航空、海军、海防艇）还原官方研发树；游戏内 `.avif` 预览图作为载具图标；7 列研发线、等级徽标、文件夹组、名称/ID 搜索与详情弹窗。
- **涂装工坊**：浏览 `UserSkins` 全部涂装；导入自定义涂装文件夹；从载具导出默认涂装模板（全部贴图 + 可编辑 `.blk`）。
- **数值对比**：左右任选资产，逐字段比较，颜色标记高低与文本差异。
- **设置 / 首次设置**：自动探测游戏、CDK、Blender、UE5、IDA、x64dbg、Python；中英切换；中文注入开关；CDK 检查。
- **工具启动**：资产查看器、关卡编辑器、任务编辑器、Blender、IDA 8.3、x64dbg 一键启动。
- **GitHub 集成**：侧栏与「关于」页均可直接打开仓库、Issues、Releases。

### 界面

- 自绘无边框窗口、DWM 圆角、原生 8px 边缘缩放。
- 实时标题栏：`.NET 版本 · Python 版本 · 游戏版本`。
- 左侧「已关联环境」卡片：路径、运行时版本、CDK 版本与当前语言。
- 暗色 Fluent 主题与 Firefly 亮色主题，标题栏一键切换并记住选择。
- 卡片、开关、表格、Toast、模态框、进度与日志。
- 中英双语界面（默认中文），首次启动提供分步向导。

### 导出

- **Blender `.blend`**：按部件分组、材质、贴图、天气光照；可直接编辑或做动画。
- **OBJ + MTL**：通用交换格式，带贴图。
- **UE5**：生成 FBX + PNG 贴图，调用 `UnrealEditor-Cmd` 导入 StaticMesh；可选自动创建关卡。
- **地图**：Dagor 地形 + 物件库 + 天气；Y-up 场景转换、实例矩阵解析。
- 失败项自动跳过并记录原因，不中断批量任务。

---

## 数据覆盖

| 数据 | 规模 | 来源 |
| --- | --- | --- |
| 资产目录 | **188,122** 条 | CDK `content` 多资源根扫描 |
| 可导出资产 | **30,774** 条 | 资产目录中的模型/动画/碰撞等 |
| 地图关卡 | **162** 张 | `levels/*.bin` 与关卡配置 |
| 弹药索引 | **2,441** 条 | `gamedata/weapons`、`gamedata/units` |
| 天气预设 | **13** 组 | `weather_preset*.blk` 与关卡 environment 配置 |
| 载具预览图 | 按需提取 | `ui/tex.vromfs.bin` 中的 `.avif` 预览图 |
| 本机涂装 | 动态扫描 | War Thunder `UserSkins` 目录 |
| 单位国家 | 3,000+ 单位 | `char.vromfs.bin` 的 `config/unittags.blk` |

数值资料支持：载具参数、装甲部位与等效厚度、武器、炮弹（穿深/引信/后效/跳弹/二次破片）、导弹（制导/GNSS/人在回路/抗干扰/推力/射程/导引头）、炸弹、雷达/RWR/MAW/LWS/HMD、主动防御 APS、ECM、挂载预设与原始 BLK 字段。

---

## 系统要求

| 项目 | 要求 |
| --- | --- |
| 操作系统 | Windows 10 1903+ / Windows 11，64 位 |
| 运行时 | [.NET 10 Desktop Runtime](https://dotnet.microsoft.com/download/dotnet/10.0)（`Microsoft.WindowsDesktop.App` 10.0） |
| 浏览器组件 | [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)（Win10/11 通常已预装） |
| 可选 | War Thunder 本体 + WarThunderCDK（资产浏览、地图导出、编辑器） |
| 可选 | Blender、Unreal Engine 5、IDA、x64dbg（仅对应功能需要） |
| 磁盘 | 安装后约 85 MB；导出文件另计 |
| 安装位置 | `%LOCALAPPDATA%\Programs\WarThunderDDL`（当前用户，无需管理员权限） |

> MSI 会把程序安装到当前用户目录，配置、缓存和导出文件默认也写在这里，不需要手动解压到可写目录。

---

## 下载与安装

### 安装包（MSI）

从 [Releases](https://github.com/snowfish2871/warthunderddl/releases) 下载 `WarThunderDDL_v2.1.2.msi`，双击后按向导安装。

- 安装到当前用户目录：`%LOCALAPPDATA%\Programs\WarThunderDDL`，无需管理员权限。
- 自动创建**桌面快捷方式**和**开始菜单 → WarThunderDDL**。
- 在 Windows「设置 → 应用」或「控制面板 → 程序和功能」中卸载。
- 安装包已包含程序本体、前端资源、内置 Python、导出器、Blender 插件、中文注入组件与 WebView2 托管依赖。

安装后启动：

- 双击桌面快捷方式；
- 或从开始菜单打开 **WarThunderDDL**；
- 或直接运行安装目录下的 `WarThunderDDL.exe`。

> 发布页只提供 MSI 安装包；不再提供便携 zip。需要绿色版可参考 [从源码构建](#从源码构建) 自行生成目录。

### 源码包

下载 `WarThunderDDL_v2.1.2_src.zip`，用 Visual Studio 打开根目录的 `WarThunderDDL.sln` 即可构建。源码包不包含构建产物、内置 Python 运行时和中文注入二进制，详见 [从源码构建](#从源码构建)。

---

## 首次使用

1. 从桌面快捷方式或开始菜单启动 `WarThunderDDL`。
2. 首次启动自动弹出「首次使用设置」：
   - **游戏目录**：选择 War Thunder 安装目录（其中应包含 `WarThunderCDK` 文件夹）
   - **CDK 目录**：通常为游戏目录下的 `WarThunderCDK`
   - **Blender / UE5 / IDA / x64dbg**：按需选择，可点「自动检测」
3. 点「检测 CDK」确认 `dagor_cdk/windows-x86_64/assetViewer2-dev.exe` 与 `application.blk` 存在。
4. 点「保存并启动」。
5. 首次加载资产目录约 10 秒；建立完整缓存可能需要更久，之后会直接读取缓存。

配置保存到安装目录下的 `config/settings.ini`，不会写系统目录。

---

## 页面说明

### 总览

- 资产总数、弹药索引、后端状态、环境状态四张统计卡。
- 「快速开始」：资源与导出、地图导出、批量导出、数值资料、弹药库、设置。
- 「工具启动」：资产查看器、关卡编辑器、任务编辑器、Blender、IDA、x64dbg。
- 「资产构成」「环境诊断」「最近活动」。

### 资源与导出

- 关键字支持资产名与包路径；类别/国家/类型组合筛选。
- 单击行查看右侧详情；双击直接导出 Blender。
- 导出选项：LOD、贴图、外部贴图目录、完全体（含内构 / X-Ray）、同时生成关卡、UE5 工程。
- 默认输出到 `<工具目录>/exports`。

### 地图导出

- 选择关卡后导出地形粗网格 + 全部物件库。
- 天气可按关卡配置自动检测，也可手动指定。
- 物件数量、每类实例上限、最少实例数可控制规模。
- 输出：`exports/地图/<关卡>.blend` + `<关卡>_terrain.obj`，含贴图与天气 JSON。

### 批量导出

- 左侧多选模型，右侧多选关卡。
- 统一设置 LOD、贴图、完全体、天气、输出目录。
- 实时进度、逐项日志、可取消。
- 模型输出：`exports/批量导出/模型/<名称>/<名称>.blend`
- 地图输出：`exports/批量导出/地图/<关卡>/<关卡>.blend`

### 数值资料

从资源页选一个载具后点「查看游戏数值」进入。页签包括：

- **载具与装甲**：类型、重量、速度、发动机、乘员、装甲部位与等效厚度。
- **武器与炮弹**：武器、弹种、初速、质量、口径、穿深、引信、后效、跳弹角、二次破片。
- **导弹与炸弹**：制导、GNSS、人在回路、抗干扰、推力、射程、导引头、战斗部。
- **雷达与 RWR**：雷达型号、波段、探测/跟踪距离、扫描模式、MAW/LWS、数据链。
- **主动防御 / APS**：拦截角度、反应时间、装填、备弹、可拦截目标。
- **挂载预设**、**全部数据**。
- 支持「复制全部数值」「打开数值文件」「对比」。

### 弹药库

- 按国家筛选，或输入 `AIM-120`、`PL-12`、`M829`、`R-77` 等名称/武器名/BLK。
- 表格显示类型、国家、制导、射程、战斗部、质量等摘要。
- 双击或「查看详情」打开完整 BLK 字段（原始字段名 + 中文标签）。

### 科技树

- 按国家与机种切换：陆军、直升机、航空、海军、海防艇；没有对应机种的国家会自动禁用不可用页签。
- 7 条研发线按等级 I–VIII 排列；文件夹组显示子节点数量，并取第一个带预览图的子节点作为封面。
- 载具图标来自游戏内 `ui/tex.vromfs.bin` 的 `.avif` 预览图，首次加载会提取到 `<CDK>/cache/previews`。
- 支持按载具名称、ID 或 unit 搜索；点击卡片打开详情，可直接「查看数值资料」或「导出涂装模板」。
- 游戏数据不含 BR，卡片徽标显示等级而不是 BR。

### 涂装工坊

- 读取 War Thunder `UserSkins` 目录，显示涂装名、对应载具、贴图数量与总大小。
- 「导入涂装文件夹」会把所选文件夹复制到 `UserSkins`，重名时自动追加 `_2`、`_3`。
- 「导出默认涂装模板」输入载具 unit（例如 `germ_leopard_2av`），会导出该载具全部贴图与可编辑的 `.blk`。
- 涂装详情列出替换贴图条目与文件列表；支持直接打开 `UserSkins` 或从详情再次导出模板。
- 游戏支持的皮肤格式取决于载具与皮肤本身，常见为 DDS，也兼容 PNG / TGA / JPG。

### 主题

- 标题栏右上角一键切换「暗色 WinUI 3」与「Firefly 亮色」。
- 选择保存在 WebView2 本地存储中，下次启动自动恢复；首次启动默认暗色。

### 数值对比

- 在数值资料页点「对比」，或从侧栏进入后选择左右资产。
- 逐字段比较载具参数、弹药、导弹、炸弹。
- 绿色：右侧数值更高；红色：更低；蓝色：文本/类型不同或只在一侧存在。

### 设置 / 首次设置

- 路径：游戏、CDK、Blender、UE5、IDA、x64dbg、Python、默认输出目录、UE5 工程。
- 语言：中文 / English。
- 中文注入开关（默认开启）。
- 自动检测、检测 CDK、保存设置、打开输出目录。
- 环境信息与缓存状态。

### 关于与日志

- 版本、运行时、工具根目录、配置路径、游戏/CDK/Blender/UE 路径。
- 组件列表、完整运行日志、清空/复制日志。
- GitHub 仓库、Issues、Releases 快捷入口。

---

## 导出格式与目录

| 目标 | 说明 |
| --- | --- |
| Blender `.blend` | 按部件分组、贴图、材质、天气光照；可直接编辑或做动画 |
| OBJ + MTL | 通用交换格式，带贴图 |
| UE5 | FBX + PNG 贴图，调用 `UnrealEditor-Cmd` 导入为 StaticMesh；可选创建关卡 |
| 地图 | 地形 + 物件库 + 天气；Dagor 场景 Y-up 转换 |

默认目录：

```text
<工具目录>/exports/
├─ <模型>.blend / <模型>_0.obj / <模型>_0.mtl
├─ dmf/<模型>_0.dmf
├─ 地图/<关卡>.blend
├─ 地图/<关卡>_terrain.obj
└─ 批量导出/
   ├─ 模型/<名称>/<名称>.blend
   └─ 地图/<关卡>/<关卡>.blend
```

导出日志会写入页面「最近活动」或「关于与日志」；失败项会跳过并保留原因。

---

## 游戏数值与弹药库

数值解析直接读取游戏 `aces.vromfs.bin` / `char.vromfs.bin` 中的 BLK：

- 单位：`gamedata/units/tankmodels`、`ships`、`flightmodels`。
- 武器：`gamedata/weapons/{groundmodels_weapons,rocketguns,bombguns,containers}`。
- 飞行性能：`gamedata/flightmodels/{fm,weaponPresets,performance}`。
- 传感器：`gamedata/sensors`。
- 伤害模型：`gamedata/damage_model`。
- 国家标签：`char.vromfs.bin` 的 `config/unittags.blk`。

弹药库索引缓存在 `<CDK>/cache/munition_index.json`；首次构建需要扫描约 4,600 个武器 BLK，耗时约 1–2 分钟，之后直接加载。

---

## 中文注入

设置 → 中文注入（默认开启）。启动资产查看器/关卡编辑器/任务编辑器时：

- 若 `tools/inject/injector.exe` 与 `tools/inject/cdktrans.dll` 存在，会以挂起方式启动并注入 DLL；
- 启动前会把 `tools/inject/cjk.ttf` 部署到 CDK 字体目录（`dagor_cdk/commonData/fonts` 下的 `roboto-regular.ttf`、`roboto-bold.ttf`、`jetbrains-mono-nl-regular.ttf`）；首次替换时把原字体备份为 `*.ttf.orig`。任务编辑器依赖该字体文件显示中文，资产查看器还会由 DLL 在内存中替换字体；
- 否则以普通模式启动，不影响程序本身；
- `dict.tsv` / `phrases.tsv` 可在 `tools/inject` 下自行补充词条。

中文注入只作用于 CDK 进程，不改动 `assetViewer2-dev.exe` / `daEditor3x-dev.exe` 文件本身；字体部署只修改 CDK 工具目录的字体文件，并保留原始备份。

---

## 配置与缓存

| 内容 | 位置 |
| --- | --- |
| 配置 | `<工具目录>/config/settings.ini` |
| 资产目录缓存 | `<CDK>/cache/asset_catalog.json` |
| 弹药索引 | `<CDK>/cache/munition_index.json` |
| 批量任务临时文件 | `<工具目录>/cache/batch/` |
| 默认导出目录 | `<工具目录>/exports/` |
| WebView2 用户数据 | `<工具目录>/config/WebView2/` |

> 如果工具目录不可写，配置会回退到程序目录下的 `config`。建议不要把工具放在受保护目录。

---

## 从源码构建

源码包 `WarThunderDDL_v2.1.2_src.zip` 可直接用 Visual Studio 打开根目录的 `WarThunderDDL.sln`。

### 环境

- Visual Studio 2022/2026，安装 **C++ 桌面开发**、**.NET 桌面开发**、**C++/CLI 支持**；
- .NET 10 SDK；
- Windows 10/11 SDK；
- WebView2 托管依赖已随 `third_party/webview2` 提供。

### 用 Visual Studio

1. 打开 `WarThunderDDL.sln`；
2. 启动项目已设为 `WarThunderDDL.Host`，配置选 `Release | x64`（`Debug | x64` 也可）；
3. 按 F5 运行。

`WarThunderDDL.Host.csproj` 的 `StageRuntime` 目标会在构建后把 `assets/web`、`backend`、`tools`、`third_party/webview2/WebView2Loader.dll`、字体复制到输出目录，因此可直接调试运行。

### 命令行

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ./build.ps1
```

或：

```powershell
& "$env:ProgramFiles\Microsoft Visual Studio\18\Community\MSBuild\Current\Bin\MSBuild.exe" .\WarThunderDDL.sln /p:Configuration=Release /p:Platform=x64 /v:m /nologo
```

产物：`build/app/WarThunderDDL.exe`。

### 生成 MSI 安装包

解决方案中的 `setup/WarThunderDDL.Setup.vdproj` 是 Visual Studio Setup Project（需要安装 **Microsoft Visual Studio Installer Projects** 扩展）。在 Visual Studio 中右键 Setup 项目 → **生成**，或使用：

```powershell
& "$env:ProgramFiles\Microsoft Visual Studio\18\Community\Common7\IDE\devenv.com" .\setup\WarThunderDDL.Setup.vdproj /Build Release
```

生成结果：`dist\WarThunderDDL_v2.1.2.msi` 与启动引导 `dist\setup.exe`。

> 生成 MSI 前需先运行 `build.ps1`，并确认 `build/app/tools/python` 与 `build/app/tools/inject` 已就位。源码仓库不包含这两项二进制运行时：可从已安装版本或二进制发布包复制；缺少时 `package.ps1` 会明确报错。

### 源码包说明

- 包含：全部 C++/CLI 与 C# 源码、`WarThunderDDL.sln`、`assets/web`（含梗图与字体）、`backend/ddl_backend.py`、`tools/exporter`、`tools/blender_addon`、`third_party/webview2`、`docs/screenshots`、`README.md`、`LICENSE`。
- 不包含：构建产物、`tools/python` 运行时、`tools/inject` 二进制、测试工程、`build`/`dist`。

需要完整体验二进制功能时，请把二进制包中的 `tools/python` 与 `tools/inject` 复制到源码构建输出目录，或直接使用二进制包。

---

## 打包

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ./package.ps1      # MSI 安装包
powershell -NoProfile -ExecutionPolicy Bypass -File ./package-src.ps1  # 纯源码包
```

产物：

- `dist/WarThunderDDL_v2.1.2.msi`（安装包，自动生成桌面与开始菜单快捷方式）
- `dist/WarThunderDDL_v2.1.2_src.zip`（可用 VS 直接打开）

---

## 项目架构

```text
┌─────────────────────────────────────────────────────────────┐
│  Web UI (HTML / CSS / JS)  ·  WinUI3 风格                    │
│  总览 / 资源 / 地图 / 批量 / 科技树 / 数值 / 弹药 / 涂装 / 设置 / 关于 │
└───────────────▲───────────────────────────────┬─────────────┘
                │ window.chrome.webview          │ postMessage
                │ (JSON 消息 {id, method, params})│
┌───────────────┴───────────────────────────────▼─────────────┐
│  WarThunderDDL.Core.dll  (C++/CLI)                           │
│  MainForm / WebView2 / 桥接 / 配置 / 路径 / 进程 / 注入       │
│  JobManager：启动 exporter 并流式转发 stdout/stderr           │
└───────────────▲───────────────────────────────┬─────────────┘
                │ JSON-Line stdin/stdout         │ 子进程
┌───────────────┴───────────────────────────────▼─────────────┐
│  ddl_backend.py  ·  资产目录 / 数值 / 弹药 / 关卡 / 天气     │
│  export_dag.py   ·  DMF / Blender / OBJ / UE5 / batch        │
└─────────────────────────────────────────────────────────────┘
```

- 前端：原生 HTML/CSS/JS，无框架，虚拟主机 `warthunderddl.local` 映射到 `assets/web`。
- 桥接：JS 发送 `{id,method,params}`；C++ 返回 `{id,ok,data}` 或 `{id,ok,error}`；事件以 `{event,...}` 推送。
- 后端：常驻 Python 进程，逐行 JSON；导出任务由 C++ `JobManager` 启动脚本并流式转发日志。
- 打包：`build.ps1` 构建 Core + Host 并 staging；`package.ps1` 调 Setup Project 生成 MSI；`package-src.ps1` 生成纯源码 zip。

---

## 目录结构

```text
setup/WarThunderDDL.Setup.vdproj  Visual Studio Setup Project（生成 MSI）
WarThunderDDL.exe            启动器（.NET 10 WinForms host）
WarThunderDDL.dll            C# 薄宿主
WarThunderDDL.Core.dll       C++/CLI 核心（窗口 / WebView2 / 桥接 / 任务 / 注入）
Microsoft.Web.WebView2.*     WebView2 托管程序集
WebView2Loader.dll           WebView2 原生加载器
Ijwhost.dll                  C++/CLI 运行时宿主
assets/web/                  HTML / CSS / JS / 梗图 / 字体
backend/ddl_backend.py       Python JSON-Line 后端（资产/数值/弹药/关卡）
tools/exporter/              Dagor 导出器（export_dag.py、Blender 构建脚本）
tools/blender_addon/         Blender DAE/DMF 导入插件
tools/inject/                中文注入 DLL 与注入器
tools/python/                内置 Python 运行时
docs/screenshots/            README 截图
LICENSE                      GPL-3.0
```

---

## 数据安全与免责声明

- 工具**只读** War Thunder 游戏本体，不会修改、删除或替换游戏客户端文件。
- 不读取游戏内存，不注入游戏进程；中文注入只作用于 CDK 查看器/编辑器。
- 首次启动中文注入时，会把 `cjk.ttf` 部署到 `WarThunderCDK/dagor_cdk/commonData/fonts/`（原字体备份为 `*.ttf.orig`），仅影响 CDK 工具目录，用于让 CDK 界面显示中文。
- 导出的模型、贴图、数值仅用于学习、研究与个人创作；请勿重新分发游戏资源。
- War Thunder、WarThunderCDK、Dagor Engine 版权归 **Gaijin Entertainment** 所有。
- 本项目与 Gaijin Entertainment 无关联，未获其官方背书。

---

## 账号安全与官方沟通记录

本项目在开发与测试期间进行了大量资产读取、模型与地图导出、CDK 启动和中文注入测试；测试账号累计进行了约一个半月的正常游玩。截至 v2.1.2，未出现账号封禁、限制或处罚。工具只读游戏文件，中文注入只作用于 WarThunderCDK 的查看器/编辑器进程，不修改游戏客户端。

但需要明确：**上述测试结果不构成 Gaijin 的官方许可，也不能理解为“绝对不会封禁”的保证。** 从公开的最终用户协议（EULA / User Agreement）文本看，没有条款明确允许或明确禁止“只读解析游戏文件 + 向 CDK 工具进程注入中文 DLL”这一具体行为；官方客服回复则援引用户协议称“修改游戏客户端文件被禁止，可能导致永久封禁”，同时说明任何 mod 的安装风险由玩家自行承担，官方不会为第三方工具提供咨询或背书。

因此，是否使用本项目、以及在什么范围内使用，请自行判断并承担风险；建议优先使用 Gaijin 官方 CDK 与官方社区内容。

[![Gaijin 客服沟通记录](docs/screenshots/gaijin-support.png)](docs/screenshots/gaijin-support.png)

<sub>截图：2026-11-22 至 2026-11-27 与 Gaijin Customer Support 的沟通记录。点击查看原图。</sub>

---

## 常见问题

**启动白屏 / 提示缺少 WebView2**  
安装 [Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) 后重试；Win10 旧版本可能未预装。

**提示缺少 .NET 运行时**  
安装 .NET 10 **Desktop** Runtime（x64），不要只装 ASP.NET Core Runtime。

**首次加载很慢**  
首次需要扫描 CDK 的 `content` 资源并建立缓存（约 10 秒起，视磁盘与资源数量而定）。之后启动会直接读缓存。

**导出提示 Permission denied**  
默认安装目录和默认导出目录都在当前用户目录下，通常可直接写入；如果手动把输出目录改到受保护目录（例如 `Program Files` 或游戏安装目录），请换回用户目录（如「文档」）再试。

**启动编辑器没有中文**  
确认设置中「中文注入」已开启，且 `tools/inject/cdktrans.dll`、`injector.exe`、`dict.tsv`、`cjk.ttf` 存在；工作台启动前会自动把 `cjk.ttf` 部署到 CDK 字体目录。若提示无法写入 CDK 字体目录，请给该目录写权限或手动复制字体并保留 `.orig` 备份。部分 CDK 版本 RVA 不同，需要重新编译 hook。

**找不到 CDK / 编辑器**  
在设置中重新选择游戏目录与 CDK 目录，点「检测 CDK」。CDK 目录下应存在 `dagor_cdk/windows-x86_64/assetViewer2-dev.exe` 与 `application.blk`。

**地图导出后模型悬空 / 错位**  
地图使用 Dagor Y-up 场景，地形与物件实例分别解析；请使用最新版本，导出时不要修改「物件数量」为 0。

**弹药库为空**  
首次需要构建弹药索引（约 1–2 分钟）。在弹药库点「建立 / 重建索引」，完成后重试。

**Python 后端未连接**  
确认 `tools/python/python.exe` 与 `backend/ddl_backend.py` 存在；打包版已内置。可在「关于与日志」查看错误日志。

**如何反馈问题**  
请在 [Issues](https://github.com/snowfish2871/warthunderddl/issues) 中附上：版本号、Windows 版本、复现步骤、`config/settings.ini`（隐去隐私路径）与日志。

---

## 版本历史

### v2.1.2

- 修复中文注入后界面显示黑色菱形问号（tofu）的问题：安装包补带 `cjk.ttf`。
- 启动注入前自动把 `cjk.ttf` 部署到 CDK 字体目录（首次备份原字体为 `*.ttf.orig`），修复任务编辑器/关卡编辑器中文不显示。
- 注入 DLL 支持对任意 TTF/OTF 字体重定向，并在内存字体加载时替换为 `cjk.ttf`，资产查看器无需替换 CDK 字体也可显示中文。
- CDK 检查新增 `cjk.ttf` 组件校验。

### v2.1.1

- 新增「隐藏载具」页面与工作台应用图标。

### v2.1.0

- 新增载具科技树：按国家与机种还原官方研发树，游戏内预览图作为图标，文件夹组、等级徽标、搜索与详情。
- 新增涂装工坊：浏览 / 导入 `UserSkins`，从载具导出带全部贴图与 `.blk` 的默认涂装模板。
- 新增 Firefly 亮色主题，标题栏一键切换并与暗色 WinUI 3 主题共存。
- 首页保留梗图轮播，整体界面更紧凑干净。
- 修复 `build.ps1` staging 时误删内置 `tools/python` 与 `tools/inject` 的问题。

### v2.0.3

- 新增 MSI 安装包（Visual Studio Setup Project），安装到当前用户目录，自动创建桌面与开始菜单快捷方式。
- 新增 GitHub 集成：侧栏与「关于」页可直接打开仓库、Issues、Releases。
- 标题栏显示 `.NET / Python / 游戏` 版本，侧栏显示 CDK 版本与全部已关联路径。
- 修复「关于」页链接点击报错、Python 版本在页面重载后丢失等问题。

### v2.0.2

- 首页纯图轮播、游戏版本同步。
- Visual Studio 解决方案与纯源码包。
- Python 版本回填与若干 UI 修复。

### v2.0.1

- 标题栏版本信息、战雷梗图首页、侧栏「已关联环境」卡片。
- 修复高 DPI 下导航被裁切。

### v2.0.0

- C++/CLI + WebView2 全新重写，功能对齐旧版 C# 工作台。
- 资产浏览、Blender/OBJ/UE5 导出、地图导出、批量导出、游戏数值、弹药库、数值对比。

---

## 参与贡献

欢迎提交 Issue 或 Pull Request：

1. Fork 仓库并创建分支：`git checkout -b feature/your-feature`；
2. 提交修改：`git commit -m "feat: ..."`；
3. 推送并创建 PR。

提交前请确保：

- `MSBuild WarThunderDDL.sln /p:Configuration=Release /p:Platform=x64` 通过；
- 前端改动通过 `node --check assets/web/js/*.js`；
- 不提交 `build/`、`dist/`、`config/`、`exports/`、`cache/` 与日志。

---

## 许可证与致谢

本项目使用 **GNU General Public License v3.0**，详见 [LICENSE](LICENSE)。

第三方组件：

- **WebView2**（Microsoft）— Edge 浏览器控件。
- **Dagor Asset Explorer** — Dagor DMF/DAE 解析参考。
- **WtFileUtils** — War Thunder vromfs 解析。
- **MinHook** — 中文注入 hook。
- 界面字体「有爱魔兽圆体-M」，字体来自网络，字体版权归原作者；随工具仅供本机预览使用，再分发请遵守字体授权。

特别感谢 War Thunder 社区与 CDK 工具链的所有贡献者。
感谢以下群友贡献账号和环境进行测试（排名不分先后）：
Blacktea、魈宝爆炒W、aaa长钉批发、阿梅立卡、清凛

---

**仓库**：<https://github.com/snowfish2871/warthunderddl>  
**版本**：2.1.2 · **构建**：C++/CLI + .NET 10 + WebView2 · **界面**：WinUI 3 / Fluent 风格
