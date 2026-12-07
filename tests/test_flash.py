"""Unit tests for flash.py using mocked Pyboard interfaces."""

import io
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import flash


class TestRemoteHelpers(unittest.TestCase):
    """Tests for low-level remote evaluation and filesystem helpers."""

    def test_remote_eval_decodes_and_evaluates_literal(self):
        pyb = MagicMock()
        pyb.eval.return_value = b"['main.py', 'userapp']"

        result = flash.remoteEval(pyb, "os.listdir('/flash')")

        pyb.eval.assert_called_once_with("os.listdir('/flash')")
        self.assertEqual(result, ["main.py", "userapp"])

    def test_remote_path_is_file_true_for_regular_file_mode(self):
        pyb = MagicMock()
        pyb.eval.return_value = b"32768"

        self.assertTrue(flash.remotePathIsFile(pyb, "/flash/userapp/app.py"))

    def test_remote_path_is_file_false_for_directory_mode(self):
        pyb = MagicMock()
        pyb.eval.return_value = b"16384"

        self.assertFalse(flash.remotePathIsFile(pyb, "/flash/userapp"))

    def test_create_dirpath_creates_only_missing_directories(self):
        pyb = MagicMock()
        # 'userapp' exists in '/flash', 'pkg' does not exist in '/flash/userapp'
        pyb.eval.side_effect = [b"True", b"False"]

        flash.createDirpath(pyb, "/flash/userapp/pkg", verbose=False)

        pyb.exec.assert_called_once_with("os.mkdir('/flash/userapp/pkg')")


class TestFileFlashing(unittest.TestCase):
    """Tests for text, binary, and directory flashing routines."""

    def test_flash_text_file_writes_escaped_lines_and_closes(self):
        pyb = MagicMock()
        pyb.eval.return_value = b"True"

        with tempfile.TemporaryDirectory() as tmpdir:
            local_file = os.path.join(tmpdir, "sample.py")
            with open(local_file, "w", encoding="utf-8") as handle:
                handle.write("print('hi')\n")
                handle.write("x = 1\n")

            with patch("flash.time.sleep"):
                flash.flashTextFile(
                    pyb,
                    local_file,
                    "/flash/userapp/sample.py",
                    flushAfterLines=2,
                    verbose=False,
                )

        raw_calls = [call.args[0] for call in pyb.exec_raw_no_follow.call_args_list]
        self.assertEqual(raw_calls[0], "f = open('/flash/userapp/sample.py', 'w')")
        self.assertIn("f.write('print(\\'hi\\')\\n')", raw_calls)
        self.assertIn("f.write('x = 1\\n')", raw_calls)
        self.assertIn("f.flush()", raw_calls)
        self.assertEqual(raw_calls[-1], "f.close()")

    def test_flash_binary_file_chunks_payload_and_closes(self):
        pyb = MagicMock()
        pyb.eval.return_value = b"True"
        payload = b"\x00\x01\x02\x03" * 20  # 80 bytes > BINARY_BUFFER_SIZE (64)

        with tempfile.TemporaryDirectory() as tmpdir:
            local_file = os.path.join(tmpdir, "data.bin")
            with open(local_file, "wb") as handle:
                handle.write(payload)

            flash.flashBinaryFile(pyb, local_file, "/flash/userapp/data.bin", verbose=False)

        raw_calls = [call.args[0] for call in pyb.exec_raw_no_follow.call_args_list]
        self.assertEqual(raw_calls[0], "f = open('/flash/userapp/data.bin', 'wb')")
        write_calls = [cmd for cmd in raw_calls if cmd.startswith("f.write(")]
        self.assertEqual(len(write_calls), 2)
        self.assertEqual(raw_calls[-1], "f.close()")

    def test_flash_dir_filters_pyc_and_pycache_and_respects_force_binary(self):
        pyb = MagicMock()

        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, "main.py"), "w", encoding="utf-8") as handle:
                handle.write("pass\n")
            with open(os.path.join(tmpdir, "image.bin"), "wb") as handle:
                handle.write(b"\xff\x00")
            with open(os.path.join(tmpdir, "ignored.pyc"), "wb") as handle:
                handle.write(b"\x00")
            os.makedirs(os.path.join(tmpdir, "__pycache__"))
            with open(os.path.join(tmpdir, "__pycache__", "cached.py"), "w", encoding="utf-8") as handle:
                handle.write("pass\n")

            with patch("flash.flashTextFile") as mock_text, patch("flash.flashBinaryFile") as mock_bin:
                flash.flashDir(pyb, tmpdir, "/flash/userapp", False, 5, False)

            mock_text.assert_called_once()
            self.assertTrue(mock_text.call_args.args[1].endswith("main.py"))
            mock_bin.assert_called_once()
            self.assertTrue(mock_bin.call_args.args[1].endswith("image.bin"))


class TestEntryPointAndErase(unittest.TestCase):
    """Tests for main.py management, erase, dump, and CLI validation."""

    def test_clear_main_aborts_when_user_declines(self):
        pyb = MagicMock()
        with patch("flash._prompt", return_value="n"):
            flash.clearMain(pyb)

        pyb.eval.assert_not_called()
        pyb.exec.assert_not_called()

    def test_set_main_writes_import_and_entrypoint_on_confirmation(self):
        pyb = MagicMock()
        with patch("flash._prompt", return_value="Y"):
            flash.setMain(pyb, "myapp.runner.start")

        exec_calls = [call.args[0] for call in pyb.exec.call_args_list]
        self.assertIn("f.write('import myapp.runner\\n')", exec_calls)
        self.assertIn("f.write('myapp.runner.start()\\n')", exec_calls)

    def test_erase_all_does_nothing_when_no_userapp_exists(self):
        pyb = MagicMock()
        pyb.eval.return_value = b"False"

        flash.eraseAll(pyb, verbose=False)

        pyb.exec.assert_not_called()

    def test_dump_file_closes_remote_file_after_reading(self):
        pyb = MagicMock()
        pyb.eval.side_effect = [b"hello", b""]

        with patch("sys.stdout", new_callable=io.StringIO) as fake_out:
            flash.dumpFile(pyb, "/flash/main.py")

        self.assertEqual(fake_out.getvalue(), "hello\n")
        exec_calls = [call.args[0] for call in pyb.exec.call_args_list]
        self.assertEqual(exec_calls[0], "file = open('/flash/main.py', 'r')")
        self.assertEqual(exec_calls[-1], "file.close()")

    def test_main_without_arguments_does_not_open_pyboard(self):
        with (
            patch("sys.argv", ["flash.py"]),
            patch("flash.Pyboard") as mock_pyboard,
            patch("sys.stdout", new_callable=io.StringIO),
        ):
            flash.main()

        mock_pyboard.assert_not_called()


if __name__ == "__main__":
    unittest.main()
