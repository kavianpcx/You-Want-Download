"""Portable contract of exact UIA semantic/id/label matching. No native claim."""
from types import SimpleNamespace
from windows_timed_traffic_controls import find_timed_traffic_field

class Rect:
    def __init__(self,l,t,r,b):self.left,self.top,self.right,self.bottom=l,t,r,b
    def width(self):return self.right-self.left
    def height(self):return self.bottom-self.top
    def mid_point(self):return SimpleNamespace(x=(self.left+self.right)/2,y=(self.top+self.bottom)/2)
class Control:
    def __init__(self,kind,name,value='',rect=(0,0,20,20),enabled=True,visible=True,automation=''):
        self.element_info=SimpleNamespace(control_type=kind,name=name,automation_id=automation)
        self._text=value if kind in ('Edit','Spinner') else name
        self.iface_value=SimpleNamespace(CurrentValue=value,CurrentIsReadOnly=False)
        self._rect=Rect(*rect);self.enabled=enabled;self.visible=visible
    def window_text(self):return self._text
    def rectangle(self):return self._rect
    def is_enabled(self):return self.enabled
    def is_visible(self):return self.visible

start=Control('Edit','Start time','22:00',(244,533,500,569))
end=Control('Edit','End time','06:00',(510,533,766,569))
limit=Control('Spinner','Per-file ceiling (KiB/s)','512',(776,533,1031,558))
labels=[Control('Text','Start time',rect=(244,509,300,525)),
        Control('Text','End time',rect=(510,509,568,525)),
        Control('Text','Per-file ceiling (KiB/s)',rect=(776,509,908,525))]
decoy=Control('Edit','Other clock','22:00',(276,300,540,332))
controls=[decoy,end,*labels,limit,start]
surface=SimpleNamespace(descendants=lambda:controls)
for key,target in [('start',start),('end',end),('limit',limit)]:
    assert find_timed_traffic_field(surface,key) is target
start.element_info.name='22:00';end.element_info.name='06:00';limit.element_info.name='512'
for key,target in [('start',start),('end',end),('limit',limit)]:
    assert find_timed_traffic_field(surface,key) is target
duplicate=Control('Edit','09:00','09:00',(245,536,499,568))
controls.append(duplicate)
assert find_timed_traffic_field(surface,'start') is None,'Ambiguous same-position edit must fail closed'
start.element_info.automation_id='next-traffic-schedule-start'
assert find_timed_traffic_field(surface,'start') is start
duplicate.enabled=False
start.enabled=False
assert find_timed_traffic_field(surface,'start') is None,'Never target a disabled or absent field'
print('PASS: value-wrapper names, semantic Name, exact authored id, label geometry and ambiguity/disabled refusal')
