#pragma once
using namespace System;
using namespace System::Text;

namespace WarThunderDDL {
    public ref class JsonUtil abstract sealed {
    public:
        static String^ Quote(String^ s) {
            if (s == nullptr) return "\"\"";
            StringBuilder^ b = gcnew StringBuilder();
            b->Append((wchar_t)'"');
            for each (wchar_t ch in s) {
                switch (ch) {
                    case '"': b->Append("\\\""); break;
                    case '\\': b->Append("\\\\"); break;
                    case '\b': b->Append("\\b"); break;
                    case '\f': b->Append("\\f"); break;
                    case '\n': b->Append("\\n"); break;
                    case '\r': b->Append("\\r"); break;
                    case '\t': b->Append("\\t"); break;
                    default:
                        if (ch < 0x20) b->AppendFormat("\\u{0:x4}", (int)ch);
                        else b->Append(ch);
                        break;
                }
            }
            b->Append((wchar_t)'"');
            return b->ToString();
        }
        static String^ Obj() { return "{}"; }
        static String^ Arr() { return "[]"; }
        static String^ Join(array<String^>^ parts, String^ sep) { return String::Join(sep, parts); }
    };
}
