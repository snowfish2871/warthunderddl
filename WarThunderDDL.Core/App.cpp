#include "App.h"
#include "MainForm.h"
using namespace System;
using namespace System::Windows::Forms;

namespace WarThunderDDL {
    void App::Run() {
        try {
            Application::SetHighDpiMode(HighDpiMode::PerMonitorV2);
        } catch (...) { }
        Application::EnableVisualStyles();
        Application::SetCompatibleTextRenderingDefault(false);
        Application::Run(gcnew MainForm());
    }
}
