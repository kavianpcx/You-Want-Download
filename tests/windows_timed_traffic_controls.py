"""Find P8's native timed-ceiling fields by their actual semantic identity.

WebView2's EditWrapper.window_text() may return the input value (22:00)
instead of its accessible Name, as independently seen in the queue clocks.
Never select a random Edit from the network screen or infer solely by value.
"""
import re

FIELDS={
    'start':('Start time','next-traffic-schedule-start',('Edit',)),
    'end':('End time','next-traffic-schedule-end',('Edit',)),
    'limit':('Per-file ceiling (KiB/s)','next-traffic-schedule-limit',('Edit','Spinner')),
}
CLOCK=re.compile(r'^(?:[01]\d|2[0-3]):[0-5]\d$')

def valid_value(control,field):
    try:
        if control.iface_value.CurrentIsReadOnly:return False
        value=str(control.iface_value.CurrentValue)
        return bool(CLOCK.fullmatch(value)) if field!='limit' else value.isdecimal()
    except Exception:
        if field=='limit':
            try:
                value=control.iface_range_value.CurrentValue
                return float(value).is_integer() and value>=0
            except Exception:
                pass
        return False

def names(control):
    result={str(control.window_text()),str(getattr(control.element_info,'name',''))}
    try:result.add(str(control.iface_legacy_iaccessible.CurrentName))
    except Exception:pass
    return result

def find_timed_traffic_field(surface,field):
    label,automation_id,kinds=FIELDS[field]
    controls=surface.descendants()
    candidates=[c for c in controls if c.element_info.control_type in kinds and c.is_enabled() and valid_value(c,field)]
    # An exact authored HTML id exposed through UIA is strongest. Ambiguous
    # ids never fall through to a weaker heuristic.
    identified=[c for c in candidates if getattr(c.element_info,'automation_id','')==automation_id]
    if identified:return identified[0] if len(identified)==1 else None
    named=[c for c in candidates if label in names(c)]
    if named:
        visible=[c for c in named if c.is_visible()]
        return visible[0] if len(visible)==1 else named[0] if len(named)==1 else None
    # Observed native screenshot has three side-by-side labeled fields. If
    # wrapper names are values AND AutomationId is absent, use only a
    # uniquely positioned enabled input immediately below its actual label.
    labels=[c for c in controls if c.element_info.control_type in ('Text','Group','Header','Heading')
            and c.is_visible() and label in names(c)]
    if len(labels)!=1:return None
    text=labels[0].rectangle()
    matches=[]
    for c in candidates:
        if not c.is_visible():continue
        r=c.rectangle()
        if r.width()<12 or r.height()<12:continue
        if abs(r.top-text.bottom)>32 or r.top<text.top:continue
        # The label's horizontal midpoint and start align with the associated
        # input, in both Original and Premium. Ignore neighboring time values.
        if r.left-4<=text.mid_point().x<=r.right+4 and abs(r.left-text.left)<=18:
            matches.append(c)
    return matches[0] if len(matches)==1 else None
