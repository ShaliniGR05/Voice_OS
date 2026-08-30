import os
import subprocess
import uuid
from typing import Optional
from voice_os.utils import config


class WhisperTranscriber:
    """Handles speech-to-text transcription using a local Whisper.cpp binary."""

    def __init__(
        self,
        cli_path: Optional[str] = None,
        model_path: Optional[str] = None,
        temp_dir: Optional[str] = None,
    ) -> None:
        """Initializes the transcriber with paths to whisper-cli and model binary.

        Args:
            cli_path: Path to the whisper-cli executable.
            model_path: Path to the Whisper model file.
            temp_dir: Path to directory for temporary WAV files.
        """
        self.cli_path = cli_path or config.WHISPER_CLI_PATH
        self.model_path = model_path or config.WHISPER_MODEL_PATH
        self.temp_dir = temp_dir or config.TEMP_DIR

        # Validate paths
        if not os.path.exists(self.cli_path):
            raise FileNotFoundError(f"Whisper CLI not found at: {self.cli_path}")
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(f"Whisper model not found at: {self.model_path}")

        # Ensure temp directory exists
        os.makedirs(self.temp_dir, exist_ok=True)

    def transcribe(self, wav_bytes: bytes, language: str = "en") -> str:
        """Transcribes raw WAV audio bytes to text.

        Args:
            wav_bytes: Raw bytes of a 16kHz, 16-bit, mono WAV file.
            language: Language code for transcription.

        Returns:
            The recognized text string (empty string if no speech or error).
        """
        # Create a unique temporary file path
        temp_file_name = f"voice_os_temp_{uuid.uuid4().hex}.wav"
        temp_file_path = os.path.join(self.temp_dir, temp_file_name)

        try:
            # Write WAV bytes to the temporary file
            with open(temp_file_path, "wb") as f:
                f.write(wav_bytes)

            # Build command list
            # -nt: no timestamps, -np: no prints other than results
            command = [
                self.cli_path,
                "-m", self.model_path,
                "-f", temp_file_path,
                "-nt",
                "-np",
                "-l", language
            ]

            # Execute Whisper CLI
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True
            )

            # Process output text
            transcription = result.stdout.strip()

            # Handle Whisper-specific noise indicators
            if transcription.upper() in ("[BLANK_AUDIO]", "[MUSIC]", "[NOISE]"):
                return ""

            return transcription

        except subprocess.CalledProcessError as e:
            # log or handle error
            print(f"Error running Whisper CLI: {e.stderr}")
            return ""
        except Exception as e:
            print(f"Error during transcription: {e}")
            return ""
        finally:
            # Always clean up temporary WAV file
            if os.path.exists(temp_file_path):
                try:
                    os.remove(temp_file_path)
                except OSError as e:
                    print(f"Failed to remove temp file {temp_file_path}: {e}")


class GoogleTranscriber:
    """Handles speech-to-text transcription using the Google Web Speech API."""

    def __init__(self) -> None:
        """Initializes the transcriber."""
        import speech_recognition as sr
        self.recognizer = sr.Recognizer()

    def transcribe(self, wav_bytes: bytes, language: str = "en") -> str:
        """Transcribes raw WAV audio bytes to text using Google Web Speech API.

        Args:
            wav_bytes: Raw bytes of a 16kHz, 16-bit, mono WAV file.
            language: Language code for transcription.

        Returns:
            The recognized text string (empty string if no speech or error).
        """
        import io
        import speech_recognition as sr

        try:
            audio_file = io.BytesIO(wav_bytes)
            with sr.AudioFile(audio_file) as source:
                audio = self.recognizer.record(source)

            # Map simple language codes to full locales
            lang_code = "en-US" if language == "en" else language

            transcription = self.recognizer.recognize_google(audio, language=lang_code)
            return transcription.strip()

        except sr.UnknownValueError:
            return ""
        except sr.RequestError as e:
            print(f"Google Speech Recognition service error: {e}")
            return ""
        except Exception as e:
            print(f"Error during Google transcription: {e}")
            return ""

