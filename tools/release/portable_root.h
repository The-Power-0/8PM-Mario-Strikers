// SPDX-License-Identifier: GPL-3.0-or-later
// Session-local short path for legacy build tools and runtime libraries.
// No elevation, registry changes, or persistent install-location configuration.
#pragma once
#include <windows.h>
#include <string>
#include <algorithm>
#include <cwchar>

namespace portable {
inline std::wstring extended(std::wstring path) {
    if (path.rfind(L"\\\\?\\", 0) == 0) return path;
    if (path.rfind(L"\\\\", 0) == 0) return L"\\\\?\\UNC\\" + path.substr(2);
    return L"\\\\?\\" + path;
}
inline std::wstring module_folder() {
    wchar_t buffer[32768];
    DWORD length = GetModuleFileNameW(nullptr, buffer, 32768);
    if (!length || length >= 32768) return {};
    std::wstring path(buffer, length);
    auto split = path.find_last_of(L"\\/");
    if (split == std::wstring::npos) return {};
    bool drive_root = split == 2 || (split == 6 && path.rfind(L"\\\\?\\", 0) == 0);
    return path.substr(0, split + (drive_root ? 1 : 0));
}
inline std::wstring canonical(const std::wstring &path) {
    HANDLE h = CreateFileW(extended(path).c_str(), FILE_READ_ATTRIBUTES,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    if (h == INVALID_HANDLE_VALUE) return {};
    wchar_t buffer[32768];
    DWORD n = GetFinalPathNameByHandleW(h, buffer, 32768, FILE_NAME_NORMALIZED | VOLUME_NAME_DOS);
    CloseHandle(h);
    return n && n < 32768 ? std::wstring(buffer, n) : std::wstring();
}
inline bool same_folder(const std::wstring &a, const std::wstring &b) {
    auto open = [](const std::wstring &p) {
        return CreateFileW(extended(p).c_str(), FILE_READ_ATTRIBUTES,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING,
            FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    };
    HANDLE x = open(a), y = open(b);
    BY_HANDLE_FILE_INFORMATION u{}, v{};
    bool match = x != INVALID_HANDLE_VALUE && y != INVALID_HANDLE_VALUE &&
        GetFileInformationByHandle(x, &u) && GetFileInformationByHandle(y, &v) &&
        u.dwVolumeSerialNumber == v.dwVolumeSerialNumber &&
        u.nFileIndexHigh == v.nFileIndexHigh && u.nFileIndexLow == v.nFileIndexLow;
    if (x != INVALID_HANDLE_VALUE) CloseHandle(x);
    if (y != INVALID_HANDLE_VALUE) CloseHandle(y);
    return match;
}
class Root {
    std::wstring drive_, target_;
public:
    std::wstring path, physical;
    Root() = default;
    Root(const Root&) = delete;
    Root& operator=(const Root&) = delete;
    bool open(const std::wstring &folder) {
        if (folder.empty()) return false;
        physical = canonical(folder);
        if (physical.empty()) return false;
        // Keep ordinary paths ordinary; ensure the handoff path never depends on an alias.
        const bool local = physical.size() >= 7 && physical[5] == L':' && physical[6] == L'\\';
        std::wstring normal = local ? physical.substr(4) : folder;
        const bool short_enough = normal.size() <= 100 &&
            std::all_of(normal.begin(), normal.end(), [](wchar_t c){ return c > 0 && c < 128; });
        if (short_enough) { path = normal; physical = normal; return true; }
        if (!local) return false; // short drive projection is supported on local volumes.
        target_ = L"\\??\\" + normal;
        HANDLE mutex = CreateMutexW(nullptr, FALSE, L"Local\\8PM.Strikers.PortableDriveLease");
        if (!mutex) return false;
        DWORD locked = WaitForSingleObject(mutex, 10000);
        if (locked != WAIT_OBJECT_0 && locked != WAIT_ABANDONED) { CloseHandle(mutex); return false; }
        DWORD mask = GetLogicalDrives();
        if (mask) for (wchar_t c = L'Z'; c >= L'D'; --c) {
            if (mask & (1u << (c - L'A'))) continue;
            std::wstring candidate = std::wstring(1, c) + L":";
            wchar_t existing[32768];
            if (QueryDosDeviceW(candidate.c_str(), existing, 32768) ||
                GetLastError() != ERROR_FILE_NOT_FOUND) continue;
            if (!DefineDosDeviceW(DDD_RAW_TARGET_PATH | DDD_NO_BROADCAST_SYSTEM,
                                  candidate.c_str(), target_.c_str())) continue;
            drive_ = candidate;
            path = drive_ + L"\\";
            break;
        }
        ReleaseMutex(mutex); CloseHandle(mutex);
        if (drive_.empty()) return false;
        // Confirm the projection resolves to this exact installation, not another device.
        if (!same_folder(path, physical)) { close(); return false; }
        return true;
    }
    void close() {
        if (!drive_.empty()) {
            DefineDosDeviceW(DDD_REMOVE_DEFINITION | DDD_EXACT_MATCH_ON_REMOVE |
                DDD_RAW_TARGET_PATH | DDD_NO_BROADCAST_SYSTEM, drive_.c_str(), target_.c_str());
            drive_.clear();
        }
    }
    ~Root() { close(); }
};
inline bool open_or_report(Root &root, const std::wstring &folder) {
    if (root.open(folder)) return true;
    MessageBoxW(nullptr, L"Cannot open this installation or reserve a free temporary drive for its long path. "
        L"Use a writable local drive with a free drive letter (D–Z), then retry.",
        L"8PM Mario Strikers", MB_OK | MB_ICONERROR);
    return false;
}
// Launch a persistent GUI through its real (extended-length) path. Its own
// process acquires a new alias; the parent may safely release its alias.
inline bool handoff(const std::wstring &physical, const wchar_t *exe, const wchar_t *args) {
    std::wstring path = physical;
    if (!path.empty() && path.back() != L'\\') path += L'\\';
    path += exe;
    std::wstring command = L"\"" + path + L"\" " + args;
    wchar_t system[32768];
    UINT n = GetSystemDirectoryW(system, 32768);
    if (!n || n >= 32768) return false;
    STARTUPINFOW si = {sizeof si};
    PROCESS_INFORMATION p = {};
    if (!CreateProcessW(path.c_str(), command.data(), nullptr, nullptr, FALSE, 0,
                         nullptr, system, &si, &p)) return false;
    CloseHandle(p.hThread); CloseHandle(p.hProcess);
    return true;
}
}
