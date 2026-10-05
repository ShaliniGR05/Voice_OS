import unittest
from unittest.mock import patch, MagicMock
from voice_os.utils.context_cache import ContextCache, ContextItem, extract_app_from_title
from voice_os.utils.executor import OSExecutor
from voice_os.llm.local_llm import LocalLLM


class TestContextCache(unittest.TestCase):
    """Unit tests for ContextCache and pronoun resolution."""

    def setUp(self) -> None:
        self.cache = ContextCache.reset_instance()
        self.cache.clear()

    def tearDown(self) -> None:
        self.cache.clear()

    def test_extract_app_from_title(self) -> None:
        """Verify extraction of known app names from window titles."""
        self.assertEqual(extract_app_from_title("Untitled - Notepad"), "notepad")
        self.assertEqual(extract_app_from_title("main.py - Visual Studio Code"), "vs code")
        self.assertEqual(extract_app_from_title("Google Chrome"), "chrome")
        self.assertEqual(extract_app_from_title("New Tab - Personal - Microsoft​ Edge"), "edge")
        self.assertEqual(extract_app_from_title("Calculator"), "calc")
        self.assertEqual(extract_app_from_title("D:\\Voice_OS_v2"), "explorer")
        self.assertIsNone(extract_app_from_title(None))
        self.assertIsNone(extract_app_from_title(""))

    def test_record_and_peek_app(self) -> None:
        """Verify recording an app puts it in open_stack."""
        self.cache.record_opened_app("chrome")
        item = self.cache.peek_last_opened()
        self.assertIsNotNone(item)
        self.assertEqual(item.name, "chrome")
        self.assertEqual(item.item_type, "app")

    def test_multiple_apps_lifo_close_order(self) -> None:
        """Verify that multiple apps in cache are closed in LIFO order."""
        self.cache.record_opened_app("chrome")
        self.cache.record_opened_app("notepad")

        # First close it -> should close notepad
        res1 = self.cache.resolve_close_target("it")
        self.assertEqual(res1["action"], "close_application")
        self.assertEqual(res1["target"], "notepad")

        # Simulate closing notepad
        self.cache.record_closed_app("notepad")

        # Second close it -> should close chrome
        res2 = self.cache.resolve_close_target("it")
        self.assertEqual(res2["action"], "close_application")
        self.assertEqual(res2["target"], "chrome")

    def test_resolve_close_file_with_app(self) -> None:
        """Verify closing a file opened with an application targets that app."""
        self.cache.record_opened_file("D:\\html\\sample.py", app="vs code")
        res = self.cache.resolve_close_target("it")
        self.assertEqual(res["action"], "close_application")
        self.assertEqual(res["target"], "vs code")

    def test_resolve_close_folder(self) -> None:
        """Verify closing a folder issues Alt+F4 to safely close Explorer window."""
        self.cache.record_opened_folder("D:\\html")
        res = self.cache.resolve_close_target("the folder")
        self.assertEqual(res["action"], "keyboard_press")
        self.assertEqual(res["keys"], ["alt", "f4"])

    def test_resolve_open_it_after_create_folder(self) -> None:
        """Verify 'open it' opens the created folder."""
        self.cache.record_created_folder("Gate Notes", location="Desktop")
        res = self.cache.resolve_open_target("open it")
        self.assertIsNotNone(res)
        self.assertEqual(res["intent"], "open_folder")
        self.assertEqual(res["folder_name"], "Gate Notes")
        self.assertEqual(res["location"], "Desktop")

    def test_active_window_fallback_when_cache_empty(self) -> None:
        """Verify fallback to active window title when cache is empty."""
        res = self.cache.resolve_close_target("it", active_window_title="Untitled - Notepad")
        self.assertEqual(res["action"], "close_application")
        self.assertEqual(res["target"], "notepad")

        res_exp = self.cache.resolve_close_target("it", active_window_title="D:\\Projects - File Explorer")
        self.assertEqual(res_exp["action"], "keyboard_press")
        self.assertEqual(res_exp["keys"], ["alt", "f4"])

    @patch("subprocess.run")
    def test_executor_close_it_integration(self, mock_run) -> None:
        """Verify that OSExecutor resolves 'close it' using the cache."""
        mock_run.return_value.returncode = 0
        executor = OSExecutor(cache=self.cache)

        # Open Notepad
        with patch("subprocess.Popen"):
            executor.execute({"intent": "open_application", "application": "notepad"})

        self.assertEqual(self.cache.peek_last_opened().name, "notepad")

        # Now say "close it"
        result = executor.execute({"intent": "close_application", "application": "it"})
        self.assertIn("Closed application: notepad", result)
        mock_run.assert_called_with(["taskkill", "/f", "/im", "notepad.exe"], capture_output=True, text=True)

    @patch("pyautogui.hotkey")
    def test_executor_close_folder_alt_f4_safe(self, mock_hotkey) -> None:
        """Verify that closing an explorer folder uses Alt+F4 and does not taskkill explorer.exe."""
        executor = OSExecutor(cache=self.cache)
        self.cache.record_opened_folder("D:\\html")

        result = executor.execute({"intent": "close_application", "application": "it"})
        self.assertIn("Closed window", result)
        mock_hotkey.assert_called_with("alt", "f4")

    def test_llm_close_it_pronoun_resolution(self) -> None:
        """Verify LocalLLM resolves 'close it', 'close that', 'close this' with cache."""
        llm = LocalLLM(mode="mock", cache=self.cache)
        self.cache.record_opened_app("chrome")

        for phrase in ("close it", "close that", "close this", "close", "close the app"):
            res = llm.process(phrase)
            self.assertEqual(res.get("intent"), "close_application", f"Failed for '{phrase}'")
            self.assertEqual(res.get("application"), "chrome", f"Failed for '{phrase}'")


    def test_cache_persistence_and_file_exists(self) -> None:
        """Verify that cache exists() returns True and persists data to disk."""
        import tempfile
        import os
        with tempfile.TemporaryDirectory() as tmpdir:
            test_cache_file = os.path.join(tmpdir, "test_cache.json")
            cache = ContextCache(cache_file=test_cache_file)
            self.assertTrue(cache.exists())
            self.assertEqual(cache.get_cache_path(), os.path.abspath(test_cache_file))

            # Record an app
            cache.record_opened_app("chrome", metadata={"url": "https://mail.google.com"})
            self.assertTrue(os.path.exists(test_cache_file))

            # Reload into a fresh instance
            reloaded_cache = ContextCache(cache_file=test_cache_file)
            last_item = reloaded_cache.peek_last_opened()
            self.assertIsNotNone(last_item)
            self.assertEqual(last_item.name, "chrome")
            self.assertEqual(last_item.metadata.get("url"), "https://mail.google.com")

    @patch("webbrowser.open")
    def test_search_web_and_open_website_cache_integration(self, mock_web_open) -> None:
        """Verify that opening website and searching web update the context cache."""
        executor = OSExecutor(cache=self.cache)

        # 1. Open website
        executor.execute({"intent": "open_website", "url": "gmail.com"})
        item1 = self.cache.peek_last_opened()
        self.assertIsNotNone(item1)
        self.assertEqual(item1.name, "chrome")
        self.assertEqual(item1.metadata.get("url"), "https://gmail.com")

        # 2. Search web
        executor.execute({"intent": "search_web", "query": "Bitcoin mail.gov.in"})
        item2 = self.cache.peek_last_opened()
        self.assertIsNotNone(item2)
        self.assertEqual(item2.name, "chrome")
        self.assertEqual(item2.metadata.get("query"), "Bitcoin mail.gov.in")


if __name__ == "__main__":
    unittest.main()
