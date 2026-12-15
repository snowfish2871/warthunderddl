#include "MainForm.h"
#include "JsonUtil.h"

using namespace System;
using namespace System::Collections::Generic;
using namespace System::Diagnostics;
using namespace System::Drawing;
using namespace System::IO;
using namespace System::Text;
using namespace System::Text::Json;
using namespace System::Runtime::InteropServices;
using namespace System::Threading;
using namespace System::Threading::Tasks;
using namespace System::Windows::Forms;
using namespace Microsoft::Web::WebView2::Core;
using namespace Microsoft::Web::WebView2::WinForms;

namespace WarThunderDDL {

    ref class NativeMethods abstract sealed {
    public:
        [DllImport("user32.dll")]
        static bool ReleaseCapture();
        [DllImport("user32.dll")]
        static IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);
        [DllImport("dwmapi.dll")]
        static int DwmSetWindowAttribute(IntPtr hwnd, int attr, IntPtr value, int size);
    };

    static String^ JStr(JsonElement obj, String^ name, String^ def) {
        try {
            if (obj.ValueKind != JsonValueKind::Object) return def;
            JsonElement v;
            if (!obj.TryGetProperty(name, v)) return def;
            if (v.ValueKind == JsonValueKind::String) {
                String^ s = v.GetString();
                return s == nullptr ? def : s;
            }
            if (v.ValueKind == JsonValueKind::Null || v.ValueKind == JsonValueKind::Undefined) return def;
            return v.GetRawText();
        } catch (...) { return def; }
    }

    static bool JBool(JsonElement obj, String^ name, bool def) {
        try {
            if (obj.ValueKind != JsonValueKind::Object) return def;
            JsonElement v;
            if (!obj.TryGetProperty(name, v)) return def;
            if (v.ValueKind == JsonValueKind::True) return true;
            if (v.ValueKind == JsonValueKind::False) return false;
            if (v.ValueKind == JsonValueKind::String) {
                String^ s = v.GetString();
                return s != nullptr && (s->ToLower() == "true" || s == "1");
            }
            return def;
        } catch (...) { return def; }
    }

    static int JInt(JsonElement obj, String^ name, int def) {
        try {
            if (obj.ValueKind != JsonValueKind::Object) return def;
            JsonElement v;
            if (!obj.TryGetProperty(name, v)) return def;
            int n;
            if (v.TryGetInt32(n)) return n;
            String^ s = v.ToString();
            int r;
            if (Int32::TryParse(s, r)) return r;
            return def;
        } catch (...) { return def; }
    }

    static String^ FileInfoJson(String^ path) {
        try {
            if (!String::IsNullOrWhiteSpace(path) && File::Exists(path)) {
                return "{\"exists\":true,\"size\":" + (gcnew FileInfo(path))->Length.ToString() +
                    ",\"mtime\":" + JsonUtil::Quote(File::GetLastWriteTime(path).ToString("yyyy-MM-dd HH:mm:ss")) + "}";
            }
        } catch (...) { }
        return "{\"exists\":false}";
    }

    static String^ RuntimeJson(String^ cdkDir) {
        String^ dotnet = "";
        try { dotnet = Environment::Version->ToString(3); } catch (...) { }
        String^ game = "";
        try {
            if (!String::IsNullOrWhiteSpace(cdkDir)) {
                String^ gameRoot = Path::GetDirectoryName(cdkDir);
                array<String^>^ candidates = gcnew array<String^>{
                    Path::Combine(gameRoot, "win64", "aces.exe"),
                    Path::Combine(gameRoot, "win32", "aces.exe")
                };
                for each (String^ exe in candidates) {
                    if (File::Exists(exe)) {
                        game = FileVersionInfo::GetVersionInfo(exe)->FileVersion;
                        if (!String::IsNullOrWhiteSpace(game)) break;
                    }
                }
            }
        } catch (...) { }
        String^ cdk = "";
        String^ rev = "";
        try {
            if (!String::IsNullOrWhiteSpace(cdkDir)) {
                String^ stampDir = Path::Combine(cdkDir, "dagor_cdk", "windows-x86_64");
                if (Directory::Exists(stampDir)) {
                    array<String^>^ stamps = Directory::GetFiles(stampDir, "*-STAMP");
                    if (stamps->Length > 0) {
                        String^ txt = File::ReadAllText(stamps[0])->Trim();
                        array<Char>^ seps = gcnew array<Char>{ (Char)' ', (Char)'\t' };
                        array<String^>^ parts = txt->Split(seps, StringSplitOptions::RemoveEmptyEntries);
                        if (parts->Length >= 3) {
                            array<String^>^ months = gcnew array<String^>{ "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec" };
                            int mon = Array::IndexOf<String^>(months, parts[0]);
                            int day = 0, year = 0;
                            if (mon >= 0 && Int32::TryParse(parts[1], day) && Int32::TryParse(parts[2], year)) {
                                cdk = String::Format("{0:D4}.{1:D2}.{2:D2}", year, mon + 1, day);
                            }
                        }
                        int ri = txt->IndexOf("rev:");
                        if (ri >= 0) {
                            int end = txt->IndexOf((Char)')', ri);
                            rev = (end > ri ? txt->Substring(ri + 4, end - ri - 4) : txt->Substring(ri + 4))->Trim();
                        }
                    }
                }
            }
        } catch (...) { }
        return "{\"dotnet\":" + JsonUtil::Quote(dotnet) + ",\"game\":" + JsonUtil::Quote(game) + ",\"cdk\":" + JsonUtil::Quote(cdk) + ",\"cdkRev\":" + JsonUtil::Quote(rev) + "}";
    }

    MainForm::MainForm() {
        cfg = AppConfig::Load();
        jobs = gcnew JobManager(this);
        backend = gcnew BackendClient(this, Paths::ToolRoot());
        navReady = false;
        backendStarted = false;
        pendingJs = gcnew System::Collections::Generic::List<String^>();
        BuildUi();
        web->EnsureCoreWebView2Async(nullptr)->ContinueWith(gcnew Action<Task^>(this, &MainForm::OnWebReady));
        FormClosing += gcnew FormClosingEventHandler(this, &MainForm::OnFormClosingInternal);
    }

    void MainForm::BuildUi() {
        SuspendLayout();
        Text = "War Thunder CDK Workbench";
        try { Icon = Drawing::Icon::ExtractAssociatedIcon(Application::ExecutablePath); } catch (...) { }
        FormBorderStyle = System::Windows::Forms::FormBorderStyle::None;
        StartPosition = System::Windows::Forms::FormStartPosition::CenterScreen;
        try {
            double dpiScale = (double)DeviceDpi / 96.0;
            if (dpiScale < 1.0) dpiScale = 1.0;
            Rectangle wa = Screen::PrimaryScreen->WorkingArea;
            int wantW = (int)Math::Round(1280.0 * dpiScale);
            int wantH = (int)Math::Round(820.0 * dpiScale);
            int minW = (int)Math::Round(1040.0 * dpiScale);
            int minH = (int)Math::Round(700.0 * dpiScale);
            ClientSize = Drawing::Size(Math::Min(wantW, wa.Width - 80), Math::Min(wantH, wa.Height - 80));
            MinimumSize = Drawing::Size(Math::Min(minW, wa.Width - 120), Math::Min(minH, wa.Height - 120));
        } catch (...) {
            ClientSize = Drawing::Size(1280, 860);
            MinimumSize = Drawing::Size(1040, 700);
        }
        BackColor = Color::FromArgb(18, 19, 22);
        Padding = System::Windows::Forms::Padding(6);
        DoubleBuffered = true;
        KeyPreview = true;

        web = gcnew WebView2();
        web->Dock = DockStyle::Fill;
        web->DefaultBackgroundColor = Color::FromArgb(20, 21, 24);
        CoreWebView2CreationProperties^ props = gcnew CoreWebView2CreationProperties();
        String^ udf = Path::Combine(AppConfig::ConfigDir(), "WebView2");
        Directory::CreateDirectory(udf);
        props->UserDataFolder = udf;
        web->CreationProperties = props;
        Controls->Add(web);
        ResumeLayout(false);
    }

    void MainForm::OnWebReady(Task^ task) {
        if (InvokeRequired) {
            array<Object^>^ args = gcnew array<Object^>(1);
            args[0] = task;
            BeginInvoke(gcnew Action<Task^>(this, &MainForm::OnWebReady), args);
            return;
        }
        if (task->IsFaulted) {
            String^ msg = task->Exception != nullptr ? task->Exception->GetBaseException()->Message : "未知错误";
            MessageBox::Show(this, "WebView2 初始化失败：\n" + msg +
                "\n\n请确认已安装 Microsoft Edge WebView2 Runtime。", "War Thunder CDK Workbench",
                System::Windows::Forms::MessageBoxButtons::OK, System::Windows::Forms::MessageBoxIcon::Error);
            return;
        }
        try {
            CoreWebView2^ core = web->CoreWebView2;
            core->Settings->AreDefaultContextMenusEnabled = false;
            core->Settings->IsStatusBarEnabled = false;
            core->Settings->IsZoomControlEnabled = false;
            core->Settings->AreBrowserAcceleratorKeysEnabled = false;
            core->Settings->AreDevToolsEnabled = true;

            String^ root = Path::Combine(Paths::ToolRoot(), "assets", "web");
            Directory::CreateDirectory(root);
            core->SetVirtualHostNameToFolderMapping("warthunderddl.local", root,
                CoreWebView2HostResourceAccessKind::Allow);
            String^ cacheRoot = Path::Combine(Paths::ToolRoot(), "cache");
            Directory::CreateDirectory(cacheRoot);
            core->SetVirtualHostNameToFolderMapping("warthunderddl-cache.local", cacheRoot,
                CoreWebView2HostResourceAccessKind::Allow);
            core->WebMessageReceived += gcnew EventHandler<CoreWebView2WebMessageReceivedEventArgs^>(this, &MainForm::OnWebMessage);
            core->NavigationCompleted += gcnew EventHandler<CoreWebView2NavigationCompletedEventArgs^>(this, &MainForm::OnNavigationCompleted);
            web->Source = gcnew Uri("https://warthunderddl.local/index.html");
        } catch (Exception^ ex) {
            MessageBox::Show(this, "WebView2 初始化失败：\n" + ex->Message, "War Thunder CDK Workbench",
                System::Windows::Forms::MessageBoxButtons::OK, System::Windows::Forms::MessageBoxIcon::Error);
        }
    }

    void MainForm::OnNavigationCompleted(Object^, CoreWebView2NavigationCompletedEventArgs^ e) {
        if (e->IsSuccess) {
            navReady = true;
            for each (String^ queued in pendingJs) {
                try {
                    web->CoreWebView2->PostWebMessageAsJson(queued);
                } catch (Exception^) {
                }
            }
            pendingJs->Clear();
            StartBackend();
            PostToJs("{\"event\":\"app.navigation\",\"ok\":true}");
        } else {
            MessageBox::Show(this, "界面加载失败，错误码：" + e->WebErrorStatus.ToString(),
                "War Thunder CDK Workbench", System::Windows::Forms::MessageBoxButtons::OK, System::Windows::Forms::MessageBoxIcon::Error);
        }
    }

    void MainForm::PostToJs(String^ json) {
        if (json == nullptr) return;
        try {
            if (InvokeRequired) {
                array<Object^>^ args = gcnew array<Object^>(1);
                args[0] = json;
                BeginInvoke(gcnew Action<String^>(this, &MainForm::PostToJs), args);
                return;
            }
            if (web == nullptr || web->CoreWebView2 == nullptr) return;
            if (!navReady) { pendingJs->Add(json); return; }
            web->CoreWebView2->PostWebMessageAsJson(json);
        } catch (Exception^) {
        } catch (...) { }
    }

    void MainForm::ReplyOk(String^ id, String^ dataJson) {
        PostToJs("{\"id\":" + id + ",\"ok\":true,\"data\":" + dataJson + "}");
    }
    void MainForm::ReplyErr(String^ id, String^ message) {
        PostToJs("{\"id\":" + id + ",\"ok\":false,\"error\":" + JsonUtil::Quote(message) + "}");
    }

    String^ MainForm::ToolPath(String^ relative) {
        if (String::IsNullOrWhiteSpace(relative)) return Paths::ToolRoot();
        if (relative->StartsWith("exporter:"))
            return Path::Combine(Paths::ToolRoot(), "tools", "exporter", relative->Substring(9));
        if (relative->StartsWith("backend:"))
            return Path::Combine(Paths::ToolRoot(), "backend", relative->Substring(8));
        if (Path::IsPathRooted(relative)) return relative;
        return Path::Combine(Paths::ToolRoot(), relative);
    }

    String^ MainForm::ConfigJson() {
        StringBuilder^ b = gcnew StringBuilder();
        b->Append("{\"gameDir\":")->Append(JsonUtil::Quote(cfg->GameDir));
        b->Append(",\"cdkDir\":")->Append(JsonUtil::Quote(cfg->CdkDir));
        b->Append(",\"blenderExe\":")->Append(JsonUtil::Quote(cfg->BlenderExe));
        b->Append(",\"ueEditor\":")->Append(JsonUtil::Quote(cfg->UeEditor));
        b->Append(",\"idaExe\":")->Append(JsonUtil::Quote(cfg->IdaExe));
        b->Append(",\"x64dbgExe\":")->Append(JsonUtil::Quote(cfg->X64dbgExe));
        b->Append(",\"pythonExe\":")->Append(JsonUtil::Quote(cfg->PythonExe));
        b->Append(",\"lastOutputDir\":")->Append(JsonUtil::Quote(cfg->LastOutputDir));
        b->Append(",\"ueProject\":")->Append(JsonUtil::Quote(cfg->UeProject));
        b->Append(",\"language\":")->Append(JsonUtil::Quote(cfg->Language));
        b->Append(",\"injectChinese\":")->Append(cfg->InjectChinese ? "true" : "false");
        b->Append(",\"setupCompleted\":")->Append(cfg->SetupCompleted ? "true" : "false");
        b->Append(",\"configPath\":")->Append(JsonUtil::Quote(AppConfig::ConfigPath()));
        b->Append("}");
        return b->ToString();
    }

    String^ MainForm::IssuesJson() {
        List<String^>^ issues = Paths::CheckCdk(cfg->CdkDir, cfg->GameDir, Paths::ToolRoot());
        StringBuilder^ b = gcnew StringBuilder("[");
        for (int i = 0; i < issues->Count; i++) {
            if (i > 0) b->Append((wchar_t)',');
            b->Append(JsonUtil::Quote(issues[i]));
        }
        b->Append((wchar_t)']');
        return b->ToString();
    }

    String^ MainForm::CacheJson() {
        String^ root = Paths::ToolRoot();
        String^ catalog = "";
        String^ munitions = "";
        if (!String::IsNullOrWhiteSpace(cfg->CdkDir)) {
            catalog = Path::Combine(cfg->CdkDir, "cache", "asset_catalog.json");
            munitions = Path::Combine(cfg->CdkDir, "cache", "munition_index.json");
        }
        return "{\"catalog\":" + FileInfoJson(catalog) + ",\"munitions\":" + FileInfoJson(munitions) + "}";
    }

    void MainForm::ApplyConfigFromJson(String^ paramsJson) {
        try {
            JsonDocument^ doc = JsonDocument::Parse(paramsJson);
            JsonElement root = doc->RootElement;
            cfg->GameDir = JStr(root, "gameDir", cfg->GameDir);
            cfg->CdkDir = JStr(root, "cdkDir", cfg->CdkDir);
            cfg->BlenderExe = JStr(root, "blenderExe", cfg->BlenderExe);
            cfg->UeEditor = JStr(root, "ueEditor", cfg->UeEditor);
            cfg->IdaExe = JStr(root, "idaExe", cfg->IdaExe);
            cfg->X64dbgExe = JStr(root, "x64dbgExe", cfg->X64dbgExe);
            cfg->PythonExe = JStr(root, "pythonExe", cfg->PythonExe);
            cfg->LastOutputDir = JStr(root, "lastOutputDir", cfg->LastOutputDir);
            cfg->UeProject = JStr(root, "ueProject", cfg->UeProject);
            cfg->Language = JStr(root, "language", cfg->Language);
            cfg->InjectChinese = JBool(root, "injectChinese", cfg->InjectChinese);
            cfg->SetupCompleted = JBool(root, "setupCompleted", cfg->SetupCompleted);
            cfg->AutoFill();
            cfg->Save();
            delete doc;
        } catch (Exception^ ex) {
            throw gcnew InvalidOperationException("配置解析失败：" + ex->Message);
        }
    }

    void MainForm::StartBackend() {
        if (backend->Running()) return;
        String^ python = cfg->PythonExe;
        if (String::IsNullOrWhiteSpace(python) || !File::Exists(python))
            python = Paths::FindPython(Paths::ToolRoot());
        if (String::IsNullOrWhiteSpace(python) || !File::Exists(python)) {
            PostToJs("{\"event\":\"backend.error\",\"message\":\"找不到 Python 运行时（tools\\\\python\\\\python.exe）\"}");
            return;
        }
        String^ script = ToolPath("backend/ddl_backend.py");
        if (!File::Exists(script)) {
            PostToJs("{\"event\":\"backend.error\",\"message\":\"找不到 Python 后端 ddl_backend.py\"}");
            return;
        }
        backendStarted = true;
        if (!backend->Start(python, script)) {
            backendStarted = false;
            PostToJs("{\"event\":\"backend.error\",\"message\":\"无法启动 Python 后端\"}");
        }
    }

    bool MainForm::EnsureBackend() {
        if (backend->Running()) return true;
        StartBackend();
        return backend->Running();
    }

    void MainForm::LaunchCdkTool(String^ id, String^ exeName, String^ args, String^ label) {
        String^ cdk = cfg->CdkDir;
        if (String::IsNullOrWhiteSpace(cdk) || !Paths::IsCdk(cdk)) {
            ReplyErr(id, "CDK 目录无效，请先在设置中选择 WarThunderCDK 目录");
            return;
        }
        String^ exe = Path::Combine(cdk, "dagor_cdk", "windows-x86_64", exeName);
        if (!File::Exists(exe)) {
            ReplyErr(id, "找不到程序：" + exe);
            return;
        }
        String^ injector = ToolPath("tools/inject/injector.exe");
        String^ dll = ToolPath("tools/inject/cdktrans.dll");
        if (cfg->InjectChinese && File::Exists(injector) && File::Exists(dll)) {
            String^ fontMsg = "";
            if (!Paths::EnsureCjkFonts(cdk, Paths::ToolRoot(), fontMsg)) {
                ReplyErr(id, "中文注入准备失败：" + fontMsg);
                return;
            }
            ProcessLauncher::LaunchInjectedAsync(injector, dll, exe, args, cdk, label, this);
            ReplyOk(id, "{\"mode\":\"injected\",\"font\":" + JsonUtil::Quote(fontMsg) + ",\"exe\":" + JsonUtil::Quote(exe) + ",\"label\":" + JsonUtil::Quote(label) + "}");
        } else {
            String^ err = "";
            int pid = ProcessLauncher::LaunchPlain(exe, args, cdk, err);
            if (pid <= 0) ReplyErr(id, err);
            else ReplyOk(id, "{\"mode\":\"plain\",\"pid\":" + pid.ToString() + ",\"exe\":" + JsonUtil::Quote(exe) + ",\"label\":" + JsonUtil::Quote(label) + "}");
        }
    }

    void MainForm::LaunchPlainTool(String^ id, String^ exe, String^ args, String^ cwd, String^ label) {
        if (String::IsNullOrWhiteSpace(exe) || !File::Exists(exe)) {
            ReplyErr(id, "找不到程序：" + (String::IsNullOrWhiteSpace(exe) ? "(未配置)" : exe));
            return;
        }
        String^ dir = cwd;
        if (String::IsNullOrWhiteSpace(dir) || !Directory::Exists(dir)) {
            try { dir = Path::GetDirectoryName(exe); } catch (...) { dir = ""; }
        }
        String^ err = "";
        int pid = ProcessLauncher::LaunchPlain(exe, args, dir, err);
        if (pid <= 0) ReplyErr(id, err);
        else ReplyOk(id, "{\"pid\":" + pid.ToString() + ",\"exe\":" + JsonUtil::Quote(exe) + ",\"label\":" + JsonUtil::Quote(label) + "}");
    }

    void MainForm::Dispatch(String^ id, String^ method, String^ paramsJson) {
        if (method == "app.init" || method == "config.get") {
            String^ data = "{\"version\":\"2.1.2\",\"runtime\":" + RuntimeJson(cfg->CdkDir) + ",\"config\":" + ConfigJson() +
                ",\"issues\":" + IssuesJson() +
                ",\"cache\":" + CacheJson() +
                ",\"toolRoot\":" + JsonUtil::Quote(Paths::ToolRoot()) +
                ",\"assetDir\":" + JsonUtil::Quote(Path::Combine(Paths::ToolRoot(), "assets", "web")) + "}";
            ReplyOk(id, data);
            return;
        }
        if (method == "config.save") {
            try {
                ApplyConfigFromJson(paramsJson);
                if (backendStarted) { backend->Stop(); backendStarted = false; }
                StartBackend();
                ReplyOk(id, "{\"config\":" + ConfigJson() + ",\"issues\":" + IssuesJson() + "}");
            } catch (Exception^ ex) { ReplyErr(id, ex->Message); }
            return;
        }
        if (method == "config.autofill" || method == "env.probe") {
            try {
                cfg = AppConfig::Load();
                cfg->Save();
                if (backendStarted) { backend->Stop(); backendStarted = false; }
                StartBackend();
                ReplyOk(id, "{\"config\":" + ConfigJson() + ",\"issues\":" + IssuesJson() + "}");
            } catch (Exception^ ex) { ReplyErr(id, ex->Message); }
            return;
        }
        if (method == "cdk.check") {
            ReplyOk(id, "{\"ok\":" + (IssuesJson() == "[]" ? "true" : "false") + ",\"issues\":" + IssuesJson() + "}");
            return;
        }
        if (method == "dialog.pickFolder") {
            String^ def = JStr(JsonDocument::Parse(paramsJson)->RootElement, "path", cfg->GameDir);
            FolderBrowserDialog^ d = gcnew FolderBrowserDialog();
            d->Description = "选择目录";
            d->ShowNewFolderButton = true;
            if (!String::IsNullOrWhiteSpace(def) && Directory::Exists(def)) d->SelectedPath = def;
            ReplyOk(id, "{\"path\":" + JsonUtil::Quote(d->ShowDialog(this) == System::Windows::Forms::DialogResult::OK ? d->SelectedPath : "") + "}");
            return;
        }
        if (method == "dialog.pickFile") {
            JsonElement root = JsonDocument::Parse(paramsJson)->RootElement;
            String^ def = JStr(root, "path", "");
            String^ filter = JStr(root, "filter", "所有文件|*.*");
            OpenFileDialog^ d = gcnew OpenFileDialog();
            d->Filter = filter;
            d->CheckFileExists = false;
            if (!String::IsNullOrWhiteSpace(def)) {
                String^ dir = Directory::Exists(def) ? def : Path::GetDirectoryName(def);
                if (!String::IsNullOrWhiteSpace(dir) && Directory::Exists(dir)) d->InitialDirectory = dir;
            }
            ReplyOk(id, "{\"path\":" + JsonUtil::Quote(d->ShowDialog(this) == System::Windows::Forms::DialogResult::OK ? d->FileName : "") + "}");
            return;
        }
        if (method == "dialog.saveFile") {
            JsonElement root = JsonDocument::Parse(paramsJson)->RootElement;
            String^ def = JStr(root, "path", "");
            String^ filter = JStr(root, "filter", "所有文件|*.*");
            SaveFileDialog^ d = gcnew SaveFileDialog();
            d->Filter = filter;
            if (!String::IsNullOrWhiteSpace(def)) {
                String^ dir = Path::GetDirectoryName(def);
                if (!String::IsNullOrWhiteSpace(dir) && Directory::Exists(dir)) d->InitialDirectory = dir;
                d->FileName = Path::GetFileName(def);
            }
            ReplyOk(id, "{\"path\":" + JsonUtil::Quote(d->ShowDialog(this) == System::Windows::Forms::DialogResult::OK ? d->FileName : "") + "}");
            return;
        }
        if (method == "shell.openFolder") {
            String^ path = JStr(JsonDocument::Parse(paramsJson)->RootElement, "path", "");
            if (String::IsNullOrWhiteSpace(path) || !Directory::Exists(path)) { ReplyErr(id, "目录不存在：" + path); return; }
            try { Process::Start("explorer.exe", "\"" + path + "\""); ReplyOk(id, "{}"); }
            catch (Exception^ ex) { ReplyErr(id, ex->Message); }
            return;
        }
        if (method == "shell.openFile" || method == "shell.openUrl") {
            String^ path = JStr(JsonDocument::Parse(paramsJson)->RootElement, "path", "");
            if (String::IsNullOrWhiteSpace(path)) { ReplyErr(id, "路径为空"); return; }
            try {
                ProcessStartInfo^ psi = gcnew ProcessStartInfo(path);
                psi->UseShellExecute = true;
                Process::Start(psi);
                ReplyOk(id, "{}");
            } catch (Exception^ ex) { ReplyErr(id, ex->Message); }
            return;
        }
        if (method == "window.drag") {
            NativeMethods::ReleaseCapture();
            NativeMethods::SendMessage(Handle, 0xA1, (IntPtr)2, IntPtr::Zero);
            ReplyOk(id, "{}");
            return;
        }
        if (method == "window.minimize") { WindowState = System::Windows::Forms::FormWindowState::Minimized; ReplyOk(id, "{}"); return; }
        if (method == "window.maximize") {
            WindowState = WindowState == System::Windows::Forms::FormWindowState::Maximized ? System::Windows::Forms::FormWindowState::Normal : System::Windows::Forms::FormWindowState::Maximized;
            ReplyOk(id, "{\"maximized\":" + (WindowState == System::Windows::Forms::FormWindowState::Maximized ? "true" : "false") + "}");
            return;
        }
        if (method == "window.state") {
            ReplyOk(id, "{\"maximized\":" + (WindowState == System::Windows::Forms::FormWindowState::Maximized ? "true" : "false") + "}");
            return;
        }
        if (method == "window.close" || method == "app.exit") { Close(); return; }

        if (method == "backend.status") {
            ReplyOk(id, "{\"running\":" + (backend->Running() ? "true" : "false") + ",\"started\":" + (backendStarted ? "true" : "false") + "}");
            return;
        }
        if (method == "backend.restart") {
            bool restarted = backend->Restart();
            backendStarted = restarted && backend->Running();
            if (!backendStarted) StartBackend();
            ReplyOk(id, "{\"running\":" + (backend->Running() ? "true" : "false") + "}");
            return;
        }

        if (method == "launch.assetViewer") { LaunchCdkTool(id, "assetViewer2-dev.exe", "application.blk", "资产查看器"); return; }
        if (method == "launch.levelEditor") {
            String^ a = "-ws:WarThunderCDK -include_dll_re:heightmapLand-aces -enable:Landscape -enable:StaticGeom \"-disable:Scene view\" \"-disable:(srv) Phys object entities\"";
            LaunchCdkTool(id, "daEditor3x-dev.exe", a, "关卡编辑器");
            return;
        }
        if (method == "launch.missionEditor") {
            String^ a = "-ws:WarThunderMissionEditor -lateSceneSelect -no_src_assets levels/mission_editor_location/mission_editor_location.level.blk \"-enable:(srv) Grass\" -exclude_dll_re:heightmap -disable:Landscape -disable:Collision -disable:Occluders -disable:ScnExport -disable:SGeometry \"-disable:(srv) Phys object entities\" \"-disable:(srv) Prefab entities\" \"-disable:(filter) Distinct entities\" \"-disable:(filter) Generated by polygon\" \"-disable:(filter) Generated by landclass map\" \"-disable:(filter) Generated by spline\" \"-disable:(filter) Road geom and objects\" \"-disable:(filter) CSG\"";
            LaunchCdkTool(id, "daEditor3x-dev.exe", a, "任务编辑器");
            return;
        }
        if (method == "launch.ida") {
            String^ file = JStr(JsonDocument::Parse(paramsJson)->RootElement, "path", "");
            String^ a = String::IsNullOrWhiteSpace(file) ? "" : "\"" + file + "\"";
            LaunchPlainTool(id, cfg->IdaExe, a, "", "IDA 8.3");
            return;
        }
        if (method == "launch.x64dbg") {
            String^ file = JStr(JsonDocument::Parse(paramsJson)->RootElement, "path", "");
            String^ a = String::IsNullOrWhiteSpace(file) ? "" : "\"" + file + "\"";
            LaunchPlainTool(id, cfg->X64dbgExe, a, "", "x64dbg");
            return;
        }
        if (method == "launch.blender") {
            String^ file = JStr(JsonDocument::Parse(paramsJson)->RootElement, "path", "");
            String^ a = String::IsNullOrWhiteSpace(file) ? "" : "\"" + file + "\"";
            LaunchPlainTool(id, cfg->BlenderExe, a, "", "Blender");
            return;
        }
        if (method == "launch.custom") {
            JsonElement root = JsonDocument::Parse(paramsJson)->RootElement;
            String^ exe = JStr(root, "exe", "");
            String^ a = JStr(root, "args", "");
            String^ cwd = JStr(root, "cwd", "");
            LaunchPlainTool(id, exe, a, cwd, JStr(root, "label", "程序"));
            return;
        }

        if (method == "job.start") {
            try {
                JsonElement root = JsonDocument::Parse(paramsJson)->RootElement;
                String^ kind = JStr(root, "kind", "job");
                String^ label = JStr(root, "label", kind);
                String^ scriptRel = JStr(root, "script", "exporter:export_dag.py");
                String^ script = ToolPath(scriptRel);
                if (!File::Exists(script)) { ReplyErr(id, "找不到脚本：" + script); return; }
                List<String^>^ args = gcnew List<String^>();
                JsonElement arr;
                if (root.TryGetProperty("args", arr) && arr.ValueKind == JsonValueKind::Array) {
                    JsonElement::ArrayEnumerator it = arr.EnumerateArray();
                    while (it.MoveNext()) {
                        JsonElement e = it.Current;
                        if (e.ValueKind == JsonValueKind::String) args->Add(e.GetString());
                        else args->Add(e.GetRawText());
                    }
                }
                String^ python = cfg->PythonExe;
                if (String::IsNullOrWhiteSpace(python) || !File::Exists(python)) python = Paths::FindPython(Paths::ToolRoot());
                if (String::IsNullOrWhiteSpace(python) || !File::Exists(python)) { ReplyErr(id, "找不到 Python 运行时"); return; }
                String^ jobId = jobs->Start(kind, label, python, script, cfg->CdkDir, args);
                if (String::IsNullOrEmpty(jobId)) ReplyErr(id, "任务启动失败");
                else ReplyOk(id, "{\"jobId\":" + JsonUtil::Quote(jobId) + "}");
            } catch (Exception^ ex) { ReplyErr(id, ex->Message); }
            return;
        }
        if (method == "job.cancel") {
            String^ jobId = JStr(JsonDocument::Parse(paramsJson)->RootElement, "jobId", "");
            bool ok = jobs->Cancel(jobId);
            ReplyOk(id, "{\"canceled\":" + (ok ? "true" : "false") + "}");
            return;
        }
        if (method == "job.list") {
            ReplyOk(id, jobs->ListJson());
            return;
        }

        bool forward = method == "ping" || method == "cache.info" || method == "levels.list" ||
            method == "weather.list" || method == "stats.get" || method == "munitions.query" ||
            method == "munitions.detail" || method == "batch.prepare" || method->StartsWith("catalog.") ||
            method->StartsWith("tree.") || method->StartsWith("preview.") || method->StartsWith("skins.") ||
            method->StartsWith("hidden.");
        if (forward) {
            if (!EnsureBackend()) { ReplyErr(id, "Python 后端尚未就绪，请稍后重试"); return; }
            String^ req = "{\"id\":" + id + ",\"method\":" + JsonUtil::Quote(method) + ",\"params\":" + paramsJson + "}";
            backend->Send(req);
            return;
        }

        ReplyErr(id, "未知接口：" + method);
    }

    void MainForm::OnWebMessage(Object^, CoreWebView2WebMessageReceivedEventArgs^ e) {
        String^ id = "null";
        try {
            JsonDocument^ doc = JsonDocument::Parse(e->WebMessageAsJson);
            JsonElement root = doc->RootElement;
            JsonElement idEl;
            if (root.TryGetProperty("id", idEl)) {
                if (idEl.ValueKind == JsonValueKind::String) id = JsonUtil::Quote(idEl.GetString());
                else id = idEl.GetRawText();
            }
            String^ method = JStr(root, "method", "");
            String^ params = "{}";
            JsonElement pEl;
            if (root.TryGetProperty("params", pEl)) params = pEl.GetRawText();
            delete doc;
            Dispatch(id, method, params);
        } catch (Exception^ ex) {
            ReplyErr(id, "消息解析失败：" + ex->Message);
        }
    }

    void MainForm::OnBackendLine(String^ line) {
        if (String::IsNullOrWhiteSpace(line)) return;
        if (line->StartsWith("{")) PostToJs(line);
        else PostToJs("{\"event\":\"backend.log\",\"line\":" + JsonUtil::Quote(line) + "}");
    }
    void MainForm::OnJobEvent(String^ json) { PostToJs(json); }
    void MainForm::OnLaunchEvent(String^ json) { PostToJs(json); }

    void MainForm::OnFormClosingInternal(Object^, FormClosingEventArgs^ e) {
        try { backend->Stop(); } catch (...) { }
    }

    void MainForm::OnResize(EventArgs^ e) {
        Form::OnResize(e);
        Padding = WindowState == System::Windows::Forms::FormWindowState::Normal ? System::Windows::Forms::Padding(6) : System::Windows::Forms::Padding(0);
    }

    void MainForm::OnHandleCreated(EventArgs^ e) {
        Form::OnHandleCreated(e);
        try {
            IntPtr mem = Marshal::AllocHGlobal(4);
            Marshal::WriteInt32(mem, 0, 2);
            NativeMethods::DwmSetWindowAttribute(Handle, 33, mem, 4);
            Marshal::FreeHGlobal(mem);
        } catch (...) { }
    }

    void MainForm::WndProc(Message% m) {
        if (m.Msg == 0x0084 && WindowState == System::Windows::Forms::FormWindowState::Normal) {
            __int64 lp = m.LParam.ToInt64();
            int sx = (short)(lp & 0xFFFF);
            int sy = (short)((lp >> 16) & 0xFFFF);
            Point p = PointToClient(Point(sx, sy));
            int b = 6;
            bool left = p.X < b, right = p.X >= ClientSize.Width - b;
            bool top = p.Y < b, bottom = p.Y >= ClientSize.Height - b;
            if (top && left) { m.Result = IntPtr(13); return; }
            if (top && right) { m.Result = IntPtr(14); return; }
            if (bottom && left) { m.Result = IntPtr(16); return; }
            if (bottom && right) { m.Result = IntPtr(17); return; }
            if (left) { m.Result = IntPtr(10); return; }
            if (right) { m.Result = IntPtr(11); return; }
            if (top) { m.Result = IntPtr(12); return; }
            if (bottom) { m.Result = IntPtr(15); return; }
        }
        Form::WndProc(m);
    }
}
