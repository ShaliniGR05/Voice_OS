import json
import requests
from typing import Any, Dict, Optional
from voice_os.utils import config


class LocalLLM:
    """Interface for processing natural language commands into structured JSON intents."""

    # Supported intents list for validation
    SUPPORTED_INTENTS = {
        "open_application", "close_application", "open_folder", "create_folder",
        "open_file", "delete_file", "rename_file", "copy_file", "move_file", "search_file",
        "shutdown", "restart", "sleep", "lock_screen", "open_website", "search_web",
        "keyboard_type", "keyboard_press", "mouse_click", "mouse_double_click", "mouse_move", "mouse_scroll",
        "navigate_back", "list_files", "agentic_mode", "need_context", "unknown"
    }

    JSON_SCHEMA = {
        "type": "object",
        "properties": {
            "requires_context": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": ["active_window", "current_directory"]
                }
            },
            "intent": {
                "type": "string",
                "enum": list(SUPPORTED_INTENTS)
            },
            "arguments": {
                "type": "object",
                "properties": {
                    "application": {"type": ["string", "null"]},
                    "profile": {"type": ["string", "null"]},
                    "folder_name": {"type": ["string", "null"]},
                    "location": {"type": ["string", "null"]},
                    "file_name": {"type": ["string", "null"]},
                    "new_file_name": {"type": ["string", "null"]},
                    "source": {"type": ["string", "null"]},
                    "destination": {"type": ["string", "null"]},
                    "query": {"type": ["string", "null"]},
                    "url": {"type": ["string", "null"]},
                    "text": {"type": ["string", "null"]},
                    "keys": {
                        "type": "array",
                        "items": {"type": "string"}
                    },
                    "button": {"type": ["string", "null"], "enum": ["left", "right", "middle", None]},
                    "x": {"type": ["integer", "null"]},
                    "y": {"type": ["integer", "null"]},
                    "direction": {"type": ["string", "null"], "enum": ["up", "down", "left", "right", None]},
                    "distance": {"type": ["integer", "null"]},
                    "amount": {"type": ["integer", "null"]}
                }
            }
        },
        "required": ["intent", "arguments", "requires_context"]
    }

    SYSTEM_PROMPT = """
You are the Intent Engine of an offline Voice Operating System.
Your ONLY job is to convert the user's spoken command into structured JSON matching the schema.
Only output JSON. No markdown, no explanations, no chat.

RULES:
1. If the user's command is context-dependent (e.g. "close this tab", "click the button", "what folder am I in?"), you MUST output intent="need_context" and list the required context in 'requires_context'. Do NOT guess.
   - Use "active_window" if the command depends on the screen or active application.
   - Use "current_directory" if the command depends on the current file path.
2. If the command is self-contained (e.g. "open D drive", "open chrome"), output the correct intent and leave 'requires_context' empty [].
3. Classify the user command into one of the supported intents.
4. Active Window Context:
   - If you requested "active_window" context and it's provided:
     - If the user says "open new tab" or "new tab" / "close tab" / "close this tab":
       - If the Active Window contains browser keywords (e.g. "Chrome", "Edge", "Firefox", "New Tab"), map to 'keyboard_press' with keys ['ctrl', 't'] or ['ctrl', 'w'].
       - If the Active Window does NOT contain browser keywords, map to 'unknown' (since we cannot open browser tabs when browser is not active).
3. Web Searches:
   - Commands starting with "search" (e.g. "search Hon", "search actor", "search the web for X") MUST map to 'search_web' with the query parameter set (e.g. "Hon", "actor").
4. Websites vs Applications:
   - Commands to open popular websites (e.g., "open YouTube", "open Gmail", "open Google", "open GitHub") MUST map to 'open_website' with the appropriate URL (e.g., "youtube.com", "gmail.com", "google.com", "github.com"), NEVER to 'open_application'.
5. Agentic Mode:
   - "change to agentic mode" or "activate agentic mode" MUST map to intent 'agentic_mode' with empty arguments.
6. Keyboard/Clipboard Actions:
   - "copy", "copy this", "paste", "paste this", "cut" are general clipboard shortcuts and must map to intent 'keyboard_press' with keys ['ctrl', 'c'], ['ctrl', 'v'], ['ctrl', 'x'].
7. Keyboard Press Keys representation:
   - The 'keys' parameter must be an array of strings representing individual keys (e.g. ["ctrl", "alt", "del"], ["enter"]). Split combinations into separate strings.
8. Default coordinates (x, y) to null unless explicitly specified in the query. Never invent coordinates (e.g. never return 0 or default to 0).
9. Map "move mouse ..." to 'mouse_move', NEVER to 'move_file'.
10. For conversational input (e.g. "hello", "how are you"), exit commands ("exit", "quit"), or unsupported actions, map to intent 'unknown' with empty arguments.
11. Resolve ambiguous references (e.g., "it", "this", "that") using the provided history or context.

SUPPORTED INTENTS:
open_application, close_application, open_folder, create_folder, list_files, open_file, delete_file, rename_file, copy_file, move_file, search_file, shutdown, restart, sleep, lock_screen, open_website, search_web, keyboard_type, keyboard_press, mouse_click, mouse_double_click, mouse_move, mouse_scroll, navigate_back, agentic_mode, need_context, unknown

EXAMPLES:
Command: "open Chrome"
Output: {"requires_context": [], "intent": "open_application", "arguments": {"application": "chrome", "profile": null}}

Command: "open documents folder"
Output: {"requires_context": [], "intent": "open_folder", "arguments": {"folder_name": "documents", "location": null}}

Command: "open D drive"
Output: {"requires_context": [], "intent": "open_folder", "arguments": {"folder_name": null, "location": "D:\\"}}

Command: "create folder called Notes on Desktop"
Output: {"requires_context": [], "intent": "create_folder", "arguments": {"folder_name": "Notes", "location": "Desktop"}}

Command: "open the sample file in notepad"
Output: {"requires_context": [], "intent": "open_file", "arguments": {"file_name": "sample", "application": "notepad"}}

Command: "open sample.pdf"
Output: {"requires_context": [], "intent": "open_file", "arguments": {"file_name": "sample.pdf", "application": null}}

Command: "copy this"
Output: {"requires_context": [], "intent": "keyboard_press", "arguments": {"keys": ["ctrl", "c"]}}

Command: "paste"
Output: {"requires_context": [], "intent": "keyboard_press", "arguments": {"keys": ["ctrl", "v"]}}

Command: "press enter"
Output: {"requires_context": [], "intent": "keyboard_press", "arguments": {"keys": ["enter"]}}

Command: "press control alt delete"
Output: {"requires_context": [], "intent": "keyboard_press", "arguments": {"keys": ["ctrl", "alt", "del"]}}

Command: "type hello world"
Output: {"requires_context": [], "intent": "keyboard_type", "arguments": {"text": "hello world"}}

Command: "click"
Output: {"requires_context": [], "intent": "mouse_click", "arguments": {"button": "left", "x": null, "y": null}}

Command: "double click"
Output: {"requires_context": [], "intent": "mouse_double_click", "arguments": {"button": "left", "x": null, "y": null}}

Command: "move mouse up by 150 pixels"
Output: {"requires_context": [], "intent": "mouse_move", "arguments": {"direction": "up", "distance": 150, "x": null, "y": null}}

Command: "scroll down"
Output: {"requires_context": [], "intent": "mouse_scroll", "arguments": {"direction": "down", "amount": null}}

Command: "open YouTube"
Output: {"requires_context": [], "intent": "open_website", "arguments": {"url": "youtube.com"}}

Command: "search Hon"
Output: {"requires_context": [], "intent": "search_web", "arguments": {"query": "Hon"}}

Command: "search actor"
Output: {"requires_context": [], "intent": "search_web", "arguments": {"query": "actor"}}

Command: "change to agentic mode"
Output: {"requires_context": [], "intent": "agentic_mode", "arguments": {}}

Command: "close this tab"
Output: {"requires_context": ["active_window"], "intent": "need_context", "arguments": {}}

Active Window: New Tab - Google Chrome
Command: "close this tab"
Output: {"requires_context": [], "intent": "keyboard_press", "arguments": {"keys": ["ctrl", "w"]}}

Active Window: C:\\Windows\\System32\\cmd.exe
Command: "open new tab"
Output: {"requires_context": [], "intent": "unknown", "arguments": {}}

Command: "hello"
Output: {"requires_context": [], "intent": "unknown", "arguments": {}}

Command: "tell me a joke"
Output: {"requires_context": [], "intent": "unknown", "arguments": {}}
"""

    def __init__(self, mode: Optional[str] = None) -> None:
        """Initializes the LocalLLM processor.

        Args:
            mode: Mode of operation, either "mock" or "ollama". Defaults to config.LLM_MODE.
        """
        self.mode = mode or config.LLM_MODE
        if self.mode not in ("mock", "ollama"):
            raise ValueError(f"Invalid LLM mode: {self.mode}. Must be 'mock' or 'ollama'.")

    def is_online(self) -> bool:
        """Checks if the LLM backend is online/reachable.

        Returns:
            True if the LLM backend is reachable, False otherwise.
        """
        if self.mode == "mock":
            return False
        try:
            response = requests.get(config.OLLAMA_API_URL, timeout=2.0)
            # Ollama root endpoint returns a status 200 "Ollama is running"
            return response.status_code == 200
        except requests.RequestException:
            return False

    def _get_active_window_title(self) -> str:
        """Retrieves the title of the active window on Windows using ctypes."""
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buff = ctypes.create_unicode_buffer(length + 1)
                ctypes.windll.user32.GetWindowTextW(hwnd, buff, length + 1)
                return buff.value
        except Exception:
            pass
        return ""

    def classify_intent(self, text: str, history: Optional[list] = None) -> Dict[str, Any]:
        """Stage 1: Classify intent and determine if context is needed."""
        if self.mode == "mock":
            res = self._process_mock(text, active_window_title=None, current_dir=None, history=history)
            if res.get("intent") in ("need_context", "unknown") or "tab" in text.lower():
                res["requires_context"] = ["active_window"]
            return res
        else:
            return self._process_ollama(text, active_window_title=None, current_dir=None, history=history)

    def resolve_intent(self, text: str, context_data: Dict[str, Any], history: Optional[list] = None) -> Dict[str, Any]:
        """Stage 2: Resolve intent using fetched context."""
        active_window_title = context_data.get("active_window")
        current_dir = context_data.get("current_directory")
        if self.mode == "mock":
            return self._process_mock(text, active_window_title, current_dir, history)
        else:
            return self._process_ollama(text, active_window_title, current_dir, history)

    def process(
        self,
        text: str,
        active_window_title: Optional[str] = None,
        current_dir: Optional[str] = None,
        history: Optional[list] = None
    ) -> Dict[str, Any]:
        """Legacy method for backward compatibility."""
        if active_window_title is None:
            active_window_title = self._get_active_window_title()

        if self.mode == "mock":
            return self._process_mock(text, active_window_title, current_dir, history)
        else:
            return self._process_ollama(text, active_window_title, current_dir, history)

    def _process_mock(
        self,
        text: str,
        active_window_title: Optional[str] = None,
        current_dir: Optional[str] = None,
        history: Optional[list] = None
    ) -> Dict[str, Any]:
        """Provides mock intent results for testing/stubbing without calling Ollama."""
        clean_text = text.strip().lower()
        active_lower = (active_window_title or "").lower()

        # Helper to ensure requires_context is present
        def make_res(data: Dict[str, Any]) -> Dict[str, Any]:
            if "requires_context" not in data:
                data["requires_context"] = []
            return data

        # Pronoun resolution check for mock tests
        if clean_text in ("open it", "open that", "open this"):
            if history:
                for item in reversed(history):
                    cmd_intent = item.get("intent", {})
                    if cmd_intent.get("intent") == "create_folder" and cmd_intent.get("folder_name"):
                        return make_res({
                            "intent": "open_folder",
                            "folder_name": cmd_intent.get("folder_name"),
                            "location": cmd_intent.get("location")
                        })
                    elif cmd_intent.get("intent") == "open_application" and cmd_intent.get("application"):
                        return make_res({
                            "intent": "open_application",
                            "application": cmd_intent.get("application"),
                            "profile": cmd_intent.get("profile")
                        })

        if "open chrome" in clean_text or "open application chrome" in clean_text:
            profile = None
            if "profile" in clean_text:
                parts = clean_text.split("profile")
                if len(parts) > 1:
                    profile = parts[1].strip().strip(".,?!")
            return make_res({"intent": "open_application", "application": "chrome", "profile": profile})

        if "sarenkrum" in clean_text or "proveil" in clean_text or "prevail" in clean_text:
            if "saran" in active_lower:
                return make_res({"intent": "open_application", "application": "chrome", "profile": "SARAN"})
            elif "saren" in active_lower:
                return make_res({"intent": "open_application", "application": "chrome", "profile": "saren"})
            return make_res({"intent": "open_application", "application": "chrome", "profile": "SARAN"})

        if "saren chrome" in clean_text:
            return make_res({"intent": "open_application", "application": "chrome", "profile": "saren"})

        if "sa-ran chrome" in clean_text:
            return make_res({"intent": "open_application", "application": "chrome", "profile": "sa-ran"})

        if "new tab" in clean_text or "open new tab" in clean_text:
            if any(x in active_lower for x in ("chrome", "edge", "firefox", "new tab")):
                return make_res({"intent": "keyboard_press", "keys": ["ctrl", "t"]})
            else:
                return make_res({"intent": "unknown"})

        if "agentic mode" in clean_text:
            return make_res({"intent": "agentic_mode"})

        if "open youtube" in clean_text:
            return make_res({"intent": "open_website", "url": "youtube.com"})
        if "open gmail" in clean_text:
            return make_res({"intent": "open_website", "url": "gmail.com"})
        if "open google" in clean_text:
            return make_res({"intent": "open_website", "url": "google.com"})
        if "open github" in clean_text:
            return make_res({"intent": "open_website", "url": "github.com"})

        if clean_text.startswith("search "):
            return make_res({"intent": "search_web", "query": text.strip()[7:]})

        if "create a folder called" in clean_text or "create folder" in clean_text:
            # Simple keyword match parsing
            folder_name = "Notes"
            if "gate notes" in clean_text:
                folder_name = "Gate Notes"
            location = "Desktop" if "desktop" in clean_text else "Current"
            return make_res({
                "intent": "create_folder",
                "folder_name": folder_name,
                "location": location
            })

        if "open folder" in clean_text:
            folder_name = "Documents"
            if "notes" in clean_text:
                folder_name = "Notes"
            location = "Desktop" if "desktop" in clean_text else "Current"
            return make_res({
                "intent": "open_folder",
                "folder_name": folder_name,
                "location": location
            })

        if "delete" in clean_text:
            file_name = "report.pdf"
            if "notes.txt" in clean_text:
                file_name = "notes.txt"
            return make_res({
                "intent": "delete_file",
                "file_name": file_name
            })

        if "lock the screen" in clean_text or "lock screen" in clean_text:
            return make_res({"intent": "lock_screen"})

        if "type hello" in clean_text or "keyboard type" in clean_text:
            return make_res({"intent": "keyboard_type", "text": "hello world"})

        if "press enter" in clean_text or "press key" in clean_text:
            return make_res({"intent": "keyboard_press", "keys": "enter"})

        if "click" in clean_text:
            button = "left"
            if "right" in clean_text:
                button = "right"
            elif "double" in clean_text:
                button = "double"
            
            if button == "double":
                return make_res({"intent": "mouse_double_click", "button": "left", "x": None, "y": None})
            return make_res({"intent": "mouse_click", "button": button, "x": None, "y": None})

        if "move mouse up" in clean_text or "mouse move" in clean_text:
            return make_res({"intent": "mouse_move", "direction": "up", "distance": 100, "x": None, "y": None})

        if "scroll down" in clean_text or "mouse scroll" in clean_text:
            return make_res({"intent": "mouse_scroll", "direction": "down", "amount": 3})

        if "go back" in clean_text or "come back" in clean_text or "navigate back" in clean_text:
            return make_res({"intent": "navigate_back"})

        if "list files" in clean_text or "show files" in clean_text or "access all files" in clean_text:
            return make_res({"intent": "list_files"})

        # Keyboard shortcuts mapping
        if clean_text in ("select all", "select everything"):
            return make_res({"intent": "keyboard_press", "keys": "ctrl+a"})
        if clean_text in ("copy", "copy this", "copy files", "copy file"):
            return make_res({"intent": "keyboard_press", "keys": "ctrl+c"})
        if clean_text in ("paste", "paste this", "paste files", "paste file"):
            return make_res({"intent": "keyboard_press", "keys": "ctrl+v"})
        if clean_text in ("cut", "cut this", "cut files", "cut file"):
            return make_res({"intent": "keyboard_press", "keys": "ctrl+x"})

        return make_res({"intent": "unknown"})

    def _rule_based_match(
        self,
        text: str,
        active_window_title: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Deterministic rule-based matching for common voice commands.

        Returns a flat intent dict if a rule matches, or None to fall back to
        the LLM.
        """
        import re
        clean = text.strip().lower()
        active_lower = (active_window_title or "").lower()
        is_browser = any(x in active_lower for x in ("chrome", "edge", "firefox", "new tab", "brave", "opera"))

        # --- Agentic mode ---
        if "agentic mode" in clean:
            return {"intent": "agentic_mode"}

        # --- Browser tab actions (context-dependent) ---
        if re.search(r"\b(open\s+)?(new\s+tab|newtab)\b", clean):
            if is_browser:
                return {"intent": "keyboard_press", "keys": ["ctrl", "t"]}
            return {"intent": "unknown"}

        if re.search(r"\bclose\s+(this\s+)?tab\b", clean):
            if is_browser:
                return {"intent": "keyboard_press", "keys": ["ctrl", "w"]}
            return {"intent": "unknown"}

        # --- Mouse actions ---
        if re.search(r"\bdouble\s*click\b", clean):
            return {"intent": "mouse_double_click", "button": "left", "x": None, "y": None}

        if re.search(r"\bright\s*click\b", clean):
            return {"intent": "mouse_click", "button": "right", "x": None, "y": None}

        if re.search(r"\b(left\s*)?click\b", clean) and "double" not in clean and "right" not in clean:
            return {"intent": "mouse_click", "button": "left", "x": None, "y": None}

        if re.search(r"\bscroll\s+(up|down)\b", clean):
            direction = "down" if "down" in clean else "up"
            amount_match = re.search(r"(\d+)", clean)
            amount = int(amount_match.group(1)) if amount_match else None
            return {"intent": "mouse_scroll", "direction": direction, "amount": amount}

        if re.search(r"\bmove\s+mouse\b", clean) or re.search(r"\bmouse\s+move\b", clean):
            direction = None
            for d in ("up", "down", "left", "right"):
                if d in clean:
                    direction = d
                    break
            distance_match = re.search(r"(\d+)", clean)
            distance = int(distance_match.group(1)) if distance_match else 100
            return {"intent": "mouse_move", "direction": direction, "distance": distance, "x": None, "y": None}

        # --- Clipboard shortcuts ---
        if clean in ("copy", "copy this", "copy that"):
            return {"intent": "keyboard_press", "keys": ["ctrl", "c"]}
        if clean in ("paste", "paste this", "paste that"):
            return {"intent": "keyboard_press", "keys": ["ctrl", "v"]}
        if clean in ("cut", "cut this", "cut that"):
            return {"intent": "keyboard_press", "keys": ["ctrl", "x"]}
        if clean in ("select all", "select everything"):
            return {"intent": "keyboard_press", "keys": ["ctrl", "a"]}
        if clean in ("undo",):
            return {"intent": "keyboard_press", "keys": ["ctrl", "z"]}
        if clean in ("redo",):
            return {"intent": "keyboard_press", "keys": ["ctrl", "y"]}

        # --- Websites ---
        website_map = {
            "youtube": "youtube.com", "gmail": "gmail.com", "google": "google.com",
            "github": "github.com", "facebook": "facebook.com", "twitter": "twitter.com",
            "instagram": "instagram.com", "reddit": "reddit.com", "linkedin": "linkedin.com",
            "whatsapp": "web.whatsapp.com", "amazon": "amazon.com", "netflix": "netflix.com",
        }
        for name, url in website_map.items():
            if re.search(rf"\bopen\s+{name}\b", clean):
                return {"intent": "open_website", "url": url}

        # --- Search ---
        if clean.startswith("search "):
            query = text.strip()[7:].strip()
            if query:
                return {"intent": "search_web", "query": query}

        # --- Close application ---
        close_match = re.search(r"\b(close|exit|quit)(?:\s+from)?\s+(.*)\b", clean)
        if close_match and "tab" not in clean:
            app = close_match.group(2).strip()
            # If closing a folder, simply send Alt+F4 to gracefully close the active explorer window
            if "folder" in app:
                return {"intent": "keyboard_press", "keys": ["alt", "f4"]}
            return {"intent": "close_application", "application": app}

        # --- Navigate back ---
        if re.search(r"\b(go\s+back|come\s+back|navigate\s+back)\b", clean):
            is_explorer = active_window_title and ("File Explorer" in active_window_title or "Explorer" in active_window_title or active_window_title.lower().endswith(" - file explorer"))
            if is_explorer:
                return {"intent": "keyboard_press", "keys": ["alt", "left"]}
            return {"intent": "navigate_back"}

        # --- List files ---
        if re.search(r"\b(list|show)\s+files\b", clean):
            return {"intent": "list_files"}

        # --- Open application / folder / file ---
        open_match = re.search(r"\b(?:open|go\s+to|navigate\s+to)\s+(.*)\b", clean)
        if open_match and "tab" not in clean and not any(w in clean for w in website_map.keys()):
            target = open_match.group(1).strip()
            
            # Fast-path for common system folders
            if "folder" in target or target in ("documents", "downloads", "pictures", "desktop"):
                folder_name = target.replace("folder", "").strip()
                if folder_name:
                    return {"intent": "open_folder", "folder_name": folder_name}
                return {"intent": "open_folder"}
                
            # Fast-path for common exact applications
            known_apps = {
                "chrome", "google chrome", "notepad", "calculator", "calc", 
                "edge", "microsoft edge", "explorer", "file explorer", 
                "settings", "cmd", "command prompt", "terminal", "powershell"
            }
            if target in known_apps:
                return {"intent": "open_application", "application": target}
                
        # Catch bare "[Name] folder" commands that omit the word "open"
        if not open_match and clean.endswith("folder"):
            folder_name = clean[:-6].strip()
            if folder_name:
                return {"intent": "open_folder", "folder_name": folder_name}
            return {"intent": "open_folder"}

        # --- Conversational / unsupported ---
        conversational = {"hello", "hi", "hey", "how are you", "what's up", "good morning", "good night", "exit", "quit"}
        if clean.strip(".,?!") in conversational:
            return {"intent": "unknown"}

        if re.search(r"\b(tell me|what is|who is|explain|describe)\b", clean):
            return {"intent": "unknown"}

        # No rule matched — fall through to LLM
        return None

    def _process_ollama(
        self,
        text: str,
        active_window_title: Optional[str] = None,
        current_dir: Optional[str] = None,
        history: Optional[list] = None
    ) -> Dict[str, Any]:
        """Sends the command to the local Ollama service with format constraints.

        First attempts deterministic rule-based matching for common commands.
        Falls back to the LLM for ambiguous or complex queries.
        """
        # Try rule-based matching first
        rule_result = self._rule_based_match(text, active_window_title)
        if rule_result is not None:
            return rule_result

        context_str = ""
        if active_window_title:
            context_str += f"Active Window: {active_window_title}\n"
        if current_dir:
            context_str += f"Current Directory: {current_dir}\n"
        if history:
            context_str += "Previous Conversation:\n"
            for item in history:
                cmd = item.get("command")
                intent_info = item.get("intent")
                context_str += f"- User said: '{cmd}' -> Resolved Intent: {json.dumps(intent_info)}\n"

        prompt_text = f'{context_str}Command: "{text}"\n'

        payload = {
            "model": config.OLLAMA_MODEL,
            "prompt": f"{prompt_text}Output:",
            "system": self.SYSTEM_PROMPT,
            "stream": False,
            "format": self.JSON_SCHEMA,
            "options": {
                "temperature": 0.0,
                "num_ctx": 4096
            }
        }

        try:
            response = requests.post(
                f"{config.OLLAMA_API_URL}/api/generate",
                json=payload,
                timeout=60.0
            )
            response.raise_for_status()
            response_json = response.json()
            response_text = response_json.get("response", "").strip()

            parsed_data = json.loads(response_text)

            # Validate that it is a dict
            if not isinstance(parsed_data, dict):
                return {"intent": "unknown"}

            # Validate that intent is supported
            intent = parsed_data.get("intent")
            if intent not in self.SUPPORTED_INTENTS:
                intent = "unknown"

            # Flatten arguments dictionary for executor compatibility
            flat_data = {"intent": intent, "requires_context": parsed_data.get("requires_context", [])}
            args = parsed_data.get("arguments") or {}
            if isinstance(args, dict):
                for k, v in args.items():
                    flat_data[k] = v

            return flat_data

        except requests.RequestException as e:
            print(f"Ollama connection error: {e}")
            return {"intent": "unknown", "requires_context": []}
        except (json.JSONDecodeError, KeyError) as e:
            print(f"Error parsing Ollama response: {e}")
            return {"intent": "unknown", "requires_context": []}

    def rectify_code(self, original_code: str, instruction: str, active_window_title: str = "") -> str:
        """Rectifies/modifies the original code or text according to the instruction using Ollama."""
        if self.mode == "mock":
            # Mock mode returns a hardcoded comment change for testing
            return f"# Rectified: {instruction}\n" + original_code

        active_lower = active_window_title.lower()
        is_editor = (
            any(x in active_lower for x in ("notepad", "visual studio code", "vs code", "code -"))
            or any(active_lower.endswith(ext) for ext in (".py", ".js", ".json", ".txt", ".html", ".css", ".cpp", ".c"))
        )

        if is_editor or not active_window_title:
            system_prompt = (
                "You are an expert software developer.\n"
                "Your task is to modify the provided source code according to the user's instruction.\n"
                "Return ONLY the updated source code. Do not include any explanations, markdown code blocks, "
                "or text outside the code. If no changes are needed, return the original code unchanged."
            )
            prompt_text = (
                f"Original Code:\n{original_code}\n\n"
                f"Instruction: {instruction}\n\n"
                f"Updated Code:"
            )
        else:
            system_prompt = (
                "You are a helpful AI assistant.\n"
                "Your task is to draft, modify, or rewrite text according to the user's instruction.\n"
                "Return ONLY the resulting text. Do not include any explanations, markdown blocks, "
                "or extra conversational text."
            )
            prompt_text = (
                f"Original Text:\n{original_code}\n\n"
                f"Instruction: {instruction}\n\n"
                f"Updated Text:"
            )

        payload = {
            "model": config.OLLAMA_MODEL,
            "prompt": prompt_text,
            "system": system_prompt,
            "stream": False,
            "options": {
                "temperature": 0.0,
                "num_ctx": 4096
            }
        }

        try:
            response = requests.post(
                f"{config.OLLAMA_API_URL}/api/generate",
                json=payload,
                timeout=60.0
            )
            response.raise_for_status()
            response_json = response.json()
            response_text = response_json.get("response", "").strip()

            return self._clean_code_output(response_text)
        except Exception as e:
            print(f"Error rectifying code via Ollama: {e}")
            return original_code

    def _clean_code_output(self, response_text: str) -> str:
        response_text = response_text.strip()
        if response_text.startswith("```"):
            lines = response_text.splitlines()
            if len(lines) > 2:
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines[-1].startswith("```"):
                    lines = lines[:-1]
                response_text = "\n".join(lines)
        return response_text
