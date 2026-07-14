#define NOMINMAX
#include <windows.h>
#include <mmsystem.h>
#include "whisper.h"

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <cmath>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#pragma comment(lib, "winmm.lib")

namespace {

constexpr int kSampleRate = 16000;
constexpr int kChannels = 1;
constexpr int kBitsPerSample = 16;
constexpr int kBufferMs = 100;
constexpr int kNumBuffers = 4;

struct StreamOptions {
    int threads = 4;
    int audio_ctx = 768;
    int max_tokens = 48;
    int min_speech_ms = 400;
    int silence_ms = 700;
    int pre_roll_ms = 300;
    int max_speech_ms = 8000;
    float vad_rms = 0.006f;
};

std::mutex g_mutex;
std::condition_variable g_cv;
std::deque<std::vector<int16_t>> g_chunks;
std::atomic<bool> g_running{true};

std::string narrow(const std::wstring & s) {
    if (s.empty()) {
        return "";
    }
    const int needed = WideCharToMultiByte(CP_UTF8, 0, s.c_str(), -1, nullptr, 0, nullptr, nullptr);
    std::string out(needed - 1, '\0');
    WideCharToMultiByte(CP_UTF8, 0, s.c_str(), -1, out.data(), needed, nullptr, nullptr);
    return out;
}

BOOL WINAPI on_ctrl(DWORD type) {
    if (type == CTRL_C_EVENT || type == CTRL_CLOSE_EVENT || type == CTRL_BREAK_EVENT) {
        g_running = false;
        g_cv.notify_all();
        return TRUE;
    }
    return FALSE;
}

void quiet_log(enum ggml_log_level level, const char * text, void *) {
    if (level >= GGML_LOG_LEVEL_ERROR && text) {
        std::fputs(text, stderr);
    }
}

void CALLBACK wave_proc(HWAVEIN hwi, UINT msg, DWORD_PTR, DWORD_PTR p1, DWORD_PTR) {
    if (msg != WIM_DATA || !g_running) {
        return;
    }

    auto * header = reinterpret_cast<WAVEHDR *>(p1);
    if (header->dwBytesRecorded > 0) {
        const auto * data = reinterpret_cast<const int16_t *>(header->lpData);
        const size_t samples = header->dwBytesRecorded / sizeof(int16_t);
        {
            std::lock_guard<std::mutex> lock(g_mutex);
            g_chunks.emplace_back(data, data + samples);
        }
        g_cv.notify_one();
    }

    header->dwFlags = 0;
    header->dwBytesRecorded = 0;
    waveInPrepareHeader(hwi, header, sizeof(WAVEHDR));
    waveInAddBuffer(hwi, header, sizeof(WAVEHDR));
}

void list_devices() {
    const UINT count = waveInGetNumDevs();
    std::printf("Input devices:\n");
    for (UINT i = 0; i < count; ++i) {
        WAVEINCAPSW caps{};
        if (waveInGetDevCapsW(i, &caps, sizeof(caps)) == MMSYSERR_NOERROR) {
            std::printf("  %u: %s\n", i, narrow(caps.szPname).c_str());
        }
    }
}

float rms_level(const std::vector<int16_t> & samples) {
    if (samples.empty()) {
        return 0.0f;
    }

    double sum = 0.0;
    for (const int16_t sample : samples) {
        const double v = static_cast<double>(sample) / 32768.0;
        sum += v * v;
    }
    return static_cast<float>(std::sqrt(sum / samples.size()));
}

void append_limited(std::vector<int16_t> & dst, const std::vector<int16_t> & src, size_t max_samples) {
    dst.insert(dst.end(), src.begin(), src.end());
    if (dst.size() > max_samples) {
        dst.erase(dst.begin(), dst.begin() + (dst.size() - max_samples));
    }
}

std::vector<int16_t> flatten(const std::deque<std::vector<int16_t>> & chunks) {
    size_t total = 0;
    for (const auto & chunk : chunks) {
        total += chunk.size();
    }

    std::vector<int16_t> out;
    out.reserve(total);
    for (const auto & chunk : chunks) {
        out.insert(out.end(), chunk.begin(), chunk.end());
    }
    return out;
}

void transcribe(
    struct whisper_context * ctx,
    const std::vector<int16_t> & samples,
    const std::string & language,
    const StreamOptions & options) {
    std::vector<float> pcmf32;
    pcmf32.reserve(samples.size());
    for (const int16_t sample : samples) {
        pcmf32.push_back(static_cast<float>(sample) / 32768.0f);
    }

    whisper_full_params params = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    params.n_threads = options.threads;
    params.language = language.c_str();
    params.no_context = true;
    params.no_timestamps = true;
    params.single_segment = true;
    params.audio_ctx = options.audio_ctx;
    params.max_tokens = options.max_tokens;
    params.suppress_nst = true;
    params.temperature = 0.0f;
    params.temperature_inc = 0.0f;
    params.no_speech_thold = 0.45f;
    params.logprob_thold = -0.6f;
    params.print_progress = false;
    params.print_realtime = false;
    params.print_timestamps = false;

    if (whisper_full(ctx, params, pcmf32.data(), static_cast<int>(pcmf32.size())) != 0) {
        std::fprintf(stderr, "whisper_full failed\n");
        return;
    }

    const int n_segments = whisper_full_n_segments(ctx);
    bool printed = false;
    for (int i = 0; i < n_segments; ++i) {
        if (whisper_full_get_segment_no_speech_prob(ctx, i) > 0.55f) {
            continue;
        }
        const char * text = whisper_full_get_segment_text(ctx, i);
        if (text && text[0]) {
            std::printf("%s", text);
            printed = true;
        }
    }
    if (printed) {
        std::printf("\n");
    }
}

void usage() {
    std::puts(
        "usage: wisper_stream.exe [options]\n"
        "\n"
        "options:\n"
        "  --list-devices          show microphone device IDs and exit\n"
        "  --device N              microphone device ID, default is Windows default\n"
        "  --model PATH            model path\n"
        "  --language LANG         spoken language, default en\n"
        "  --threads N             whisper threads, default 4\n"
        "  --step-ms N             accepted for old commands; endpoint mode ignores it\n"
        "  --length-ms N           max phrase length, default 8000, minimum 4000\n"
        "  --audio-ctx N           smaller is faster, default 768, 0 means full\n"
        "  --max-tokens N          cap generated tokens per phrase, default 48\n"
        "  --vad-rms N             speech start RMS level, default 0.006\n"
        "  --silence-ms N          phrase ends after this silence, default 700\n"
        "  --min-speech-ms N       ignore shorter noise bursts, default 400\n"
        "\n"
        "example:\n"
        "  wisper_stream.exe --device 1 --vad-rms 0.006\n");
}

} // namespace

int wmain(int argc, wchar_t ** argv) {
    std::wstring model = L"whisper.cpp\\models\\ggml-base.en.bin";
    std::wstring language = L"en";
    int device = WAVE_MAPPER;
    int step_ms = 1000;
    int length_ms = 8000;
    StreamOptions options;

    for (int i = 1; i < argc; ++i) {
        const std::wstring arg = argv[i];
        if (arg == L"--help" || arg == L"-h") {
            usage();
            return 0;
        } else if (arg == L"--list-devices") {
            list_devices();
            return 0;
        } else if (arg == L"--device" && i + 1 < argc) {
            device = std::wcstol(argv[++i], nullptr, 10);
        } else if (arg == L"--model" && i + 1 < argc) {
            model = argv[++i];
        } else if (arg == L"--language" && i + 1 < argc) {
            language = argv[++i];
        } else if (arg == L"--threads" && i + 1 < argc) {
            options.threads = std::wcstol(argv[++i], nullptr, 10);
        } else if (arg == L"--step-ms" && i + 1 < argc) {
            step_ms = std::wcstol(argv[++i], nullptr, 10);
        } else if (arg == L"--length-ms" && i + 1 < argc) {
            length_ms = std::wcstol(argv[++i], nullptr, 10);
        } else if (arg == L"--audio-ctx" && i + 1 < argc) {
            options.audio_ctx = std::wcstol(argv[++i], nullptr, 10);
        } else if (arg == L"--max-tokens" && i + 1 < argc) {
            options.max_tokens = std::wcstol(argv[++i], nullptr, 10);
        } else if (arg == L"--vad-rms" && i + 1 < argc) {
            options.vad_rms = std::wcstof(argv[++i], nullptr);
        } else if (arg == L"--silence-ms" && i + 1 < argc) {
            options.silence_ms = std::wcstol(argv[++i], nullptr, 10);
        } else if (arg == L"--min-speech-ms" && i + 1 < argc) {
            options.min_speech_ms = std::wcstol(argv[++i], nullptr, 10);
        } else {
            std::fwprintf(stderr, L"unknown or incomplete option: %s\n", arg.c_str());
            usage();
            return 2;
        }
    }

    SetConsoleCtrlHandler(on_ctrl, TRUE);
    whisper_log_set(quiet_log, nullptr);

    options.max_speech_ms = std::max(4000, length_ms);

    std::printf("Loading model once: %s\n", narrow(model).c_str());
    whisper_context_params cparams = whisper_context_default_params();
    cparams.use_gpu = true;
    struct whisper_context * ctx = whisper_init_from_file_with_params(narrow(model).c_str(), cparams);
    if (!ctx) {
        std::fprintf(stderr, "failed to load model\n");
        return 1;
    }

    WAVEFORMATEX fmt{};
    fmt.wFormatTag = WAVE_FORMAT_PCM;
    fmt.nChannels = kChannels;
    fmt.nSamplesPerSec = kSampleRate;
    fmt.wBitsPerSample = kBitsPerSample;
    fmt.nBlockAlign = fmt.nChannels * fmt.wBitsPerSample / 8;
    fmt.nAvgBytesPerSec = fmt.nSamplesPerSec * fmt.nBlockAlign;

    HWAVEIN hwi = nullptr;
    MMRESULT res = waveInOpen(&hwi, device == WAVE_MAPPER ? WAVE_MAPPER : static_cast<UINT>(device), &fmt,
                              reinterpret_cast<DWORD_PTR>(wave_proc), 0, CALLBACK_FUNCTION);
    if (res != MMSYSERR_NOERROR) {
        std::fprintf(stderr, "failed to open microphone at 16 kHz mono PCM. Try --list-devices and --device N.\n");
        whisper_free(ctx);
        return 1;
    }

    const int buffer_samples = kSampleRate * kBufferMs / 1000;
    std::vector<std::vector<int16_t>> buffers(kNumBuffers, std::vector<int16_t>(buffer_samples));
    std::vector<WAVEHDR> headers(kNumBuffers);
    for (int i = 0; i < kNumBuffers; ++i) {
        headers[i].lpData = reinterpret_cast<LPSTR>(buffers[i].data());
        headers[i].dwBufferLength = static_cast<DWORD>(buffers[i].size() * sizeof(int16_t));
        waveInPrepareHeader(hwi, &headers[i], sizeof(WAVEHDR));
        waveInAddBuffer(hwi, &headers[i], sizeof(WAVEHDR));
    }

    std::printf(
        "Listening. Press Ctrl+C to stop. endpoint mode, max_phrase=%d ms, silence=%d ms, audio_ctx=%d, max_tokens=%d, vad_rms=%.3f\n\n",
        options.max_speech_ms,
        options.silence_ms,
        options.audio_ctx,
        options.max_tokens,
        options.vad_rms);
    waveInStart(hwi);

    const std::string language_utf8 = narrow(language);
    const size_t max_phrase_samples = static_cast<size_t>(kSampleRate) * options.max_speech_ms / 1000;
    const size_t pre_roll_samples = static_cast<size_t>(kSampleRate) * options.pre_roll_ms / 1000;
    const int chunk_ms = kBufferMs;

    std::deque<std::vector<int16_t>> pre_roll;
    size_t pre_roll_count = 0;
    std::vector<int16_t> phrase;
    bool in_speech = false;
    int speech_ms = 0;
    int quiet_ms = 0;

    while (g_running) {
        std::unique_lock<std::mutex> lock(g_mutex);
        g_cv.wait_for(lock, std::chrono::milliseconds(100), [] { return !g_chunks.empty() || !g_running; });
        while (!g_chunks.empty()) {
            auto chunk = std::move(g_chunks.front());
            g_chunks.pop_front();
            lock.unlock();

            const float chunk_rms = rms_level(chunk);
            const bool speechy = chunk_rms >= options.vad_rms;

            if (!in_speech) {
                pre_roll.push_back(chunk);
                pre_roll_count += pre_roll.back().size();
                while (pre_roll_count > pre_roll_samples && !pre_roll.empty()) {
                    pre_roll_count -= pre_roll.front().size();
                    pre_roll.pop_front();
                }

                if (speechy) {
                    in_speech = true;
                    phrase = flatten(pre_roll);
                    pre_roll.clear();
                    pre_roll_count = 0;
                    speech_ms = chunk_ms;
                    quiet_ms = 0;
                    std::printf("[speech start rms %.3f]\n", chunk_rms);
                }
            } else {
                append_limited(phrase, chunk, max_phrase_samples);
                speech_ms += chunk_ms;

                if (speechy) {
                    quiet_ms = 0;
                } else {
                    quiet_ms += chunk_ms;
                }

                const bool enough_speech = speech_ms >= options.min_speech_ms;
                const bool phrase_done = enough_speech && quiet_ms >= options.silence_ms;
                const bool phrase_full = phrase.size() >= max_phrase_samples;

                if (phrase_done || phrase_full) {
                    const auto snapshot = phrase;
                    const float phrase_rms = rms_level(snapshot);
                    phrase.clear();
                    in_speech = false;
                    speech_ms = 0;
                    quiet_ms = 0;

                    if (phrase_rms >= options.vad_rms) {
                        std::printf("\n--- phrase %.1f sec, rms %.3f ---\n", snapshot.size() / static_cast<double>(kSampleRate), phrase_rms);
                        transcribe(ctx, snapshot, language_utf8, options);
                    }
                }
            }
            lock.lock();
        }
        lock.unlock();
    }

    waveInStop(hwi);
    waveInReset(hwi);
    for (auto & header : headers) {
        waveInUnprepareHeader(hwi, &header, sizeof(WAVEHDR));
    }
    waveInClose(hwi);
    whisper_free(ctx);
    std::puts("\nStopped.");
    return 0;
}
