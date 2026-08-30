import io
import os
import unittest
import wave
from voice_os.speech.transcriber import WhisperTranscriber
from voice_os.utils import config


class TestWhisperTranscriber(unittest.TestCase):
    """Unit tests for WhisperTranscriber."""

    def setUp(self) -> None:
        """Create a simple in-memory WAV byte array representing 1 second of silence."""
        self.sample_rate = 16000
        self.sample_width = 2
        self.channels = 1
        
        # Write dummy WAV bytes
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, "wb") as wav_file:
            wav_file.setnchannels(self.channels)
            wav_file.setsampwidth(self.sample_width)
            wav_file.setframerate(self.sample_rate)
            # Write 1 second of silence (16000 frames of 0)
            wav_file.writeframes(b"\x00" * self.sample_rate * self.sample_width)
            
        self.dummy_wav_bytes = wav_buffer.getvalue()

    def test_invalid_cli_path_raises_file_not_found(self) -> None:
        """Verify that non-existent CLI path raises FileNotFoundError."""
        with self.assertRaises(FileNotFoundError):
            WhisperTranscriber(cli_path="non_existent_cli_path.exe")

    def test_invalid_model_path_raises_file_not_found(self) -> None:
        """Verify that non-existent model path raises FileNotFoundError."""
        with self.assertRaises(FileNotFoundError):
            WhisperTranscriber(model_path="non_existent_model.bin")

    def test_transcribe_runs_successfully_on_silence(self) -> None:
        """Verify that transcribing valid silence audio returns a clean string."""
        # Ensure files from config exist before running
        if not os.path.exists(config.WHISPER_CLI_PATH) or not os.path.exists(config.WHISPER_MODEL_PATH):
            self.skipTest("Whisper CLI or model file not found in config paths.")
            
        transcriber = WhisperTranscriber()
        result = transcriber.transcribe(self.dummy_wav_bytes)
        
        # Silence should yield a string (it might contain minor hallucinations like 'you')
        self.assertIsInstance(result, str)


from unittest.mock import MagicMock, patch
from voice_os.speech.transcriber import GoogleTranscriber


class TestGoogleTranscriber(unittest.TestCase):
    """Unit tests for GoogleTranscriber."""

    def setUp(self) -> None:
        """Create a simple in-memory WAV byte array representing 1 second of silence."""
        self.sample_rate = 16000
        self.sample_width = 2
        self.channels = 1
        
        # Write dummy WAV bytes
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, "wb") as wav_file:
            wav_file.setnchannels(self.channels)
            wav_file.setsampwidth(self.sample_width)
            wav_file.setframerate(self.sample_rate)
            # Write 1 second of silence (16000 frames of 0)
            wav_file.writeframes(b"\x00" * self.sample_rate * self.sample_width)
            
        self.dummy_wav_bytes = wav_buffer.getvalue()

    @patch("speech_recognition.Recognizer.recognize_google")
    def test_transcribe_google_success(self, mock_recognize: MagicMock) -> None:
        """Verify that successful Google transcription returns the expected text."""
        mock_recognize.return_value = "hello world"
        
        transcriber = GoogleTranscriber()
        result = transcriber.transcribe(self.dummy_wav_bytes)
        
        self.assertEqual(result, "hello world")
        mock_recognize.assert_called_once()

    @patch("speech_recognition.Recognizer.recognize_google")
    def test_transcribe_google_unknown_value(self, mock_recognize: MagicMock) -> None:
        """Verify that UnknownValueError (silence/unintelligible) returns an empty string."""
        import speech_recognition as sr
        mock_recognize.side_effect = sr.UnknownValueError("unintelligible")
        
        transcriber = GoogleTranscriber()
        result = transcriber.transcribe(self.dummy_wav_bytes)
        
        self.assertEqual(result, "")

    @patch("speech_recognition.Recognizer.recognize_google")
    def test_transcribe_google_request_error(self, mock_recognize: MagicMock) -> None:
        """Verify that RequestError returns an empty string."""
        import speech_recognition as sr
        mock_recognize.side_effect = sr.RequestError("connection failed")
        
        transcriber = GoogleTranscriber()
        result = transcriber.transcribe(self.dummy_wav_bytes)
        
        self.assertEqual(result, "")


if __name__ == "__main__":
    unittest.main()
