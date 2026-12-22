"""Portable deterministic regression for visible Edge first-run overlay."""
import ast
from pathlib import Path
from types import SimpleNamespace
source=Path(__file__).with_name('windows_nova_browser_management.py').read_text()
class Control:
    def __init__(self, kind, name, on_click=None, visible=True):
        self.element_info=SimpleNamespace(control_type=kind); self.name=name; self.on_click=on_click; self.visible=visible
    def window_text(self): return self.name
    def is_visible(self): return self.visible
    def is_enabled(self): return True
    def click_input(self):
        assert self.on_click, f'Unexpected click: {self.name}'
        self.on_click()
class Window:
    handle=123
    def __init__(self, overlay=True, edit=True, hidden=False):
        self.overlay,self.edit,self.hidden=overlay,edit,hidden; self.clicks=[]
    def class_name(self): return 'Chrome_WidgetWin_1'
    def window_text(self): return 'Extensions - Profile 1 - Microsoft\u200b Edge'
    def set_focus(self): pass
    def click_skip(self): self.clicks.append('Start without your data'); self.overlay=False
    def descendants(self, control_type=None):
        controls=[Control('Button','New Tab'),Control('Button','Close tab')]
        if self.edit: controls += [Control('Edit','Address and search bar')]
        if self.overlay or self.hidden:
            controls += [Control('Text','Welcome to Microsoft Edge, the best-performing browser on Windows',visible=self.overlay), Control('Button','Sign in to sync data',visible=self.overlay), Control('Button','Start without your data',self.click_skip,visible=self.overlay)]
        return [c for c in controls if not control_type or c.element_info.control_type==control_type]
def wait(check, why, seconds):
    for _ in range(10):
        if result:=check(): return result
    raise AssertionError(why)
tree=ast.parse(source)
names={'edge_onboarding_active','wait_for_omnibox'}
body=[n for n in tree.body if (isinstance(n,ast.FunctionDef) and n.name in names) or (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in ('ONBOARDING_ACTIONS','NAMES') for t in n.targets))]
ns={'ctypes':SimpleNamespace(windll=SimpleNamespace(user32=SimpleNamespace(GetForegroundWindow=lambda:123))), 'time':SimpleNamespace(sleep=lambda _:None),'wait':wait}
exec(compile(ast.Module(body=body,type_ignores=[]),'browser_management_helpers','exec'),ns)
for overlay,edit,hidden in ((True,True,False),(True,False,False),(False,True,False),(False,False,True)):
    wnd=Window(overlay,edit,hidden); ns['current_windows']=lambda desktop,image:[wnd]; actions=[]
    assert ns['wait_for_omnibox'](None,'msedge.exe',actions) is wnd
    assert actions==wnd.clicks==(['Start without your data'] if overlay else [])
    assert not ns['edge_onboarding_active'](wnd)
    print('PASS overlay/edit/hidden',overlay,edit,hidden)
