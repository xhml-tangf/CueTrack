// SPDX-License-Identifier: AGPL-3.0-only
#include <windows.h>
#include <wchar.h>

int WINAPI wWinMain(HINSTANCE h, HINSTANCE prev, PWSTR args, int show) {
    wchar_t directory[32768], python[32768];
    DWORD len = GetModuleFileNameW(NULL, directory, 32768);
    if (!len || len > 32700) return 1;
    *wcsrchr(directory, L'\\') = 0;
    wcscat(directory, L"\\runtime");
    wcscpy(python, directory);
    wcscat(python, L"\\pythonw.exe");
    wchar_t command[] = L"pythonw.exe -B -X utf8 app\\desktop.py";
    STARTUPINFOW si = {.cb = sizeof(si)};
    PROCESS_INFORMATION pi = {0};
    if (!CreateProcessW(python, command, NULL, NULL, FALSE, 0, NULL, directory, &si, &pi)) {
        MessageBoxW(NULL, L"Please extract the entire CueTrack ZIP before launching.", L"CueTrack", MB_ICONERROR);
        return 1;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
}
