"""Portable regression for the real Windows browser-launch focus selector.

Load only the pure selection function, without importing Win32 or pywinauto.
No browser navigation is simulated as successful by this unit test; packaged
Windows verification still must supply actual clipboard/foreground/URL receipts.
"""
import ast
import unittest
from pathlib import Path

source=Path(__file__).with_name('windows_nova_browser_management.py')
tree=ast.parse(source.read_text(encoding='utf-8'),filename=str(source))
fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='choose_ready_browser')
ns={}
exec(compile(ast.Module(body=[fn],type_ignores=[]),str(source),'exec'),ns)
choose=ns['choose_ready_browser']


class FakeWindow:
    def __init__(self,handle,state,activate=True):
        self.handle=handle
        self.state=state
        self.activate=activate
        self.focus_requests=0

    def set_focus(self):
        self.focus_requests+=1
        if self.activate:self.state[0]=self.handle


class FocusSelection(unittest.TestCase):
    def test_p14_warm_race_waits_for_new_actual_foreground(self):
        # The old Extensions window is ready while YWD is foreground. Do not
        # focus it before the new Chrome window arrives.
        state=[99]
        old=FakeWindow(10,state)
        new=FakeWindow(11,state)
        self.assertIsNone(choose([old],{10},.25,lambda:state[0]))
        self.assertEqual(old.focus_requests,0)
        state[0]=11
        self.assertIs(choose([old,new],{10},.5,lambda:state[0]),new)
        self.assertEqual(old.focus_requests+new.focus_requests,0)

    def test_same_warm_window_allowed_only_after_settle(self):
        state=[10]
        old=FakeWindow(10,state)
        self.assertIsNone(choose([old],{10},1.9,lambda:state[0]))
        self.assertIs(choose([old],{10},2.1,lambda:state[0]),old)

    def test_new_ready_background_window_requires_verified_activation(self):
        state=[99]
        old=FakeWindow(10,state)
        new=FakeWindow(11,state,activate=False)
        self.assertIsNone(choose([old,new],{10},2.1,lambda:state[0]))
        self.assertEqual(new.focus_requests,1)
        self.assertEqual(old.focus_requests,0)
        state[0]=11
        self.assertIs(choose([old,new],{10},2.3,lambda:state[0]),new)

    def test_cold_foreground_is_immediately_eligible(self):
        state=[11]
        new=FakeWindow(11,state)
        self.assertIs(choose([new],set(),.1,lambda:state[0]),new)


if __name__=='__main__':
    unittest.main()
