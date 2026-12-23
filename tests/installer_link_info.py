"""Read the actual Shell Link binary local path and serialized target PIDL.

MS-SHLLINK §2.1, §2.2, §2.3 and §2.4. Never turn ANSI path bytes into an
accepted target. Preserve their original hex as diagnostic data only.
"""
import struct


def parse_shell_link(data):
    def u16(pos):
        assert 0<=pos<=len(data)-2
        return struct.unpack_from("<H",data,pos)[0]
    def u32(pos):
        assert 0<=pos<=len(data)-4
        return struct.unpack_from("<I",data,pos)[0]
    assert len(data)>=76 and u32(0)==76, "Invalid ShellLinkHeader"
    assert data[4:20]==bytes.fromhex("0114020000000000c000000000000046"), "Unexpected ShellLink CLSID"
    flags=u32(20)
    result={"link_flags":hex(flags)}
    pos=76;pidl=b""
    if flags&1:
        length=u16(pos);pos+=2
        assert length>=2 and pos+length<=len(data)
        pidl=data[pos:pos+length];pos+=length
        # SHITEMID cb includes its own two-byte length. Require an exact
        # TerminalID before giving this memory to the Windows W API.
        n=0
        while n+2<=len(pidl):
            cb=struct.unpack_from("<H",pidl,n)[0]
            if cb==0:
                assert n+2==len(pidl), "Unexpected trailing PIDL bytes"
                break
            assert cb>=2 and n+cb+2<=len(pidl), "Invalid serialized SHITEMID"
            n+=cb
        else:
            raise AssertionError("Missing TerminalID")
        result["pidl_bytes"]=len(pidl)
    if flags&2:
        base=pos;size=u32(base);header=u32(base+4);link_flags=u32(base+8)
        assert 28<=header<=size and base+size<=len(data)
        result["link_info_header_size"]=header
        result["link_info_flags"]=hex(link_flags)
        def ansi_hex(offset):
            if not offset:return ""
            assert header<=offset<size
            start=base+offset;stop=data.index(b"\0",start,base+size)
            return data[start:stop].hex()
        def wide(offset):
            if not offset:return ""
            assert header<=offset<=size-2
            start=base+offset;stop=start
            while stop+2<=base+size and data[stop:stop+2]!=b"\0\0":
                stop+=2
            assert stop+2<=base+size, "Unterminated UTF-16 LinkInfo"
            return data[start:stop].decode("utf-16le",errors="strict")
        if link_flags&1:  # local volume and local base path
            result["ansi_local_base_path_hex"]=ansi_hex(u32(base+16))
            result["ansi_common_suffix_hex"]=ansi_hex(u32(base+24))
            if header>=36:
                local=wide(u32(base+28));suffix=wide(u32(base+32))
                result["local_base_path_unicode"]=local
                result["common_suffix_unicode"]=suffix
                if local:result["unicode_target"]=local+suffix
        pos+=size
    for bit,label in ((4,"name"),(8,"relative_path"),(16,"working_dir"),(32,"arguments"),(64,"icon_location")):
        if flags&bit:
            chars=u16(pos);pos+=2;size=chars*(2 if flags&128 else 1)
            assert pos+size<=len(data)
            value=data[pos:pos+size];pos+=size
            if flags&128:result[label+"_unicode"]=value.decode("utf-16le",errors="strict")
            else:result[label+"_ansi_bytes_hex"]=value.hex()
    return result,pidl
