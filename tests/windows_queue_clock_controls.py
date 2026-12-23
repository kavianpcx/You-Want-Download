"""Find the actual WebView2 queue Edit controls, not their displayed values.

pywinauto's EditWrapper.window_text() may return the current HH:mm value
rather than the semantic accessible Name. The P2 exact native gallery has
Edit wrapper values 08:30/14:00 while Chromium exposes the correct names.
Prefer actual UIA identity; fall back only to a unique matching Edit with
a valid clock value and an enabled checkbox on the same row.
"""
import re

CLOCK=re.compile(r'^(?:[01]\d|2[0-3]):[0-5]\d$')
FIELDS={'start':('Start time','queue-time-editor','Start downloads at'),
        'stop':('End time','queue-end-time-editor','Stop downloads at')}

def clock_value(control):
    value=str(control.iface_value.CurrentValue)
    if not CLOCK.fullmatch(value):
        raise ValueError(f'Native clock does not expose a valid HH:mm value: {value!r}')
    return value

def find_clock(window, kind):
    label, field_id, checkbox_name=FIELDS[kind]
    controls=window.descendants()
    candidates=[]
    for control in controls:
        if control.element_info.control_type!='Edit' or not control.is_enabled() or not control.is_visible():
            continue
        try:
            if control.iface_value.CurrentIsReadOnly:
                continue
            clock_value(control)
            candidates.append(control)
        except Exception:
            continue
    named=[]
    for control in candidates:
        info=control.element_info
        names={str(getattr(info,'name','')),str(control.window_text())}
        try:names.add(str(control.iface_legacy_iaccessible.CurrentName))
        except Exception:pass
        if label in names or getattr(info,'automation_id','')==field_id:
            named.append(control)
    if len(named)==1:return named[0]
    if named:return None
    # Value wrappers can mask label text. Restrict the fallback to the
    # actual start/stop row; never return a random Edit based on a value.
    checkboxes=[control for control in controls if control.element_info.control_type=='CheckBox'
                and control.is_visible() and control.is_enabled() and control.window_text()==checkbox_name]
    if len(checkboxes)!=1:return None
    row=checkboxes[0].rectangle()
    matches=[]
    for control in candidates:
        r=control.rectangle()
        if r.width()<=10 or r.height()<=10:continue
        if abs(row.mid_point().y-r.mid_point().y)>max(row.height(),r.height())/2+4:continue
        # The checkbox label and editor are adjacent, non-overlapping
        # controls; support either left-to-right or right-to-left layouts.
        if r.left<row.right and row.left<r.right:continue
        matches.append(control)
    return matches[0] if len(matches)==1 else None
