"""Independent native screenshot matching for real provider artwork.

No DOM inspection, bridge injection, generated thumbnail, or app metadata
substitution. Fetch a permitted provider API image under the same official
origin and policy, then compare actual desktop pixels, not AX label claims.
"""
from io import BytesIO
from hashlib import sha256
import json
from urllib.parse import urlencode,urlsplit,urlunsplit
from urllib.request import build_opener,Request,HTTPRedirectHandler
from urllib.error import URLError,HTTPError
from PIL import Image,ImageChops,ImageStat

MAX_IMAGE=1<<20
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def opener():return build_opener(NoRedirect())
def get_json(url):
    with opener().open(Request(url,headers={'Accept':'application/json','User-Agent':'YouWantDownload/0.6.2 (https://github.com/kavianpcx/You-Want-Download)'}),timeout=15) as result:
        body=result.read((2<<20)+1)
        if result.status!=200 or len(body)>2<<20:raise ValueError('Provider metadata response exceeded bounds')
        return json.loads(body)
def image_from_url(raw,provider):
    u=urlsplit(raw)
    if (u.scheme!='https' or u.username or u.password or u.fragment or u.port is not None):raise ValueError('Unexpected public artwork URL')
    if provider=='commons':
        if u.netloc not in ('upload.wikimedia.org','thumb.wikimedia.org'):raise ValueError('Unexpected Commons artwork origin')
        if not u.path.startswith('/wikipedia/commons/thumb/c/c4/Big_buck_bunny_ecu.ogv/') or '/' in u.path.split('Big_buck_bunny_ecu.ogv/',1)[1]:raise ValueError('Artwork does not belong to exact clip')
        if u.query not in ('','utm_source=commons.wikimedia.org&utm_campaign=imageinfo','utm_campaign=imageinfo&utm_source=commons.wikimedia.org'):raise ValueError('Unexpected artwork query')
        raw=urlunsplit((u.scheme,u.netloc,u.path,'',''))
    elif provider=='spotify':
        host=u.hostname
        if not host or not (host=='scdn.co' or host.endswith('.scdn.co') or host=='spotifycdn.com' or host.endswith('.spotifycdn.com')):raise ValueError('Unexpected Spotify artwork CDN')
        # Never retain URL values in reports; signed/private URLs are excluded
        # rather than replayed for this independent metadata test.
        if u.query:raise ValueError('Artwork URL has private or signed query')
    else:raise ValueError('Unknown official provider')
    with opener().open(Request(raw,headers={'Accept':'image/png,image/jpeg','User-Agent':'YouWantDownload/0.6.2 (https://github.com/kavianpcx/You-Want-Download)'}),timeout=12) as result:
        b=result.read(MAX_IMAGE+1)
        if result.status!=200 or len(b)>MAX_IMAGE:raise ValueError('Provider image response exceeded bounds')
    im=Image.open(BytesIO(b))
    if im.format not in ('JPEG','PNG') or min(im.size)<1 or max(im.size)>2048:raise ValueError('Provider artwork type or dimensions unsupported')
    im.load()
    return im.convert('RGB'),{'bytes':len(b),'sha256':sha256(b).hexdigest(),'decoded_px':list(im.size),'decoded_type':im.format or Image.open(BytesIO(b)).format,'origin':u.hostname}
def commons_poster():
    api='https://commons.wikimedia.org/w/api.php?'+urlencode({'action':'query','format':'json','formatversion':'2','prop':'videoinfo','viprop':'url|size|mime|thumbmime','viurlwidth':'384','titles':'File:Big_buck_bunny_ecu.ogv','vilimit':'1'})
    page=get_json(api)['query']['pages'][0]
    assert page['pageid']==10095188 and page['title']=='File:Big buck bunny ecu.ogv'
    vi=page['videoinfo'][0]
    assert vi['size']==285750 and vi['thumbmime'] in ('image/jpeg','image/png')
    im,receipt=image_from_url(vi['thumburl'],'commons')
    receipt.update(pageid=page['pageid'],title=page['title'],declared_px=[vi['thumbwidth'],vi['thumbheight']],provider='Wikimedia Commons',attribution='(c) copyright Blender Foundation | www.bigbuckbunny.org; CC BY 3.0 https://creativecommons.org/licenses/by/3.0/')
    return im,receipt

def actual_visible_art_match(window,source,title_rect,kind='video'):
    """Find a contiguous high-similarity interior of the actual provider bitmap.

    Search is limited to the media identity region established by a genuine
    title control. A neutral glyph cannot pass. Resize exact source at
    plausible native sizes, sample a grid of 8x8 averaged RGB patch cells
    and then verify the candidate at exact output-pixel coordinates. Rounded
    corner pixels are excluded; nothing is pasted into the screenshot.
    """
    frame=window.rectangle();actual=window.capture_as_image().convert('RGB')
    # Convert UIA physical screen coordinates to capture-local, accounting for
    # native outer frame; title identifies the vertical search band, not an
    # assumed poster position. Include both sides for platform layout.
    y0=max(0,title_rect.top-frame.top-56);y1=min(actual.height,title_rect.bottom-frame.top+152)
    x0=max(0,title_rect.left-frame.left-270);x1=min(actual.width,title_rect.right-frame.left+270)
    region=actual.crop((x0,y0,x1,y1))
    # Search a 4px lattice at all actual preferred widths ± OS border/scaling
    # variations. We don't assert size from desired CSS; record matched pixels.
    scale=4
    small=region.resize((max(1,region.width//scale),max(1,region.height//scale)),Image.Resampling.BOX)
    ref_ratio=source.width/source.height
    widths=range(60,225,4) if kind=='video' else range(52,149,4)
    best=None
    for width in widths:
        height=max(1,round(width/ref_ratio))
        dw=max(1,round(width/scale));dh=max(1,round(height/scale))
        if min(dw,dh)<8 or dw>=small.width or dh>=small.height:continue
        tile=source.resize((dw,dh),Image.Resampling.BOX)
        # Compare middle pixels only, so radius and border don't bias result.
        a=max(1,dw//8);b=max(1,dh//8);ref=tile.crop((a,b,dw-a,dh-b))
        points=[(int((ref.width-1)*j/4),int((ref.height-1)*i/4)) for i in range(5) for j in range(5)]
        rp=[ref.getpixel(pt) for pt in points];sp=small.load()
        for dy in range(small.height-dh+1):
            for dx in range(small.width-dw+1):
                coarse=sum(abs(v[c]-sp[dx+a+px,dy+b+py][c]) for (px,py),v in zip(points,rp) for c in range(3))/75
                if best is not None and coarse>=best[0]:continue
                best=(coarse,dx,dy,dw,dh)
    if best is None:return {'matched':False,'reason':'No feasible visible art rectangle'}
    coarse,dx,dy,dw,dh=best
    # Re-evaluate the full area at actual physical pixel coordinates. Do not
    # scale the screenshot; only resize the reference to compare composition.
    rw=dw*scale;rh=dh*scale
    x=x0+dx*scale;y=y0+dy*scale
    score=None
    for w in range(rw-3,rw+4):
        for h in range(rh-3,rh+4):
            if w<=0 or h<=0:continue
            ref=source.resize((w,h),Image.Resampling.LANCZOS)
            ax=max(3,w//10);ay=max(3,h//10);roi=ref.crop((ax,ay,w-ax,h-ay))
            for ox in range(-3,4):
                for oy in range(-3,4):
                    left=x+ox;top=y+oy
                    if left<0 or top<0 or left+w>actual.width or top+h>actual.height:continue
                    crop=actual.crop((left+ax,top+ay,left+w-ax,top+h-ay))
                    metric=sum(ImageStat.Stat(ImageChops.difference(roi,crop)).mean)/3
                    if score is None or metric<score[0]:score=(metric,left,top,w,h)
    if score is None:return {'matched':False,'reason':'No actual pixel rectangle with comparable art','coarse_mae':coarse}
    mae,left,top,w,h=score
    return {'matched':mae<=17 and coarse<=26,'actual_capture_rect_px':[left,top,left+w,top+h],
            'actual_visible_art_px':[w,h],'interior RGB mean absolute error':round(mae,3),'coarse_mae':round(coarse,3),
            'matching_method':'independent provider bitmap against actual unmodified native window screenshot; no synthesized art'}
