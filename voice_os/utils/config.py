import os

# Base Directories
WORKSPACE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VOICE_OS_DIR = os.path.join(WORKSPACE_DIR, "voice_os")

# Whisper.cpp Configuration
WHISPER_CLI_PATH = os.path.abspath(os.path.join(WORKSPACE_DIR, "whisper.cpp", "build", "bin", "Release", "whisper-cli.exe"))
WHISPER_MODEL_PATH = os.path.abspath(os.path.join(WORKSPACE_DIR, "whisper.cpp", "models", "ggml-base.en.bin"))

# Whisper Stream Configuration
WHISPER_STREAM_PATH = os.path.abspath(os.path.join(WORKSPACE_DIR, "whisper.cpp", "whisper-stream.exe"))
if not os.path.exists(WHISPER_STREAM_PATH):
    WHISPER_STREAM_PATH = os.path.abspath(os.path.join(WORKSPACE_DIR, "whisper.cpp", "wisper_stream.exe"))

WHISPER_STREAM_DEVICE = 0
WHISPER_STREAM_LANGUAGE = "en"
WHISPER_STREAM_VAD_RMS = 0.0003
WHISPER_STREAM_SILENCE_MS = 1500
WHISPER_STREAM_MIN_SPEECH_MS = 500
WHISPER_STREAM_LENGTH_MS = 30000

# Speech-to-Text Engine Selection ("whisper" or "google")
STT_ENGINE = "google"


# Audio Recording Settings
SAMPLE_RATE = 16000  # Whisper.cpp requires 16000Hz
SAMPLE_WIDTH = 2     # 16-bit audio
CHANNELS = 1         # Mono audio

# Temporary files directory
TEMP_DIR = os.path.join(WORKSPACE_DIR, "temp")
CACHE_FILE = os.path.join(TEMP_DIR, "context_cache.json")

# Voice Activity Detection (VAD) / Recognition Settings
ENERGY_THRESHOLD = 300            # Default threshold for speech recognition
DYNAMIC_ENERGY_THRESHOLD = True   # Automatically adjust to ambient noise
PAUSE_THRESHOLD = 0.8             # Seconds of silence before a phrase is considered complete

# LLM Configuration
LLM_MODE = "ollama"               # Can be "ollama" or "mock"
OLLAMA_API_URL = "http://localhost:11434"
OLLAMA_MODEL = "llama3.1:latest"
# OLLAMA_API_URL = "https://uncomforted-agnatical-orion.ngrok-free.dev"
# OLLAMA_MODEL = "ornith:35b"
