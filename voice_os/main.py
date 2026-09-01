import os
import sys
import subprocess

# Ensure the parent directory of voice_os is in the Python path
# to support running main.py directly from within the voice_os folder.
parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from voice_os.llm.local_llm import LocalLLM
from voice_os.utils import config
from voice_os.utils.executor import OSExecutor
from voice_os.speech import MicrophoneListener, GoogleTranscriber


def main() -> None:
    """Main entry point for the Voice OS.

    Starts a continuous speech recognition stream using whisper-stream,
    passes recognized text to the LocalLLM engine, and prints the response
    until the user commands 'exit'.
    """
    print("=== Offline Voice OS Starting ===")
    
    try:
        llm = LocalLLM()
        executor = OSExecutor()
        
        # Check and print LLM online/offline status
        status = "Online (Ollama)" if llm.is_online() else "Offline (Mock / Fallback)"
        print(f"LLM Status: {status}")
    except Exception as e:
        print(f"Initialization error: {e}")
        sys.exit(1)
    history = []
    agentic_mode = False
    stt_mode = getattr(config, "STT_ENGINE", "whisper")
    print(f"STT Mode: {stt_mode.upper()}")

    if stt_mode == "google":
        print("\nStarting Google Speech Recognition stream...")
        try:
            listener = MicrophoneListener()
            transcriber = GoogleTranscriber()
        except Exception as e:
            print(f"Failed to start Google Speech Recognition: {e}")
            sys.exit(1)

        print("\nSystem ready. Start speaking. (Say 'exit' to quit)")
        print("-" * 50)

        try:
            while True:
                wav_bytes = listener.listen()
                if not wav_bytes:
                    continue

                clean_line = transcriber.transcribe(wav_bytes, language=config.WHISPER_STREAM_LANGUAGE)
                clean_line = clean_line.strip()
                if not clean_line:
                    continue

                # 4. Print the recognized text in the expected format
                print("\nRecognized:")
                print(clean_line)

                # 5. Check if the user wants to exit
                normalized_command = clean_line.strip(".,?!").lower()
                if normalized_command == "exit":
                    print("Exiting Voice OS...")
                    break

                if agentic_mode:
                    active_title = llm._get_active_window_title()
                    active_title_lower = active_title.lower() if active_title else ""
                    is_editor = (
                        any(x in active_title_lower for x in ("notepad", "visual studio code", "vs code", "code -"))
                        or any(active_title_lower.endswith(ext) for ext in (".py", ".js", ".json", ".txt", ".html", ".css", ".cpp", ".c"))
                    )
                    
                    if active_title:
                        print(f"Screen Context (Active Window): {active_title}")
                    print("Processing task in agentic mode...", end="", flush=True)
                    
                    import pyautogui
                    import pyperclip
                    import time
                    
                    pyautogui.hotkey('ctrl', 'c')
                    time.sleep(0.2)
                    
                    original_text = pyperclip.paste()
                    rectified_text = llm.rectify_code(original_text, clean_line, active_window_title=active_title or "")
                    
                    pyperclip.copy(rectified_text)
                    pyautogui.hotkey('ctrl', 'v')
                    time.sleep(0.2)
                    if is_editor:
                        pyautogui.hotkey('ctrl', 's')
                    
                    print(" [Done]")
                    print("Result: Task processed successfully. Returning to normal mode.")
                    try:
                        import winsound
                        winsound.Beep(1200, 200)
                        winsound.Beep(1000, 200)
                    except:
                        pass
                    agentic_mode = False
                    continue

                # 6. Process with LocalLLM (Stage 1: Intent Classification)
                print("Classifying intent...", end="", flush=True)
                intent_result = llm.classify_intent(clean_line, history=history)
                print(" [Done]")

                requires_context = intent_result.get("requires_context", [])
                active_title = None

                # 6.5 Stage 2: Context Resolution if needed
                if requires_context and intent_result.get("intent") == "need_context":
                    context_data = {}
                    if "active_window" in requires_context:
                        active_title = llm._get_active_window_title()
                        context_data["active_window"] = active_title
                        if active_title:
                            print(f"Screen Context Fetched (Active Window): {active_title}")
                    
                    if "current_directory" in requires_context:
                        context_data["current_directory"] = executor.current_dir
                        print(f"Context Fetched (Current Directory): {executor.current_dir}")
                    
                    print("Resolving intent with context...", end="", flush=True)
                    intent_result = llm.resolve_intent(clean_line, context_data, history=history)
                    print(" [Done]")

                print("Response:")
                print(intent_result)

                # Update conversation history
                history.append({"command": clean_line, "intent": intent_result})
                if len(history) > 5:
                    history.pop(0)

                # Check if this command activated agentic mode
                if intent_result.get("intent") == "agentic_mode":
                    agentic_mode = True
                    try:
                        import winsound
                        winsound.Beep(1000, 200)
                        winsound.Beep(1200, 200)
                    except:
                        pass

                # 7. Execute command on OS
                print("Executing command...", end="", flush=True)
                exec_result = executor.execute(intent_result, active_window_title=active_title)
                print(" [Done]")
                print("Result:")
                print(exec_result)

        except KeyboardInterrupt:
            print("\nExiting Voice OS (interrupted by user)...")
        except Exception as e:
            print(f"\nAn unexpected error occurred: {e}")

    else:
        # Build command list
        cmd = [
            config.WHISPER_STREAM_PATH,
            "--device", str(config.WHISPER_STREAM_DEVICE),
            "--model", config.WHISPER_MODEL_PATH,
            "--language", config.WHISPER_STREAM_LANGUAGE,
            "--vad-rms", str(config.WHISPER_STREAM_VAD_RMS),
            "--silence-ms", str(config.WHISPER_STREAM_SILENCE_MS),
            "--min-speech-ms", str(config.WHISPER_STREAM_MIN_SPEECH_MS),
            "--length-ms", str(config.WHISPER_STREAM_LENGTH_MS)
        ]

        print("\nStarting Whisper stream...")
        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                cwd=os.path.dirname(config.WHISPER_STREAM_PATH)
            )
        except Exception as e:
            print(f"Failed to start Whisper stream: {e}")
            sys.exit(1)

        print("\nSystem ready. Start speaking. (Say 'exit' to quit)")
        print("-" * 50)

        try:
            for line in iter(process.stdout.readline, ""):
                clean_line = line.strip()
                if not clean_line:
                    continue
                    
                # Filter out metadata lines from wisper_stream
                if (clean_line.startswith("Loading model once:") or
                    clean_line.startswith("Input devices:") or
                    clean_line.startswith("Listening.") or
                    clean_line.startswith("[speech start") or
                    clean_line.startswith("--- phrase") or
                    clean_line.startswith("Stopped.") or
                    "device ID" in clean_line or
                    "microphone at" in clean_line):
                    continue

                # 4. Print the recognized text in the expected format
                print("\nRecognized:")
                print(clean_line)

                # 5. Check if the user wants to exit
                normalized_command = clean_line.strip(".,?!").lower()
                if normalized_command == "exit":
                    print("Exiting Voice OS...")
                    break

                if agentic_mode:
                    active_title = llm._get_active_window_title()
                    active_title_lower = active_title.lower() if active_title else ""
                    is_editor = (
                        any(x in active_title_lower for x in ("notepad", "visual studio code", "vs code", "code -"))
                        or any(active_title_lower.endswith(ext) for ext in (".py", ".js", ".json", ".txt", ".html", ".css", ".cpp", ".c"))
                    )
                    
                    if active_title:
                        print(f"Screen Context (Active Window): {active_title}")
                    print("Processing task in agentic mode...", end="", flush=True)
                    
                    import pyautogui
                    import pyperclip
                    import time
                    
                    pyautogui.hotkey('ctrl', 'c')
                    time.sleep(0.2)
                    
                    original_text = pyperclip.paste()
                    rectified_text = llm.rectify_code(original_text, clean_line, active_window_title=active_title or "")
                    
                    pyperclip.copy(rectified_text)
                    pyautogui.hotkey('ctrl', 'v')
                    time.sleep(0.2)
                    if is_editor:
                        pyautogui.hotkey('ctrl', 's')
                    
                    print(" [Done]")
                    print("Result: Task processed successfully. Returning to normal mode.")
                    try:
                        import winsound
                        winsound.Beep(1200, 200)
                        winsound.Beep(1000, 200)
                    except:
                        pass
                    agentic_mode = False
                    continue

                # 6. Process with LocalLLM (Stage 1: Intent Classification)
                print("Classifying intent...", end="", flush=True)
                intent_result = llm.classify_intent(clean_line, history=history)
                print(" [Done]")

                requires_context = intent_result.get("requires_context", [])
                active_title = None

                # 6.5 Stage 2: Context Resolution if needed
                if requires_context and intent_result.get("intent") == "need_context":
                    context_data = {}
                    if "active_window" in requires_context:
                        active_title = llm._get_active_window_title()
                        context_data["active_window"] = active_title
                        if active_title:
                            print(f"Screen Context Fetched (Active Window): {active_title}")
                    
                    if "current_directory" in requires_context:
                        context_data["current_directory"] = executor.current_dir
                        print(f"Context Fetched (Current Directory): {executor.current_dir}")
                    
                    print("Resolving intent with context...", end="", flush=True)
                    intent_result = llm.resolve_intent(clean_line, context_data, history=history)
                    print(" [Done]")

                print("Response:")
                print(intent_result)

                # Update conversation history
                history.append({"command": clean_line, "intent": intent_result})
                if len(history) > 5:
                    history.pop(0)

                # Check if this command activated agentic mode
                if intent_result.get("intent") == "agentic_mode":
                    agentic_mode = True
                    try:
                        import winsound
                        winsound.Beep(1000, 200)
                        winsound.Beep(1200, 200)
                    except:
                        pass

                # 7. Execute command on OS
                print("Executing command...", end="", flush=True)
                exec_result = executor.execute(intent_result, active_window_title=active_title)
                print(" [Done]")
                print("Result:")
                print(exec_result)

        except KeyboardInterrupt:
            print("\nExiting Voice OS (interrupted by user)...")
        except Exception as e:
            print(f"\nAn unexpected error occurred: {e}")
        finally:
            # Ensure the subprocess is properly terminated
            if 'process' in locals() and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    process.kill()
if __name__ == "__main__":
    main()
