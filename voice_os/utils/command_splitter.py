import re
from typing import List, Optional

KNOWN_APPS = {
    "chrome", "google chrome", "notepad", "calculator", "calc",
    "edge", "microsoft edge", "vs code", "vscode", "visual studio code",
    "explorer", "file explorer", "fileexplorer", "file_explorer",
    "cmd", "terminal", "powershell", "word", "excel", "powerpoint",
    "paint", "spotify"
}

KNOWN_WEBSITES = {
    "youtube", "google", "gmail", "github", "reddit", "facebook",
    "twitter", "instagram", "linkedin", "amazon", "wikipedia"
}

KNOWN_FOLDERS = {
    "desktop", "documents", "downloads", "music", "pictures", "videos",
    "c drive", "d drive", "e drive"
}

COMMAND_VERBS = [
    # Agentic / AI
    "activate agentic mode", "change to agentic mode", "agentic mode",
    "draft mail", "draft email", "draft letter", "draft message", "draft",
    "compose mail", "compose email", "compose letter", "compose",
    "rectify code", "rectify error", "rectify the code", "rectify the error", "rectify",
    "fix error", "fix code", "fix the error", "fix the code", "fix",
    "review code", "review the code", "review",
    # Browser / Navigation / Tabs
    "open website", "open folder", "open file", "open new tab", "close this tab", "close tab", "new tab",
    "navigate back", "go back",
    # Links & Search Results
    "open the first link", "open first link", "open the first result", "open first result", "open the first",
    "open the second link", "open second link", "open the second result", "open the second",
    "open the third link", "open third link", "open the third result", "open the third",
    "open the link", "open link",
    "click the first link", "click first link", "click the first result", "click first result", "click the first",
    "click the second link", "click second link", "click the second result", "click the second",
    "click the link", "click link",
    "the first link", "the first result", "the first",
    "the second link", "the second result", "the second",
    "the third link", "the third result", "the third",
    # Applications
    "open", "launch", "start",
    "close", "exit", "quit", "kill",
    # Files / Folders
    "create folder", "create file", "create", "make folder", "make",
    "delete folder", "delete file", "delete", "remove",
    "rename file", "rename folder", "rename",
    "copy this", "copy",
    "paste this", "paste",
    "cut this", "cut",
    "move mouse", "move",
    "list files", "list",
    # Web & Search
    "search the web for", "search web for", "search the web", "search web", "search for", "search",
    "browse",
    # Keyboard & Typing
    "type", "write",
    "press", "hit",
    "select all",
    "save file", "save it", "save",
    "undo", "redo",
    # Mouse
    "double click", "right click", "click",
    "scroll down", "scroll up", "scroll",
    # System Controls
    "shutdown", "restart", "reboot", "sleep", "lock screen", "lock"
]

# Sort verbs by length descending to match multi-word verbs first
COMMAND_VERBS.sort(key=len, reverse=True)


def is_known_target(term: str) -> bool:
    """Checks if a term is a known app, website, or folder."""
    t = term.lower().strip()
    if t in KNOWN_APPS or t in KNOWN_WEBSITES or t in KNOWN_FOLDERS:
        return True
    if (
        t.endswith(" folder")
        or t.endswith(" drive")
        or t.endswith(" app")
        or t.endswith(" application")
        or t.endswith(".py")
        or t.endswith(".txt")
        or t.endswith(".html")
        or t.endswith(".pdf")
    ):
        return True
    return False


def starts_with_command_verb(text: str) -> bool:
    """Checks whether the given text begins with any known command verb."""
    t = text.lower().strip()
    # Strip optional polite filler
    t = re.sub(r"^(?:please|can you|could you|now|kindly)\s+", "", t).strip()
    for verb in COMMAND_VERBS:
        if t == verb or t.startswith(verb + " "):
            return True
    return False


def split_distributed_verbs(text: str) -> List[str]:
    """
    Distributes an initial verb across multiple targets.
    Example:
        'open chrome and notepad and calculator' -> ['open chrome', 'open notepad', 'open calculator']
        'open chrome, notepad, and calc' -> ['open chrome', 'open notepad', 'open calc']
        'close chrome and notepad' -> ['close chrome', 'close notepad']
    """
    t = text.strip()
    match = re.match(r"^(open|launch|start|close|exit|quit)\s+(.+)$", t, re.IGNORECASE)
    if not match:
        return [t]

    verb = match.group(1).lower()
    rest = match.group(2).strip()

    # Split rest by comma and/or 'and'
    raw_targets = re.split(r"(?:,\s*(?:and\s+)?|\s+and\s+)", rest, flags=re.IGNORECASE)
    cleaned_targets = [tgt.strip(" ,;.") for tgt in raw_targets if tgt.strip(" ,;.")]

    if len(cleaned_targets) <= 1:
        return [t]

    # Verify that all targets are known entities (apps, websites, folders, files)
    # This prevents accidentally splitting "open tom and jerry" or "open rock and roll"
    all_known = all(is_known_target(tgt) for tgt in cleaned_targets)
    if all_known:
        return [f"{verb} {tgt}" for tgt in cleaned_targets]

    return [t]


def split_compound_commands(text: str) -> List[str]:
    """
    Splits compound spoken commands into individual sequential tasks.
    
    Supports:
    - Explicit connectors: 'and then', 'then', 'after that', 'and also', 'as well as'
    - Action-verb conjunctions: 'and open', 'and close', 'and create', 'and type', etc.
    - Verb-distributed targets: 'open chrome and notepad and calculator'
    - Comma-delimited action sequences: 'open chrome, open notepad, and open calc'
    - Non-compound safety: Preserves queries like 'search tom and jerry', 'press ctrl and c',
      and 'create folder rock and roll'.
    """
    clean = text.strip()
    if not clean:
        return []

    clean_lower = clean.lower()

    # Protection 1: Self-contained search query without explicit 'and then' transition or action conjunction
    if re.match(r"^(?:search|browse)\b", clean_lower):
        if not re.search(r"\b(?:and\s+then|then|after\s+that)\b", clean_lower):
            verb_pattern_check = "|".join(re.escape(v) for v in COMMAND_VERBS)
            has_action_conjunction = bool(re.search(rf"\b(?:and|,)\s+(?:please\s+|now\s+)?(?:{verb_pattern_check})\b", clean_lower))
            if not has_action_conjunction:
                return [clean]

    # Protection 2: Key combinations (e.g. 'press ctrl and c', 'hit control and alt')
    if re.match(r"^(?:press|hit)\b", clean_lower):
        if not re.search(r"\b(?:and\s+then|then|after\s+that)\b", clean_lower):
            return [clean]

    # Protection 3: Pure typing/writing text without sequential action verb
    if re.match(r"^(?:type|write)\b", clean_lower):
        if not re.search(r"\b(?:and\s+then|then|after\s+that|and\s+press|and\s+save)\b", clean_lower):
            return [clean]

    # Build regex pattern for command verbs
    verb_pattern = "|".join(re.escape(v) for v in COMMAND_VERBS)

    # Connector regex:
    # Matches commas (optionally followed by and/then) or explicit transitions ('and then', 'then', 'and')
    # strictly when followed by a command verb
    connector_regex = re.compile(
        r"(?:,\s*(?:and\s+then|and\s+after\s+that|after\s+that|and\s+also|as\s+well\s+as|and|then)?\s*|\s+(?:and\s+then|and\s+after\s+that|after\s+that|and\s+also|as\s+well\s+as|then|and)\s+)"
        r"(?=(?:please\s+|now\s+)?(?:" + verb_pattern + r")\b)",
        re.IGNORECASE
    )

    parts = connector_regex.split(clean)
    if len(parts) > 1:
        result = []
        for p in parts:
            p_clean = p.strip(" ,;.")
            if p_clean:
                # Strip leading ordinal markers like 'first', 'second', '1.', 'then', 'and'
                p_clean = re.sub(
                    r"^(?:first(?:ly)?|second(?:ly)?|third(?:ly)?|1st|2nd|3rd|\d+[\.\)]|at\s+first|then|and|also)\s+",
                    "",
                    p_clean,
                    flags=re.IGNORECASE
                ).strip()
                # Recursively check if sub-part has distributed verbs
                sub_parts = split_distributed_verbs(p_clean)
                result.extend(sub_parts)
        return result

    # Stage 2: Check comma-separated lists of commands
    # e.g. "open chrome, open notepad, open calculator"
    if "," in clean:
        comma_parts = [c.strip(" ,;.") for c in clean.split(",")]
        cmd_count = sum(1 for c in comma_parts if starts_with_command_verb(c))
        if cmd_count >= 2 and cmd_count == len(comma_parts):
            return comma_parts

    # Stage 3: Verb distribution (e.g. "open chrome and notepad and calculator")
    distributed = split_distributed_verbs(clean)
    if len(distributed) > 1:
        return distributed

    return [clean]
