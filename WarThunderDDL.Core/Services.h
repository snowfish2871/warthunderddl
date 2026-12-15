#pragma once
using namespace System;
using namespace System::Collections::Generic;
using namespace System::Diagnostics;
using namespace System::IO;
using namespace System::Text;
using namespace System::Threading;

namespace WarThunderDDL {

    public ref class AppConfig {
    public:
        String^ GameDir;
        String^ CdkDir;
        String^ BlenderExe;
        String^ UeEditor;
        String^ IdaExe;
        String^ X64dbgExe;
        String^ PythonExe;
        String^ LastOutputDir;
        String^ UeProject;
        String^ Language;
        bool InjectChinese;
        bool SetupCompleted;

        AppConfig();
        static String^ ConfigDir();
        static String^ ConfigPath();
        static AppConfig^ Load();
        void Save();
        void AutoFill();
    };

    public ref class Paths abstract sealed {
    public:
        static String^ ToolRoot();
        static bool IsGameDir(String^ dir);
        static bool IsCdk(String^ dir);
        static String^ FindGameDir();
        static String^ FindCdk(String^ gameDir);
        static String^ FindBlender();
        static String^ FindUeEditor();
        static String^ FindIda();
        static String^ FindX64dbg();
        static String^ FindPython(String^ toolRoot);
        static List<String^>^ CheckCdk(String^ cdk, String^ gameDir, String^ toolRoot);
        static bool EnsureCjkFonts(String^ cdk, String^ toolRoot, String^% message);
        static int CountEntries(String^ dir);
    };

    public interface class IBackendSink {
        void OnBackendLine(String^ line);
    };

    public ref class BackendClient {
    private:
        Process^ proc;
        StreamWriter^ input;
        IBackendSink^ sink;
        String^ root;
        String^ lastPython;
        String^ lastScript;
        bool stopping;
        void OnOut(Object^ sender, DataReceivedEventArgs^ e);
        void OnErr(Object^ sender, DataReceivedEventArgs^ e);
        void OnExit(Object^ sender, EventArgs^ e);
    public:
        BackendClient(IBackendSink^ sink, String^ toolRoot);
        bool Start(String^ python, String^ scriptPath);
        bool Running();
        void Send(String^ line);
        void Stop();
        bool Restart();
    };

    public interface class IJobSink {
        void OnJobEvent(String^ json);
    };

    ref class JobManager;

    public ref class Job {
    public:
        String^ Id;
        String^ Kind;
        String^ Label;
        String^ Result;
        DateTime Started;
        Process^ Proc;
        JobManager^ Manager;
        bool Canceled;
        void OnOut(Object^ sender, DataReceivedEventArgs^ e);
        void OnErr(Object^ sender, DataReceivedEventArgs^ e);
        void OnExit(Object^ sender, EventArgs^ e);
    };

    public ref class JobManager {
    private:
        Dictionary<String^, Job^>^ jobs;
        IJobSink^ sink;
        int seq;
    public:
        JobManager(IJobSink^ sink);
        void JobLine(Job^ job, String^ line, bool err);
        String^ Start(String^ kind, String^ label, String^ python, String^ script,
                      String^ cdk, List<String^>^ args);
        bool Cancel(String^ id);
        void Post(String^ json);
        void Remove(String^ id);
        String^ ListJson();
        int ActiveCount();
    };

    public interface class ILaunchSink {
        void OnLaunchEvent(String^ json);
    };

    public ref class ProcessLauncher abstract sealed {
    public:
        static int LaunchPlain(String^ exe, String^ args, String^ cwd, String^% error);
        static void LaunchInjectedAsync(String^ injector, String^ dll, String^ exe,
                                        String^ args, String^ cwd, String^ label, ILaunchSink^ sink);
    };
}
