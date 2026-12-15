#include "Services.h"
#include "JsonUtil.h"
using namespace System::Text::Json;

namespace WarThunderDDL {

    // ------------------------------------------------------------- AppConfig
    AppConfig::AppConfig() {
        GameDir = "";
        CdkDir = "";
        BlenderExe = "";
        UeEditor = "";
        IdaExe = "";
        X64dbgExe = "";
        PythonExe = "";
        LastOutputDir = "";
        UeProject = "";
        Language = "zh";
        InjectChinese = true;
        SetupCompleted = false;
    }

    String^ AppConfig::ConfigDir() {
        String^ p = Path::Combine(Environment::GetFolderPath(Environment::SpecialFolder::LocalApplicationData), "WarThunderDDL");
        try { Directory::CreateDirectory(p); return p; }
        catch (Exception^) { }
        String^ fallback = Path::Combine(AppContext::BaseDirectory, "config");
        Directory::CreateDirectory(fallback);
        return fallback;
    }
    String^ AppConfig::ConfigPath() { return Path::Combine(ConfigDir(), "settings.ini"); }

    static String^ IniValue(String^ line, String^ key) {
        int p = line->IndexOf('=');
        if (p <= 0) return nullptr;
        String^ k = line->Substring(0, p)->Trim();
        if (String::Compare(k, key, true) != 0) return nullptr;
        return line->Substring(p + 1)->Trim();
    }

    AppConfig^ AppConfig::Load() {
        AppConfig^ c = gcnew AppConfig();
        try {
            if (File::Exists(ConfigPath())) {
                for each (String^ line in File::ReadAllLines(ConfigPath(), Encoding::UTF8)) {
                    String^ v;
                    if ((v = IniValue(line, "GameDir")) != nullptr) c->GameDir = v;
                    else if ((v = IniValue(line, "CdkDir")) != nullptr) c->CdkDir = v;
                    else if ((v = IniValue(line, "BlenderExe")) != nullptr) c->BlenderExe = v;
                    else if ((v = IniValue(line, "UeEditor")) != nullptr) c->UeEditor = v;
                    else if ((v = IniValue(line, "IdaExe")) != nullptr) c->IdaExe = v;
                    else if ((v = IniValue(line, "X64dbgExe")) != nullptr) c->X64dbgExe = v;
                    else if ((v = IniValue(line, "PythonExe")) != nullptr) c->PythonExe = v;
                    else if ((v = IniValue(line, "LastOutputDir")) != nullptr) c->LastOutputDir = v;
                    else if ((v = IniValue(line, "UeProject")) != nullptr) c->UeProject = v;
                    else if ((v = IniValue(line, "Language")) != nullptr) c->Language = v;
                    else if ((v = IniValue(line, "InjectChinese")) != nullptr) c->InjectChinese = (v == "1" || v->ToLower() == "true");
                    else if ((v = IniValue(line, "SetupCompleted")) != nullptr) c->SetupCompleted = (v == "1" || v->ToLower() == "true");
                }
            }
        } catch (...) { }
        c->AutoFill();
        return c;
    }

    void AppConfig::AutoFill() {
        if (!Paths::IsGameDir(GameDir)) GameDir = Paths::FindGameDir();
        if (!Paths::IsCdk(CdkDir)) CdkDir = Paths::FindCdk(GameDir);
        if (!File::Exists(BlenderExe)) BlenderExe = Paths::FindBlender();
        if (!File::Exists(UeEditor)) UeEditor = Paths::FindUeEditor();
        if (!File::Exists(IdaExe)) IdaExe = Paths::FindIda();
        if (!File::Exists(X64dbgExe)) X64dbgExe = Paths::FindX64dbg();
        if (!File::Exists(PythonExe)) PythonExe = Paths::FindPython(Paths::ToolRoot());
        if (String::IsNullOrWhiteSpace(LastOutputDir))
            LastOutputDir = Path::Combine(Paths::ToolRoot(), "exports");
        if (String::IsNullOrWhiteSpace(Language)) Language = "zh";
        if (Paths::IsGameDir(GameDir) && Paths::IsCdk(CdkDir)) SetupCompleted = true;
    }

    void AppConfig::Save() {
        StringBuilder^ b = gcnew StringBuilder();
        b->AppendLine("# WarThunderDDL settings");
        b->AppendLine("GameDir=" + (GameDir ? GameDir : ""));
        b->AppendLine("CdkDir=" + (CdkDir ? CdkDir : ""));
        b->AppendLine("BlenderExe=" + (BlenderExe ? BlenderExe : ""));
        b->AppendLine("UeEditor=" + (UeEditor ? UeEditor : ""));
        b->AppendLine("IdaExe=" + (IdaExe ? IdaExe : ""));
        b->AppendLine("X64dbgExe=" + (X64dbgExe ? X64dbgExe : ""));
        b->AppendLine("PythonExe=" + (PythonExe ? PythonExe : ""));
        b->AppendLine("LastOutputDir=" + (LastOutputDir ? LastOutputDir : ""));
        b->AppendLine("UeProject=" + (UeProject ? UeProject : ""));
        b->AppendLine("Language=" + (Language ? Language : "zh"));
        b->AppendLine(String::Format("InjectChinese={0}", InjectChinese ? "1" : "0"));
        b->AppendLine(String::Format("SetupCompleted={0}", SetupCompleted ? "1" : "0"));
        File::WriteAllText(ConfigPath(), b->ToString(), gcnew UTF8Encoding(false));
    }

    // ----------------------------------------------------------------- Paths
    String^ Paths::ToolRoot() {
        return AppContext::BaseDirectory->TrimEnd(Path::DirectorySeparatorChar);
    }
    bool Paths::IsGameDir(String^ dir) {
        try {
            if (String::IsNullOrWhiteSpace(dir)) return false;
            return File::Exists(Path::Combine(dir, "aces.vromfs.bin")) &&
                   Directory::Exists(Path::Combine(dir, "content", "base", "res"));
        } catch (...) { return false; }
    }
    bool Paths::IsCdk(String^ dir) {
        try {
            if (String::IsNullOrWhiteSpace(dir)) return false;
            return File::Exists(Path::Combine(dir, "dagor_cdk", "windows-x86_64", "assetViewer2-dev.exe")) &&
                   File::Exists(Path::Combine(dir, "application.blk"));
        } catch (...) { return false; }
    }
    int Paths::CountEntries(String^ dir) {
        try { return Directory::Exists(dir) ? Directory::GetFileSystemEntries(dir)->Length : 0; }
        catch (...) { return 0; }
    }

    String^ Paths::FindGameDir() {
        List<String^>^ c = gcnew List<String^>();
        String^ env = Environment::GetEnvironmentVariable("WARTHUNDER_GAME");
        if (!String::IsNullOrWhiteSpace(env)) c->Add(env);
        c->Add("D:\\SteamLibrary\\steamapps\\common\\War Thunder");
        c->Add("C:\\SteamLibrary\\steamapps\\common\\War Thunder");
        c->Add("E:\\SteamLibrary\\steamapps\\common\\War Thunder");
        c->Add("F:\\SteamLibrary\\steamapps\\common\\War Thunder");
        c->Add("D:\\Games\\SteamLibrary\\steamapps\\common\\War Thunder");
        c->Add("C:\\Program Files (x86)\\Steam\\steamapps\\common\\War Thunder");
        c->Add("C:\\Program Files\\Steam\\steamapps\\common\\War Thunder");
        for each (String^ p in c) if (IsGameDir(p)) return p;
        return "";
    }

    String^ Paths::FindCdk(String^ gameDir) {
        List<String^>^ c = gcnew List<String^>();
        if (!String::IsNullOrWhiteSpace(gameDir)) {
            c->Add(Path::Combine(gameDir, "WarThunderCDK"));
            c->Add(Path::Combine(gameDir, "CDK"));
        }
        c->Add("D:\\warthundercdk\\WarThunderCDK");
        c->Add("D:\\WarThunderCDK");
        c->Add("E:\\WarThunderCDK");
        for each (String^ p in c) if (IsCdk(p)) return p;
        return "";
    }

    static String^ FindExisting(List<String^>^ c) {
        for each (String^ p in c) { try { if (!String::IsNullOrWhiteSpace(p) && File::Exists(p)) return p; } catch (...) { } }
        return "";
    }

    String^ Paths::FindBlender() {
        List<String^>^ c = gcnew List<String^>();
        String^ env = Environment::GetEnvironmentVariable("WARTHUNDER_BLENDER");
        if (!String::IsNullOrWhiteSpace(env)) c->Add(env);
        c->Add("D:\\blander\\blender.exe");
        c->Add("D:\\Blender\\blender.exe");
        c->Add("C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe");
        c->Add("C:\\Program Files\\Blender Foundation\\Blender 5.1\\blender.exe");
        c->Add("C:\\Program Files\\Blender Foundation\\Blender 4.2\\blender.exe");
        return FindExisting(c);
    }
    String^ Paths::FindUeEditor() {
        List<String^>^ c = gcnew List<String^>();
        String^ env = Environment::GetEnvironmentVariable("WARTHUNDER_UE");
        if (!String::IsNullOrWhiteSpace(env)) c->Add(env);
        c->Add("D:\\ue5\\UE_5.8\\Engine\\Binaries\\Win64\\UnrealEditor-Cmd.exe");
        c->Add("D:\\ue5\\UE_5.7\\Engine\\Binaries\\Win64\\UnrealEditor-Cmd.exe");
        c->Add("C:\\Program Files\\Epic Games\\UE_5.8\\Engine\\Binaries\\Win64\\UnrealEditor-Cmd.exe");
        return FindExisting(c);
    }
    String^ Paths::FindIda() {
        List<String^>^ c = gcnew List<String^>();
        String^ env = Environment::GetEnvironmentVariable("WARTHUNDER_IDA");
        if (!String::IsNullOrWhiteSpace(env)) c->Add(env);
        c->Add("D:\\IDA83_real\\ida64.exe");
        c->Add("D:\\IDA83_real\\ida.exe");
        c->Add("C:\\Program Files\\IDA 8.3\\ida64.exe");
        return FindExisting(c);
    }
    String^ Paths::FindX64dbg() {
        List<String^>^ c = gcnew List<String^>();
        String^ env = Environment::GetEnvironmentVariable("WARTHUNDER_X64DBG");
        if (!String::IsNullOrWhiteSpace(env)) c->Add(env);
        c->Add("D:\\桌面\\x64dbg\\release\\x64\\x64dbg.exe");
        c->Add("D:\\x64dbg\\release\\x64\\x64dbg.exe");
        c->Add("C:\\Program Files\\x64dbg\\release\\x64\\x64dbg.exe");
        return FindExisting(c);
    }
    String^ Paths::FindPython(String^ toolRoot) {
        List<String^>^ c = gcnew List<String^>();
        String^ env = Environment::GetEnvironmentVariable("WARTHUNDER_PYTHON");
        if (!String::IsNullOrWhiteSpace(env)) c->Add(env);
        c->Add(Path::Combine(toolRoot, "tools", "python", "python.exe"));
        c->Add(Path::Combine(toolRoot, "python", "python.exe"));
        c->Add(Path::Combine(toolRoot, "runtime", "python", "python.exe"));
        c->Add("D:\\IDA83_real\\python311\\python.exe");
        String^ found = FindExisting(c);
        if (!String::IsNullOrEmpty(found)) return found;
        String^ path = Environment::GetEnvironmentVariable("PATH");
        if (path != nullptr) {
            for each (String^ d in path->Split(Path::PathSeparator)) {
                try {
                    String^ f = Path::Combine(d->Trim(), "python.exe");
                    if (File::Exists(f)) return f;
                } catch (...) { }
            }
        }
        return "python.exe";
    }

    List<String^>^ Paths::CheckCdk(String^ cdk, String^ gameDir, String^ toolRoot) {
        List<String^>^ issues = gcnew List<String^>();
        if (String::IsNullOrWhiteSpace(cdk) || !IsCdk(cdk)) {
            issues->Add("CDK 目录无效（需要 dagor_cdk\\windows-x86_64\\assetViewer2-dev.exe 与 application.blk）");
        }
        String^ root = gameDir;
        if (String::IsNullOrWhiteSpace(root) && !String::IsNullOrWhiteSpace(cdk)) {
            try { root = Directory::GetParent(cdk)->FullName; } catch (...) { root = ""; }
        }
        if (String::IsNullOrWhiteSpace(root)) issues->Add("找不到游戏根目录");
        else {
            if (!File::Exists(Path::Combine(root, "aces.vromfs.bin"))) issues->Add("游戏根目录缺少 aces.vromfs.bin");
            if (!File::Exists(Path::Combine(root, "gui.vromfs.bin"))) issues->Add("游戏根目录缺少 gui.vromfs.bin");
            if (CountEntries(Path::Combine(root, "content", "base", "res")) < 10)
                issues->Add("content\\base\\res 资源目录不完整");
        }
        if (!String::IsNullOrWhiteSpace(cdk)) {
            String^ exeView = Path::Combine(cdk, "dagor_cdk", "windows-x86_64", "assetViewer2-dev.exe");
            String^ exeEdit = Path::Combine(cdk, "dagor_cdk", "windows-x86_64", "daEditor3x-dev.exe");
            if (!File::Exists(exeView)) issues->Add("缺少资产查看器 assetViewer2-dev.exe");
            if (!File::Exists(exeEdit)) issues->Add("缺少编辑器 daEditor3x-dev.exe");
            if (!File::Exists(Path::Combine(cdk, "application.blk"))) issues->Add("缺少 application.blk");
        }
        String^ inject = Path::Combine(toolRoot, "tools", "inject");
        if (!File::Exists(Path::Combine(inject, "cdktrans.dll"))) issues->Add("缺少汉化组件 cdktrans.dll");
        if (!File::Exists(Path::Combine(inject, "injector.exe"))) issues->Add("缺少汉化组件 injector.exe");
        if (!File::Exists(Path::Combine(inject, "dict.tsv"))) issues->Add("缺少汉化词典 dict.tsv");
        if (!File::Exists(Path::Combine(inject, "cjk.ttf"))) issues->Add("缺少中文字体 cjk.ttf");
        String^ exporter = Path::Combine(toolRoot, "tools", "exporter", "export_dag.py");
        if (!File::Exists(exporter)) issues->Add("缺少数据导出器 export_dag.py");
        String^ python = Path::Combine(toolRoot, "tools", "python", "python.exe");
        if (!File::Exists(python)) issues->Add("缺少内置 Python 运行时");
        return issues;
    }

    bool Paths::EnsureCjkFonts(String^ cdk, String^ toolRoot, String^% message) {
        message = "";
        try {
            if (String::IsNullOrWhiteSpace(cdk)) { message = "CDK 目录为空"; return false; }
            String^ cjk = Path::Combine(toolRoot, "tools", "inject", "cjk.ttf");
            if (!File::Exists(cjk)) { message = "缺少中文字体 cjk.ttf：" + cjk; return false; }
            String^ fonts = Path::Combine(cdk, "dagor_cdk", "commonData", "fonts");
            if (!Directory::Exists(fonts)) { message = "找不到 CDK 字体目录：" + fonts; return false; }
            long long cjkLen = (gcnew FileInfo(cjk))->Length;
            array<String^>^ names = gcnew array<String^> {
                "roboto-regular.ttf", "roboto-bold.ttf", "jetbrains-mono-nl-regular.ttf"
            };
            int changed = 0;
            for each (String^ name in names) {
                String^ target = Path::Combine(fonts, name);
                if (File::Exists(target) && (gcnew FileInfo(target))->Length == cjkLen) continue;
                if (File::Exists(target)) {
                    String^ backup = target + ".orig";
                    if (!File::Exists(backup)) File::Copy(target, backup, false);
                }
                File::Copy(cjk, target, true);
                changed++;
            }
            message = changed > 0 ? ("已部署中文字体（" + changed.ToString() + " 个）") : "中文字体已就绪";
            return true;
        } catch (Exception^ ex) {
            message = "部署中文字体失败：" + ex->Message;
            return false;
        }
    }

    // --------------------------------------------------------- BackendClient
    BackendClient::BackendClient(IBackendSink^ s, String^ toolRoot) {
        sink = s;
        root = toolRoot;
        lastPython = nullptr;
        lastScript = nullptr;
        stopping = false;
        proc = nullptr;
        input = nullptr;
    }
    bool BackendClient::Running() {
        try { return proc != nullptr && !proc->HasExited; } catch (...) { return false; }
    }
    bool BackendClient::Start(String^ python, String^ scriptPath) {
        if (Running()) return true;
        Stop();
        stopping = false;
        try {
            ProcessStartInfo^ psi = gcnew ProcessStartInfo(python);
            psi->ArgumentList->Add(scriptPath);
            psi->WorkingDirectory = root;
            psi->UseShellExecute = false;
            psi->CreateNoWindow = true;
            psi->RedirectStandardInput = true;
            psi->RedirectStandardOutput = true;
            psi->RedirectStandardError = true;
            psi->StandardInputEncoding = gcnew UTF8Encoding(false);
            psi->StandardOutputEncoding = gcnew UTF8Encoding(false);
            psi->StandardErrorEncoding = gcnew UTF8Encoding(false);
            psi->EnvironmentVariables["PYTHONUTF8"] = "1";
            psi->EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            proc = gcnew Process();
            proc->StartInfo = psi;
            proc->OutputDataReceived += gcnew DataReceivedEventHandler(this, &BackendClient::OnOut);
            proc->ErrorDataReceived += gcnew DataReceivedEventHandler(this, &BackendClient::OnErr);
            proc->Exited += gcnew EventHandler(this, &BackendClient::OnExit);
            proc->EnableRaisingEvents = true;
            if (!proc->Start()) return false;
            input = proc->StandardInput;
            proc->BeginOutputReadLine();
            proc->BeginErrorReadLine();
            lastPython = python;
            lastScript = scriptPath;
            return true;
        } catch (Exception^ ex) {
            sink->OnBackendLine("{\"event\":\"backend.error\",\"message\":" + JsonUtil::Quote(ex->Message) + "}");
            return false;
        }
    }
    void BackendClient::OnOut(Object^, DataReceivedEventArgs^ e) {
        if (e->Data != nullptr && sink != nullptr) sink->OnBackendLine(e->Data);
    }
    void BackendClient::OnErr(Object^, DataReceivedEventArgs^ e) {
        if (e->Data != nullptr && sink != nullptr)
            sink->OnBackendLine("{\"event\":\"backend.log\",\"line\":" + JsonUtil::Quote(e->Data) + "}");
    }
    void BackendClient::OnExit(Object^, EventArgs^) {
        if (!stopping && sink != nullptr) {
            int code = -1;
            try { code = proc->ExitCode; } catch (...) { }
            sink->OnBackendLine("{\"event\":\"backend.exit\",\"code\":" + code.ToString() + "}");
        }
    }
    void BackendClient::Send(String^ line) {
        if (input == nullptr || proc == nullptr || proc->HasExited) return;
        try {
            input->WriteLine(line);
            input->Flush();
        } catch (...) { }
    }
    void BackendClient::Stop() {
        stopping = true;
        try { if (input != nullptr) input->Close(); } catch (...) { }
        try {
            if (proc != nullptr && !proc->HasExited) {
                proc->Kill(true);
                proc->WaitForExit(3000);
            }
        } catch (...) { }
        try { if (proc != nullptr) delete proc; } catch (...) { }
        proc = nullptr;
        input = nullptr;
    }
    bool BackendClient::Restart() {
        String^ python = lastPython;
        String^ script = lastScript;
        Stop();
        if (String::IsNullOrWhiteSpace(python) || !File::Exists(python) ||
            String::IsNullOrWhiteSpace(script) || !File::Exists(script)) return false;
        return Start(python, script);
    }

    // ------------------------------------------------------------- JobManager
    JobManager::JobManager(IJobSink^ s) {
        sink = s;
        jobs = gcnew Dictionary<String^, Job^>();
        seq = 0;
    }
    void JobManager::Post(String^ json) { if (sink != nullptr) sink->OnJobEvent(json); }
    void JobManager::Remove(String^ id) { if (jobs->ContainsKey(id)) jobs->Remove(id); }
    int JobManager::ActiveCount() { return jobs->Count; }

    void JobManager::JobLine(Job^ job, String^ line, bool err) {
        if (line == nullptr) line = "";
        if (!err && line->StartsWith("RESULT ")) job->Result = line->Substring(7)->Trim();
        StringBuilder^ b = gcnew StringBuilder();
        b->Append("{\"event\":\"job.log\",\"jobId\":")->Append(JsonUtil::Quote(job->Id));
        b->Append(",\"kind\":")->Append(JsonUtil::Quote(job->Kind));
        b->Append(",\"label\":")->Append(JsonUtil::Quote(job->Label));
        b->Append(",\"stream\":")->Append(JsonUtil::Quote(err ? "stderr" : "stdout"));
        b->Append(",\"line\":")->Append(JsonUtil::Quote(line))->Append("}");
        Post(b->ToString());
    }
    String^ JobManager::Start(String^ kind, String^ label, String^ python, String^ script,
                              String^ cdk, List<String^>^ args) {
        seq++;
        String^ id = "job-" + seq.ToString();
        Job^ job = gcnew Job();
        job->Id = id; job->Kind = kind; job->Label = label;
        job->Started = DateTime::Now; job->Manager = this; job->Result = nullptr; job->Canceled = false;
        try {
            ProcessStartInfo^ psi = gcnew ProcessStartInfo(python);
            psi->ArgumentList->Add(script);
            if (args != nullptr) for each (String^ a in args) psi->ArgumentList->Add(a);
            psi->WorkingDirectory = Path::GetDirectoryName(script);
            psi->UseShellExecute = false;
            psi->CreateNoWindow = true;
            psi->RedirectStandardOutput = true;
            psi->RedirectStandardError = true;
            psi->StandardOutputEncoding = gcnew UTF8Encoding(false);
            psi->StandardErrorEncoding = gcnew UTF8Encoding(false);
            psi->EnvironmentVariables["PYTHONUTF8"] = "1";
            psi->EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            Process^ p = gcnew Process();
            p->StartInfo = psi;
            job->Proc = p;
            jobs[id] = job;
            p->OutputDataReceived += gcnew DataReceivedEventHandler(job, &Job::OnOut);
            p->ErrorDataReceived += gcnew DataReceivedEventHandler(job, &Job::OnErr);
            p->EnableRaisingEvents = true;
            p->Exited += gcnew EventHandler(job, &Job::OnExit);
            if (!p->Start()) {
                jobs->Remove(id);
                Post("{\"event\":\"job.error\",\"jobId\":" + JsonUtil::Quote(id) + ",\"message\":\"无法启动 Python\"}");
                return "";
            }
            p->BeginOutputReadLine();
            p->BeginErrorReadLine();
            return id;
        } catch (Exception^ ex) {
            jobs->Remove(id);
            Post("{\"event\":\"job.error\",\"jobId\":" + JsonUtil::Quote(id) + ",\"message\":" + JsonUtil::Quote(ex->Message) + "}");
            return "";
        }
    }
    bool JobManager::Cancel(String^ id) {
        if (!jobs->ContainsKey(id)) return false;
        Job^ j = jobs[id];
        try {
            j->Canceled = true;
            if (j->Proc != nullptr && !j->Proc->HasExited) j->Proc->Kill(true);
            return true;
        } catch (...) { return false; }
    }
    String^ JobManager::ListJson() {
        StringBuilder^ b = gcnew StringBuilder("[");
        bool first = true;
        for each (KeyValuePair<String^, Job^> kv in jobs) {
            if (!first) b->Append((wchar_t)',');
            first = false;
            b->Append("{\"id\":")->Append(JsonUtil::Quote(kv.Value->Id));
            b->Append(",\"kind\":")->Append(JsonUtil::Quote(kv.Value->Kind));
            b->Append(",\"label\":")->Append(JsonUtil::Quote(kv.Value->Label));
            b->Append(",\"active\":true}");
        }
        b->Append((wchar_t)']');
        return b->ToString();
    }

    void Job::OnOut(Object^, DataReceivedEventArgs^ e) { if (e->Data != nullptr) Manager->JobLine(this, e->Data, false); }
    void Job::OnErr(Object^, DataReceivedEventArgs^ e) { if (e->Data != nullptr) Manager->JobLine(this, e->Data, true); }
    void Job::OnExit(Object^, EventArgs^) {
        int code = -1;
        try { code = Proc->ExitCode; } catch (...) { }
        double secs = (DateTime::Now - Started).TotalSeconds;
        StringBuilder^ b = gcnew StringBuilder();
        b->Append("{\"event\":\"job.done\",\"jobId\":")->Append(JsonUtil::Quote(Id));
        b->Append(",\"kind\":")->Append(JsonUtil::Quote(Kind));
        b->Append(",\"label\":")->Append(JsonUtil::Quote(Label));
        b->Append(",\"code\":")->Append(code.ToString());
        b->Append(",\"canceled\":")->Append(Canceled ? "true" : "false");
        b->Append(",\"seconds\":")->Append(secs.ToString("0.0", System::Globalization::CultureInfo::InvariantCulture));
        b->Append(",\"result\":")->Append(Result != nullptr ? Result : "null")->Append("}");
        Manager->Post(b->ToString());
        Manager->Remove(Id);
    }

    // --------------------------------------------------------- ProcessLauncher
    static String^ Q(String^ s) { return "\"" + (s ? s : "") + "\""; }

    int ProcessLauncher::LaunchPlain(String^ exe, String^ args, String^ cwd, String^% error) {
        error = "";
        try {
            if (!File::Exists(exe)) { error = "找不到程序：" + exe; return -1; }
            ProcessStartInfo^ psi = gcnew ProcessStartInfo(exe, args);
            psi->WorkingDirectory = cwd;
            psi->UseShellExecute = true;
            Process^ p = Process::Start(psi);
            return p != nullptr ? p->Id : -1;
        } catch (Exception^ ex) { error = ex->Message; return -1; }
    }

    ref class InjectedTask {
    public:
        String^ Injector;
        String^ Dll;
        String^ Exe;
        String^ Args;
        String^ Cwd;
        String^ Label;
        ILaunchSink^ Sink;
        void Run() {
            StringBuilder^ out = gcnew StringBuilder();
            int code = -1;
            try {
                ProcessStartInfo^ psi = gcnew ProcessStartInfo(Injector);
                psi->Arguments = Q(Dll) + " " + Q(Exe) + " " + (Args ? Args : "");
                psi->WorkingDirectory = Cwd;
                psi->UseShellExecute = false;
                psi->CreateNoWindow = true;
                psi->RedirectStandardOutput = true;
                psi->RedirectStandardError = true;
                psi->StandardOutputEncoding = gcnew UTF8Encoding(false);
                psi->StandardErrorEncoding = gcnew UTF8Encoding(false);
                Process^ p = Process::Start(psi);
                String^ so = p->StandardOutput->ReadToEnd();
                String^ se = p->StandardError->ReadToEnd();
                if (!p->WaitForExit(40000)) { try { p->Kill(true); } catch (...) { } }
                code = p->HasExited ? p->ExitCode : -1;
                out->Append(so)->Append(se);
            } catch (Exception^ ex) { out->Append(ex->Message); }
            String^ text = out->ToString();
            if (text->Length > 4000) text = text->Substring(0, 4000);
            String^ json = "{\"event\":\"launch.done\",\"label\":" + JsonUtil::Quote(Label) +
                ",\"code\":" + code.ToString() + ",\"ok\":" + (code == 0 ? "true" : "false") +
                ",\"output\":" + JsonUtil::Quote(text) + "}";
            if (Sink != nullptr) Sink->OnLaunchEvent(json);
        }
    };

    void ProcessLauncher::LaunchInjectedAsync(String^ injector, String^ dll, String^ exe,
                                              String^ args, String^ cwd, String^ label, ILaunchSink^ sink) {
        InjectedTask^ task = gcnew InjectedTask();
        task->Injector = injector; task->Dll = dll; task->Exe = exe; task->Args = args;
        task->Cwd = cwd; task->Label = label; task->Sink = sink;
        Thread^ t = gcnew Thread(gcnew ThreadStart(task, &InjectedTask::Run));
        t->IsBackground = true;
        t->Start();
    }
}
