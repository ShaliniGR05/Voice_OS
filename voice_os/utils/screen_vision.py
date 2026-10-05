import re
import time
from typing import Optional, Tuple
from PIL import Image

try:
    import winocr
except ImportError:
    winocr = None

try:
    import uiautomation as auto
except ImportError:
    auto = None

import pyautogui


def ensure_default_desktop() -> None:
    """Ensures the calling thread is attached to the interactive Windows desktop."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hdesk = user32.OpenDesktopW("default", 0, False, 0x10000000)
        if hdesk:
            user32.SetThreadDesktop(hdesk)
    except Exception:
        pass


def capture_screen_gdi() -> Optional[Image.Image]:
    """Captures a screenshot of the primary display via Windows GDI in a dedicated worker thread."""
    import threading
    res = [None]

    def _worker():
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32

            hdesk = user32.OpenDesktopW("default", 0, False, 0x10000000)
            if hdesk:
                user32.SetThreadDesktop(hdesk)

            # Set DPI awareness for accurate 1:1 screen resolution
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                try:
                    user32.SetProcessDPIAware()
                except Exception:
                    pass

            # Explicitly declare 64-bit handle types to prevent ctypes integer overflow
            user32.GetDC.argtypes = [wintypes.HWND]
            user32.GetDC.restype = wintypes.HDC
            gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
            gdi32.CreateCompatibleDC.restype = wintypes.HDC
            gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
            gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
            gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
            gdi32.SelectObject.restype = wintypes.HGDIOBJ
            gdi32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
            gdi32.BitBlt.restype = wintypes.BOOL
            gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
            gdi32.GetDIBits.restype = ctypes.c_int
            gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
            gdi32.DeleteObject.restype = wintypes.BOOL
            gdi32.DeleteDC.argtypes = [wintypes.HDC]
            gdi32.DeleteDC.restype = wintypes.BOOL
            user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
            user32.ReleaseDC.restype = ctypes.c_int

            width = user32.GetSystemMetrics(0)
            height = user32.GetSystemMetrics(1)
            if width <= 0 or height <= 0:
                return

            hdc_screen = user32.GetDC(0)
            if not hdc_screen:
                return

            hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
            hbitmap = gdi32.CreateCompatibleBitmap(hdc_screen, width, height)
            h_old_bmp = gdi32.SelectObject(hdc_mem, hbitmap)

            # Standard SRCCOPY (0x00CC0020) avoids ERROR_ACCESS_DENIED from CAPTUREBLT
            gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_screen, 0, 0, 0x00CC0020)

            class BITMAPINFOHEADER(ctypes.Structure):
                _fields_ = [
                    ('biSize', wintypes.DWORD),
                    ('biWidth', wintypes.LONG),
                    ('biHeight', wintypes.LONG),
                    ('biPlanes', wintypes.WORD),
                    ('biBitCount', wintypes.WORD),
                    ('biCompression', wintypes.DWORD),
                    ('biSizeImage', wintypes.DWORD),
                    ('biXPelsPerMeter', wintypes.LONG),
                    ('biYPelsPerMeter', wintypes.LONG),
                    ('biClrUsed', wintypes.DWORD),
                    ('biClrImportant', wintypes.DWORD)
                ]

            bmi = BITMAPINFOHEADER()
            bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.biWidth = width
            bmi.biHeight = -height  # top-down DIB
            bmi.biPlanes = 1
            bmi.biBitCount = 32
            bmi.biCompression = 0

            buffer = ctypes.create_string_buffer(width * height * 4)
            gdi32.GetDIBits(hdc_mem, hbitmap, 0, height, buffer, ctypes.byref(bmi), 0)

            gdi32.SelectObject(hdc_mem, h_old_bmp)
            gdi32.DeleteObject(hbitmap)
            gdi32.DeleteDC(hdc_mem)
            user32.ReleaseDC(0, hdc_screen)

            res[0] = Image.frombuffer('RGBA', (width, height), buffer, 'raw', 'BGRA', 0, 1).convert('RGB')
        except Exception:
            pass

    t = threading.Thread(target=_worker)
    t.start()
    t.join(timeout=2.0)
    return res[0]


def capture_screen() -> Optional[Image.Image]:
    """Captures a screenshot of the primary display with multiple robust fallbacks."""
    ensure_default_desktop()

    # 1. Try Windows GDI BitBlt (direct & reliable across Windows sessions)
    img = capture_screen_gdi()
    if img is not None:
        return img

    # 2. Try PIL ImageGrab
    try:
        from PIL import ImageGrab
        return ImageGrab.grab()
    except Exception:
        pass

    # 3. Try pyautogui
    try:
        return pyautogui.screenshot()
    except Exception:
        pass

    return None


def _score_match(candidate: str, target: str) -> int:
    """Computes a match score (0-100) between screen text candidate and spoken target."""
    c = candidate.lower().strip()
    t = target.lower().strip()
    if not c or not t:
        return 0

    # 1. Exact match
    if c == t:
        return 100

    # 2. Candidate contains target as a whole word or substring (e.g. "Compose email" vs "compose")
    if t in c:
        return 90

    # 3. Target contains candidate, BUT only if candidate is a substantial stem/word
    # (e.g. "comp" for "compose", but NOT single letter "c" or 2 letters "co")
    if len(c) >= 4 and c in t:
        return 80

    # 4. Same prefix (stemming, e.g. "composer" vs "compose")
    if len(c) >= 4 and len(t) >= 4 and (c.startswith(t[:4]) or t.startswith(c[:4])):
        return 75

    # 5. Cleaned alphanumeric match (e.g. "log in" vs "login")
    c_clean = re.sub(r"[^a-z0-9]", "", c)
    t_clean = re.sub(r"[^a-z0-9]", "", t)
    if c_clean and t_clean:
        if c_clean == t_clean:
            return 95
        if t_clean in c_clean:
            return 85
        if len(c_clean) >= 4 and c_clean in t_clean:
            return 70

    return 0


def _is_match(candidate: str, target: str) -> bool:
    """Checks if a candidate text on screen matches the user's spoken target."""
    return _score_match(candidate, target) >= 70


def locate_text_via_ocr(target: str, image: Optional[Image.Image] = None) -> Optional[Tuple[int, int, str]]:
    """
    Locates text on screen using fast Windows Native OCR (winocr).
    Returns (center_x, center_y, matched_text) if found, else None.
    """
    if winocr is None:
        return None

    is_fullscreen_capture = (image is None)
    if image is None:
        image = capture_screen()
    if image is None:
        return None

    try:
        res = winocr.recognize_pil_sync(image)
        if not res or not res.get("lines"):
            return None

        if is_fullscreen_capture:
            screen_w, screen_h = pyautogui.size()
            img_w, img_h = image.size
            scale_x = screen_w / img_w if img_w > 0 else 1.0
            scale_y = screen_h / img_h if img_h > 0 else 1.0
        else:
            scale_x = 1.0
            scale_y = 1.0

        candidates = []

        # Pass 1: Word-level search for precise bounds and highest score
        for line in res.get("lines", []):
            line_text = line.get("text", "").strip()
            line_score = _score_match(line_text, target)

            for word in line.get("words", []):
                w_text = word.get("text", "").strip()
                score = _score_match(w_text, target)
                if score >= 70:
                    rect = word.get("bounding_rect", {})
                    x = rect.get("x", 0)
                    y = rect.get("y", 0)
                    w = rect.get("width", 0)
                    h = rect.get("height", 0)
                    if w > 0 and h > 0:
                        cx = int((x + w / 2) * scale_x)
                        cy = int((y + h / 2) * scale_y)
                        candidates.append((score, cx, cy, w_text))

            # Pass 2: If whole line matched but individual words didn't have high score
            if line_score >= 80 and not candidates:
                words = line.get("words", [])
                if words:
                    first_rect = words[0].get("bounding_rect", {})
                    last_rect = words[-1].get("bounding_rect", {})
                    x1 = first_rect.get("x", 0)
                    y1 = first_rect.get("y", 0)
                    x2 = last_rect.get("x", 0) + last_rect.get("width", 0)
                    y2 = last_rect.get("y", 0) + last_rect.get("height", 0)
                    cx = int(((x1 + x2) / 2) * scale_x)
                    cy = int(((y1 + y2) / 2) * scale_y)
                    candidates.append((line_score, cx, cy, line_text))

        if candidates:
            # Pick highest score
            candidates.sort(key=lambda item: item[0], reverse=True)
            best = candidates[0]
            return (best[1], best[2], best[3])

    except Exception as e:
        print(f"OCR search error: {e}")

    return None


def locate_element_via_uia(target: str) -> Optional[Tuple[int, int, str]]:
    """
    Locates an interactive UI element using Microsoft UI Automation.
    Returns (center_x, center_y, element_name) if found, else None.
    """
    if auto is None:
        return None

    ensure_default_desktop()

    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        root = auto.ControlFromHandle(hwnd) if hwnd else auto.GetRootControl()
        if not root:
            root = auto.GetRootControl()

        # Search for buttons, links, text, or generic controls matching target
        for ctrl, depth in auto.WalkControl(root, maxDepth=10):
            name = (ctrl.Name or "").strip()
            if not name:
                continue

            if _is_match(name, target):
                rect = ctrl.BoundingRectangle
                if rect and rect.width() > 0 and rect.height() > 0:
                    cx = rect.left + rect.width() // 2
                    cy = rect.top + rect.height() // 2
                    # Ensure coordinates are within screen boundaries
                    screen_w, screen_h = pyautogui.size()
                    if 0 <= cx < screen_w and 0 <= cy < screen_h:
                        return (cx, cy, name)
    except Exception:
        pass

    return None


def bring_window_to_foreground(hwnd: int) -> bool:
    """
    Brings a window to the true foreground in Windows without modifying its maximized state.
    Uses AttachThreadInput and Alt-key unlock trick to overcome Windows SetForegroundWindow restrictions.
    """
    if not hwnd:
        return False
    try:
        import ctypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        if not user32.IsWindow(hwnd):
            return False

        # Only restore (SW_RESTORE = 9) if the window is currently minimized (IsIconic).
        # If already visible or maximized, use SW_SHOW (5) so it doesn't change window geometry or un-maximize!
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

        fg_hwnd = user32.GetForegroundWindow()
        if fg_hwnd == hwnd:
            return True

        fg_thread = user32.GetWindowThreadProcessId(fg_hwnd, None)
        cur_thread = kernel32.GetCurrentThreadId()

        # AttachThreadInput trick to grant SetForegroundWindow permission across processes
        if fg_thread and fg_thread != cur_thread:
            user32.AttachThreadInput(cur_thread, fg_thread, True)
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
            user32.AttachThreadInput(cur_thread, fg_thread, False)
        else:
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)

        # Fallback: Alt key event bypasses Windows ASFW lock
        if user32.GetForegroundWindow() != hwnd:
            user32.keybd_event(0x12, 0, 0, 0)  # VK_MENU (Alt) down
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
            user32.keybd_event(0x12, 0, 2, 0)  # VK_MENU (Alt) up

        time.sleep(0.25)
        return user32.GetForegroundWindow() == hwnd
    except Exception as e:
        print(f"Error bringing window to foreground: {e}")
        return False


def find_window_by_query(title_query: Optional[str]) -> Optional[int]:
    """
    Finds the HWND of a visible top-level window matching title_query, URL, or application name.
    Runs inside a dedicated worker thread attached to the interactive desktop.
    """
    if not title_query or not title_query.strip():
        return None

    import threading
    import ctypes
    from ctypes import wintypes
    res = [None]

    def _worker():
        try:
            user32 = ctypes.windll.user32
            hdesk = user32.OpenDesktopW("default", 0, False, 0x10000000)
            if hdesk:
                user32.SetThreadDesktop(hdesk)

            raw = title_query.strip().lower()
            # Clean URL to domain keywords (e.g. 'https://gmail.com' -> 'gmail')
            clean = re.sub(r"^https?://(www\.)?", "", raw)
            clean = clean.split("/")[0]  # 'gmail.com'
            domain_name = clean.split(".")[0]  # 'gmail'

            keywords = [k for k in (raw, clean, domain_name) if len(k) >= 3]

            matched_hwnd = None
            def enum_cb(hwnd, lparam):
                nonlocal matched_hwnd
                if user32.IsWindowVisible(hwnd):
                    length = user32.GetWindowTextLengthW(hwnd)
                    if length > 0:
                        buff = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(hwnd, buff, length + 1)
                        title = buff.value
                        if title:
                            t_lower = title.lower()
                            # Match title against query keywords
                            if any(kw in t_lower for kw in keywords):
                                matched_hwnd = hwnd
                                return 0  # Stop enumerating
                            # Common browser / app keywords
                            for kw in ("gmail", "chrome", "edge", "code", "notepad", "calculator", "word", "excel"):
                                if (kw in raw or kw in domain_name) and kw in t_lower:
                                    matched_hwnd = hwnd
                                    return 0
                return 1  # Continue enumerating

            WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
            res[0] = matched_hwnd
        except Exception:
            pass

    t = threading.Thread(target=_worker)
    t.start()
    t.join(timeout=1.5)
    return res[0]


def focus_window_by_title(title_query: Optional[str]) -> bool:
    """
    Brings the window matching title_query to the foreground.
    Ensures that when an action is targeted at an application (e.g. Chrome, Gmail),
    that window is visible on screen before OCR or mouse actions occur.
    """
    hwnd = find_window_by_query(title_query)
    if hwnd:
        return bring_window_to_foreground(hwnd)
    return False


def locate_element_on_screen(target: str, active_window_title: Optional[str] = None) -> Optional[Tuple[int, int, str]]:
    """
    Attempts to locate an element on the screen using OCR and UI Automation.
    """
    # 1. Try Windows Native OCR
    ocr_result = locate_text_via_ocr(target)
    if ocr_result:
        return ocr_result

    # 2. Try UI Automation
    uia_result = locate_element_via_uia(target)
    if uia_result:
        return uia_result

    return None


def locate_and_click_element(
    target: str,
    button: str = "left",
    double: bool = False,
    active_window_title: Optional[str] = None
) -> Tuple[bool, str]:
    """
    Locates the target element visually on screen and clicks it.
    
    Args:
        target: The name of the element (e.g. 'composer', 'compose', 'compose button', 'send', 'search').
        button: 'left', 'right', or 'middle'.
        double: True for double click.
        active_window_title: Title of active foreground window.
        
    Returns:
        tuple (success: bool, message: str)
    """
    clean_target = target.strip()
    if not clean_target:
        return False, "Target name is empty."

    # Strip natural language control descriptors like 'button', 'icon', 'tab', 'link', 'menu'
    core_target = re.sub(r"\b(button|icon|tab|link|menu)\b", "", clean_target, flags=re.IGNORECASE).strip()
    if not core_target:
        core_target = clean_target

    pyautogui.FAILSAFE = False

    # Ensure targeted window or cached app window is brought to foreground before seeing screen
    target_window_focused = False
    if active_window_title and not any(term in active_window_title.lower() for term in ("cmd", "powershell", "terminal")):
        target_window_focused = focus_window_by_title(active_window_title)

    if not target_window_focused:
        try:
            from voice_os.utils.context_cache import ContextCache
            cache = ContextCache.get_instance()
            last_item = cache.peek_last_opened()
            if last_item:
                target_hint = last_item.name
                if last_item.metadata and "url" in last_item.metadata:
                    target_hint = last_item.metadata["url"]
                focus_window_by_title(target_hint)
        except Exception:
            pass

    print(f"Seeing screen to locate '{clean_target}'...", end="", flush=True)

    # 1. Search for full target name on screen
    coords = locate_element_on_screen(clean_target, active_window_title=active_window_title)

    # 2. If not found and target had descriptor words (e.g. 'compose button' -> 'compose'), search for core target
    if not coords and core_target != clean_target:
        coords = locate_element_on_screen(core_target, active_window_title=active_window_title)

    if coords:
        cx, cy, found_text = coords
        print(f" [Found '{found_text}' at ({cx}, {cy})]")
        pyautogui.moveTo(cx, cy, duration=0.25)
        time.sleep(0.05)
        if double:
            pyautogui.doubleClick(cx, cy, button=button)
            return True, f"Located '{found_text}' at ({cx}, {cy}) and double-clicked."
        else:
            pyautogui.click(cx, cy, button=button)
            return True, f"Located '{found_text}' at ({cx}, {cy}) and clicked."

    print(" [Not found visually]")

    # Application-specific smart fallbacks (e.g. Gmail Compose)
    fg_title = ""
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        l = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if l > 0:
            b = ctypes.create_unicode_buffer(l + 1)
            ctypes.windll.user32.GetWindowTextW(hwnd, b, l + 1)
            fg_title = b.value
    except Exception:
        pass

    combined_titles = f"{active_window_title or ''} {fg_title}".lower()
    is_gmail = any(k in combined_titles for k in ("gmail", "mail.google.com"))
    if not is_gmail:
        try:
            from voice_os.utils.context_cache import ContextCache
            cache = ContextCache.get_instance()
            last_item = cache.peek_last_opened()
            if last_item and ("gmail" in last_item.name.lower() or (last_item.metadata and "gmail" in str(last_item.metadata).lower())):
                is_gmail = True
        except Exception:
            pass

    if is_gmail:
        target_check = (clean_target.lower(), core_target.lower())
        if any(t in ("compose", "composer", "new mail", "new email") for t in target_check):
            print("Using Gmail Compose shortcut ('c')...", end="", flush=True)
            pyautogui.press('c')
            print(" [Done]")
            return True, "Triggered Gmail Compose via keyboard shortcut ('c')."

    return False, f"Could not locate '{clean_target}' on screen."


def locate_search_result_or_link(
    index: int = 1,
    target: Optional[str] = None,
    image: Optional[Image.Image] = None,
    active_window_title: Optional[str] = None
) -> Optional[Tuple[int, int, str]]:
    """
    Locates search results or hyperlinks on the screen using OCR and UI Automation.
    
    Args:
        index: 1-based index (e.g. 1 for 'first link', 2 for 'second link').
        target: Optional specific link text or title.
        image: Optional PIL Image to inspect.
        active_window_title: Optional active window title.
        
    Returns:
        (center_x, center_y, title_text) if found, else None.
    """
    # 1. If explicit target text is given, search for that text directly
    if target:
        found = locate_element_on_screen(target, active_window_title=active_window_title)
        if found:
            return found

    # 2. Extract search result links via OCR
    if winocr is not None:
        if image is None:
            image = capture_screen()
        if image is not None:
            try:
                res = winocr.recognize_pil_sync(image)
                if res and res.get("lines"):
                    items = []
                    for line in res.get("lines", []):
                        t = line.get("text", "").strip()
                        words = line.get("words", [])
                        if not words or len(t) < 3:
                            continue
                        rect = words[0].get("bounding_rect", {})
                        y = rect.get("y", 0)
                        x = rect.get("x", 0)
                        # Filter out top navigation/search bar area
                        if y < 140 or x < 40:
                            continue
                        is_url = any(u in t.lower() for u in ("http", "www.", ".com", ".org", ".net", ".gov", ".edu", "://"))
                        w_last = words[-1].get("bounding_rect", {})
                        cx = int((x + w_last.get("x", 0) + w_last.get("width", 0)) / 2)
                        cy = int(y + rect.get("height", 0) / 2)
                        items.append({"y": y, "x": x, "cx": cx, "cy": cy, "text": t, "is_url": is_url})

                    items.sort(key=lambda it: it["y"])

                    # Cluster lines into distinct search results by vertical gap (> 50px)
                    results = []
                    current_cluster = []
                    last_y = None
                    for it in items:
                        if last_y is not None and (it["y"] - last_y) > 50:
                            if current_cluster:
                                results.append(current_cluster)
                                current_cluster = []
                        current_cluster.append(it)
                        last_y = it["y"]
                    if current_cluster:
                        results.append(current_cluster)

                    # Extract clickable title headline from each cluster
                    clickable_links = []
                    for cluster in results:
                        headline = None
                        for it in cluster:
                            if not it["is_url"]:
                                headline = it
                                break
                        if not headline and cluster:
                            headline = cluster[0]
                        if headline:
                            clickable_links.append(headline)

                    target_idx = max(0, index - 1)
                    if target_idx < len(clickable_links):
                        link = clickable_links[target_idx]
                        return (link["cx"], link["cy"], link["text"])
            except Exception as e:
                print(f"OCR search result error: {e}")

    # 3. Fallback: UI Automation Hyperlink inspection
    if auto is not None:
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            root = auto.ControlFromHandle(hwnd) if hwnd else auto.GetRootControl()
            if root:
                links = []
                for ctrl, depth in auto.WalkControl(root, maxDepth=12):
                    if ctrl.ControlType == auto.ControlType.HyperlinkControl or ctrl.ClassName == "Link":
                        rect = ctrl.BoundingRectangle
                        if rect and rect.top > 160 and rect.width() > 80 and rect.height() > 0:
                            name = (ctrl.Name or "").strip()
                            if name and not any(skip in name.lower() for skip in ("all", "images", "videos", "maps", "news", "settings", "tools", "privacy", "terms")):
                                cx = rect.left + rect.width() // 2
                                cy = rect.top + rect.height() // 2
                                links.append((rect.top, cx, cy, name))
                links.sort(key=lambda x: x[0])
                target_idx = max(0, index - 1)
                if target_idx < len(links):
                    _, cx, cy, name = links[target_idx]
                    return (cx, cy, name)
        except Exception:
            pass

    return None


def open_search_result_or_link(
    index: int = 1,
    target: Optional[str] = None,
    active_window_title: Optional[str] = None
) -> Tuple[bool, str]:
    """
    Locates and clicks a search result link on screen.
    """
    pyautogui.FAILSAFE = False

    if active_window_title:
        focus_window_by_title(active_window_title)

    ordinal_names = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth"}
    ord_name = ordinal_names.get(index, f"#{index}")

    print(f"Locating {ord_name} link on screen...", end="", flush=True)

    match = locate_search_result_or_link(index=index, target=target, active_window_title=active_window_title)
    if match:
        cx, cy, title = match
        print(f" [Found '{title}' at ({cx}, {cy})]")
        pyautogui.moveTo(cx, cy, duration=0.25)
        time.sleep(0.05)
        pyautogui.click(cx, cy)
        return True, f"Opened {ord_name} link: '{title}' at ({cx}, {cy})"

    print(" [Visual link detection fallback]")
    # In a web browser (e.g. Google Search), Tab / Enter fallback
    title_lower = (active_window_title or "").lower()
    if any(b in title_lower for b in ("chrome", "edge", "firefox", "brave", "opera", "google search")):
        pyautogui.press('tab')
        time.sleep(0.1)
        pyautogui.press('enter')
        return True, f"Navigated to {ord_name} link via browser focus."

    return False, f"Could not find {ord_name} link on the screen."

