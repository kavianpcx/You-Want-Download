"""Generate offline in-app brand treatment from the approved editable master."""
from pathlib import Path
from xml.etree import ElementTree as ET
import argparse

ROOT = Path(__file__).resolve().parents[1]
master = ROOT / 'docs/branding/nova/yd-logo-master.svg'
paths = [p.attrib['d'] for p in ET.parse(master).getroot().findall('{http://www.w3.org/2000/svg}path')]
assert len(paths) == 2, 'Review approved master geometry before regeneration'
THEMES = {
    'classic': ('#101E35','#18375D','#18A5F1','#1758CC','#F4F8FF','#56C8FF',''),
    'cinema': ('#180D14','#2A1723','#F56C7D','#B02845','#FFF0F0','#FFC0C8',
               '<path d="M288 65h142l-61 32H228z" fill="#402232"/>'),
    'light': ('#EDF5FF','#CBDCF2','#366AB4','#173661','#132A4B','#294A7F',
              '<path d="M59 316 316 59h102L59 418z" fill="#D6E6FA"/>'),
    'pink': ('#291A29','#442D44','#FAB0D1','#BB638F','#FFF1F6','#EEA9C6',
             '<path d="M80 355Q192 493 374 470" fill="none" stroke="#67465B" stroke-width="8" stroke-linecap="round"/>'),
    'matrix': ('#081812','#265143','#70F1A2','#197C51','#E8FFF1','#9AF6BF',
               '<path d="M385 70h58v58M70 385v58h58" fill="none" stroke="#387757" stroke-width="9"/>'),
    'pure-black': ('#060606','#353535','#EAEAEA','#929292','#FFFFFF','#C3C3C3',''),
}
parser = argparse.ArgumentParser()
parser.add_argument('--check', action='store_true')
args = parser.parse_args()
for name,(surface,edge,arc,arc_end,mark,stem,detail) in THEMES.items():
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 535 535">'
           f'<title>You Want Download (YWD) - {name}</title><defs><linearGradient id="d" x2="1" y2="1">'
           f'<stop stop-color="{arc}"/><stop offset="1" stop-color="{arc_end}"/></linearGradient>'
           f'<linearGradient id="y" x2="0" y2="1"><stop offset=".58" stop-color="{mark}"/>'
           f'<stop offset="1" stop-color="{stem}"/></linearGradient></defs>'
           f'<rect x="22" y="22" width="491" height="491" rx="114" fill="{surface}" stroke="{edge}" stroke-width="13"/>'
           f'{detail}<path fill="url(#d)" d="{paths[0]}"/><path fill="url(#y)" d="{paths[1]}"/></svg>\n')
    path = ROOT / f'frontend/dist/application-brand-{name}.svg'
    if args.check:
        assert path.read_text() == svg, path
    else:
        path.write_text(svg)
