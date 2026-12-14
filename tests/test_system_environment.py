import os
import unittest

from unittest.mock import patch
from app.core.system_environment import system_environment


class SystemEnvironmentTests(unittest.TestCase):

    @patch("sys.platform", "linux")
    @patch("sys.frozen", True, create=True)
    def test_restore_original(self):

        with patch.dict(os.environ, {
            "LD_LIBRARY_PATH": "/bundle",
            "LD_LIBRARY_PATH_ORIG": "/original"
        }, clear=True):

            env = system_environment()

            self.assertEqual(
                env["LD_LIBRARY_PATH"], "/original"
            )

            self.assertNotIn(
                "LD_LIBRARY_PATH_ORIG", env
            )

    @patch("sys.platform", "linux")
    @patch("sys.frozen", True, create=True)
    def test_remove_bundle_path(self):

        with patch.dict(os.environ, {
            "LD_LIBRARY_PATH": "/bundle"
        }, clear=True):

            env = system_environment()

            self.assertNotIn("LD_LIBRARY_PATH", env)

    @patch("sys.frozen", False, create=True)
    def test_normal_environment(self):

        with patch.dict(os.environ, {
            "LD_LIBRARY_PATH": "/original"
        }, clear=True):

            env = system_environment()

            self.assertEqual(
                env["LD_LIBRARY_PATH"], "/original"
            )

    def test_overrides(self):

        env = system_environment({"LC_ALL": "C"})

        self.assertEqual(env["LC_ALL"], "C")

    def test_parent_environment_unchanged(self):

        before = os.environ.copy()

        system_environment({"LC_ALL": "C"})

        self.assertEqual(dict(os.environ), before)


if __name__ == "__main__":
    unittest.main()
