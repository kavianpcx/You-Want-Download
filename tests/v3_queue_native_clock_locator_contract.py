"""Portable contract test for the native locator, using the observed P2
Edit wrapper values and fake UIA rectangles. Actual Win32 remains CI-only."""
from types import SimpleNamespace
from windows_queue_clock_controls import find_clock,clock_value

class Rect:
    def __init__(self,l,t,r,b):self.left,self.top,self.right,self.bottom=l,t,r,b
    def width(self):return self.right-self.left
    def height(self):return self.bottom-self.top
    def mid_point(self):return SimpleNamespace(x=(self.left+self.right)/2,y=(self.top+self.bottom)/2)

class Control:
    def __init__(self,kind,name,value='',rect=(0,0,20,20),enabled=True,visible=True,automation=''):
        self.element_info=SimpleNamespace(control_type=kind,name=name,automation_id=automation)
        self._text=value if kind=='Edit' else name
        self.iface_value=SimpleNamespace(CurrentValue=value,CurrentIsReadOnly=False)
        self._rect=Rect(*rect);self.enabled=enabled;self.visible=visible
    def window_text(self):return self._text
    def rectangle(self):return self._rect
    def is_enabled(self):return self.enabled
    def is_visible(self):return self.visible

start=Control('Edit','Start time','08:30',rect=(400,320,480,350))
end=Control('Edit','End time','14:00',rect=(400,370,480,400))
start_check=Control('CheckBox','Start downloads at',rect=(230,320,360,350))
end_check=Control('CheckBox','Stop downloads at',rect=(230,370,360,400))
decoy=Control('Edit','Other clock','08:30',rect=(400,420,480,450))
controls=[decoy,end_check,start,end,start_check]
w=SimpleNamespace(descendants=lambda:controls)
assert find_clock(w,'start') is start and find_clock(w,'stop') is end
assert clock_value(start)=='08:30' and clock_value(end)=='14:00'
start.element_info.name='08:30';end.element_info.name='14:00'
assert find_clock(w,'start') is start and find_clock(w,'stop') is end
controls.append(Control('Edit','Other same row','09:00',rect=(520,320,580,350)))
assert find_clock(w,'start') is None, 'Ambiguous row must fail closed'
start.element_info.automation_id='queue-time-editor'
assert find_clock(w,'start') is start, 'Actual AutomationId disambiguates'
start.visible=False
controls[-1].visible=False
assert find_clock(w,'start') is None, 'Missing clock must remain missing'
print('PASS: observed native Edit wrapper values, semantic Name/AutomationId, exact row fallback, ambiguity and missing field')
