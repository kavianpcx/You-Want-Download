"""Verify the main Windows x64 application's version resource without Win32's locale fallback."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct


def inspect(data):
    def u16(p): return struct.unpack_from('<H', data, p)[0]
    def u32(p): return struct.unpack_from('<I', data, p)[0]

    assert data[:2] == b'MZ', 'not an executable'
    pe = u32(60)
    assert data[pe:pe+4] == b'PE\x00\x00', 'missing PE signature'
    assert u16(pe+4) == 0x8664, 'portable is not Windows AMD64'
    optional = pe+24
    assert u16(optional) == 0x20b, 'portable is not PE32+'
    resource_rva = u32(optional+112+2*8)
    base = optional+u16(pe+20)
    sections=[]
    for i in range(u16(pe+6)):
        section=base+40*i
        sections.append((u32(section+12),u32(section+16),u32(section+20)))

    def offset(rva,size):
        for start,count,raw in sections:
            if start<=rva and rva+size<=start+count:
                p=raw+rva-start
                assert p+size<=len(data), 'resource exceeds file'
                return p
        raise AssertionError('resource RVA not backed by PE bytes')

    root=offset(resource_rva,16)
    def directories(at):
        here=root+at
        count=u16(here+12)+u16(here+14)
        return [struct.unpack_from('<II',data,here+16+i*8) for i in range(count)]
    def version_data():
        kinds=[target for key,target in directories(0) if key==16]
        assert len(kinds)==1 and kinds[0]>>31, 'missing RT_VERSION directory'
        for _, name in directories(kinds[0]&0x7fffffff):
            assert name>>31, 'unexpected RT_VERSION name entry'
            for _, lang in directories(name&0x7fffffff):
                assert not lang>>31, 'unexpected RT_VERSION language directory'
                rva,size=struct.unpack_from('<II',data,root+lang)
                begin=offset(rva,size)
                yield data[begin:begin+size]

    def version(a,b):
        return '.'.join(map(str,(a>>16,a&65535,b>>16,b&65535)))
    found=[]
    for payload in version_data():
        key='VS_VERSION_INFO\x00'.encode('utf-16le')
        assert payload[6:6+len(key)]==key, 'malformed RT_VERSION root'
        fixed=(6+len(key)+3)&~3
        sig,_,a,b,p,q=struct.unpack_from('<6I',payload,fixed)
        assert sig==0xfeef04bd, 'missing VS_FIXEDFILEINFO'
        # PE strings can use a non-default language/translation. FileVersion
        # on the resource is canonical even when FileVersionInfo returns "".
        product_name='You Want Download\x00'.encode('utf-16le') in payload
        if product_name:
            found.append(dict(arch='windows-x64',file_version=version(a,b),
                              fixed_product_version=version(p,q),product_name='You Want Download'))
    assert found, 'no top-level You Want Download version resource'
    assert all(x==found[0] for x in found), 'divergent app version resources'
    return found[0]


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path)
    parser.add_argument('--version',required=True)
    parser.add_argument('--sha256',required=True)
    args=parser.parse_args()
    buf=args.file.read_bytes()
    receipt=inspect(buf)
    receipt.update(sha256=sha256(buf).hexdigest(), filename=args.file.name)
    assert receipt['sha256']==args.sha256, 'portable SHA-256 pin mismatch'
    assert receipt['file_version']==args.version+'.0', ('wrong portable file version',receipt)
    print(json.dumps(receipt,indent=2))
