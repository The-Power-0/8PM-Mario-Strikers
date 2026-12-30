// Game-free native test: cl /nologo /EHsc /std:c++17 /utf-8 tests\portable_root_win32.cpp user32.lib
#include "../tools/release/portable_root.h"
#include <filesystem>
#include <fstream>
#include <iostream>

int wmain() {
    namespace fs = std::filesystem;
    auto shallow = fs::temp_directory_path() / (L"8PM-root-test-" + std::to_wstring(GetCurrentProcessId()));
    auto deep = shallow / std::wstring(64, L'a') / std::wstring(64, L'b') / std::wstring(64, L'c') / std::wstring(64, L'd');
    std::error_code ec;
    fs::create_directories(portable::extended(deep.wstring()), ec);
    if (ec) { std::wcerr << ec.message().c_str(); return 1; }
    std::wstring alias;
    int result = 0;
    {
        portable::Root lease;
        if (!lease.open(deep.wstring())) result = 2;
        else {
            alias = lease.path;
            if (alias.size() > 4 || !portable::same_folder(alias, portable::extended(deep.wstring()))) result = 3;
            else {
                std::ofstream fixture(fs::path(alias) / L"fixture.txt");
                fixture << "8PM";
                fixture.close();
                if (!fs::is_regular_file(portable::extended((deep/L"fixture.txt").wstring()))) result = 4;
            }
        }
    }
    if (!alias.empty() && GetFileAttributesW(alias.c_str()) != INVALID_FILE_ATTRIBUTES) result = 5;
    fs::remove_all(portable::extended(shallow.wstring()), ec);
    return result;
}
