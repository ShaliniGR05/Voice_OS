import os
import tempfile
import unittest
from unittest.mock import patch
from voice_os.utils.executor import OSExecutor


class TestOSExecutor(unittest.TestCase):
    """Unit tests for OSExecutor."""

    def setUp(self) -> None:
        self.executor = OSExecutor()
        self.temp_dir = tempfile.TemporaryDirectory()
        
    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_get_location_path_default(self) -> None:
        """Verify fallback to current directory when location is empty."""
        path = self.executor._get_location_path("")
        self.assertEqual(path, os.getcwd())

    def test_get_location_path_symbolic(self) -> None:
        """Verify resolution of symbolic locations like 'Desktop' or 'Documents'."""
        with patch.dict(os.environ, {"USERPROFILE": "C:\\Users\\FakeUser"}):
            desktop_path = self.executor._get_location_path("Desktop")
            self.assertEqual(desktop_path, "C:\\Users\\FakeUser\\Desktop")
            
            documents_path = self.executor._get_location_path("Documents")
            self.assertEqual(documents_path, "C:\\Users\\FakeUser\\Documents")

    def test_create_folder(self) -> None:
        """Verify that create_folder correctly creates a directory."""
        folder_name = "test_sub_folder"
        dest_location = self.temp_dir.name
        
        result = self.executor.execute({
            "intent": "create_folder",
            "folder_name": folder_name,
            "location": dest_location
        })
        
        expected_path = os.path.join(dest_location, folder_name)
        self.assertTrue(os.path.exists(expected_path))
        self.assertIn("Created folder", result)

    def test_open_folder_non_existent(self) -> None:
        """Verify that open_folder returns error message for non-existent directories."""
        result = self.executor.execute({
            "intent": "open_folder",
            "folder_name": "non_existent_folder_xyz_123",
            "location": self.temp_dir.name
        })
        self.assertIn("Folder does not exist", result)

    def test_delete_file_not_found(self) -> None:
        """Verify delete_file returns error message if file is not found."""
        result = self.executor.execute({
            "intent": "delete_file",
            "file_name": "non_existent_file_xyz_123.txt"
        })
        self.assertIn("File not found", result)

    def test_delete_file_success(self) -> None:
        """Verify delete_file deletes a file successfully if found in current directory path."""
        # Create a temp file in the temporary directory (used as a fallback search location)
        temp_file_path = os.path.join(self.temp_dir.name, "temp_delete_test.txt")
        with open(temp_file_path, "w") as f:
            f.write("test")
            
        # Patch _get_location_path to return our temp dir when checking documents
        with patch.object(self.executor, "_get_location_path", return_value=self.temp_dir.name):
            result = self.executor.execute({
                "intent": "delete_file",
                "file_name": "temp_delete_test.txt"
            })
            self.assertFalse(os.path.exists(temp_file_path))
            self.assertIn("Deleted file", result)

    def test_rename_file_success(self) -> None:
        """Verify rename_file renames a file successfully."""
        temp_file_path = os.path.join(self.temp_dir.name, "old_name.txt")
        with open(temp_file_path, "w") as f:
            f.write("test")

        with patch.object(self.executor, "_get_location_path", return_value=self.temp_dir.name):
            result = self.executor.execute({
                "intent": "rename_file",
                "file_name": "old_name.txt",
                "new_file_name": "new_name.txt"
            })
            self.assertFalse(os.path.exists(temp_file_path))
            self.assertTrue(os.path.exists(os.path.join(self.temp_dir.name, "new_name.txt")))
            self.assertIn("Renamed file", result)

    def test_unknown_intent(self) -> None:
        """Verify unknown/unsupported intent handling."""
        result = self.executor.execute({"intent": "invalid_intent_xyz"})
        self.assertIn("Unsupported intent", result)

    @patch("pyautogui.write")
    def test_keyboard_type(self, mock_write) -> None:
        """Verify that keyboard_type calls pyautogui.write."""
        result = self.executor.execute({
            "intent": "keyboard_type",
            "text": "hello"
        })
        mock_write.assert_called_once_with("hello", interval=0.05)
        self.assertIn("Typed text", result)

    @patch("pyautogui.press")
    @patch("pyautogui.hotkey")
    def test_keyboard_press_single(self, mock_hotkey, mock_press) -> None:
        """Verify that keyboard_press calls pyautogui.press for single keys."""
        result = self.executor.execute({
            "intent": "keyboard_press",
            "keys": "enter"
        })
        mock_press.assert_called_once_with("enter")
        mock_hotkey.assert_not_called()
        self.assertIn("Pressed key", result)

    @patch("pyautogui.press")
    @patch("pyautogui.hotkey")
    def test_keyboard_press_combination(self, mock_hotkey, mock_press) -> None:
        """Verify that keyboard_press calls pyautogui.hotkey for key combinations."""
        result = self.executor.execute({
            "intent": "keyboard_press",
            "keys": "ctrl+c"
        })
        mock_hotkey.assert_called_once_with("ctrl", "c")
        mock_press.assert_not_called()
        self.assertIn("Pressed key combination", result)

    @patch("pyautogui.click")
    def test_mouse_click_default(self, mock_click) -> None:
        """Verify that mouse_click calls pyautogui.click."""
        result = self.executor.execute({
            "intent": "mouse_click",
            "button": "right"
        })
        mock_click.assert_called_once_with(button="right")
        self.assertIn("Performed right click", result)

    @patch("pyautogui.click")
    def test_mouse_click_coordinates(self, mock_click) -> None:
        """Verify that mouse_click calls pyautogui.click with coordinates."""
        result = self.executor.execute({
            "intent": "mouse_click",
            "button": "left",
            "x": 100,
            "y": 200
        })
        mock_click.assert_called_once_with(x=100, y=200, button="left")
        self.assertIn("Performed left click at coordinates", result)

    @patch("pyautogui.move")
    @patch("pyautogui.moveTo")
    def test_mouse_move_relative(self, mock_moveTo, mock_move) -> None:
        """Verify relative mouse_move calls pyautogui.move."""
        result = self.executor.execute({
            "intent": "mouse_move",
            "direction": "up",
            "distance": 150
        })
        mock_move.assert_called_once_with(0, -150)
        mock_moveTo.assert_not_called()
        self.assertIn("Moved mouse up", result)

    @patch("pyautogui.move")
    @patch("pyautogui.moveTo")
    def test_mouse_move_absolute(self, mock_moveTo, mock_move) -> None:
        """Verify absolute mouse_move calls pyautogui.moveTo."""
        result = self.executor.execute({
            "intent": "mouse_move",
            "x": 500,
            "y": 600
        })
        mock_moveTo.assert_called_once_with(500, 600)
        mock_move.assert_not_called()
        self.assertIn("Moved mouse to coordinates", result)

    @patch("pyautogui.scroll")
    def test_mouse_scroll(self, mock_scroll) -> None:
        """Verify mouse_scroll calls pyautogui.scroll with scaled units."""
        result = self.executor.execute({
            "intent": "mouse_scroll",
            "direction": "down",
            "amount": 2
        })
        mock_scroll.assert_called_once_with(-200)
        self.assertIn("Scrolled mouse down", result)

    def test_get_location_path_c_drive(self) -> None:
        """Verify that C drive strings resolve to C:\\."""
        self.assertEqual(self.executor._get_location_path("C drive"), "C:\\")
        self.assertEqual(self.executor._get_location_path("C:"), "C:\\")
        self.assertEqual(self.executor._get_location_path("c"), "C:\\")

    @patch("os.startfile")
    def test_contextual_folder_navigation(self, mock_startfile) -> None:
        """Verify that folder changes push to history and update active directory."""
        # Create a subfolder inside self.temp_dir
        subfolder_name = "subfolder_abc"
        subfolder_path = os.path.join(self.temp_dir.name, subfolder_name)
        os.makedirs(subfolder_path)

        self.executor.current_dir = self.temp_dir.name

        # Navigate forward to the subfolder
        result = self.executor.execute({
            "intent": "open_folder",
            "folder_name": subfolder_name
        })

        mock_startfile.assert_called_once_with(subfolder_path)
        self.assertEqual(self.executor.current_dir, subfolder_path)
        self.assertEqual(self.executor.dir_history, [{"type": "folder", "value": self.temp_dir.name}])
        self.assertIn("Opened folder", result)

    @patch("os.startfile")
    def test_navigate_back_folder(self, mock_startfile) -> None:
        """Verify that navigate_back correctly restores the previous directory path."""
        self.executor.current_dir = "C:\\current_active"
        self.executor.dir_history = [{"type": "folder", "value": "C:\\previous_path"}]

        result = self.executor.execute({"intent": "navigate_back"})
        
        mock_startfile.assert_called_once_with("C:\\previous_path")
        self.assertEqual(self.executor.current_dir, "C:\\previous_path")
        self.assertEqual(self.executor.dir_history, [])
        self.assertIn("Navigated back to folder", result)

    @patch("subprocess.run")
    def test_navigate_back_app_kills_process(self, mock_run) -> None:
        """Verify that navigate_back closes the opened app using taskkill."""
        mock_run.return_value.returncode = 0
        self.executor.dir_history = [{"type": "app", "value": "chrome"}]

        result = self.executor.execute({"intent": "navigate_back"})

        mock_run.assert_called_once_with(["taskkill", "/f", "/im", "chrome.exe"], capture_output=True, text=True)
        self.assertEqual(self.executor.dir_history, [])
        self.assertIn("Closed application to go back", result)

    @patch("os.walk")
    @patch("os.path.exists")
    def test_find_start_menu_shortcut(self, mock_exists, mock_walk) -> None:
        """Verify that shortcut search correctly finds .lnk files matching app name."""
        mock_exists.return_value = True
        mock_walk.return_value = [
            ("C:\\ProgramData\\Microsoft\\Windows\\Start Menu\\Programs", [], ["Visual Studio Code.lnk", "Slack.lnk"])
        ]
        
        shortcut_path = self.executor._find_start_menu_shortcut("visual studio code")
        self.assertEqual(os.path.basename(shortcut_path), "Visual Studio Code.lnk")

    @patch("subprocess.Popen")
    def test_open_application_underscore_normalization(self, mock_popen) -> None:
        """Verify that open_application resolves names with underscores correctly (e.g. file_explorer)."""
        result = self.executor.execute({
            "intent": "open_application",
            "application": "file_explorer"
        })
        mock_popen.assert_called_once()
        self.assertIn("Opening application", result)

    @patch("subprocess.Popen")
    def test_open_application_compact_file_explorer_name(self, mock_popen) -> None:
        """Verify that the LLM's compact `fileexplorer` name opens Explorer."""
        result = self.executor.execute({
            "intent": "open_application",
            "application": "fileexplorer"
        })
        mock_popen.assert_called_once_with("start explorer.exe", shell=True)
        self.assertIn("Opening application", result)

    @patch("subprocess.Popen")
    def test_open_chrome_profile(self, mock_popen) -> None:
        """Verify that open_application launches Chrome with profile-directory argument."""
        with patch.object(self.executor, "_find_chrome_profile_directory", return_value="Profile 1"):
            result = self.executor.execute({
                "intent": "open_application",
                "application": "chrome",
                "profile": "Work"
            })
            args, kwargs = mock_popen.call_args
            self.assertTrue(any("--profile-directory=Profile 1" in item for item in args[0]))
            self.assertIn("Opening Chrome with profile directory", result)

    @patch("os.startfile")
    @patch("os.path.exists")
    def test_open_application_drive_redirection(self, mock_exists, mock_startfile) -> None:
        """Verify that open_application redirects drive names to open_folder."""
        mock_exists.return_value = True
        result = self.executor.execute({
            "intent": "open_application",
            "application": "C Drive"
        })
        mock_startfile.assert_called_once_with("C:\\")
        self.assertEqual(self.executor.current_dir, "C:\\")
        self.assertIn("Opened folder: C:\\", result)

    @patch("os.startfile")
    @patch("os.path.exists")
    def test_open_application_compact_drive_redirection(self, mock_exists, mock_startfile) -> None:
        """Verify that a compact speech-derived drive name such as `ddrive` opens D:."""
        mock_exists.return_value = True
        result = self.executor.execute({
            "intent": "open_application",
            "application": "ddrive"
        })
        mock_startfile.assert_called_once_with("D:\\")
        self.assertEqual(self.executor.current_dir, "D:\\")
        self.assertIn("Opened folder: D:\\", result)

    def test_list_files_contents(self) -> None:
        """Verify that list_files lists directory contents accurately."""
        temp_file = os.path.join(self.temp_dir.name, "test_file.txt")
        temp_subfolder = os.path.join(self.temp_dir.name, "test_folder")
        
        with open(temp_file, "w") as f:
            f.write("data")
        os.makedirs(temp_subfolder)

        self.executor.current_dir = self.temp_dir.name
        result = self.executor.execute({"intent": "list_files"})
        
        self.assertIn("test_file.txt", result)
        self.assertIn("test_folder/", result)

    @patch("subprocess.Popen")
    def test_open_chrome_phonetic_fallback(self, mock_popen) -> None:
        """Verify that open_application resolves Sarenkrum Proveil correctly to Chrome with profile SARAN."""
        with patch.object(self.executor, "_find_chrome_profile_directory", return_value="Profile 1"):
            result = self.executor.execute({
                "intent": "open_application",
                "application": "Sarenkrum Proveil"
            })
            args, kwargs = mock_popen.call_args
            self.assertTrue(any("--profile-directory=Profile 1" in item for item in args[0]))
            self.assertIn("Opening Chrome with profile directory", result)

    @patch("subprocess.Popen")
    def test_open_chrome_inferred_profile_fallback(self, mock_popen) -> None:
        """Verify that open_application infers profile name from sa-ran chrome profile."""
        with patch.object(self.executor, "_find_chrome_profile_directory", return_value="Profile 2"):
            result = self.executor.execute({
                "intent": "open_application",
                "application": "sa-ran chrome profile"
            })
            args, kwargs = mock_popen.call_args
            self.assertTrue(any("--profile-directory=Profile 2" in item for item in args[0]))
            self.assertIn("Opening Chrome with profile directory", result)

    @patch("pyautogui.doubleClick")
    def test_mouse_double_click(self, mock_double_click) -> None:
        """Verify that mouse_double_click execution calls pyautogui.doubleClick."""
        result = self.executor.execute({
            "intent": "mouse_double_click",
            "button": "right",
            "x": 120,
            "y": 240
        })
        mock_double_click.assert_called_once_with(x=120, y=240, button="right")
        self.assertIn("Performed double click at coordinates", result)

    @patch("pyautogui.hotkey")
    def test_keyboard_press_list(self, mock_hotkey) -> None:
        """Verify that keyboard_press resolves a list array of keys to hotkey execution."""
        result = self.executor.execute({
            "intent": "keyboard_press",
            "keys": ["ctrl", "alt", "del"]
        })
        mock_hotkey.assert_called_once_with("ctrl", "alt", "del")
        self.assertIn("Pressed key combination: ctrl+alt+del", result)


if __name__ == "__main__":
    unittest.main()
