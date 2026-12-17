"""Audit fresh Windows review images before giving the ZIP to the owner.

Run after copying each CI lane's CAPTURE-MANIFEST.json next to its images,
before any optional reorganization. Check original lane receipts only.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import re


def audit(root, sha, artifact, require_clean=True):
    matches=[]
    paths=set()
    entries=0
    for manifest in sorted(root.rglob('CAPTURE-MANIFEST.json')):
        source=json.loads(manifest.read_text(encoding='utf-8-sig'))
        assert source['candidate_commit']==sha, f'Wrong candidate: {manifest}'
        assert source['portable_sha256']==artifact, f'Wrong executable: {manifest}'
        assert source['environment'].get('run_id'), f'Missing CI run ID: {manifest}'
        matches.append((str(manifest.relative_to(root)), source['environment']['run_id']))
        for entry in source['screenshots']:
            path=(manifest.parent/entry['file']).resolve(strict=True)
            assert path.is_relative_to(manifest.parent.resolve()), f'Manifest path outside lane: {path}'
            assert path not in paths, f'Duplicate screenshot manifest entry: {path}'
            paths.add(path)
            entries += 1
            blob=path.read_bytes()
            assert sha256(blob).hexdigest()==entry['file_sha256'], f'Modified capture: {path}'
            assert blob[:8]==b'\x89PNG\r\n\x1a\n', f'Expected native PNG: {path}'
            assert struct.unpack_from('!II',blob,16)==tuple(entry['image_px']), f'Wrong image dimensions: {path}'
            assert entry['component'], f'Missing component description: {path}'
            assert all(x>0 for x in entry['client_px']), f'Missing client dimensions: {path}'
            assert entry['language'], f'Missing language: {path}'
            assert entry['theme'], f'Missing theme: {path}'
    assert matches and entries, 'No current-candidate evidence'
    extra={p.resolve() for p in root.rglob('*.png')}-paths
    if require_clean:
        assert not extra, 'PNG files without exact capture receipts: '+', '.join(str(x.relative_to(root.resolve())) for x in sorted(extra))
    return dict(candidate_commit=sha,portable_sha256=artifact,screenshots=entries,lanes=matches,
                extra=[str(x.relative_to(root.resolve())) for x in sorted(extra)])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture_root',type=Path)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--allow-extra', action='store_true', help='Diagnostic only; do not ship extra PNGs')
    args=parser.parse_args()
    assert re.fullmatch('[a-f0-9]{40}',args.commit)
    assert re.fullmatch('[a-f0-9]{64}',args.sha256)
    print(json.dumps(audit(args.capture_root,args.commit,args.sha256,not args.allow_extra),indent=2))
