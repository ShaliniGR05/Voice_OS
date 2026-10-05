import json
import os
import shutil
import subprocess
import webbrowser
from typing import Any, Dict, Optional
import time
import pyautogui

from voice_os.utils.context_cache import ContextCache


class OSExecutor:
    """Executes structured intents on the Windows Operating System."""

    def __init__(self, cache: Optional[ContextCache] = None) -> None:
        self.current_dir = os.path.expanduser("~")
        self.dir_history = []  # Stack of {"type": "folder"|"app", "value": str}
        self.cache = cache or ContextCache.get_instance()

    # Common application name to executable mapping for launch/kill
    APP_MAPPING = {
        "chrome": "chrome.exe",
        "google chrome": "chrome.exe",
        "notepad": "notepad.exe",
        "calculator": "calc.exe",
        "calc": "calc.exe",
        "microsoft edge": "msedge.exe",
        "edge": "msedge.exe",
        "explorer": "explorer.exe",
        "fileexplorer": "explorer.exe",
        "file explorer": "explorer.exe",
        "file_explorer": "explorer.exe",
        "vs code": "code",
        "vscode": "code",
        "visual studio code": "code",
    }

    def execute(self, intent_data: Dict[str, Any], active_window_title: Optional[str] = None) -> str:
        """
        Parses the structured JSON intent and executes the corresponding OS action.
        
        Args:
            intent_data: A dictionary containing 'intent' and optional parameters.
            active_window_title: Optional string of the active window title.

        Returns:
            A string describing what action was taken.
        """
        intent = intent_data.get("intent", "unknown")
        
        # If the intent is a method of this class, call it
        method_name = f"_execute_{intent}"
        if hasattr(self, method_name):
            try:
                import inspect
                sig = inspect.signature(getattr(self, method_name))
                if "active_window_title" in sig.parameters:
                    return getattr(self, method_name)(intent_data, active_window_title=active_window_title)
                else:
                    return getattr(self, method_name)(intent_data)
            except Exception as e:
                return f"Failed to execute {intent}: {e}"
        else:
            return f"Unsupported intent: {intent}"

    def _get_location_path(self, location: str) -> str:
        """Resolves symbolic locations like 'Desktop', 'Documents', etc. to absolute paths."""
        if not location:
            return os.getcwd()

        loc_lower = location.lower().strip()
        
        # Handle common STT misrecognitions
        if loc_lower in ("the drive", "drive", "dee drive"):
            return "D:\\" if os.path.exists("D:\\") else "C:\\"
        elif loc_lower in ("see drive", "sea drive", "c-drive"):
            return "C:\\"
            
        if len(loc_lower) == 2 and loc_lower[1] == ":" and loc_lower[0].isalpha():
            return loc_lower.upper() + "\\"
        elif len(loc_lower) == 1 and loc_lower.isalpha():
            return loc_lower.upper() + ":\\"
        elif loc_lower.endswith(" drive") and len(loc_lower) == 7 and loc_lower[0].isalpha():
            return loc_lower[0].upper() + ":\\"
        elif loc_lower.endswith("drive") and len(loc_lower) == 6 and loc_lower[0].isalpha():
            return loc_lower[0].upper() + ":\\"

        user_profile = os.environ.get("USERPROFILE") or os.path.expanduser("~")

        if "desktop" in loc_lower:
            return os.path.join(user_profile, "Desktop")
        elif "document" in loc_lower:
            return os.path.join(user_profile, "Documents")
        elif "download" in loc_lower:
            return os.path.join(user_profile, "Downloads")
        elif "music" in loc_lower:
            return os.path.join(user_profile, "Music")
        elif "picture" in loc_lower:
            return os.path.join(user_profile, "Pictures")
        elif "video" in loc_lower:
            return os.path.join(user_profile, "Videos")
        else:
            # Fallback to current directory or resolve as absolute/relative
            return os.path.abspath(location)

    def _find_start_menu_shortcut(self, app_name: str) -> Optional[str]:
        """Searches the Start Menu directories for a shortcut matching the application name."""
        search_name = app_name.lower().strip()
        user_profile = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        start_menu_paths = [
            os.path.join(os.environ.get("ProgramData", "C:\\ProgramData"), "Microsoft\\Windows\\Start Menu\\Programs"),
            os.path.join(user_profile, "AppData\\Roaming\\Microsoft\\Windows\\Start Menu\\Programs")
        ]
        for path in start_menu_paths:
            if not os.path.exists(path):
                continue
            for root, dirs, files in os.walk(path):
                for file in files:
                    if file.lower().endswith(".lnk"):
                        name_without_ext = file[:-4].lower()
                        if search_name in name_without_ext or name_without_ext in search_name:
                            return os.path.join(root, file)
        return None

    def _find_chrome_profile_directory(self, profile_name: str) -> str:
        """Resolves a user-facing Chrome profile name (e.g., 'Work') to its folder name (e.g., 'Profile 1')."""
        user_profile = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        local_state_path = os.path.join(user_profile, "AppData\\Local\\Google\\Chrome\\User Data\\Local State")
        
        if not os.path.exists(local_state_path):
            return profile_name

        try:
            with open(local_state_path, "r", encoding="utf-8") as f:
                state_data = json.loads(f.read())
            
            profiles_info = state_data.get("profile", {}).get("info_cache", {})
            search_name = profile_name.lower().strip()

            for folder_name, info in profiles_info.items():
                name = info.get("name", "").lower().strip()
                given_name = info.get("given_name", "").lower().strip()
                if search_name == name or search_name == given_name or search_name == folder_name.lower():
                    return folder_name
        except Exception as e:
            print(f"Error parsing Chrome Local State: {e}")

        # Standard defaults fallbacks
        if "default" in profile_name.lower() or "personal" in profile_name.lower():
            return "Default"
        
        import re
        match = re.search(r"\d+", profile_name)
        if match:
            return f"Profile {match.group(0)}"

        return profile_name

    def _execute_open_application(self, data: Dict[str, Any], active_window_title: Optional[str] = None) -> str:
        app_name = data.get("application")
        if not app_name:
            return "Application name is missing."

        app_name_lower = app_name.lower().strip()
        app_name_clean = app_name_lower.replace("_", " ")
        exe_name = self.APP_MAPPING.get(app_name_lower) or self.APP_MAPPING.get(app_name_clean)

        # Check if app name represents a drive (e.g. "C Drive") and redirect to open_folder
        is_drive = False
        drive_path = None
        if app_name_clean.endswith(" drive"):
            drive_path = app_name_clean[:-6].strip().upper() + ":\\"
            is_drive = True
        elif len(app_name_clean) == 6 and app_name_clean.endswith("drive") and app_name_clean[0].isalpha():
            # Speech recognition may omit the space in names such as "D drive".
            drive_path = app_name_clean[0].upper() + ":\\"
            is_drive = True
        elif len(app_name_clean) == 2 and app_name_clean[1] == ":":
            drive_path = app_name_clean.upper() + "\\"
            is_drive = True
        elif len(app_name_clean) == 1 and app_name_clean.isalpha():
            test_path = app_name_clean.upper() + ":\\"
            if os.path.exists(test_path):
                drive_path = test_path
                is_drive = True

        if is_drive and drive_path:
            return self._execute_open_folder({"intent": "open_folder", "folder_name": None, "location": drive_path}, active_window_title=active_window_title)

        # Check if the application name contains "chrome", "sarenkrum", "saran", or "sa-ran"
        is_chrome_request = False
        inferred_profile = None

        if "sarenkrum" in app_name_clean or "proveil" in app_name_clean or "prevail" in app_name_clean:
            is_chrome_request = True
            inferred_profile = "SARAN"
        elif "chrome" in app_name_clean:
            is_chrome_request = True
            # Extract profile name from strings like "saren chrome", "sa-ran chrome profile"
            words = app_name_clean.split()
            filtered_words = []
            for w in words:
                w_clean = w.strip(".,?!")
                if w_clean not in ("chrome", "profile", "open", "application", "with", "the"):
                    filtered_words.append(w_clean)
            if filtered_words:
                inferred_profile = " ".join(filtered_words)

        # Special handling for Google Chrome profile parameter
        if exe_name == "chrome.exe" or app_name_clean == "chrome" or app_name_clean == "google chrome" or is_chrome_request:
            profile = data.get("profile") or inferred_profile
            
            chrome_path = "chrome.exe"
            standard_paths = [
                "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
                "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe"
            ]
            for p in standard_paths:
                if os.path.exists(p):
                    chrome_path = p
                    break
            
            try:
                if profile:
                    profile_dir = self._find_chrome_profile_directory(profile)
                    subprocess.Popen([chrome_path, f"--profile-directory={profile_dir}"])
                    self.dir_history.append({"type": "app", "value": "chrome"})
                    self.cache.record_opened_app("chrome")
                    return f"Opening Chrome with profile directory: {profile_dir}"
                else:
                    subprocess.Popen(chrome_path)
                    self.dir_history.append({"type": "app", "value": "chrome"})
                    self.cache.record_opened_app("chrome")
                    return "Opening application: chrome"
            except Exception as e:
                if profile:
                    profile_dir = self._find_chrome_profile_directory(profile)
                    subprocess.Popen(f'start chrome.exe --profile-directory="{profile_dir}"', shell=True)
                    self.dir_history.append({"type": "app", "value": "chrome"})
                    self.cache.record_opened_app("chrome")
                    return f"Opening Chrome (fallback shell) with profile directory: {profile_dir}"
                else:
                    subprocess.Popen("start chrome.exe", shell=True)
                    self.dir_history.append({"type": "app", "value": "chrome"})
                    self.cache.record_opened_app("chrome")
                    return "Opening application: chrome"

        # Try direct mapping
        if exe_name:
            try:
                subprocess.Popen(f"start {exe_name}", shell=True)
                self.dir_history.append({"type": "app", "value": exe_name[:-4] if exe_name.endswith(".exe") else exe_name})
                self.cache.record_opened_app(app_name_clean)
                return f"Opening application: {app_name}"
            except Exception as e:
                return f"Failed to open mapping {app_name}: {e}"

        # Try Start Menu shortcut
        shortcut = self._find_start_menu_shortcut(app_name_clean)
        if shortcut:
            try:
                os.startfile(shortcut)
                self.dir_history.append({"type": "app", "value": app_name_clean})
                self.cache.record_opened_app(app_name_clean)
                return f"Opening application shortcut: {os.path.basename(shortcut)}"
            except Exception as e:
                return f"Failed to open shortcut {shortcut}: {e}"

        # Fallback to direct shell launch
        try:
            subprocess.Popen(f"start {app_name_clean}", shell=True)
            self.dir_history.append({"type": "app", "value": app_name_clean})
            self.cache.record_opened_app(app_name_clean)
            return f"Opening application: {app_name}"
        except Exception as e:
            return f"Could not find or open application: {app_name}. Error: {e}"

    def _execute_close_application(self, data: Dict[str, Any], active_window_title: Optional[str] = None) -> str:
        app_name = data.get("application")

        # Resolve pronoun or generic target from context cache or active window
        if not app_name or app_name.lower().strip() in (
            "it", "this", "that", "the app", "the application", "app", "application",
            "the file", "file", "the folder", "folder", "the window", "window", "everything"
        ):
            resolved = self.cache.resolve_close_target(app_name, active_window_title)
            action = resolved.get("action")
            target = resolved.get("target")

            if action in ("keyboard_press", "close_folder") or target == "explorer":
                keys = resolved.get("keys", ["alt", "f4"])
                pyautogui.hotkey(*keys)
                self.cache.pop_last_opened()
                return f"Closed window: {target or 'active window'}"

            if target and target != "it":
                app_name = target
            else:
                return "No active application or context found to close."

        app_name_lower = app_name.lower().strip()
        app_name_clean = app_name_lower.replace("_", " ")

        # Safe handling for Explorer / folders: do not taskkill explorer.exe
        if app_name_clean in ("explorer", "file explorer", "file_explorer", "folder"):
            pyautogui.hotkey('alt', 'f4')
            self.cache.record_closed_app(app_name)
            return f"Closed folder window: {app_name}"

        exe_name = self.APP_MAPPING.get(app_name_lower) or self.APP_MAPPING.get(app_name_clean) or app_name_clean
        if not exe_name.endswith(".exe"):
            exe_name += ".exe"

        # Run taskkill
        result = subprocess.run(
            ["taskkill", "/f", "/im", exe_name],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            self.cache.record_closed_app(app_name)
            return f"Closed application: {app_name}"
        else:
            # Fallback: if taskkill failed, try Alt+F4 if the active window matches
            if active_window_title and app_name_lower in active_window_title.lower():
                pyautogui.hotkey('alt', 'f4')
                self.cache.record_closed_app(app_name)
                return f"Closed application window: {app_name}"
            return f"Failed to close application {app_name}: {result.stderr.strip()}"

    def _execute_open_folder(self, data: Dict[str, Any], active_window_title: Optional[str] = None) -> str:
        folder_name = data.get("folder_name")
        location = data.get("location")
        
        base_path = self._get_location_path(location)
        folder_path = None

        if folder_name and not location:
            # Check if folder exists inside the active navigated dir
            cand_path = os.path.join(self.current_dir, folder_name)
            if os.path.exists(cand_path) and os.path.isdir(cand_path):
                folder_path = cand_path
            else:
                # Search common locations
                common_locations = [
                    self._get_location_path("desktop"),
                    self._get_location_path("documents"),
                    self._get_location_path("downloads"),
                    self._get_location_path("pictures"),
                    "C:\\",
                    "D:\\"
                ]
                for loc in common_locations:
                    loc_path = os.path.join(loc, folder_name)
                    if os.path.exists(loc_path) and os.path.isdir(loc_path):
                        folder_path = loc_path
                        break
                
                # Fallback to base_path if still not found
                if not folder_path:
                    folder_path = os.path.join(base_path, folder_name)
        elif folder_name:
            folder_path = os.path.join(base_path, folder_name)
        else:
            folder_path = base_path

        is_explorer = active_window_title and ("File Explorer" in active_window_title or "Explorer" in active_window_title)

        if not os.path.exists(folder_path):
            if is_explorer and folder_name:
                # Interactively try to open it by typing to select and pressing Enter
                pyautogui.write(folder_name, interval=0.05)
                time.sleep(0.2)
                pyautogui.press('enter')
                return f"Attempted to open '{folder_name}' interactively in active File Explorer."
            return f"Folder does not exist: {folder_path}"

        # Push the previous folder path to history
        self.dir_history.append({"type": "folder", "value": self.current_dir})
        self.current_dir = folder_path
        self.cache.record_opened_folder(folder_path)

        if is_explorer:
            pyautogui.hotkey('ctrl', 'l')
            time.sleep(0.1)
            pyautogui.write(folder_path)
            time.sleep(0.1)
            pyautogui.press('enter')
            return f"Navigated to folder in active window: {folder_path}"
        else:
            os.startfile(folder_path)
            return f"Opened folder: {folder_path}"

    def _execute_open_file(self, data: Dict[str, Any], active_window_title: Optional[str] = None) -> str:
        file_name = data.get("file_name")
        app_name = data.get("application")

        if not file_name:
            return "File name is missing."

        found_path = None
        # Try exact matches first
        possible_paths = [
            os.path.abspath(file_name),
            os.path.join(self.current_dir, file_name),
            os.path.join(self._get_location_path("desktop"), file_name),
            os.path.join(self._get_location_path("documents"), file_name),
        ]
        
        for path in possible_paths:
            if os.path.exists(path) and os.path.isfile(path):
                found_path = path
                break

        # If not found exactly, try fuzzy matching in current_dir
        if not found_path and os.path.exists(self.current_dir):
            file_name_lower = file_name.lower().strip()
            
            # Extract potential extension from phrases like "py file", "html file", "text file"
            target_ext = None
            if file_name_lower.endswith(" file"):
                ext_prefix = file_name_lower[:-5].strip()
                if ext_prefix in ("py", "python"):
                    target_ext = ".py"
                elif ext_prefix == "html":
                    target_ext = ".html"
                elif ext_prefix in ("text", "txt"):
                    target_ext = ".txt"
                elif ext_prefix == "pdf":
                    target_ext = ".pdf"
                elif ext_prefix in ("js", "javascript"):
                    target_ext = ".js"
                elif ext_prefix == "css":
                    target_ext = ".css"
                elif ext_prefix == "json":
                    target_ext = ".json"
                elif ext_prefix in ("doc", "word"):
                    target_ext = ".docx"
                
            try:
                items = os.listdir(self.current_dir)
                files = [f for f in items if os.path.isfile(os.path.join(self.current_dir, f))]
                
                # 1. If looking for a specific extension and there's one such file
                if target_ext:
                    ext_files = [f for f in files if f.lower().endswith(target_ext)]
                    if len(ext_files) == 1:
                        found_path = os.path.join(self.current_dir, ext_files[0])
                        file_name = ext_files[0]
                
                # 2. If user just said "the file" or "this file" and there's exactly one file
                elif not found_path and file_name_lower in ("the file", "this file", "that file", "a file"):
                    if len(files) == 1:
                        found_path = os.path.join(self.current_dir, files[0])
                        file_name = files[0]
                        
                # 3. Simple substring match
                elif not found_path:
                    # Clean up common spoken artifacts for the search
                    search_term = file_name_lower
                    if search_term.startswith("the "):
                        search_term = search_term[4:].strip()
                    if search_term.endswith(" file"):
                        search_term = search_term[:-5].strip()
                        
                    if search_term:
                        for f in files:
                            f_lower = f.lower()
                            if search_term in f_lower or f_lower.startswith(search_term):
                                found_path = os.path.join(self.current_dir, f)
                                file_name = f
                                break
            except Exception:
                pass

        # 1. If we successfully resolved the absolute path, open it directly (fastest and most reliable)
        if found_path:
            if app_name:
                app_name_lower = app_name.lower().strip()
                exe = self.APP_MAPPING.get(app_name_lower, app_name)
                # Use os.system with 'start' to decouple the process properly. 
                # UWP apps (like Windows 11 Notepad) launched via Popen can be forcefully terminated.
                command = f'start "" "{exe}" "{found_path}"'
                os.system(command)
                self.cache.record_opened_file(found_path, app=app_name)
                return f"Opened file: {found_path} with {app_name}"
            else:
                os.startfile(found_path)
                self.cache.record_opened_file(found_path)
                return f"Opened file: {found_path}"
                
        # 2. Fallback: If absolute path isn't known but File Explorer is active, try typing it
        is_explorer = active_window_title and ("File Explorer" in active_window_title or "Explorer" in active_window_title)

        if is_explorer:
            if app_name:
                pyautogui.hotkey('ctrl', 'l')
                time.sleep(0.1)
                exe = self.APP_MAPPING.get(app_name, app_name)
                pyautogui.write(f'{exe} "{file_name}"', interval=0.05)
                time.sleep(0.1)
                pyautogui.press('enter')
                return f"Attempted to open '{file_name}' with '{app_name}' via File Explorer address bar."
            else:
                pyautogui.write(file_name, interval=0.05)
                time.sleep(0.2)
                pyautogui.press('enter')
                return f"Attempted to open file '{file_name}' interactively."

        return f"File not found: {file_name}"

    def _execute_create_folder(self, data: Dict[str, Any]) -> str:
        folder_name = data.get("folder_name")
        if not folder_name:
            return "Folder name is missing."
            
        location = data.get("location")
        base_path = self._get_location_path(location)
        folder_path = os.path.join(base_path, folder_name)

        os.makedirs(folder_path, exist_ok=True)
        self.cache.record_created_folder(folder_name, location=location, full_path=folder_path)
        return f"Created folder: {folder_path}"

    def _execute_delete_file(self, data: Dict[str, Any]) -> str:
        file_name = data.get("file_name")
        if not file_name:
            return "File name is missing."

        # Search for file in current directory and Desktop
        possible_paths = [
            os.path.abspath(file_name),
            os.path.join(self._get_location_path("desktop"), file_name),
            os.path.join(self._get_location_path("documents"), file_name),
        ]
        
        for path in possible_paths:
            if os.path.exists(path) and os.path.isfile(path):
                os.remove(path)
                return f"Deleted file: {path}"

        return f"File not found: {file_name}"

    def _execute_rename_file(self, data: Dict[str, Any]) -> str:
        file_name = data.get("file_name")
        new_name = data.get("new_file_name")
        if not file_name or not new_name:
            return "File name or new file name is missing."

        src_path = None
        possible_src_paths = [
            os.path.abspath(file_name),
            os.path.join(self._get_location_path("desktop"), file_name),
            os.path.join(self._get_location_path("documents"), file_name),
        ]
        for path in possible_src_paths:
            if os.path.exists(path):
                src_path = path
                break

        if not src_path:
            return f"Source file not found: {file_name}"

        dest_path = os.path.join(os.path.dirname(src_path), new_name)
        os.rename(src_path, dest_path)
        return f"Renamed file '{file_name}' to '{new_name}'"

    def _execute_copy_file(self, data: Dict[str, Any]) -> str:
        src = data.get("source")
        dest = data.get("destination")
        if not src or not dest:
            return "Source or destination is missing."

        src_path = os.path.abspath(src)
        dest_path = os.path.abspath(dest)

        shutil.copy(src_path, dest_path)
        return f"Copied file from '{src_path}' to '{dest_path}'"

    def _execute_move_file(self, data: Dict[str, Any]) -> str:
        src = data.get("source")
        dest = data.get("destination")
        if not src or not dest:
            return "Source or destination is missing."

        src_path = os.path.abspath(src)
        dest_path = os.path.abspath(dest)

        shutil.move(src_path, dest_path)
        return f"Moved file from '{src_path}' to '{dest_path}'"

    def _execute_search_file(self, data: Dict[str, Any]) -> str:
        query = data.get("query")
        if not query:
            return "Search query is missing."

        matches = []
        for root, dirs, files in os.walk(os.getcwd()):
            for file in files:
                if query.lower() in file.lower():
                    matches.append(os.path.join(root, file))
                    if len(matches) >= 5:
                        break
            if len(matches) >= 5:
                break

        if matches:
            return f"Found matching files:\n" + "\n".join(matches)
        return f"No files found matching: {query}"

    def _execute_shutdown(self, data: Dict[str, Any]) -> str:
        subprocess.Popen("shutdown /s /t 10", shell=True)
        return "System shutting down in 10 seconds. Use 'shutdown /a' to abort."

    def _execute_restart(self, data: Dict[str, Any]) -> str:
        subprocess.Popen("shutdown /r /t 10", shell=True)
        return "System restarting in 10 seconds. Use 'shutdown /a' to abort."

    def _execute_sleep(self, data: Dict[str, Any]) -> str:
        subprocess.Popen("rundll32.exe powrprof.dll,SetSuspendState 0,1,0", shell=True)
        return "System entering sleep mode."

    def _execute_lock_screen(self, data: Dict[str, Any]) -> str:
        subprocess.Popen("rundll32.exe user32.dll,LockWorkStation", shell=True)
        return "Screen locked."

    def _execute_open_website(self, data: Dict[str, Any]) -> str:
        url = data.get("url")
        if not url:
            return "URL is missing."
        
        if not (url.startswith("http://") or url.startswith("https://")):
            url = "https://" + url

        webbrowser.open(url)
        self.cache.record_opened_app("chrome", metadata={"url": url})
        self.dir_history.append({"type": "app", "value": "chrome"})
        return f"Opening website: {url}"

    def _execute_search_web(self, data: Dict[str, Any]) -> str:
        query = data.get("query")
        if not query:
            return "Search query is missing."

        webbrowser.open(f"https://www.google.com/search?q={query}")
        self.cache.record_opened_app("chrome", metadata={"query": query})
        self.dir_history.append({"type": "app", "value": "chrome"})
        return f"Searching the web for: {query}"

    def _execute_keyboard_type(self, data: Dict[str, Any]) -> str:
        text = data.get("text")
        if not text:
            return "No text specified to type."
        pyautogui.write(text, interval=0.05)
        return f"Typed text: {text}"

    def _execute_keyboard_press(self, data: Dict[str, Any]) -> str:
        keys_val = data.get("keys")
        if not keys_val:
            return "No keys specified to press."
        
        if isinstance(keys_val, list):
            keys_list = [k.strip().lower() for k in keys_val]
            if len(keys_list) > 1:
                pyautogui.hotkey(*keys_list)
                return f"Pressed key combination: {'+'.join(keys_list)}"
            elif keys_list:
                pyautogui.press(keys_list[0])
                return f"Pressed key: {keys_list[0]}"
            else:
                return "No keys specified to press."
        
        # Split combinations like 'ctrl+c' or 'ctrl, c'
        keys_list = [k.strip().lower() for k in keys_val.replace("+", ",").split(",")]
        if len(keys_list) > 1:
            pyautogui.hotkey(*keys_list)
            return f"Pressed key combination: {'+'.join(keys_list)}"
        else:
            pyautogui.press(keys_list[0])
            return f"Pressed key: {keys_list[0]}"

    def _execute_mouse_click(self, data: Dict[str, Any], active_window_title: Optional[str] = None) -> str:
        button = data.get("button") or "left"
        x = data.get("x")
        y = data.get("y")
        target = data.get("target")

        button = button.lower()
        if button not in ("left", "right", "middle", "double"):
            button = "left"

        if x is not None and y is not None:
            pyautogui.click(x=x, y=y, button=button)
            return f"Performed {button} click at coordinates ({x}, {y})"
        elif target:
            from voice_os.utils.screen_vision import locate_and_click_element
            success, msg = locate_and_click_element(
                target, button=button, double=False, active_window_title=active_window_title
            )
            return msg
        else:
            pyautogui.click(button=button)
            return f"Performed {button} click at current mouse position"

    def _execute_mouse_double_click(self, data: Dict[str, Any], active_window_title: Optional[str] = None) -> str:
        button = data.get("button") or "left"
        x = data.get("x")
        y = data.get("y")
        target = data.get("target")

        button = button.lower()
        if button not in ("left", "right", "middle"):
            button = "left"

        if x is not None and y is not None:
            pyautogui.doubleClick(x=x, y=y, button=button)
            return f"Performed double click at coordinates ({x}, {y})"
        elif target:
            from voice_os.utils.screen_vision import locate_and_click_element
            success, msg = locate_and_click_element(
                target, button=button, double=True, active_window_title=active_window_title
            )
            return msg
        else:
            pyautogui.doubleClick(button=button)
            return f"Performed double click at current mouse position"

    def _execute_mouse_move(self, data: Dict[str, Any]) -> str:
        direction = data.get("direction")
        distance = data.get("distance") or 100
        x = data.get("x")
        y = data.get("y")

        if x is not None and y is not None:
            pyautogui.moveTo(x, y)
            return f"Moved mouse to coordinates ({x}, {y})"
        elif direction:
            dir_lower = direction.lower()
            if dir_lower == "up":
                pyautogui.move(0, -distance)
            elif dir_lower == "down":
                pyautogui.move(0, distance)
            elif dir_lower == "left":
                pyautogui.move(-distance, 0)
            elif dir_lower == "right":
                pyautogui.move(distance, 0)
            else:
                return f"Invalid move direction: {direction}"
            return f"Moved mouse {direction} by {distance} pixels"
        else:
            return "No move coordinates or direction specified."

    def _execute_mouse_scroll(self, data: Dict[str, Any]) -> str:
        direction = data.get("direction") or "down"
        amount = data.get("amount") or 3
        clicks = amount * 100
        
        if direction.lower() == "down":
            pyautogui.scroll(-clicks)
        else:
            pyautogui.scroll(clicks)
        return f"Scrolled mouse {direction} by {amount} units"

    def _execute_navigate_back(self, data: Dict[str, Any], active_window_title: Optional[str] = None) -> str:
        # If an active window or browser is in the foreground, send Alt+Left (Back)
        if active_window_title:
            pyautogui.hotkey('alt', 'left')
            return f"Navigated back in '{active_window_title}'"

        if not self.dir_history:
            pyautogui.hotkey('alt', 'left')
            return "Navigated back."
        
        last_action = self.dir_history.pop()
        action_type = last_action.get("type")
        value = last_action.get("value")

        if action_type == "folder":
            try:
                os.startfile(value)
                self.current_dir = value
                return f"Navigated back to folder: {value}"
            except Exception as e:
                return f"Failed to navigate back to folder {value}: {e}"
        elif action_type == "app":
            # Close the application
            exe_name = self.APP_MAPPING.get(value, value)
            if not exe_name.endswith(".exe"):
                exe_name += ".exe"
            
            result = subprocess.run(
                ["taskkill", "/f", "/im", exe_name],
                capture_output=True,
                text=True
            )
            if result.returncode == 0:
                return f"Closed application to go back: {value}"
            else:
                return f"Closed application (fallback check): {value}"
        else:
            return "Unknown action type in history."

    def _execute_list_files(self, data: Dict[str, Any]) -> str:
        if not os.path.exists(self.current_dir):
            return f"Active directory does not exist: {self.current_dir}"
        
        try:
            items = os.listdir(self.current_dir)
            if not items:
                return f"Directory is empty: {self.current_dir}"
            
            folders = []
            files = []
            for item in items:
                item_path = os.path.join(self.current_dir, item)
                if os.path.isdir(item_path):
                    folders.append(item + "/")
                else:
                    files.append(item)
            
            output = f"Contents of {self.current_dir}:\n"
            if folders:
                output += "Folders:\n  " + "\n  ".join(folders) + "\n"
            if files:
                output += "Files:\n  " + "\n  ".join(files) + "\n"
            return output
        except Exception as e:
            return f"Failed to list directory contents: {e}"

    def _execute_unknown(self, data: Dict[str, Any]) -> str:
        return "Unknown command. No action taken."

    def _execute_agentic_mode(self, data: Dict[str, Any]) -> str:
        return "Agentic mode activated. Please describe your task (e.g. code changes, drafting an email, or writing text)."

    def _execute_rectify_code(self, data: Dict[str, Any]) -> str:
        instruction = data.get("instruction", "")
        return f"Code modification triggered: {instruction}"

    def _execute_close_folder(self, data: Dict[str, Any], active_window_title: Optional[str] = None) -> str:
        pyautogui.hotkey('alt', 'f4')
        self.cache.pop_last_opened()
        return "Closed active folder window."

    def _execute_open_link(self, data: Dict[str, Any], active_window_title: Optional[str] = None) -> str:
        index = data.get("index") or 1
        target = data.get("target")
        from voice_os.utils.screen_vision import open_search_result_or_link
        success, msg = open_search_result_or_link(index=index, target=target, active_window_title=active_window_title)
        return msg



