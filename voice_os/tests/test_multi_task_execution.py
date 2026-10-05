import unittest
from unittest.mock import patch, MagicMock

from voice_os.utils.context_cache import ContextCache
from voice_os.llm.local_llm import LocalLLM
from voice_os.utils.executor import OSExecutor
from voice_os.main import execute_command_step
from voice_os.utils.command_splitter import split_compound_commands


class TestMultiTaskExecution(unittest.TestCase):
    """Integration tests for sequential multi-task command execution."""

    def setUp(self) -> None:
        self.cache = ContextCache.reset_instance()
        self.llm = LocalLLM(mode="mock", cache=self.cache)
        self.executor = OSExecutor(cache=self.cache)
        self.history = []

    def tearDown(self) -> None:
        self.cache.clear()

    @patch.object(OSExecutor, "execute")
    def test_two_tasks_sequential_execution(self, mock_exec) -> None:
        """Verify that 'open chrome and open notepad' executes both tasks sequentially."""
        mock_exec.side_effect = ["Opened application: chrome", "Opened application: notepad"]

        input_text = "open chrome and open notepad"
        tasks = split_compound_commands(input_text)
        self.assertEqual(tasks, ["open chrome", "open notepad"])

        agentic_mode = False
        for task in tasks:
            agentic_mode, should_exit = execute_command_step(
                task, self.llm, self.executor, self.history, agentic_mode
            )
            self.assertFalse(should_exit)

        self.assertEqual(mock_exec.call_count, 2)
        self.assertEqual(len(self.history), 2)
        self.assertEqual(self.history[0]["command"], "open chrome")
        self.assertEqual(self.history[1]["command"], "open notepad")

    @patch.object(OSExecutor, "execute")
    def test_three_tasks_sequential_execution(self, mock_exec) -> None:
        """Verify that 'open chrome, open notepad, and open calculator' executes 3 tasks."""
        mock_exec.side_effect = [
            "Opened application: chrome",
            "Opened application: notepad",
            "Opened application: calc"
        ]

        input_text = "open chrome, open notepad, and open calculator"
        tasks = split_compound_commands(input_text)
        self.assertEqual(tasks, ["open chrome", "open notepad", "open calculator"])

        agentic_mode = False
        for task in tasks:
            agentic_mode, should_exit = execute_command_step(
                task, self.llm, self.executor, self.history, agentic_mode
            )
            self.assertFalse(should_exit)

        self.assertEqual(mock_exec.call_count, 3)
        self.assertEqual(len(self.history), 3)

    @patch("voice_os.main.perform_code_rectification")
    def test_activate_agentic_mode_and_draft_pipeline(self, mock_rectify) -> None:
        """Verify that 'activate agentic mode and draft mail to my HOD' executes sequentially."""
        mock_rectify.return_value = True

        input_text = "activate agentic mode and draft mail to my HOD"
        tasks = split_compound_commands(input_text)
        self.assertEqual(tasks, ["activate agentic mode", "draft mail to my HOD"])

        agentic_mode = False
        # Task 1: activate agentic mode
        agentic_mode, should_exit = execute_command_step(
            tasks[0], self.llm, self.executor, self.history, agentic_mode
        )
        self.assertTrue(agentic_mode)
        self.assertFalse(should_exit)

        # Task 2: draft mail (executed while agentic_mode is True)
        agentic_mode, should_exit = execute_command_step(
            tasks[1], self.llm, self.executor, self.history, agentic_mode
        )
        self.assertFalse(agentic_mode)  # Returned to normal mode
        self.assertFalse(should_exit)
        mock_rectify.assert_called_once_with(self.llm, "draft mail to my HOD")


if __name__ == "__main__":
    unittest.main()
