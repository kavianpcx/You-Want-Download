"""Portable regression for P3 native disclosure retry bug (not runtime UIA)."""
from windows_mixed_disclosure import reveal_disclosure

class Fixture:
    def __init__(self, expanded, pattern=True, misses=0):
        self.expanded=expanded
        self.pattern=pattern
        self.misses=misses
        self.toggles=0
        self.trace=[]
        self.child=object()
    def focus_child(self, timeout):
        if not self.expanded: return None
        if self.misses:
            self.misses-=1
            return None
        return self.child
    def focus_summary(self):
        return int(self.expanded) if self.pattern else None
    def activate_summary(self):
        self.toggles+=1
        self.expanded=not self.expanded
    def record(self, action, state=None): self.trace.append((action,state))
    def run(self):
        return reveal_disclosure(self.focus_child,self.focus_summary,self.activate_summary,self.record)

# Known expanded/offscreen never toggles.
f=Fixture(True, misses=1);assert f.run() is f.child and f.toggles==0
# Known collapsed requires one actual activation.
f=Fixture(False);assert f.run() is f.child and f.toggles==1
# No ExpandCollapse provider: summary scrolling can reveal an open child.
f=Fixture(True,pattern=False,misses=1);assert f.run() is f.child and f.toggles==0
# P3 observed state, missing child in viewport during first probes: recover
# boundedly after the wrong toggle, never report success until child focused.
f=Fixture(True,pattern=False,misses=2);assert f.run() is f.child and f.toggles==2 and f.expanded
# Unsupported provider with actual collapsed section opens once.
f=Fixture(False,pattern=False);assert f.run() is f.child and f.toggles==1
# True missing child must fail even if opened (do not skip real native check).
f=Fixture(False,pattern=False,misses=100)
try: f.run()
except AssertionError: pass
else: raise AssertionError('missing child must fail')
assert f.toggles<=2
print('PASS: expanded offscreen, collapsed, unsupported UIA, bounded opposite-state recovery, genuine child focus required')
