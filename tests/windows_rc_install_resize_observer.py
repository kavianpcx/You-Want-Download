"""Append native resize telemetry to the temporary probe only."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"ywd_visual_probe.js"
s=p.read_text(encoding="utf-8")
needle="  const emit = () => {"
assert s.count(needle)==1
s=s.replace(needle,"""  let resizeEvents=0;
  let latestResize=[];
  window.addEventListener('resize',()=>{resizeEvents++;latestResize=[innerWidth,innerHeight];},{passive:true});
"""+needle)
needle="    result.stage=stage;"
assert s.count(needle)==1
s=s.replace(needle,needle+"""
    const inspector=document.querySelector('#details');
    result.resizeEvents=resizeEvents;
    result.resizeLatest=latestResize;
    result.resizeInspectorVisible=!!visible(inspector);
    result.resizeInspectorPosition=visible(inspector)?getComputedStyle(inspector).position:'closed';
    result.resizeListGrid=getComputedStyle(document.querySelector('#downloads-screen')).gridTemplateColumns;
    result.resizeOpenDialogs=[...document.querySelectorAll('dialog[open]')].filter(visible).map(x=>x.id||x.getAttribute('aria-label')||'dialog').join(',');
    result.resizeFooterRect=(()=>{const e=document.querySelector('.v2-global-status,.bottom-row');const r=e?.getBoundingClientRect();return r&&[r.left,r.top,r.right,r.bottom]})();
""")
p.write_text(s,encoding="utf-8")
