"""Reveal actual native WebView2 disclosure controls without guessing expansion
from a child's viewport visibility. Portable policy; actual UIA remains CI-only.
"""

def reveal_disclosure(focus_child, focus_summary, activate_summary, record):
    """Return only the actual focused child; every toggle is bounded and audited.

    focus_child(timeout) returns the verified native focus or None exclusively
    for the ordinary 'not exposed' locator outcome. focus_summary() returns its
    UIA ExpandCollapse state (0 collapsed/1 expanded/None unsupported).
    activate_summary() uses actual verified keyboard focus, never coordinates.
    """
    child = focus_child(3)
    if child is not None:
        record('already-exposed')
        return child
    state = focus_summary()
    record('summary-state', state)
    if state == 1:
        # The child may be outside the viewport. Never close an expanded
        # disclosure on that account; the scrolled native locator must find it.
        child = focus_child(15)
        assert child is not None, 'Expanded disclosure has no accessible focused child'
        return child
    if state is None:
        # Without ExpandCollapse, the native summary focus may itself have
        # scrolled an already-open child into view. Probe before toggling.
        child = focus_child(4)
        if child is not None:
            record('exposed-after-summary-scroll')
            return child
        state = focus_summary()
        record('summary-state-after-scroll', state)
        if state == 1:
            child = focus_child(15)
            assert child is not None, 'Expanded disclosure has no accessible focused child'
            return child
    activate_summary()
    record('activated')
    child = focus_child(8)
    if child is not None:
        return child
    # A provider without ExpandCollapse may have reported only offscreen
    # children and hidden an already-open section on the first toggle.
    # Inspect the actual summary again; bounded opposite-toggle recovery
    # is allowed only if its state is collapsed or unavailable. Never
    # toggle a proven expanded disclosure and never skip final child focus.
    state = focus_summary()
    record('state-after-first-activation', state)
    if state != 1:
        activate_summary()
        record('opposite-state-recovery')
    child = focus_child(15)
    assert child is not None, 'Disclosure never exposed the actual focused child'
    return child
