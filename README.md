# War Thunder CDK 中文工作台 2.0

> 用 C++/CLI + WebView2 重写的 War Thunder CDK 中文前端。  
> 界面参考 WinUI 3 / Fluent Design，默认字体为「有爱魔兽圆体-M」。

本工具把旧版 C# 工作台的全部功能重新实现，并补充了更完整的资产浏览、Blender / UE5 导出、游戏内数值与弹药查询。

## 功能总览

- **总览**：环境状态、资产/弹药索引状态、快速入口、工具启动器，以及单图展示的战雷梗图轮播（每 15 秒自动换一张，点击图片可下一张）。
- **资源与导出**：浏览 18 万+ Dagor 资产；按类别/国家/类型/关键字筛选；导出 Blender（.blend）、OBJ、UE5。
- **地图导出**：162 张关卡；地形 + 全部物件库 + 天气光照；可调物件数量、每类实例上限、最少实例数。
- **批量导出**：多选模型 / 多选关卡，一次导出为 .blend，带进度、逐项日志、失败跳过。
- **数值资料**：载具与装甲、武器与炮弹、导弹与炸弹、雷达与 RWR、主动防御 APS、挂载预设、全部原始数据。
- **弹药库**：2,441 条炮弹/导弹/炸弹，可按国家筛选或直接搜索名称、武器、BLK，双击查看完整字段。
- **数值对比**：左右选择任意载具，对比载具参数、弹药、导弹、炸弹逐字段差异。
- **设置 / 首次设置**：自动探测游戏、CDK、Blender、UE5、IDA、x64dbg、Python；中英切换；中文注入开关。
- **工具启动**：资产查看器、关卡编辑器、任务编辑器、Blender、IDA 8.3、x64dbg 一键启动。
- **深色 Fluent UI**：自绘标题栏（实时显示 .NET / Python / 游戏 版本）、侧栏「已关联环境」卡片（全部已关联路径 + 版本 + 语言）、卡片、圆角、开关、表格、Toast、模态对话框。

## 环境要求

- Windows 10 1903+ / Windows 11，64 位。
- [.NET 10 Desktop Runtime](https://dotnet.microsoft.com/download/dotnet/10.0)（`Microsoft.WindowsDesktop.App` 10.0）。
- [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)（Win10/11 通常已自带）。
- 可选：War Thunder 本体与 WarThunderCDK（资产浏览、地图导出、编辑器启动需要）。
- 可选：Blender、UE5、IDA、x64dbg（仅对应功能需要）。

> 工具不会修改游戏本体文件。中文注入只对 CDK 的查看器/编辑器进程注入 `cdktrans.dll`，不改动 `assetViewer2-dev.exe` / `daEditor3x-dev.exe`。

## 快速开始

1. 解压 `WarThunderDDL_v2.0.2.zip` 到任意可写目录（不要放在 `Program Files` 下）。
2. 双击 `WarThunderDDL.exe`。
3. 首次启动会自动弹出「首次使用设置」：
   - 游戏目录：例如 `D:/SteamLibrary/steamapps/common/War Thunder`
   - CDK 目录：游戏目录下的 `WarThunderCDK`
   - Blender / UE5 / IDA / x64dbg 按需选择
   - 点「自动检测」可自动填充常见路径
4. 点「保存并启动」。首次加载资产目录约 10 秒；建立完整资产缓存可能需要更久，之后会直接读取缓存。

## 页面说明

### 总览
顶部是单图展示的战雷梗图（含两张动态 GIF），每 15 秒自动切换一张，点击图片可直接看下一张；不叠加文字、不显示侧边缩略图。下方显示资产目录、弹药索引、Python 后端、环境检查结果；再往下「工具启动」可直接拉起 CDK 编辑器、Blender、IDA 和 x64dbg。

### 资源与导出
- 搜索框支持资产名和包路径；类别/国家/类型可组合筛选。
- 单击一行查看右侧详情；双击可直接导出 Blender。
- 导出选项：LOD、贴图、外部贴图目录、完全体（含内构 / X-Ray）、同时生成关卡、UE5 工程。
- 输出目录默认为工具目录下的 `exports`，可在设置中修改。

### 地图导出
选择关卡后导出：
- 地形粗网格 + 关卡全部物件库；
- 天气根据关卡配置自动检测，也可手动指定；
- 物件数量 `全部物件`、每类实例上限、最少实例数可控制导出规模。
- 输出：`exports/地图/<关卡>.blend` + `<关卡>_terrain.obj`，并带贴图与天气 JSON。

### 批量导出
- 左侧多选模型，右侧多选关卡；
- 统一设置 LOD、贴图、完全体、天气、输出目录；
- 点击「开始批量导出」，页面会显示进度和逐项日志，可随时取消。
- 模型输出：`exports/批量导出/模型/<名称>/<名称>.blend`
- 地图输出：`exports/批量导出/地图/<关卡>/<关卡>.blend`

### 数值资料
从资源页选一个载具，点「查看游戏数值」进入。页签包括：
- **载具与装甲**：类型、重量、速度、发动机、乘员、装甲部位与等效厚度。
- **武器与炮弹**：武器、弹种、初速、质量、口径、穿深、引信、后效、跳弹角、二次破片。
- **导弹与炸弹**：制导、GNSS、人在回路、抗干扰、推力、射程、导引头、战斗部。
- **雷达与 RWR**：雷达型号、波段、探测/跟踪距离、扫描模式、MAW/LWS、数据链。
- **主动防御 / APS**：拦截角度、反应时间、装填、备弹、可拦截目标。
- **挂载预设**、**全部数据**。

### 弹药库
- 按国家筛选，或输入 `AIM-120`、`PL-12`、`M829`、`R-77` 等名称/武器名/BLK。
- 表格显示类型、国家、制导、射程、战斗部、质量等摘要。
- 双击或「查看详情」打开完整 BLK 字段（含原始字段名与中文标签）。

### 数值对比
- 在数值资料页点「对比」，或从侧栏进入后选择左右资产。
- 逐字段比较载具参数、弹药、导弹、炸弹；绿色表示右侧更高，红色表示更低，蓝色表示文本/类型不同或只在一侧存在。

## 导出格式

| 目标 | 说明 |
| --- | --- |
| Blender `.blend` | 按部件分组、贴图、材质、天气光照；可直接编辑或做动画 |
| OBJ + MTL | 通用交换格式，带贴图 |
| UE5 | 生成 FBX 与 PNG 贴图，调用 `UnrealEditor-Cmd` 导入为 StaticMesh；可选自动创建关卡 |
| 地图 | 地形 + 物件库 + 天气；Dagor 场景 Y-up 转换 |

导出日志会写入页面「最近活动」和工具目录日志中；失败项会跳过并保留原因。

## 中文注入

设置 → 中文注入 开关（默认开启）。启动资产查看器/关卡编辑器/任务编辑器时：
- 若 `tools/inject/injector.exe` 与 `tools/inject/cdktrans.dll` 存在，会以挂起方式启动并注入 DLL；
- 否则以普通模式启动，不影响程序本身。
- `dict.tsv` / `phrases.tsv` 可在 `tools/inject` 下自行补充词条。

## 缓存与配置

- 配置：`config/settings.ini`（工具目录下；不会写系统目录）。
- 资产目录缓存：`<CDK>/cache/asset_catalog.json`。
- 弹药索引：`<CDK>/cache/munition_index.json`。
- 导出默认目录：`<工具目录>/exports`。
- 缓存可在「设置 → 环境信息」查看大小和时间；资产/弹药页可重建索引。

## 目录结构

```
WarThunderDDL.exe            启动器（.NET 10 WinForms host）
WarThunderDDL.dll            C# 薄宿主
WarThunderDDL.Core.dll       C++/CLI 核心（窗口 / WebView2 / 桥接 / 任务 / 注入）
Microsoft.Web.WebView2.*     WebView2 托管程序集
WebView2Loader.dll           WebView2 原生加载器
Ijwhost.dll                  C++/CLI 运行时宿主
assets/web/                  HTML / CSS / JS 前端与字体
backend/ddl_backend.py       Python JSON-Line 后端（资产/数值/弹药/关卡）
tools/exporter/              Dagor 导出器（export_dag.py、Blender 构建脚本）
tools/blender_addon/         Blender DAE/DMF 导入插件
tools/inject/                中文注入 DLL 与注入器
tools/python/                内置 Python 运行时
```

## 从源码构建

源码包 `WarThunderDDL_v2.0.2_src.zip` 可直接用 Visual Studio 打开根目录的 `WarThunderDDL.sln`：

1. 用 VS 打开 `WarThunderDDL.sln`；
2. 启动项目已设为 `WarThunderDDL.Host`，配置选 `Release | x64`（`Debug | x64` 也可）；
3. F5 运行。`WarThunderDDL.Host.csproj` 的 `StageRuntime` 目标会在构建后把 `assets/web`、`backend`、`tools`、`third_party/webview2/WebView2Loader.dll` 与字体复制到输出目录。

> 纯源码包不含内置 Python 运行时与中文注入二进制（`tools/python`、`tools/inject`），也不含构建产物；需要开箱即用的完整功能请使用二进制包。源码包保留 `tools/exporter` 与 `tools/blender_addon` 的 Python 源码、`backend/ddl_backend.py`、全部 C++/CLI 与 C# 源码、WebView2 托管依赖。

需要：
- Visual Studio 2022/2026（含 C++ 桌面开发、.NET 桌面开发、C++/CLI 支持）
- .NET 10 SDK
- Windows 10/11 SDK

```powershell
cd D:/dshgowork/warthunderddl
powershell -NoProfile -ExecutionPolicy Bypass -File ./build.ps1
```

产物：`build/app/WarThunderDDL.exe`。也可以直接用 `MSBuild WarThunderDDL.sln /p:Configuration=Release /p:Platform=x64`。

## 打包

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ./package.ps1      # 二进制发布包
powershell -NoProfile -ExecutionPolicy Bypass -File ./package-src.ps1  # 纯源码包
```

产物：`dist/WarThunderDDL_v2.0.2.zip`（排除 config / exports / cache / 调试日志 / PDB）与 `dist/WarThunderDDL_v2.0.2_src.zip`（可用 VS 直接打开）。

## 常见问题

**启动白屏 / 提示缺少 WebView2**  
安装 Edge WebView2 Runtime 后重试；Win10 旧版本可能未预装。

**提示缺少 .NET 运行时**  
安装 .NET 10 Desktop Runtime（x64），不要只装 ASP.NET Core Runtime。

**首次加载很慢**  
首次需要扫描 CDK 的 `content` 资源并建立缓存（约 10 秒起，视磁盘与资源数量而定）。之后启动会直接读缓存。

**导出提示 Permission denied**  
把工具解压到用户可写目录，或把输出目录改到 `D:/` 下自己的文件夹；不要直接导出到游戏安装目录。

**启动编辑器没有中文**  
确认设置中「中文注入」已开启，且 `tools/inject/cdktrans.dll`、`injector.exe`、`dict.tsv` 存在；部分 CDK 版本 RVA 不同，需要重新编译 hook。

**找不到 CDK / 编辑器**  
在设置中重新选择游戏目录与 CDK 目录，点「检测 CDK」。CDK 目录下应存在 `dagor_cdk/windows-x86_64/assetViewer2-dev.exe` 与 `application.blk`。

## 说明与致谢

- War Thunder、WarThunderCDK、Dagor Engine 版权归 Gaijin Entertainment 所有。
- 本工具仅用于学习、研究与个人创作，不修改游戏本体，不分发游戏资源。
- 第三方组件：WebView2（Microsoft）、Dagor Asset Explorer、WtFileUtils、MinHook 等，遵循各自许可证。
- 界面字体「有爱魔兽圆体-M」由用户提供；字体版权归原作者，随工具仅供本机预览使用，再分发请遵守字体授权。

---

版本：2.0.2 · 构建：C++/CLI + .NET 10 + WebView2
