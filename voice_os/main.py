import os
import sys
import time
import subprocess
import ctypes
from typing import Optional, Tuple

# Ensure the parent directory of voice_os is in the Python path
# to support running main.py directly from within the voice_os folder.
parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from voice_os.llm.local_llm import LocalLLM
from voice_os.utils import config, split_compound_commands
from voice_os.utils.executor import OSExecutor
from voice_os.speech import MicrophoneListener, GoogleTranscriber


def is_terminal_window(title: str) -> bool:
    """Checks if a window title belongs to the Voice OS console or terminal."""
    if not title:
        return False
    lower = title.lower()
    # Exclude code editors that might contain 'voice_os' in the project directory name
    if any(ed in lower for ed in ("visual studio code", "antigravity ide", "pycharm", "sublime", "notepad")):
        return False
    return any(t in lower for t in (
        "cmd.exe", "command prompt", "powershell", "pwsh", "terminal", "py  main.py", "python  main.py", "python.exe"
    ))


def is_editor_window(title: str) -> bool:
    """Checks if the window title corresponds to a known code editor or code file."""
    if not title or is_terminal_window(title):
        return False
    lower = title.lower()
    return (
        any(x in lower for x in ("visual studio code", "notepad", "vs code", "code -"))
        or any(lower.endswith(ext) or f"{ext} " in lower for ext in (
            ".py", ".js", ".json", ".txt", ".html", ".css", ".cpp", ".c", ".java", ".ts", ".go", ".rs"
        ))
    )


def get_target_window(current_hwnd: int, current_title: str) -> Tuple[int, str]:
    """
    Returns the target application window hwnd and title.
    If the active window is already a user app (Chrome, VS Code, Notepad, etc.), returns it.
    If the user is currently focused on the Voice OS terminal, searches open windows
    for the most recent user application to target.
    """
    if current_title and not is_terminal_window(current_title):
        return current_hwnd, current_title

    found = []

    def enum_windows_callback(hwnd, lParam):
        if ctypes.windll.user32.IsWindowVisible(hwnd):
            length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buff = ctypes.create_unicode_buffer(length + 1)
                ctypes.windll.user32.GetWindowTextW(hwnd, buff, length + 1)
                title = buff.value
                if title and not is_terminal_window(title):
                    lower = title.lower()
                    if lower not in ("program manager", "windows input experience", "taskbar", "settings"):
                        found.append((hwnd, title))
        return True

    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    ctypes.windll.user32.EnumWindows(EnumWindowsProc(enum_windows_callback), 0)

    if found:
        return found[0][0], found[0][1]

    return current_hwnd, current_title


def focus_window(hwnd: int) -> None:
    """Restores and brings a window to the foreground without disrupting maximized state."""
    if not hwnd:
        return
    try:
        from voice_os.utils.screen_vision import bring_window_to_foreground
        bring_window_to_foreground(hwnd)
    except Exception as e:
        print(f"Error focusing window: {e}")


def perform_agentic_task(llm: LocalLLM, instruction: str) -> bool:
    """
    Performs an agentic task: either code rectification (in code editors)
    or content drafting (emails, letters, text in browsers, Word, etc.).
    """
    import pyautogui
    import pyperclip

    pyautogui.FAILSAFE = False

    current_hwnd = ctypes.windll.user32.GetForegroundWindow()
    current_title = llm._get_active_window_title()

    # Determine target window (active user app or fallback from terminal)
    target_hwnd, target_title = get_target_window(current_hwnd, current_title)
    if target_hwnd and target_hwnd != current_hwnd:
        print(f"\nTargeting window: {target_title}")
        focus_window(target_hwnd)
        hwnd = target_hwnd
        active_title = target_title
    else:
        hwnd = current_hwnd
        active_title = current_title
        if active_title:
            print(f"\nActive Window: {active_title}")

    is_editor = is_editor_window(active_title)
    is_email_or_draft = any(w in instruction.lower() for w in (
        "mail", "email", "gmail", "letter", "draft", "draught", "write", "compose", "message", "hod", "summary"
    ))

    # Read existing content if applicable
    original_text = ""
    if is_editor or not is_email_or_draft:
        print("Reading existing content from window...", end="", flush=True)
        pyperclip.copy("")
        time.sleep(0.1)

        # Select all and copy
        pyautogui.keyDown('ctrl')
        time.sleep(0.05)
        pyautogui.press('a')
        time.sleep(0.05)
        pyautogui.keyUp('ctrl')
        time.sleep(0.15)

        pyautogui.keyDown('ctrl')
        time.sleep(0.05)
        pyautogui.press('c')
        time.sleep(0.05)
        pyautogui.keyUp('ctrl')
        time.sleep(0.2)

        original_text = pyperclip.paste()
        if original_text:
            print(f" [Read {len(original_text)} chars]")
        else:
            print(" [No text selected or field is empty]")
    else:
        print(" [Drafting mode: generating content from instruction...]")

    # Generate response via LLM
    print(f"Processing task with LLM: '{instruction}'...", end="", flush=True)
    generated_text = llm.rectify_code(original_text, instruction, active_window_title=active_title or "")
    print(" [Done]")

    if not generated_text:
        print("Warning: LLM returned empty result. No changes applied.")
        return False

    # Ensure target window is in foreground before pasting
    if hwnd:
        focus_window(hwnd)

    print("Applying content to window...", end="", flush=True)
    pyperclip.copy(generated_text)
    time.sleep(0.1)

    # If modifying existing code/text that was read, replace all
    if original_text.strip() and not is_email_or_draft:
        pyautogui.keyDown('ctrl')
        time.sleep(0.05)
        pyautogui.press('a')
        time.sleep(0.05)
        pyautogui.keyUp('ctrl')
        time.sleep(0.15)
        pyautogui.press('backspace')
        time.sleep(0.15)

    # Paste the generated content
    pyautogui.keyDown('ctrl')
    time.sleep(0.05)
    pyautogui.press('v')
    time.sleep(0.05)
    pyautogui.keyUp('ctrl')
    time.sleep(0.2)

    # Save if in an editor modifying a code file
    if is_editor and not is_email_or_draft:
        pyautogui.keyDown('ctrl')
        time.sleep(0.05)
        pyautogui.press('s')
        time.sleep(0.05)
        pyautogui.keyUp('ctrl')
        time.sleep(0.2)

    print(" [Done]")
    return True


perform_code_rectification = perform_agentic_task


def get_command_stream(stt_mode: str):
    """Yields recognized voice command strings from the configured STT engine."""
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

        while True:
            wav_bytes = listener.listen()
            if not wav_bytes:
                continue

            line = transcriber.transcribe(wav_bytes, language=config.WHISPER_STREAM_LANGUAGE)
            clean = line.strip()
            if clean:
                yield clean, None
    else:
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
                clean = line.strip()
                if not clean:
                    continue

                if (clean.startswith("Loading model once:") or
                    clean.startswith("Input devices:") or
                    clean.startswith("Listening.") or
                    clean.startswith("[speech start") or
                    clean.startswith("--- phrase") or
                    clean.startswith("Stopped.") or
                    "device ID" in clean or
                    "microphone at" in clean):
                    continue

                yield clean, process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    process.kill()

def execute_command_step(
    command_text: str,
    llm: LocalLLM,
    executor: OSExecutor,
    history: list,
    agentic_mode: bool
) -> Tuple[bool, bool]:
    """
    Executes a single command step through intent classification, context resolution, and OS action.

    Returns:
        tuple (new_agentic_mode: bool, should_exit: bool)
    """
    normalized_command = command_text.strip(".,?!").lower()
    if normalized_command == "exit":
        print("Exiting Voice OS...")
        return False, True

    # Check if user wants to exit agentic mode explicitly
    if agentic_mode and normalized_command in (
        "exit agentic mode", "stop agentic mode", "cancel agentic mode",
        "back to normal mode", "normal mode", "deactivate agentic mode"
    ):
        print("Exiting agentic mode. Returning to normal mode.")
        try:
            import winsound
            winsound.Beep(1000, 200)
        except Exception:
            pass
        return False, False

    # If agentic mode is active, process the command as agentic task (code modification or drafting)
    if agentic_mode:
        success = perform_code_rectification(llm, command_text)
        if success:
            print("Result: Task completed and applied successfully. Returning to normal mode.")
            try:
                import winsound
                winsound.Beep(1200, 200)
                winsound.Beep(1000, 200)
            except Exception:
                pass
        else:
            print("Result: Task could not be completed.")
        return False, False

    # Stage 1: Intent Classification
    current_hwnd = ctypes.windll.user32.GetForegroundWindow()
    current_title = llm._get_active_window_title()
    target_hwnd, target_title = get_target_window(current_hwnd, current_title)
    active_title = target_title if is_terminal_window(current_title) and target_title else current_title
    current_dir = executor.current_dir

    print("Classifying intent...", end="", flush=True)
    intent_result = llm.classify_intent(
        command_text, history=history, active_window_title=active_title, current_dir=current_dir
    )
    print(" [Done]")

    # Stage 2: Context Resolution if needed
    requires_context = intent_result.get("requires_context", [])
    if requires_context and intent_result.get("intent") == "need_context":
        context_data = {}
        if "active_window" in requires_context:
            context_data["active_window"] = active_title
            if active_title:
                print(f"Screen Context Fetched (Active Window): {active_title}")

        if "current_directory" in requires_context:
            context_data["current_directory"] = executor.current_dir
            print(f"Context Fetched (Current Directory): {executor.current_dir}")

        print("Resolving intent with context...", end="", flush=True)
        intent_result = llm.resolve_intent(command_text, context_data, history=history)
        print(" [Done]")

    print("Response:")
    print(intent_result)

    # Update conversation history
    history.append({"command": command_text, "intent": intent_result})
    if len(history) > 5:
        history.pop(0)

    # Check if this command activates agentic mode
    if intent_result.get("intent") == "agentic_mode":
        try:
            import winsound
            winsound.Beep(1000, 200)
            winsound.Beep(1200, 200)
        except Exception:
            pass
        return True, False

    # Check if this command is direct code rectification
    if intent_result.get("intent") == "rectify_code":
        instruction = intent_result.get("instruction") or command_text
        success = perform_code_rectification(llm, instruction)
        if success:
            print("Result: Code modified and saved successfully.")
            try:
                import winsound
                winsound.Beep(1200, 200)
                winsound.Beep(1000, 200)
            except Exception:
                pass
        else:
            print("Result: Code modification could not be completed.")
        return False, False

    # Execute command on OS
    intent_name = intent_result.get("intent", "")
    if intent_name in ("mouse_click", "mouse_double_click", "open_link", "navigate_back", "keyboard_press", "keyboard_type"):
        if target_hwnd and target_hwnd != current_hwnd and not is_terminal_window(active_title):
            focus_window(target_hwnd)

    print("Executing command...", end="", flush=True)
    exec_result = executor.execute(intent_result, active_window_title=active_title)
    print(" [Done]")
    print("Result:")
    print(exec_result)

    return False, False


def main() -> None:
    """Main entry point for Voice OS."""
    print("=== Offline Voice OS Starting ===")

    try:
        from voice_os.utils.context_cache import ContextCache
        cache = ContextCache.get_instance()
        llm = LocalLLM(cache=cache)
        executor = OSExecutor(cache=cache)

        status = "Online (Ollama)" if llm.is_online() else "Offline (Mock / Fallback)"
        print(f"LLM Status: {status}")
    except Exception as e:
        print(f"Initialization error: {e}")
        sys.exit(1)

    history = []
    agentic_mode = False
    stt_mode = getattr(config, "STT_ENGINE", "whisper")
    print(f"STT Mode: {stt_mode.upper()}")

    try:
        for clean_line, process in get_command_stream(stt_mode):
            print("\nRecognized:")
            print(clean_line)

            # If already in agentic mode, do not split (the full utterance is the prompt)
            if agentic_mode:
                sub_commands = [clean_line]
            else:
                sub_commands = split_compound_commands(clean_line)

            is_multi = len(sub_commands) > 1
            if is_multi:
                print(f"\n[Multi-Task Pipeline] Detected {len(sub_commands)} tasks to execute sequentially:")
                for i, cmd in enumerate(sub_commands, 1):
                    print(f"  {i}. {cmd}")

            should_exit = False
            for idx, sub_cmd in enumerate(sub_commands, start=1):
                if is_multi:
                    print(f"\n>>> [Executing Task {idx}/{len(sub_commands)}]: '{sub_cmd}'")

                agentic_mode, should_exit = execute_command_step(
                    sub_cmd, llm, executor, history, agentic_mode
                )
                if should_exit:
                    break

                # If there are more tasks in the sequence, brief pause for OS window/process settling
                if idx < len(sub_commands):
                    time.sleep(0.5)

            if should_exit:
                if process and process.poll() is None:
                    process.terminate()
                break

    except KeyboardInterrupt:
        print("\nExiting Voice OS (interrupted by user)...")
    except Exception as e:
        print(f"\nAn unexpected error occurred: {e}")


if __name__ == "__main__":
    main()
