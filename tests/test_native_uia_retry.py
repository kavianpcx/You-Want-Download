"""Exercise the exact pywinauto wrapper failure without requiring Windows."""
import unittest
from native_uia_retry import read_uia


class TestUIAReadRetry(unittest.TestCase):
    def test_exact_transient_race_reacquires_entire_result(self):
        calls = []
        pauses = []
        named_control = object()

        def scan():
            calls.append(1)
            if len(calls) < 3:
                raise KeyError(None)
            return [named_control]

        self.assertEqual(read_uia(scan, pause=pauses.append), [named_control])
        self.assertEqual(len(calls), 3)
        self.assertEqual(pauses, [.2, .2])

    def test_persistent_missing_control_type_is_a_failure(self):
        calls = []

        def scan():
            calls.append(1)
            raise KeyError(None)

        with self.assertRaises(KeyError):
            read_uia(scan, attempts=3, pause=lambda _: None)
        self.assertEqual(len(calls), 3)

    def test_other_errors_never_retried(self):
        for error in (KeyError("not a transient control type"), AssertionError("missing exact title")):
            calls = []

            def scan():
                calls.append(1)
                raise error

            with self.assertRaises(type(error)):
                read_uia(scan, pause=lambda _: None)
            self.assertEqual(len(calls), 1)

    def test_empty_tree_is_not_manufactured_or_retried(self):
        calls = []

        def scan():
            calls.append(1)
            return []

        self.assertEqual(read_uia(scan, pause=lambda _: None), [])
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
