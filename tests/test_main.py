import sys
import unittest
from pathlib import Path
from unittest.mock import Mock


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from main import Application


class ApplicationTest(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows専用のアイコン設定")
    def test_sets_app_icon_for_source_execution(self):
        app = Application.__new__(Application)
        app._window = Mock()
        app._window.native = Mock()

        app.set_source_window_icon()

        icon = app._window.native.Icon
        self.assertEqual(32, icon.Width)
        self.assertEqual(32, icon.Height)
        icon.Dispose()


if __name__ == "__main__":
    unittest.main()
