"""Read real PE RT_GROUP_ICON/RT_ICON bytes without executing the binary.

The native setup and uninstaller icons intentionally wrap the approved Y mark
in a package graphic. Their frame bytes must match the corresponding checked-in
ICO, while the actual portable/installed app must use the plain Y mark.
"""
from io import BytesIO
from pathlib import Path
import hashlib
import struct
from PIL import Image,ImageDraw

CHECKED_SIZES=(16,20,24,32,48,256)

def u16(b,pos): return struct.unpack_from('<H',b,pos)[0]
def u32(b,pos): return struct.unpack_from('<I',b,pos)[0]
def sha(b): return hashlib.sha256(b).hexdigest()

def resources(data):
    pe=u32(data,0x3c)
    assert data[:2]==b'MZ' and data[pe:pe+4]==b'PE\0\0'
    opt=pe+24
    nsections=u16(data,pe+6)
    table=opt+u16(data,pe+20)
    dirs=opt+(112 if u16(data,opt)==0x20b else 96)
    base_rva=u32(data,dirs+16)
    def position(rva):
        for i in range(nsections):
            loc=table+40*i
            virtual_size,virtual_addr,raw_size,raw_ptr=struct.unpack_from('<IIII',data,loc+8)
            if virtual_addr<=rva<virtual_addr+max(virtual_size,raw_size):
                pos=rva-virtual_addr+raw_ptr
                assert pos<len(data), 'resource RVA beyond data'
                return pos
        raise AssertionError(f'No section for resource RVA {rva:#x}')
    root=position(base_rva)
    def tree(offset):
        loc=root+offset
        count=u16(data,loc+12)+u16(data,loc+14)
        result={}
        for i in range(count):
            key,entry=struct.unpack_from('<II',data,loc+16+i*8)
            if key&0x80000000:
                at=root+(key&0x7fffffff);key=data[at+2:at+2+2*u16(data,at)].decode('utf-16le')
            if entry&0x80000000:result[key]=tree(entry&0x7fffffff)
            else:
                rva,size=struct.unpack_from('<II',data,root+entry)
                pos=position(rva);value=data[pos:pos+size]
                assert len(value)==size
                result[key]=value
        return result
    return tree(0)

def leaf(d):
    assert isinstance(d,dict) and d
    assert len({sha(v) for v in d.values()})==1, 'Icon differs across language resources'
    return next(iter(d.values()))

def ico_frames(ico):
    _reserved,kind,count=struct.unpack_from('<HHH',ico)
    assert kind==1
    frames={}
    for i in range(count):
        w,h,_colors,_pad,planes,bits,length,offset=struct.unpack_from('<BBBBHHII',ico,6+i*16)
        frames[w or 256,h or 256]=ico[offset:offset+length]
    return frames

def image_from_payload(frame,size):
    # Reconstitute a one-entry ICO around exact resource bytes. PNG and DIB
    # payloads are accepted by Pillow's ICO decoder with their original alpha.
    payload=struct.pack('<HHHBBBBHHII',0,1,1,size%256,size%256,0,0,1,32,len(frame),22)+frame
    return Image.open(BytesIO(payload)).convert('RGBA')

def check_icon_identity(exe, expected_ico):
    expected=ico_frames(Path(expected_ico).read_bytes())
    directory=resources(Path(exe).read_bytes())
    groups=[]
    for group_id,langs in directory[14].items():
        raw=leaf(langs)
        _reserved,kind,count=struct.unpack_from('<HHH',raw)
        assert kind==1
        group={}
        for i in range(count):
            w,h,_colors,_pad,planes,bits,length,ident=struct.unpack_from('<BBBBHHIH',raw,6+i*14)
            frame=leaf(directory[3][ident])
            # NSIS reserves the larger of paired install/uninstall resource
            # slots. The group specifies the actual frame length; bytes after
            # that declared frame are slot padding and are not displayed.
            assert len(frame)>=length, (ident,length,len(frame))
            group[w or 256,h or 256]=frame[:length]
        groups.append((group_id,group))
    expected_sizes={(s,s) for s in CHECKED_SIZES}
    matching=[(gid,frames) for gid,frames in groups if expected_sizes.issubset(frames)]
    assert len(matching)==1, f'{exe}: unexpected icon groups {[(g, list(f)) for g,f in groups]}'
    group_id,frames=matching[0]
    for size in CHECKED_SIZES:
        key=(size,size)
        assert frames[key]==expected[key], (str(exe),size,sha(frames[key]),sha(expected[key]))
    return {'group':group_id,'expected_ico':Path(expected_ico).name,
            'frames':{str(s):sha(frames[s,s]) for s in CHECKED_SIZES}}, frames

def save_icon_sheet(out, entries):
    sizes=CHECKED_SIZES
    sheet=Image.new('RGB',(640,96*len(entries)),(18,28,40));draw=ImageDraw.Draw(sheet)
    for row,(name,frames) in enumerate(entries):
        draw.text((6,row*96+7),name,fill='white')
        for index,size in enumerate(sizes):
            x=180+index*75;y=row*96
            image=image_from_payload(frames[size,size],size)
            # Inspection sheet enlarges small source glyphs only. Independent
            # exact byte comparisons, not this enlarged image, establish identity.
            image=image.resize((48,48),Image.Resampling.NEAREST)
            sheet.paste(image,(x,y+24),image)
            draw.text((x,y+5),str(size),fill='white')
    sheet.save(out)

def validate_caption_frames(ico_dir):
    """Caption artwork is a byte-for-byte size subset of the approved app ICO."""
    app=ico_frames((ico_dir/'icon.ico').read_bytes())
    caption=ico_frames((ico_dir/'yd-caption.ico').read_bytes())
    assert set(caption)=={(s,s) for s in (16,20,24,32,48,64)}
    assert all(value==app[size] for size,value in caption.items())
    return {'caption_frames': {str(s[0]):sha(v) for s,v in caption.items()},
            'plain_app_frames_exact': True}


def caption_pixel_receipt(frame, ico_dir, dpi):
    """Judge only actual native pixels at the measured caption icon location.

    At 96 DPI LoadImage requests an exact 20px checked-in frame; other scales
    may use Windows icon resampling and are reported separately, not implied.
    The older package glyph and the uninstall variant are negative controls.
    """
    if dpi!=96:
        return {'result':'not-measured','reason':'frame matching limited to exact 96 DPI'}
    rgb=frame.convert('RGB')
    box=(16,10,36,30)
    assert rgb.width>=760 or rgb.width>100
    bg=rgb.getpixel((8,20))
    assert bg==(13,20,32), ('not custom dark caption', bg)
    actual=rgb.crop(box)
    def rendered_icon(name,size):
        payload=ico_frames((ico_dir/name).read_bytes())[size,size]
        layer=image_from_payload(payload,size)
        if size!=20:
            layer=layer.resize((20,20),Image.Resampling.LANCZOS)
        base=Image.new('RGBA',(20,20),bg+(255,))
        base.alpha_composite(layer)
        return base.convert('RGB')
    def distance(expected):
        colors=[(a,b) for a,b in zip(actual.getdata(),expected.getdata())
                if max(abs(x-y) for x,y in zip(a,bg))>24 or
                   max(abs(x-y) for x,y in zip(b,bg))>24]
        if not colors:return 255.
        return sum(abs(x-y) for a,b in colors for x,y in zip(a,b))/(3*len(colors))
    plain=distance(rendered_icon('yd-caption.ico',20))
    installer=distance(rendered_icon('yd-installer.ico',20))
    uninstaller=distance(rendered_icon('yd-uninstaller.ico',20))
    return {'result':'pass' if plain<18 and plain+.01<.75*min(installer,uninstaller) else 'fail',
            'window_crop_px':box,'plain_rgb_mae':round(plain,3),
            'setup_package_rgb_mae':round(installer,3),'uninstall_package_rgb_mae':round(uninstaller,3),
            'expected_frame_sha256':sha(ico_frames((ico_dir/'yd-caption.ico').read_bytes())[20,20])}


def failure_card_disclosure_pixels(collapsed, expanded, collapsed_again, dpi):
    """Use a clear sample area outside the diagnostic edit's right boundary."""
    if dpi!=96:
        return {'result':'not-measured','reason':'native exact 96 DPI sample only'}
    a,b,c=(im.convert('RGB') for im in (collapsed,expanded,collapsed_again))
    assert a.size==b.size==c.size
    body=a.height-40-72
    x,y=round(a.width*.935),40+round(body*.87)
    observed=[im.getpixel((x,y)) for im in (a,b,c)]
    expected=[(13,20,32),(19,30,45),(13,20,32)]
    return {'result':'pass' if observed==expected else 'fail',
            'sample_px':[x,y],'closed_open_closed_rgb':observed,'expected_rgb':expected}
