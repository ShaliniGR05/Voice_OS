import unittest
from unittest.mock import patch, MagicMock
from PIL import Image, ImageDraw

from voice_os.utils.screen_vision import (
    _is_match,
    locate_text_via_ocr,
    locate_and_click_element
)
from voice_os.llm.local_llm import LocalLLM
from voice_os.utils.executor import OSExecutor


class TestScreenVisionAndNavigation(unittest.TestCase):
    """Unit tests for screen-aware clicking, text matching, and back navigation."""

    def setUp(self) -> None:
        self.llm = LocalLLM(mode="mock")
        self.executor = OSExecutor()

    def test_text_matching_fuzzy_and_stems(self) -> None:
        """Verify that user speech variations match UI labels."""
        self.assertTrue(_is_match("Compose", "composer"))
        self.assertTrue(_is_match("Compose", "compose"))
        self.assertTrue(_is_match("composer", "compose"))
        self.assertTrue(_is_match("Search", "search"))
        self.assertTrue(_is_match("Log In", "login"))
        self.assertTrue(_is_match("Sign In", "signin"))
        self.assertTrue(_is_match("Submit", "submit"))
        self.assertFalse(_is_match("Cancel", "submit"))
        self.assertFalse(_is_match("", "compose"))

    def test_ocr_locates_drawn_text_on_image(self) -> None:
        """Verify that Windows OCR detects text and calculates accurate center coordinates."""
        img = Image.new("RGB", (600, 200), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.text((150, 80), "Compose", fill=(0, 0, 0), font_size=32)

        match = locate_text_via_ocr("composer", image=img)
        self.assertIsNotNone(match)
        cx, cy, label = match
        self.assertEqual(label, "Compose")
        # Center x should be roughly around 150 + width/2 (~200), y around 80 + height/2 (~100)
        self.assertTrue(150 <= cx <= 300)
        self.assertTrue(80 <= cy <= 150)

    def test_llm_parses_click_target(self) -> None:
        """Verify that click commands extract the target element name."""
        # Click with repeated word from speech stutter
        res1 = self.llm.process("click click on composer")
        self.assertEqual(res1.get("intent"), "mouse_click")
        self.assertEqual(res1.get("target"), "composer")

        # Click on compose
        res2 = self.llm.process("click on compose")
        self.assertEqual(res2.get("intent"), "mouse_click")
        self.assertEqual(res2.get("target"), "compose")

        # Click search
        res3 = self.llm.process("click search")
        self.assertEqual(res3.get("intent"), "mouse_click")
        self.assertEqual(res3.get("target"), "search")

        # Bare click without target
        res4 = self.llm.process("click")
        self.assertEqual(res4.get("intent"), "mouse_click")
        self.assertIsNone(res4.get("target"))

    def test_llm_go_back_in_active_window(self) -> None:
        """Verify that 'go back' in an active window maps to Alt+Left shortcut."""
        res = self.llm.process("go back", active_window_title="Inbox - user@gmail.com - Google Chrome")
        self.assertEqual(res.get("intent"), "keyboard_press")
        self.assertEqual(res.get("keys"), ["alt", "left"])

    @patch("pyautogui.hotkey")
    def test_executor_navigate_back_in_active_window_does_not_kill_app(self, mock_hotkey) -> None:
        """Verify that executor sends Alt+Left instead of taskkill when active window is present."""
        self.executor.dir_history = [{"type": "app", "value": "chrome"}]
        result = self.executor.execute(
            {"intent": "navigate_back"},
            active_window_title="Inbox - user@gmail.com - Google Chrome"
        )
        mock_hotkey.assert_called_once_with("alt", "left")
        self.assertIn("Navigated back in", result)
        # dir_history should NOT be popped or taskkilled
        self.assertEqual(len(self.executor.dir_history), 1)

    @patch("voice_os.utils.screen_vision.locate_element_on_screen")
    @patch("pyautogui.click")
    @patch("pyautogui.moveTo")
    def test_executor_mouse_click_with_target(self, mock_move, mock_click, mock_locate) -> None:
        """Verify that executor uses screen vision to find target and click at coordinates."""
        mock_locate.return_value = (220, 115, "Compose")
        
        result = self.executor.execute(
            {"intent": "mouse_click", "button": "left", "target": "composer"},
            active_window_title="Gmail - Google Chrome"
        )
        mock_locate.assert_called_once_with("composer", active_window_title="Gmail - Google Chrome")
        mock_click.assert_called_once_with(220, 115, button="left")
        self.assertIn("Located 'Compose' at (220, 115) and clicked", result)

    def test_locate_search_results_on_image(self) -> None:
        """Verify that locate_search_result_or_link clusters search results and extracts clickable headlines."""
        from voice_os.utils.screen_vision import locate_search_result_or_link
        img = Image.new("RGB", (1280, 720), (255, 255, 255))
        draw = ImageDraw.Draw(img)

        # Result 1: Gmail
        draw.text((100, 180), "Gmail - Google: Free, Private & Secure Email", fill=(0, 0, 0), font_size=20)
        draw.text((100, 210), "https://mail.google.com", fill=(0, 0, 0), font_size=16)

        # Result 2: Google Workspace
        draw.text((100, 310), "Google Workspace - Business Email", fill=(0, 0, 0), font_size=20)
        draw.text((100, 340), "https://workspace.google.com", fill=(0, 0, 0), font_size=16)

        res1 = locate_search_result_or_link(index=1, image=img)
        self.assertIsNotNone(res1)
        cx1, cy1, text1 = res1
        self.assertIn("Gmail", text1)
        self.assertTrue(160 <= cy1 <= 210)

        res2 = locate_search_result_or_link(index=2, image=img)
        self.assertIsNotNone(res2)
        cx2, cy2, text2 = res2
        self.assertIn("Workspace", text2)
        self.assertTrue(290 <= cy2 <= 340)

    @patch("voice_os.utils.screen_vision.locate_search_result_or_link")
    @patch("pyautogui.click")
    @patch("pyautogui.moveTo")
    def test_executor_open_link(self, mock_move, mock_click, mock_locate) -> None:
        """Verify that executor executes open_link by clicking the detected coordinates."""
        mock_locate.return_value = (350, 195, "Gmail - Google")

        result = self.executor.execute(
            {"intent": "open_link", "index": 1, "target": None},
            active_window_title="Gmail Search - Google Chrome"
        )
        mock_locate.assert_called_once_with(index=1, target=None, active_window_title="Gmail Search - Google Chrome")
        mock_move.assert_called_once_with(350, 195, duration=0.25)
        mock_click.assert_called_once_with(350, 195)
        self.assertIn("Opened first link: 'Gmail - Google' at (350, 195)", result)


if __name__ == "__main__":
    unittest.main()

