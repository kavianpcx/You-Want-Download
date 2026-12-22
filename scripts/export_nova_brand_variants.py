"""Export transparent compact/mono SVGs and, optionally, PNGs with Inkscape."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
from xml.etree import ElementTree as ET

BASE = Path(__file__).resolve().parents[1]
MASTER = BASE / 'docs/branding/nova/yd-logo-master.svg'
NS = '{http://www.w3.org/2000/svg}'
SHAPES = [element.attrib['d'] for element in ET.parse(MASTER).getroot().findall(f'{NS}path')]
assert len(SHAPES) == 2, 'The master silhouette requires review'
TEAMS = {
    'classic': ('#2487EB','#F4F8FF'),
    'cinema': ('#E86277','#FFF0F0'),
    'light': ('#2258A3','#132A4B'),
    'pink': ('#E294B9','#FFF1F6'),
    'matrix': ('#55D98C','#E8FFF1'),
    'pure-black': ('#C7C7C7','#FFFFFF'),
}
SIZES = (16,20,24,32,48,64,128,256,512)
cli = ArgumentParser(description=__doc__)
cli.add_argument('destination', type=Path)
cli.add_argument('--png', action='store_true', help='Render each size using the local inkscape executable')
args = cli.parse_args()
for name, (secondary, primary) in TEAMS.items():
    folder = args.destination / name
    folder.mkdir(parents=True, exist_ok=True)
    for variant, fills in {
        'compact': (secondary, primary),
        'mono-on-dark': ('#FFF','#FFF'),
        'mono-on-light': ('#111','#111'),
    }.items():
        target = folder / f'{variant}.svg'
        marks = ''.join(f'<path fill="{fill}" d="{d}"/>' for fill,d in zip(fills,SHAPES))
        target.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="58 57 420 420">'
            f'<title>You Want Download (YWD) - {name} {variant}</title>{marks}</svg>\n', encoding='utf-8')
        if args.png:
            for n in SIZES:
                png = folder / f'{variant}-{n}.png'
                subprocess.run(['inkscape',str(target),'--export-area-page',
                                f'--export-width={n}',f'--export-height={n}',
                                f'--export-filename={png}'], check=True, stdout=subprocess.DEVNULL)
