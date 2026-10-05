import unittest
from voice_os.utils.command_splitter import split_compound_commands, split_distributed_verbs


class TestCommandSplitter(unittest.TestCase):
    """Unit tests for compound command splitting and multi-task handling."""

    def test_two_commands_with_and(self) -> None:
        self.assertEqual(
            split_compound_commands("open chrome and open notepad"),
            ["open chrome", "open notepad"]
        )

    def test_navigation_and_file_open(self) -> None:
        self.assertEqual(
            split_compound_commands("open HTML folder and open sample.py in vs code"),
            ["open HTML folder", "open sample.py in vs code"]
        )

    def test_folder_creation_and_pronoun_open(self) -> None:
        self.assertEqual(
            split_compound_commands("create folder project and then open it"),
            ["create folder project", "open it"]
        )

    def test_three_commands_with_commas_and_and(self) -> None:
        self.assertEqual(
            split_compound_commands("open chrome, open notepad, and open calculator"),
            ["open chrome", "open notepad", "open calculator"]
        )

    def test_multiple_sequential_transitions(self) -> None:
        self.assertEqual(
            split_compound_commands("open chrome and then search youtube and then close it"),
            ["open chrome", "search youtube", "close it"]
        )

    def test_close_and_open(self) -> None:
        self.assertEqual(
            split_compound_commands("close this window and open documents"),
            ["close this window", "open documents"]
        )

    def test_distributed_open_three_apps(self) -> None:
        self.assertEqual(
            split_compound_commands("open chrome and notepad and calculator"),
            ["open chrome", "open notepad", "open calculator"]
        )

    def test_distributed_open_with_comma(self) -> None:
        self.assertEqual(
            split_compound_commands("open chrome, notepad and calc"),
            ["open chrome", "open notepad", "open calc"]
        )

    def test_distributed_close(self) -> None:
        self.assertEqual(
            split_compound_commands("close chrome and notepad"),
            ["close chrome", "close notepad"]
        )

    def test_copy_and_paste(self) -> None:
        self.assertEqual(
            split_compound_commands("copy this and paste"),
            ["copy this", "paste"]
        )

    def test_scroll_and_click(self) -> None:
        self.assertEqual(
            split_compound_commands("scroll down and click"),
            ["scroll down", "click"]
        )

    def test_agentic_mode_and_drafting(self) -> None:
        self.assertEqual(
            split_compound_commands("activate agentic mode and draft mail to my HOD"),
            ["activate agentic mode", "draft mail to my HOD"]
        )

    def test_type_and_save(self) -> None:
        self.assertEqual(
            split_compound_commands("open notepad, type hello world, and save it"),
            ["open notepad", "type hello world", "save it"]
        )

    def test_ordinal_markers(self) -> None:
        self.assertEqual(
            split_compound_commands("first open chrome and then open notepad"),
            ["open chrome", "open notepad"]
        )

    def test_new_tab(self) -> None:
        self.assertEqual(
            split_compound_commands("open chrome and open new tab"),
            ["open chrome", "open new tab"]
        )

    def test_delete_file(self) -> None:
        self.assertEqual(
            split_compound_commands("open downloads and delete file old.txt"),
            ["open downloads", "delete file old.txt"]
        )

    def test_rectify_error(self) -> None:
        self.assertEqual(
            split_compound_commands("open sample.py in vs code and rectify the error"),
            ["open sample.py in vs code", "rectify the error"]
        )

    # Protection tests: ensuring non-compound inputs are NOT split
    def test_search_query_preserves_and(self) -> None:
        self.assertEqual(
            split_compound_commands("search tom and jerry"),
            ["search tom and jerry"]
        )

    def test_type_text_preserves_and(self) -> None:
        self.assertEqual(
            split_compound_commands("type apples and oranges"),
            ["type apples and oranges"]
        )

    def test_key_press_preserves_and(self) -> None:
        self.assertEqual(
            split_compound_commands("press control and c"),
            ["press control and c"]
        )

    def test_folder_name_preserves_and(self) -> None:
        self.assertEqual(
            split_compound_commands("create folder rock and roll"),
            ["create folder rock and roll"]
        )

    def test_unknown_targets_not_distributed(self) -> None:
        self.assertEqual(
            split_compound_commands("open tom and jerry"),
            ["open tom and jerry"]
        )

    def test_search_and_open_link(self) -> None:
        self.assertEqual(
            split_compound_commands("search Gmail and open the first link"),
            ["search Gmail", "open the first link"]
        )

    def test_search_and_click_result(self) -> None:
        self.assertEqual(
            split_compound_commands("search python tutorial and click the first result"),
            ["search python tutorial", "click the first result"]
        )

    def test_empty_string(self) -> None:
        self.assertEqual(split_compound_commands(""), [])
        self.assertEqual(split_compound_commands("   "), [])


if __name__ == "__main__":
    unittest.main()
