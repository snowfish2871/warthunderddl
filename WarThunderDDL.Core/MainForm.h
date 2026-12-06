#pragma once

#include "Services.h"

using namespace System;
using namespace System::Windows::Forms;
using namespace System::Threading::Tasks;
using namespace Microsoft::Web::WebView2::Core;
using namespace Microsoft::Web::WebView2::WinForms;

namespace WarThunderDDL {

    public ref class MainForm : public Form, public IBackendSink, public IJobSink, public ILaunchSink {
    private:
        WebView2^ web;
        AppConfig^ cfg;
        BackendClient^ backend;
        JobManager^ jobs;
        bool navReady;
        bool backendStarted;
        System::Collections::Generic::List<String^>^ pendingJs;

        void BuildUi();
        void OnWebReady(Task^ task);
        void OnNavigationCompleted(Object^ sender, CoreWebView2NavigationCompletedEventArgs^ e);
        void OnWebMessage(Object^ sender, CoreWebView2WebMessageReceivedEventArgs^ e);
        void OnFormClosingInternal(Object^ sender, FormClosingEventArgs^ e);

        void PostToJs(String^ json);
        void ReplyOk(String^ id, String^ dataJson);
        void ReplyErr(String^ id, String^ message);
        void Dispatch(String^ id, String^ method, String^ paramsJson);
        void StartBackend();
        bool EnsureBackend();

        String^ ToolPath(String^ relative);
        String^ ConfigJson();
        String^ IssuesJson();
        String^ CacheJson();
        void ApplyConfigFromJson(String^ paramsJson);
        void LaunchCdkTool(String^ id, String^ exeName, String^ args, String^ label);
        void LaunchPlainTool(String^ id, String^ exe, String^ args, String^ cwd, String^ label);

    protected:
        virtual void WndProc(Message% m) override;
        virtual void OnResize(EventArgs^ e) override;
        virtual void OnHandleCreated(EventArgs^ e) override;

    public:
        MainForm();

        virtual void OnBackendLine(String^ line);
        virtual void OnJobEvent(String^ json);
        virtual void OnLaunchEvent(String^ json);
    };
}
