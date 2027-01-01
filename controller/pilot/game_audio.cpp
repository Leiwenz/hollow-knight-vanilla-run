// Windows process loopback, attached to the verified Hollow Knight executable.
// stdout: HKPCM01\n then repeated { QPC in 100 ns, frame count, flags, stereo S16LE }.
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <propidl.h>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cwchar>
#include <memory>
#include <string>
#include <vector>

namespace {
void check(HRESULT result) {
    if (FAILED(result)) throw result;
}
struct Close {
    void operator()(void *handle) const { CloseHandle(handle); }
};
using Handle = std::unique_ptr<void, Close>;
struct ReleaseCom {
    template<class T> void operator()(T *p) const { p->Release(); }
};
template<class T> using Com = std::unique_ptr<T, ReleaseCom>;

class Done final : public IActivateAudioInterfaceCompletionHandler {
    std::atomic<ULONG> refs{1};
public:
    Handle ready{CreateEventW(nullptr, FALSE, FALSE, nullptr)};
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void **out) override {
        if (!out) return E_POINTER;
        *out = nullptr;
        if (riid != __uuidof(IUnknown) && riid != __uuidof(IAgileObject) &&
            riid != __uuidof(IActivateAudioInterfaceCompletionHandler)) return E_NOINTERFACE;
        *out = static_cast<IActivateAudioInterfaceCompletionHandler *>(this);
        AddRef();
        return S_OK;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return ++refs; }
    ULONG STDMETHODCALLTYPE Release() override {
        ULONG n = --refs;
        if (!n) delete this;
        return n;
    }
    HRESULT STDMETHODCALLTYPE ActivateCompleted(IActivateAudioInterfaceAsyncOperation *) override {
        return SetEvent(ready.get()) ? S_OK : HRESULT_FROM_WIN32(GetLastError());
    }
};

Com<IAudioClient> activate(DWORD pid) {
    // Layout of AUDIOCLIENT_ACTIVATION_PARAMS on SDKs missing
    // audioclientactivationparams.h. Type 1 = process loopback, mode 0 = include tree.
    struct Params { DWORD type, pid, mode; } params{1, pid, 0};
    static_assert(sizeof(Params) == 12);
    PROPVARIANT data{};
    data.vt = VT_BLOB;
    data.blob.cbSize = sizeof(params);
    data.blob.pBlobData = reinterpret_cast<BYTE *>(&params);
    Com<Done> done(new Done);
    if (!done->ready) throw HRESULT_FROM_WIN32(GetLastError());
    IActivateAudioInterfaceAsyncOperation *operation = nullptr;
    check(ActivateAudioInterfaceAsync(L"VAD\\Process_Loopback", __uuidof(IAudioClient),
                                      &data, done.get(), &operation));
    Com<IActivateAudioInterfaceAsyncOperation> op(operation);
    if (WaitForSingleObject(done->ready.get(), 5000) != WAIT_OBJECT_0)
        throw HRESULT_FROM_WIN32(ERROR_TIMEOUT);
    HRESULT result = E_FAIL;
    IUnknown *out = nullptr;
    check(op->GetActivateResult(&result, &out));
    Com<IUnknown> object(out);
    check(result);
    if (!object) throw E_POINTER;
    IAudioClient *client = nullptr;
    check(object->QueryInterface(IID_PPV_ARGS(&client)));
    return Com<IAudioClient>(client);
}

void send(const void *data, DWORD n) {
    DWORD count = 0;
    if (!WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), data, n, &count, nullptr) || count != n)
        throw HRESULT_FROM_WIN32(ERROR_BROKEN_PIPE);
}

void capture(DWORD pid) {
    Handle target(OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid));
    if (!target) throw HRESULT_FROM_WIN32(GetLastError());
    WCHAR buffer[32768];
    DWORD size = ARRAYSIZE(buffer);
    if (!QueryFullProcessImageNameW(target.get(), 0, buffer, &size)) throw E_ACCESSDENIED;
    const WCHAR *base = wcsrchr(buffer, L'\\');
    // The isolated test build uses a separate, synthetic signal source.
#ifdef HK_AUDIO_TEST_SOURCE
    const WCHAR *allowed = L"python.exe";
#else
    const WCHAR *allowed = L"hollow_knight.exe";
#endif
    if (!base || _wcsicmp(base + 1, allowed)) throw E_ACCESSDENIED;
    auto client = activate(pid);
    WAVEFORMATEX fmt{WAVE_FORMAT_PCM, 2, 48000, 192000, 4, 16, 0};
    const DWORD flags = AUDCLNT_STREAMFLAGS_LOOPBACK | AUDCLNT_STREAMFLAGS_EVENTCALLBACK |
                        AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM;
    check(client->Initialize(AUDCLNT_SHAREMODE_SHARED, flags, 1000000, 0, &fmt, nullptr));
    Handle event(CreateEventW(nullptr, FALSE, FALSE, nullptr));
    if (!event) throw HRESULT_FROM_WIN32(GetLastError());
    check(client->SetEventHandle(event.get()));
    IAudioCaptureClient *service = nullptr;
    check(client->GetService(IID_PPV_ARGS(&service)));
    Com<IAudioCaptureClient> reader(service);
    HANDLE wait[] = {target.get(), event.get()};
    HANDLE input = GetStdHandle(STD_INPUT_HANDLE);
    std::vector<BYTE> packet;
    check(client->Start());
    send("HKPCM01\n", 8);
    for (;;) {
        DWORD pending = 0;
        if (!PeekNamedPipe(input, nullptr, 0, nullptr, &pending, nullptr) || pending) break;
        DWORD wake = WaitForMultipleObjects(2, wait, FALSE, 40);
        if (wake == WAIT_OBJECT_0) throw HRESULT_FROM_WIN32(ERROR_PROCESS_ABORTED);
        if (wake == WAIT_FAILED) throw HRESULT_FROM_WIN32(GetLastError());
        for (;;) {
            UINT32 frames = 0;
            check(reader->GetNextPacketSize(&frames));
            if (!frames) break;
            BYTE *audio = nullptr;
            DWORD packetFlags = 0;
            UINT64 stamp = 0;
            check(reader->GetBuffer(&audio, &frames, &packetFlags, nullptr, &stamp));
            if (!frames) break;
            DWORD bytes = frames * fmt.nBlockAlign;
            packet.resize(bytes + 16);
            CopyMemory(packet.data(), &stamp, 8);
            CopyMemory(packet.data() + 8, &frames, 4);
            CopyMemory(packet.data() + 12, &packetFlags, 4);
            if ((packetFlags & AUDCLNT_BUFFERFLAGS_SILENT) || !audio)
                ZeroMemory(packet.data() + 16, bytes);
            else
                CopyMemory(packet.data() + 16, audio, bytes);
            check(reader->ReleaseBuffer(frames));
            send(packet.data(), static_cast<DWORD>(packet.size()));
        }
    }
    check(client->Stop());
}
} // namespace

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    char *tail = nullptr;
    DWORD pid = strtoul(argv[1], &tail, 10);
    if (!pid || !tail || *tail != '\0') return 2;
    HRESULT status = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    if (FAILED(status)) return 3;
    int result = 0;
    try { capture(pid); }
    catch (HRESULT hr) {
        std::fprintf(stderr, "Process audio unavailable (HRESULT 0x%08lx)\n",
                     static_cast<unsigned long>(hr));
        result = 1;
    }
    CoUninitialize();
    return result;
}
