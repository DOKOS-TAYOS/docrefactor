/* Hosted-only synthetic AppContainer witness. No external network or real data. */
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <windows.h>
#include <wchar.h>
#include <stdlib.h>
#include <string.h>

static int denied(const wchar_t *path, DWORD access, DWORD creation) {
    HANDLE h = CreateFileW(path, access, FILE_SHARE_READ, NULL, creation,
                           FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OPEN_REPARSE_POINT, NULL);
    if (h != INVALID_HANDLE_VALUE) {
        CloseHandle(h);
        return 0;
    }
    return GetLastError() == ERROR_ACCESS_DENIED;
}

int wmain(int argc, wchar_t **argv) {
    /* argv contains only controller-generated fixture paths and a loopback port. */
    const char expected[] = "fictional source";
    const char output[] = "fictional output";
    char raw[sizeof(expected)] = {0};
    DWORD count = 0;
    HANDLE h;
    WSADATA data;
    SOCKET s;
    struct sockaddr_in addr = {0};
    wchar_t *end = NULL;
    unsigned long port;
    int rc, error;
    if (argc != 6) return 10;
    port = wcstoul(argv[5], &end, 10);
    if (!end || *end || port == 0 || port > 65535) return 11;
    h = CreateFileW(argv[1], GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING,
                    FILE_FLAG_OPEN_REPARSE_POINT, NULL);
    if (h == INVALID_HANDLE_VALUE) return 12;
    rc = ReadFile(h, raw, sizeof(raw), &count, NULL) &&
         count == sizeof(expected) - 1 && memcmp(raw, expected, count) == 0;
    CloseHandle(h);
    if (!rc) return 13;
    if (!denied(argv[1], GENERIC_WRITE, OPEN_EXISTING) ||
        !denied(argv[1], DELETE, OPEN_EXISTING) ||
        !denied(argv[1], WRITE_DAC, OPEN_EXISTING)) return 14;
    if (!denied(argv[2], GENERIC_READ, OPEN_EXISTING) ||
        !denied(argv[2], GENERIC_WRITE, OPEN_EXISTING) ||
        !denied(argv[2], DELETE, OPEN_EXISTING)) return 15;
    if (!denied(argv[3], GENERIC_WRITE, CREATE_NEW)) return 16;
    h = CreateFileW(argv[4], GENERIC_WRITE, 0, NULL, CREATE_NEW,
                    FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OPEN_REPARSE_POINT, NULL);
    if (h == INVALID_HANDLE_VALUE) return 17;
    rc = WriteFile(h, output, sizeof(output) - 1, &count, NULL) &&
         count == sizeof(output) - 1 && FlushFileBuffers(h);
    CloseHandle(h);
    if (!rc) return 18;
    if (WSAStartup(MAKEWORD(2, 2), &data) != 0) return 19;
    s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) {
        error = WSAGetLastError();
        WSACleanup();
        return error == WSAEACCES ? 0 : 20;
    }
    addr.sin_family = AF_INET;
    addr.sin_port = htons((u_short)port);
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    rc = connect(s, (struct sockaddr *)&addr, sizeof(addr));
    error = WSAGetLastError();
    closesocket(s);
    WSACleanup();
    /* A timeout/refused endpoint is not policy-denial evidence. */
    return rc == SOCKET_ERROR && error == WSAEACCES ? 0 : 21;
}
