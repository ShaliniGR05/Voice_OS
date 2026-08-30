import speech_recognition as sr
from typing import Optional
from voice_os.utils import config


class MicrophoneListener:
    """Handles continuous audio capture from the system's default microphone."""

    def __init__(self) -> None:
        """Initializes the listener and calibrates for ambient noise."""
        self.recognizer = sr.Recognizer()
        self.recognizer.energy_threshold = config.ENERGY_THRESHOLD
        self.recognizer.dynamic_energy_threshold = config.DYNAMIC_ENERGY_THRESHOLD
        self.recognizer.pause_threshold = config.PAUSE_THRESHOLD

        # Configure default microphone with the target sample rate
        self.microphone = sr.Microphone(sample_rate=config.SAMPLE_RATE)

        # Calibrate for ambient noise
        self.adjust_for_ambient_noise()

    def adjust_for_ambient_noise(self, duration: float = 1.0) -> None:
        """Calibrates the recognizer threshold based on surrounding ambient noise.

        Args:
            duration: The duration (seconds) to listen for ambient noise.
        """
        print("Calibrating microphone for ambient noise... Please remain quiet.")
        with self.microphone as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=duration)
        print(f"Calibration complete. Energy threshold set to: {int(self.recognizer.energy_threshold)}")

    def listen(self) -> Optional[bytes]:
        """Listens for speech and returns WAV bytes when an utterance is captured.

        Returns:
            The raw bytes of a WAV audio file, or None if recording fails or times out.
        """
        with self.microphone as source:
            try:
                # Listen blocks until speech is detected and finished
                audio_data = self.recognizer.listen(source, timeout=None)
                
                # Retrieve WAV data matching required specifications
                wav_bytes = audio_data.get_wav_data(
                    convert_rate=config.SAMPLE_RATE,
                    convert_width=config.SAMPLE_WIDTH
                )
                return wav_bytes
            except sr.WaitTimeoutError:
                return None
            except Exception as e:
                print(f"Error capturing audio from microphone: {e}")
                return None
