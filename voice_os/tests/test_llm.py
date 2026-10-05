import unittest
from unittest.mock import patch
from voice_os.llm.local_llm import LocalLLM
from voice_os.utils.context_cache import ContextCache


class TestLocalLLM(unittest.TestCase):
    """Unit tests for the LocalLLM processing class."""

    def setUp(self) -> None:
        ContextCache.reset_instance()

    def tearDown(self) -> None:
        ContextCache.reset_instance()

    def test_mock_open_application(self) -> None:
        """Verify that mock mode parses open_application commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("Open Chrome")
        self.assertEqual(result.get("intent"), "open_application")
        self.assertEqual(result.get("application"), "chrome")

    def test_mock_create_folder(self) -> None:
        """Verify that mock mode parses folder creation commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("Create a folder called Gate Notes on my desktop")
        self.assertEqual(result.get("intent"), "create_folder")
        self.assertEqual(result.get("folder_name"), "Gate Notes")
        self.assertEqual(result.get("location"), "Desktop")

    def test_mock_delete_file(self) -> None:
        """Verify that mock mode parses delete_file commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("Delete report.pdf")
        self.assertEqual(result.get("intent"), "delete_file")
        self.assertEqual(result.get("file_name"), "report.pdf")

    def test_mock_unknown_input(self) -> None:
        """Verify that mock mode falls back to unknown intent on unhandled text."""
        llm = LocalLLM(mode="mock")
        result = llm.process("Calculate the speed of light")
        self.assertEqual(result.get("intent"), "unknown")

    def test_invalid_mode_raises_value_error(self) -> None:
        """Verify that initializing with an unsupported mode raises ValueError."""
        with self.assertRaises(ValueError):
            LocalLLM(mode="invalid_mode")

    def test_ollama_graceful_fallback_on_connection_error(self) -> None:
        """Verify that Ollama mode falls back to 'unknown' when endpoint is down."""
        # Force a non-existent port to trigger connection error
        with patch("voice_os.utils.config.OLLAMA_API_URL", "http://localhost:54321"):
            llm = LocalLLM(mode="ollama")
            # Use a prompt that bypasses rule-based matching
            result = llm.process("create a folder named test")
            self.assertEqual(result, {"intent": "unknown", "requires_context": []})

    @patch("requests.get")
    def test_is_online_ollama_success(self, mock_get) -> None:
        """Verify that is_online returns True when Ollama endpoint responds 200."""
        mock_get.return_value.status_code = 200
        llm = LocalLLM(mode="ollama")
        self.assertTrue(llm.is_online())

    @patch("requests.get")
    def test_is_online_ollama_failure(self, mock_get) -> None:
        """Verify that is_online returns False when Ollama endpoint connection fails."""
        import requests
        mock_get.side_effect = requests.RequestException("Connection error")
        llm = LocalLLM(mode="ollama")
        self.assertFalse(llm.is_online())

    def test_is_online_mock_mode(self) -> None:
        """Verify that is_online returns False when in mock mode."""
        llm = LocalLLM(mode="mock")
        self.assertFalse(llm.is_online())

    def test_mock_keyboard_type(self) -> None:
        """Verify that mock mode parses keyboard_type commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("type hello world")
        self.assertEqual(result.get("intent"), "keyboard_type")
        self.assertEqual(result.get("text"), "hello world")

    def test_mock_keyboard_press(self) -> None:
        """Verify that mock mode parses keyboard_press commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("press enter")
        self.assertEqual(result.get("intent"), "keyboard_press")
        self.assertEqual(result.get("keys"), "enter")

    def test_mock_mouse_click(self) -> None:
        """Verify that mock mode parses mouse_click commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("right click")
        self.assertEqual(result.get("intent"), "mouse_click")
        self.assertEqual(result.get("button"), "right")

    def test_mock_mouse_move(self) -> None:
        """Verify that mock mode parses mouse_move commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("move mouse up")
        self.assertEqual(result.get("intent"), "mouse_move")
        self.assertEqual(result.get("direction"), "up")
        self.assertEqual(result.get("distance"), 100)

    def test_mock_mouse_scroll(self) -> None:
        """Verify that mock mode parses mouse_scroll commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("scroll down")
        self.assertEqual(result.get("intent"), "mouse_scroll")
        self.assertEqual(result.get("direction"), "down")
        self.assertEqual(result.get("amount"), 3)

    def test_mock_navigate_back(self) -> None:
        """Verify that mock mode parses navigate_back commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("come back")
        self.assertEqual(result.get("intent"), "navigate_back")

    def test_mock_open_chrome_profile(self) -> None:
        """Verify that mock mode parses Chrome profiles."""
        llm = LocalLLM(mode="mock")
        result = llm.process("open chrome with profile work")
        self.assertEqual(result.get("intent"), "open_application")
        self.assertEqual(result.get("application"), "chrome")
        self.assertEqual(result.get("profile"), "work")

    def test_mock_list_files(self) -> None:
        """Verify that mock mode parses list_files commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("list files")
        self.assertEqual(result.get("intent"), "list_files")

    def test_mock_keyboard_shortcuts(self) -> None:
        """Verify that mock mode parses voice keyboard shortcut triggers."""
        llm = LocalLLM(mode="mock")
        
        res_select = llm.process("select all")
        self.assertEqual(res_select.get("intent"), "keyboard_press")
        self.assertEqual(res_select.get("keys"), "ctrl+a")
        
        res_copy = llm.process("copy")
        self.assertEqual(res_copy.get("intent"), "keyboard_press")
        self.assertEqual(res_copy.get("keys"), "ctrl+c")
        
        res_paste = llm.process("paste")
        self.assertEqual(res_paste.get("intent"), "keyboard_press")
        self.assertEqual(res_paste.get("keys"), "ctrl+v")
        
        res_cut = llm.process("cut")
        self.assertEqual(res_cut.get("intent"), "keyboard_press")
        self.assertEqual(res_cut.get("keys"), "ctrl+x")

    def test_mock_phonetic_chrome_profiles(self) -> None:
        """Verify that mock mode parses phonetic Chrome profiles correctly."""
        llm = LocalLLM(mode="mock")
        
        res1 = llm.process("open sarenkrum proveil")
        self.assertEqual(res1.get("intent"), "open_application")
        self.assertEqual(res1.get("application"), "chrome")
        self.assertEqual(res1.get("profile"), "SARAN")
        
        res2 = llm.process("open saren chrome")
        self.assertEqual(res2.get("intent"), "open_application")
        self.assertEqual(res2.get("application"), "chrome")
        self.assertEqual(res2.get("profile"), "saren")

        res3 = llm.process("open the sa-ran chrome profile")
        self.assertEqual(res3.get("intent"), "open_application")
        self.assertEqual(res3.get("application"), "chrome")
        self.assertEqual(res3.get("profile"), "sa-ran")

    def test_get_active_window_title_runs(self) -> None:
        """Verify that _get_active_window_title runs without raising errors."""
        llm = LocalLLM(mode="mock")
        title = llm._get_active_window_title()
        self.assertIsInstance(title, str)

    def test_mock_active_window_spelling_refinement(self) -> None:
        """Verify that mock mode parses spelling corrections utilizing screen title context."""
        llm = LocalLLM(mode="mock")
        
        res_saren = llm.process("open sarenkrum profile", active_window_title="Google Chrome - Saren Profile")
        self.assertEqual(res_saren.get("intent"), "open_application")
        self.assertEqual(res_saren.get("profile"), "saren")

        res_saran = llm.process("open sarenkrum profile", active_window_title="Outlook - Saran's Work")
        self.assertEqual(res_saran.get("intent"), "open_application")
        self.assertEqual(res_saran.get("profile"), "SARAN")

    def test_mock_general_click(self) -> None:
        """Verify that mock mode parses general click commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("click the button")
        self.assertEqual(result.get("intent"), "mouse_click")
        self.assertEqual(result.get("button"), "left")

    def test_mock_open_link(self) -> None:
        """Verify that mock mode parses link opening and ordinal references."""
        llm = LocalLLM(mode="mock")
        res1 = llm.process("open the first link")
        self.assertEqual(res1.get("intent"), "open_link")
        self.assertEqual(res1.get("index"), 1)

        res2 = llm.process("open the first")
        self.assertEqual(res2.get("intent"), "open_link")
        self.assertEqual(res2.get("index"), 1)

        res3 = llm.process("the first")
        self.assertEqual(res3.get("intent"), "open_link")
        self.assertEqual(res3.get("index"), 1)

        res4 = llm.process("open the second result")
        self.assertEqual(res4.get("intent"), "open_link")
        self.assertEqual(res4.get("index"), 2)

        res5 = llm.process("open the link")
        self.assertEqual(res5.get("intent"), "open_link")
        self.assertEqual(res5.get("index"), 1)

    def test_mock_double_click(self) -> None:
        """Verify that mock mode parses double click commands."""
        llm = LocalLLM(mode="mock")
        result = llm.process("double click")
        self.assertEqual(result.get("intent"), "mouse_double_click")
        self.assertEqual(result.get("button"), "left")
    def test_mock_pronoun_resolution_open_it_after_create_folder(self) -> None:
        """Verify that 'open it' resolves to opening the last created folder."""
        llm = LocalLLM(mode="mock")
        history = [
            {
                "command": "create a folder called Gate Notes on my desktop",
                "intent": {"intent": "create_folder", "folder_name": "Gate Notes", "location": "Desktop"}
            }
        ]
        result = llm.process("open it", history=history)
        self.assertEqual(result.get("intent"), "open_folder")
        self.assertEqual(result.get("folder_name"), "Gate Notes")
        self.assertEqual(result.get("location"), "Desktop")

    def test_mock_pronoun_resolution_open_it_after_open_application(self) -> None:
        """Verify that 'open it' resolves to re-opening the last opened application."""
        llm = LocalLLM(mode="mock")
        history = [
            {
                "command": "open Chrome",
                "intent": {"intent": "open_application", "application": "chrome", "profile": None}
            }
        ]
        result = llm.process("open that", history=history)
        self.assertEqual(result.get("intent"), "open_application")
        self.assertEqual(result.get("application"), "chrome")

    def test_mock_pronoun_resolution_no_history_fallback(self) -> None:
        """Verify that 'open it' with no history falls back to unknown."""
        llm = LocalLLM(mode="mock")
        result = llm.process("open it", history=[])
        self.assertEqual(result.get("intent"), "unknown")

    def test_mock_pronoun_resolution_close_it_after_open_application(self) -> None:
        """Verify that 'close it' resolves to closing the last opened application."""
        llm = LocalLLM(mode="mock")
        history = [
            {
                "command": "open Chrome",
                "intent": {"intent": "open_application", "application": "chrome", "profile": None}
            }
        ]
        result = llm.process("close it", history=history)
        self.assertEqual(result.get("intent"), "close_application")
        self.assertEqual(result.get("application"), "chrome")

    def test_mock_pronoun_resolution_close_it_after_open_folder(self) -> None:
        """Verify that 'close it' resolves to closing the active folder via Alt+F4."""
        llm = LocalLLM(mode="mock")
        history = [
            {
                "command": "open HTML folder",
                "intent": {"intent": "open_folder", "folder_name": "HTML"}
            }
        ]
        result = llm.process("close it", history=history)
        self.assertEqual(result.get("intent"), "keyboard_press")
        self.assertEqual(result.get("keys"), ["alt", "f4"])

    @patch("requests.post")
    def test_ollama_prompt_includes_context(self, mock_post) -> None:
        """Verify that Ollama prompt includes current_dir and history context."""
        import json as _json

        mock_response = unittest.mock.MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "response": _json.dumps({
                "intent": "create_folder",
                "arguments": {"folder_name": "Gate Notes"}
            })
        }
        mock_post.return_value = mock_response

        llm = LocalLLM(mode="ollama")
        history = [
            {"command": "create folder Gate Notes", "intent": {"intent": "create_folder", "folder_name": "Gate Notes"}}
        ]
        # Use a prompt that bypasses rule-based matching
        llm.process(
            "make a new folder here",
            active_window_title="Explorer",
            current_dir="C:\\Users\\SARAN\\Desktop",
            history=history
        )

        # Verify the POST was called
        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args
        payload = call_kwargs[1]["json"] if "json" in call_kwargs[1] else call_kwargs[0][1]
        prompt = payload.get("prompt", "")

        # Verify context strings are present in the prompt
        self.assertIn("C:\\Users\\SARAN\\Desktop", prompt)
        self.assertIn("Explorer", prompt)
        self.assertIn("create folder Gate Notes", prompt)

    def test_process_accepts_current_dir_and_history(self) -> None:
        """Verify that process() runs without error when current_dir and history are given."""
        llm = LocalLLM(mode="mock")
        result = llm.process(
            "Open Chrome",
            current_dir="C:\\Users\\SARAN\\Desktop",
            history=[{"command": "list files", "intent": {"intent": "list_files"}}]
        )
        self.assertEqual(result.get("intent"), "open_application")
        self.assertEqual(result.get("application"), "chrome")

    def test_mock_open_new_tab_in_chrome(self) -> None:
        """Verify that 'open new tab' maps to keyboard_press ctrl+t when Chrome is active."""
        llm = LocalLLM(mode="mock")
        result = llm.process("open new tab", active_window_title="New Tab - Google Chrome")
        self.assertEqual(result.get("intent"), "keyboard_press")
        self.assertEqual(result.get("keys"), ["ctrl", "t"])

    def test_mock_open_new_tab_outside_chrome(self) -> None:
        """Verify that 'open new tab' maps to unknown when browser is not active."""
        llm = LocalLLM(mode="mock")
        result = llm.process("open new tab", active_window_title="C:\\Windows\\System32\\cmd.exe")
        self.assertEqual(result.get("intent"), "unknown")

    def test_mock_open_website_youtube(self) -> None:
        """Verify that 'open YouTube' maps to open_website with youtube.com."""
        llm = LocalLLM(mode="mock")
        result = llm.process("open YouTube")
        self.assertEqual(result.get("intent"), "open_website")
        self.assertEqual(result.get("url"), "youtube.com")

    def test_mock_search_query(self) -> None:
        """Verify that 'search Hon' maps to search_web with query 'Hon'."""
        llm = LocalLLM(mode="mock")
        result = llm.process("search Hon")
        self.assertEqual(result.get("intent"), "search_web")
        self.assertEqual(result.get("query"), "Hon")

    def test_mock_search_query_actor(self) -> None:
        """Verify that 'search actor' maps to search_web with query 'actor'."""
        llm = LocalLLM(mode="mock")
        result = llm.process("search actor")
        self.assertEqual(result.get("intent"), "search_web")
        self.assertEqual(result.get("query"), "actor")

    def test_mock_agentic_mode(self) -> None:
        """Verify that 'change to agentic mode' maps to agentic_mode intent."""
        llm = LocalLLM(mode="mock")
        result = llm.process("change to agentic mode")
        self.assertEqual(result.get("intent"), "agentic_mode")

    def test_mock_agentic_mode_activate(self) -> None:
        """Verify that 'activate agentic mode' maps to agentic_mode intent."""
        llm = LocalLLM(mode="mock")
        result = llm.process("activate agentic mode")
        self.assertEqual(result.get("intent"), "agentic_mode")

    def test_rectify_code_mock(self) -> None:
        """Verify that rectify_code in mock mode prepends a comment."""
        llm = LocalLLM(mode="mock")
        original = "print('hello')"
        result = llm.rectify_code(original, "fix the print")
        self.assertIn("# Rectified: fix the print", result)
        self.assertIn(original, result)

    def test_clean_code_output_strips_markdown(self) -> None:
        """Verify that _clean_code_output strips markdown code fences."""
        llm = LocalLLM(mode="mock")
        raw = "```python\nprint('hello')\n```"
        result = llm._clean_code_output(raw)
        self.assertEqual(result.strip(), "print('hello')")

    def test_clean_code_output_passthrough(self) -> None:
        """Verify that _clean_code_output passes through plain code unchanged."""
        llm = LocalLLM(mode="mock")
        raw = "print('hello')"
        result = llm._clean_code_output(raw)
        self.assertEqual(result, "print('hello')")

    def test_rectify_code_intent_detection(self) -> None:
        """Verify that phrases like 'correct the error in the code' map to rectify_code intent."""
        llm = LocalLLM(mode="mock")
        for phrase in [
            "correct the error in the code",
            "fix the code",
            "review and correct the code",
            "rectify the code"
        ]:
            result = llm.process(phrase)
            self.assertEqual(result.get("intent"), "rectify_code", f"Failed for '{phrase}'")
            self.assertEqual(result.get("instruction"), phrase)


if __name__ == "__main__":
    unittest.main()


