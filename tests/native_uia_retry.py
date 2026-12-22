"""Bounded read-only retry for the pywinauto 0.6.9 UIA wrapper race.

During WebView2 navigation, a disappearing AX element can transiently yield
no ControlType. pywinauto attempts to materialize the whole descendants list
before the caller can filter it, raising KeyError(None). Retry the entire
read, never skip an unknown node or treat an exception as an empty result.
"""
import time


def read_uia(operation, attempts=8, delay=.2, pause=time.sleep):
    if attempts < 1:
        raise ValueError("UIA read attempts must be positive")
    for attempt in range(attempts):
        try:
            return operation()
        except KeyError as error:
            # This is the exact observed pywinauto wrapper failure. No broad
            # exception handling, and never retry actions or assertions.
            if error.args != (None,) or attempt == attempts - 1:
                raise
            pause(delay)


def descendants(surface, **kwargs):
    return read_uia(lambda: surface.descendants(**kwargs))
