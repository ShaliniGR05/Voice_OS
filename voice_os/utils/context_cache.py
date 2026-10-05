import os
import json
import time
import re
from typing import Any, Dict, List, Optional, Tuple


def extract_app_from_title(title: Optional[str]) -> Optional[str]:
    """Infers application name from a Windows window title."""
    if not title:
        return None
    lower = title.lower()
    
    if "visual studio code" in lower or lower.endswith(" - code") or "vs code" in lower:
        return "vs code"
    if "notepad" in lower:
        return "notepad"
    if "chrome" in lower or "google chrome" in lower:
        return "chrome"
    if "microsoft edge" in lower or "edge" in lower:
        return "edge"
    if "calculator" in lower or "calc" in lower:
        return "calc"
    if "file explorer" in lower or "explorer" in lower or ":\\" in lower:
        return "explorer"
    if "command prompt" in lower or "cmd.exe" in lower:
        return "cmd"
    if "powershell" in lower:
        return "powershell"
    if "wordpad" in lower:
        return "wordpad"
    if "paint" in lower:
        return "paint"
    if "settings" in lower:
        return "settings"
        
    return None


class ContextItem:
    """Represents an item in the session context (an open app, file, or folder)."""

    def __init__(
        self,
        item_type: str,
        name: str,
        path: Optional[str] = None,
        app: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        timestamp: Optional[float] = None
    ) -> None:
        self.item_type = item_type  # 'app', 'file', 'folder', 'website'
        self.name = name            # e.g. 'chrome', 'sample.py', 'Gate Notes'
        self.path = path            # Absolute or relative path if applicable
        self.app = app              # Associated app (e.g. 'vs code' for sample.py)
        self.metadata = metadata or {}
        self.timestamp = timestamp or time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "item_type": self.item_type,
            "name": self.name,
            "path": self.path,
            "app": self.app,
            "metadata": self.metadata,
            "timestamp": self.timestamp
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ContextItem":
        return cls(
            item_type=data.get("item_type", "app"),
            name=data.get("name", ""),
            path=data.get("path"),
            app=data.get("app"),
            metadata=data.get("metadata", {}),
            timestamp=data.get("timestamp")
        )

    def __repr__(self) -> str:
        return f"<ContextItem type={self.item_type} name='{self.name}' app='{self.app}'>"


class ContextCache:
    """
    Manages session context, open/active items cache, and pronoun resolution.
    Allows commands like 'close it', 'open it', 'close this' to resolve accurately.
    """
    _instance: Optional["ContextCache"] = None

    def __init__(self, cache_file: Optional[str] = None) -> None:
        if cache_file is None:
            try:
                from voice_os.utils import config
                cache_file = getattr(config, "CACHE_FILE", None)
            except Exception:
                pass
        self.cache_file = cache_file
        # LIFO stack of currently opened items in the session
        self.open_stack: List[ContextItem] = []
        # History of closed items for potential re-open
        self.closed_stack: List[ContextItem] = []
        # Last created item (e.g. folder or file)
        self.last_created: Optional[ContextItem] = None
        # Last navigated directory
        self.current_dir: Optional[str] = None
        
        if self.cache_file:
            if os.path.exists(self.cache_file):
                self._load_cache()
            else:
                self._save_cache()

    @classmethod
    def get_instance(cls) -> "ContextCache":
        """Returns the shared singleton instance of ContextCache."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def reset_instance(cls, cache_file: Optional[str] = None) -> "ContextCache":
        """Resets the singleton instance (useful for unit tests)."""
        cls._instance = cls(cache_file=cache_file)
        return cls._instance

    def exists(self) -> bool:
        """Returns True if the persistent cache file exists on disk."""
        return bool(self.cache_file and os.path.exists(self.cache_file))

    def get_cache_path(self) -> Optional[str]:
        """Returns the absolute path of the cache file if configured."""
        return os.path.abspath(self.cache_file) if self.cache_file else None

    def clear(self) -> None:
        """Clears all cached context items."""
        self.open_stack.clear()
        self.closed_stack.clear()
        self.last_created = None
        self.current_dir = None
        self._save_cache()

    def record_opened_app(self, app_name: str, metadata: Optional[Dict[str, Any]] = None) -> ContextItem:
        """Records an application being opened and pushes it to the top of open_stack."""
        clean_name = app_name.lower().strip()
        # Remove any existing instance of the same app so the most recent is at the top
        self.open_stack = [
            item for item in self.open_stack
            if not (item.item_type == "app" and item.name.lower() == clean_name)
        ]
        item = ContextItem(item_type="app", name=app_name, metadata=metadata)
        self.open_stack.append(item)
        self._save_cache()
        return item

    def record_opened_file(
        self,
        file_path: str,
        app: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ContextItem:
        """Records a file being opened, optionally with the application used."""
        file_name = os.path.basename(file_path) if file_path else "file"
        item = ContextItem(item_type="file", name=file_name, path=file_path, app=app, metadata=metadata)
        self.open_stack.append(item)
        self._save_cache()
        return item

    def record_opened_folder(self, folder_path: str, metadata: Optional[Dict[str, Any]] = None) -> ContextItem:
        """Records a folder being opened or navigated into."""
        folder_name = os.path.basename(os.path.normpath(folder_path)) if folder_path else "folder"
        item = ContextItem(item_type="folder", name=folder_name, path=folder_path, metadata=metadata)
        self.open_stack.append(item)
        self.current_dir = folder_path
        self._save_cache()
        return item

    def record_created_folder(
        self,
        folder_name: str,
        location: Optional[str] = None,
        full_path: Optional[str] = None
    ) -> ContextItem:
        """Records a folder created by the user."""
        item = ContextItem(
            item_type="folder",
            name=folder_name,
            path=full_path,
            metadata={"location": location}
        )
        self.last_created = item
        self._save_cache()
        return item

    def record_closed_app(self, app_name: str) -> Optional[ContextItem]:
        """Marks an application as closed and moves it to closed_stack."""
        clean_name = app_name.lower().strip()
        found = None
        for i in range(len(self.open_stack) - 1, -1, -1):
            item = self.open_stack[i]
            if (item.item_type == "app" and item.name.lower() == clean_name) or (item.item_type == "file" and item.app and item.app.lower() == clean_name):
                found = self.open_stack.pop(i)
                self.closed_stack.append(found)
                break
        self._save_cache()
        return found

    def pop_last_opened(self) -> Optional[ContextItem]:
        """Pops and returns the topmost opened item."""
        if self.open_stack:
            item = self.open_stack.pop()
            self.closed_stack.append(item)
            self._save_cache()
            return item
        return None

    def peek_last_opened(self, item_type: Optional[str] = None) -> Optional[ContextItem]:
        """Peeks at the most recent opened item, optionally filtered by type."""
        if not item_type:
            return self.open_stack[-1] if self.open_stack else None
        for item in reversed(self.open_stack):
            if item.item_type == item_type:
                return item
        return None

    def resolve_close_target(
        self,
        reference: Optional[str] = None,
        active_window_title: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Resolves what entity to close given a reference ('it', 'this', 'that', 'the app', 'the file', etc.)
        and optional active window title.
        
        Returns:
            Dict containing:
            - 'action': 'close_application' | 'close_folder' | 'keyboard_press'
            - 'target': Target name or app string
            - 'keys': Key list if action is keyboard_press
            - 'item': ContextItem if resolved from cache
        """
        ref_clean = (reference or "").lower().strip()
        # Remove action verbs if present (e.g. 'close it' -> 'it', 'close the app' -> 'app')
        ref_clean = re.sub(r"^(close|exit|quit)(?:\s+from)?\s*", "", ref_clean).strip()
        # Remove common spoken noise
        ref_clean = re.sub(r"^(the|this|that|a)\s+", "", ref_clean).strip()

        # 1. Check if reference is explicitly a folder
        if ref_clean in ("folder", "directory"):
            folder_item = self.peek_last_opened("folder")
            if folder_item:
                return {
                    "action": "keyboard_press",
                    "keys": ["alt", "f4"],
                    "target": folder_item.name,
                    "item": folder_item
                }
            return {
                "action": "keyboard_press",
                "keys": ["alt", "f4"],
                "target": "folder",
                "item": None
            }

        # 2. Check if reference is explicitly a file
        if ref_clean == "file":
            file_item = self.peek_last_opened("file")
            if file_item and file_item.app:
                return {
                    "action": "close_application",
                    "target": file_item.app,
                    "item": file_item
                }
            return {
                "action": "keyboard_press",
                "keys": ["ctrl", "w"],
                "target": "file",
                "item": file_item
            }

        # 3. Check if reference is a pronoun ('it', 'this', 'that', 'app', 'application', 'window', or empty)
        is_pronoun = ref_clean in ("", "it", "this", "that", "app", "application", "window", "everything")
        
        if is_pronoun:
            # Check top of open_stack
            top_item = self.peek_last_opened()
            if top_item:
                if top_item.item_type == "app":
                    return {
                        "action": "close_application",
                        "target": top_item.name,
                        "item": top_item
                    }
                elif top_item.item_type == "file":
                    target_app = top_item.app or extract_app_from_title(active_window_title) or "notepad"
                    return {
                        "action": "close_application",
                        "target": target_app,
                        "item": top_item
                    }
                elif top_item.item_type == "folder":
                    return {
                        "action": "keyboard_press",
                        "keys": ["alt", "f4"],
                        "target": top_item.name,
                        "item": top_item
                    }

            # If cache is empty, inspect active_window_title
            inferred_app = extract_app_from_title(active_window_title)
            if inferred_app == "explorer":
                return {
                    "action": "keyboard_press",
                    "keys": ["alt", "f4"],
                    "target": "explorer",
                    "item": None
                }
            elif inferred_app:
                return {
                    "action": "close_application",
                    "target": inferred_app,
                    "item": None
                }
            elif active_window_title:
                return {
                    "action": "keyboard_press",
                    "keys": ["alt", "f4"],
                    "target": active_window_title,
                    "item": None
                }
            else:
                return {
                    "action": "close_application",
                    "target": "it",
                    "item": None
                }

        # 4. If reference is an explicit application name (e.g. 'chrome', 'notepad')
        return {
            "action": "close_application",
            "target": ref_clean if ref_clean else "it",
            "item": None
        }

    def resolve_open_target(self, reference: str, history: Optional[list] = None) -> Optional[Dict[str, Any]]:
        """
        Resolves ambiguous 'open it' / 'open that' to the appropriate entity:
        - If a folder was recently created (e.g. 'Gate Notes'), returns open_folder.
        - If an app or file was recently opened/closed, returns open_application or open_file.
        """
        ref_clean = reference.lower().strip()
        if ref_clean not in ("open it", "open that", "open this", "it", "that", "this"):
            return None

        # Check history first if provided (for strict backward compatibility with tests)
        if history:
            for item in reversed(history):
                cmd_intent = item.get("intent", {})
                if cmd_intent.get("intent") == "create_folder" and cmd_intent.get("folder_name"):
                    return {
                        "intent": "open_folder",
                        "folder_name": cmd_intent.get("folder_name"),
                        "location": cmd_intent.get("location")
                    }
                elif cmd_intent.get("intent") == "open_application" and cmd_intent.get("application"):
                    return {
                        "intent": "open_application",
                        "application": cmd_intent.get("application"),
                        "profile": cmd_intent.get("profile")
                    }

        # Check last created item in cache
        if self.last_created:
            if self.last_created.item_type == "folder":
                return {
                    "intent": "open_folder",
                    "folder_name": self.last_created.name,
                    "location": self.last_created.metadata.get("location")
                }
            elif self.last_created.item_type == "file":
                return {
                    "intent": "open_file",
                    "file_name": self.last_created.name
                }

        # Check last closed item in cache
        if self.closed_stack:
            last_closed = self.closed_stack[-1]
            if last_closed.item_type == "app":
                return {
                    "intent": "open_application",
                    "application": last_closed.name
                }
            elif last_closed.item_type == "folder":
                return {
                    "intent": "open_folder",
                    "folder_name": last_closed.name,
                    "location": last_closed.path
                }
            elif last_closed.item_type == "file":
                return {
                    "intent": "open_file",
                    "file_name": last_closed.name,
                    "application": last_closed.app
                }

        # Check last opened item in open_stack
        last_open = self.peek_last_opened()
        if last_open:
            if last_open.item_type == "app":
                return {
                    "intent": "open_application",
                    "application": last_open.name
                }
            elif last_open.item_type == "folder":
                return {
                    "intent": "open_folder",
                    "folder_name": last_open.name,
                    "location": last_open.path
                }

        return None

    def get_context_summary(self) -> str:
        """Returns a concise text summary of active cache context for LLM prompts."""
        lines = []
        if self.open_stack:
            recent_items = [f"{item.item_type}: '{item.name}'" for item in self.open_stack[-3:]]
            lines.append(f"Recently opened in session: {', '.join(recent_items)}")
        if self.last_created:
            lines.append(f"Recently created: {self.last_created.item_type} '{self.last_created.name}'")
        if self.current_dir:
            lines.append(f"Active directory: {self.current_dir}")
        return "\n".join(lines)

    def _save_cache(self) -> None:
        if not self.cache_file:
            return
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.cache_file)), exist_ok=True)
            data = {
                "open_stack": [item.to_dict() for item in self.open_stack],
                "closed_stack": [item.to_dict() for item in self.closed_stack],
                "last_created": self.last_created.to_dict() if self.last_created else None,
                "current_dir": self.current_dir
            }
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def _load_cache(self) -> None:
        if not self.cache_file or not os.path.exists(self.cache_file):
            return
        try:
            with open(self.cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.open_stack = [ContextItem.from_dict(d) for d in data.get("open_stack", [])]
            self.closed_stack = [ContextItem.from_dict(d) for d in data.get("closed_stack", [])]
            lc = data.get("last_created")
            self.last_created = ContextItem.from_dict(lc) if lc else None
            self.current_dir = data.get("current_dir")
        except Exception:
            pass
