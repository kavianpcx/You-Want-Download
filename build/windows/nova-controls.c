/* Native presentation only. Keep BUTTON windows, text, styles, notifications,
   tabindex, check state and stock MSAA/UIA providers intact. */
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#define _UNICODE
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <commctrl.h>

#pragma comment(linker, "/EXPORT:NovaStyle=_NovaStyle@8")
#pragma comment(linker, "/EXPORT:NovaDisplayPath=_NovaDisplayPath@8")
#pragma comment(linker, "/EXPORT:NovaCopyText=_NovaCopyText@8")
#pragma comment(linker, "/EXPORT:NovaCaptionIcon=_NovaCaptionIcon@8")

/* Keep the EDIT control native/selectable; simply supply a width-fit display
   string. The complete original path is retained by NSIS and copied explicitly.
   The GDI font measurement uses the real DPI/font and never truncates a
   UTF-16 surrogate pair. */
int WINAPI NovaDisplayPath(HWND w, LPCWSTR path) {
    int length, available, left, right;
    SIZE measured;
    RECT rect;
    HDC dc;
    HGDIOBJ oldFont;
    WCHAR *display;
    DWORD margins;
    if(!IsWindow(w)||!path)return 0;
    length=lstrlenW(path);
    if(length<1||length>32767)return 0;
    if(!GetClientRect(w,&rect))return 0;
    margins=(DWORD)SendMessageW(w,EM_GETMARGINS,0,0);
    available=rect.right-rect.left-LOWORD(margins)-HIWORD(margins)-2;
    if(available<=0)return 0;
    dc=GetDC(w); if(!dc)return 0;
    oldFont=SelectObject(dc,(HGDIOBJ)SendMessageW(w,WM_GETFONT,0,0));
    if(!GetTextExtentPoint32W(dc,path,length,&measured)||measured.cx<=available||length<5) {
        if(oldFont)SelectObject(dc,oldFont);
        ReleaseDC(w,dc);
        return SetWindowTextW(w,path);
    }
    display=(WCHAR*)HeapAlloc(GetProcessHeap(),0,((SIZE_T)length+1)*sizeof(WCHAR));
    if(!display){if(oldFont)SelectObject(dc,oldFont);ReleaseDC(w,dc);return 0;}
    /* Allocate a little more room for the end (usually the chosen folder). */
    left=(length-1)/3;right=left+1;
    while(left>=3&&right<length-1) {
        int suffix,displayLen;
        if(left>0&&path[left-1]>=0xD800&&path[left-1]<=0xDBFF)--left;
        if(path[right]>=0xDC00&&path[right]<=0xDFFF)++right;
        suffix=length-right;
        CopyMemory(display,path,(SIZE_T)left*sizeof(WCHAR));
        display[left]=0x2026;
        CopyMemory(display+left+1,path+right,(SIZE_T)(suffix+1)*sizeof(WCHAR));
        displayLen=left+1+suffix;
        if(GetTextExtentPoint32W(dc,display,displayLen,&measured)&&measured.cx<=available){
            SetWindowTextW(w,display);
            HeapFree(GetProcessHeap(),0,display);
            if(oldFont)SelectObject(dc,oldFont);
            ReleaseDC(w,dc);
            return 1;
        }
        if(left>(length-right)/2&&left>3)--left;else ++right;
    }
    HeapFree(GetProcessHeap(),0,display);
    if(oldFont)SelectObject(dc,oldFont);
    ReleaseDC(w,dc);
    /* Very narrow high-DPI layouts keep the full native selectable value and
       horizontal keyboard scrolling, without introducing visible scrollbars. */
    return SetWindowTextW(w,path);
}

/* Exact Unicode clipboard data, invoked only by a user click. */
int WINAPI NovaCopyText(HWND owner,LPCWSTR value) {
    SIZE_T size;
    HGLOBAL memory;
    void *ptr;
    int success=0;
    if(!value)return 0;
    size=((SIZE_T)lstrlenW(value)+1)*sizeof(WCHAR);
    memory=GlobalAlloc(GMEM_MOVEABLE,size);if(!memory)return 0;
    ptr=GlobalLock(memory);if(!ptr){GlobalFree(memory);return 0;}
    CopyMemory(ptr,value,size);GlobalUnlock(memory);
    if(OpenClipboard(owner)){
        if(EmptyClipboard()&&SetClipboardData(CF_UNICODETEXT,memory)){
            success=1;memory=NULL;
        }
        CloseClipboard();
    }
    if(memory)GlobalFree(memory);
    return success;
}

enum { SECONDARY, PRIMARY, DESTRUCTIVE, CHECKBOX };
#define HOVER 0x100u
static int px(int n, int dpi) { return MulDiv(n,dpi,96); }
static void panel(HDC dc, RECT r, COLORREF fill, COLORREF line, int radius) {
    HBRUSH b=CreateSolidBrush(fill);
    HPEN p=CreatePen(PS_SOLID,1,line);
    HGDIOBJ ob=SelectObject(dc,b), op=SelectObject(dc,p);
    RoundRect(dc,r.left,r.top,r.right,r.bottom,radius,radius);
    SelectObject(dc,op); SelectObject(dc,ob); DeleteObject(p); DeleteObject(b);
}
/* The card is drawn into the page background, not into a visible
   overlapping sibling. The hidden marker is geometry only; never a hit target.
   Explicitly clip every live child before painting the background. */
static void paintCard(HWND page,HDC dc,HWND marker) {
    RECT card,childRect;
    HWND child;
    int saved;
    if(!IsWindow(marker)||!GetWindowRect(marker,&card))return;
    MapWindowPoints(NULL,page,(POINT*)&card,2);
    /* Only the engine's actual log visibility expands the progress card.
       The installer layout stays fixed; no artificial progress waiting. */
    {
        HWND log=GetDlgItem(page,1016),details=GetDlgItem(page,1027);
        RECT button;
        if(log&&details&&!IsWindowVisible(log)&&IsWindowVisible(details)&&GetWindowRect(details,&button)) {
            MapWindowPoints(NULL,page,(POINT*)&button,2);
            card.bottom=min(card.bottom,button.bottom+px(20,GetDeviceCaps(dc,LOGPIXELSX)));
        }
    }
    saved=SaveDC(dc);
    if(!saved)return;
    for(child=GetWindow(page,GW_CHILD);child;child=GetWindow(child,GW_HWNDNEXT)) {
        if(child!=marker&&IsWindowVisible(child)&&GetWindowRect(child,&childRect)) {
            MapWindowPoints(NULL,page,(POINT*)&childRect,2);
            ExcludeClipRect(dc,childRect.left,childRect.top,childRect.right,childRect.bottom);
        }
    }
    panel(dc,card,RGB(19,30,45),RGB(41,57,77),px(24,GetDeviceCaps(dc,LOGPIXELSX)));
    RestoreDC(dc,saved);
}
static LRESULT CALLBACK cardParent(HWND w,UINT msg,WPARAM wp,LPARAM lp,UINT_PTR token,DWORD_PTR marker) {
    if(msg==WM_ERASEBKGND) {
        DefSubclassProc(w,msg,wp,lp);
        paintCard(w,(HDC)wp,(HWND)marker);
        return 1;
    }
    if(msg==WM_PAINT) {
        LRESULT r=DefSubclassProc(w,msg,wp,lp);
        HDC dc=GetDC(w);
        if(dc){paintCard(w,dc,(HWND)marker);ReleaseDC(w,dc);}
        return r;
    }
    if(msg==WM_COMMAND&&LOWORD(wp)==1027) {
        LRESULT r=DefSubclassProc(w,msg,wp,lp);
        InvalidateRect(w,NULL,TRUE);
        return r;
    }
    if(msg==WM_NCDESTROY)RemoveWindowSubclass(w,cardParent,token);
    return DefSubclassProc(w,msg,wp,lp);
}
static COLORREF controlBackground(HWND w) {
    HWND parent=GetParent(w);
    DWORD_PTR marker=0;
    RECT r,card;
    if(GetWindowSubclass(parent,cardParent,2,&marker)&&GetWindowRect((HWND)marker,&card)
        &&GetWindowRect(w,&r)&&r.left>=card.left&&r.top>=card.top&&r.right<=card.right&&r.bottom<=card.bottom)
        return RGB(19,30,45);
    return GetAncestor(w,GA_ROOT)==parent?RGB(19,30,45):RGB(13,20,32);
}
static int prepareCard(HWND marker) {
    HWND page=GetParent(marker);
    ShowWindow(marker,SW_HIDE);
    if(!SetWindowSubclass(page,cardParent,2,(DWORD_PTR)marker))return 0;
    InvalidateRect(page,NULL,TRUE);
    return 1;
}
/* Real EDIT HWND and provider remain unchanged. Single native border and
   native editing semantics, with no imitation window overlay. */
static void paintEditBorder(HWND w) {
    HDC dc=GetWindowDC(w);
    RECT r;
    HBRUSH brush;
    if(!dc)return;
    GetWindowRect(w,&r);
    OffsetRect(&r,-r.left,-r.top);
    brush=CreateSolidBrush(GetFocus()==w?RGB(134,181,255):RGB(41,57,77));
    if(brush){FrameRect(dc,&r,brush);DeleteObject(brush);}
    ReleaseDC(w,dc);
}
static LRESULT CALLBACK editControl(HWND w,UINT msg,WPARAM wp,LPARAM lp,UINT_PTR token,DWORD_PTR data) {
    (void)data;
    if(msg==WM_NCDESTROY)RemoveWindowSubclass(w,editControl,token);
    if(msg==WM_NCPAINT||msg==WM_SETFOCUS||msg==WM_KILLFOCUS) {
        LRESULT r=DefSubclassProc(w,msg,wp,lp);
        paintEditBorder(w);
        return r;
    }
    return DefSubclassProc(w,msg,wp,lp);
}
static int prepareEdit(HWND w) {
    if(!SetWindowSubclass(w,editControl,1,0))return 0;
    SetWindowLongPtrW(w,GWL_EXSTYLE,GetWindowLongPtrW(w,GWL_EXSTYLE)&~WS_EX_CLIENTEDGE);
    SetWindowLongPtrW(w,GWL_STYLE,GetWindowLongPtrW(w,GWL_STYLE)|WS_BORDER);
    SetWindowPos(w,NULL,0,0,0,0,SWP_NOMOVE|SWP_NOSIZE|SWP_NOZORDER|SWP_NOACTIVATE|SWP_FRAMECHANGED);
    return 1;
}
static void paint(HWND w,HDC dc,UINT_PTR kind,DWORD_PTR data) {
    RECT r, tr, focus; WCHAR title[512];
    int dpi=GetDeviceCaps(dc,LOGPIXELSX);
    int check=kind==CHECKBOX, rtl=(GetWindowLongPtrW(w,GWL_EXSTYLE)&WS_EX_LAYOUTRTL)!=0;
    int enabled=IsWindowEnabled(w), focused=GetFocus()==w;
    UINT ui=(UINT)SendMessageW(w,WM_QUERYUISTATE,0,0);
    UINT state=(UINT)SendMessageW(w,BM_GETSTATE,0,0);
    COLORREF fg=RGB(241,245,249), bg=RGB(25,38,56), border=RGB(69,88,113);
    GetClientRect(w,&r); tr=r; focus=r;
    {
        HBRUSH base=CreateSolidBrush(controlBackground(w));
        FillRect(dc,&r,base); DeleteObject(base);
    }
    if (!enabled) { bg=RGB(27,38,54); border=RGB(68,79,95);fg=RGB(150,162,179); }
    else if (kind==PRIMARY) {
        bg=state&BST_PUSHED?RGB(35,81,170):data&HOVER?RGB(48,103,214):RGB(41,96,203);
        border=bg;
    } else if (kind==DESTRUCTIVE) {
        bg=state&BST_PUSHED?RGB(134,49,61):data&HOVER?RGB(173,57,72):RGB(151,52,66);
        border=bg;
    } else if (state&BST_PUSHED) bg=RGB(30,48,74);
    else if (data&HOVER) bg=RGB(33,50,73);
    if(focused)border=RGB(157,195,255);
    if(check) {
        RECT box; int size=px(17,dpi);
        box.left=rtl?r.right-size-px(4,dpi):px(4,dpi);
        box.right=box.left+size;
        box.top=(r.bottom-size)/2;box.bottom=box.top+size;
        if ((state&3)==BST_CHECKED && enabled) {bg=RGB(41,96,203);if(!focused)border=RGB(105,162,255);}
        panel(dc,box,bg,border,px(6,dpi));
        if((state&3)==BST_CHECKED) {
            HPEN pen=CreatePen(PS_SOLID,px(2,dpi),fg); HGDIOBJ old=SelectObject(dc,pen);
            MoveToEx(dc,box.left+px(4,dpi),box.top+px(8,dpi),NULL);
            LineTo(dc,box.left+px(7,dpi),box.top+px(11,dpi));
            LineTo(dc,box.left+px(13,dpi),box.top+px(5,dpi));
            SelectObject(dc,old);DeleteObject(pen);
        }
        if(rtl)tr.right=box.left-px(8,dpi);else tr.left=box.right+px(8,dpi);
        focus=box; InflateRect(&focus,px(3,dpi),px(3,dpi));
    } else {
        panel(dc,r,bg,border,px(15,dpi));
        InflateRect(&tr,-px(8,dpi),0);
        InflateRect(&focus,-px(4,dpi),-px(4,dpi));
    }
    GetWindowTextW(w,title,ARRAYSIZE(title));
    {
        HFONT font=(HFONT)SendMessageW(w,WM_GETFONT,0,0);
        HGDIOBJ old=font?SelectObject(dc,font):NULL;
        SetBkMode(dc,TRANSPARENT); SetTextColor(dc,fg);
        DrawTextW(dc,title,-1,&tr,DT_SINGLELINE|DT_VCENTER|DT_END_ELLIPSIS|
                (check?(rtl?DT_RIGHT:DT_LEFT):DT_CENTER)|(ui&UISF_HIDEACCEL?DT_HIDEPREFIX:0));
        if(old)SelectObject(dc,old);
    }
    if(focused && !(ui&UISF_HIDEFOCUS)) {
        if(check) {
            HPEN pen=CreatePen(PS_SOLID,1,RGB(157,195,255));
            HGDIOBJ old_pen=SelectObject(dc,pen);
            HGDIOBJ old_brush=SelectObject(dc,GetStockObject(NULL_BRUSH));
            int radius=px(8,dpi);
            RoundRect(dc,focus.left,focus.top,focus.right,focus.bottom,radius,radius);
            SelectObject(dc,old_brush);SelectObject(dc,old_pen);DeleteObject(pen);
        }
    }
}
static LRESULT CALLBACK control(HWND w, UINT msg, WPARAM wp, LPARAM lp, UINT_PTR token, DWORD_PTR data) {
    UINT_PTR kind=data&3u;
    switch(msg) {
    case WM_MOUSEMOVE:
        if(!(data&HOVER)) {
            TRACKMOUSEEVENT t={sizeof(t),TME_LEAVE,w,0};
            TrackMouseEvent(&t);
            SetWindowSubclass(w,control,token,data|HOVER);
            InvalidateRect(w,NULL,FALSE);
        }
        break;
    case WM_MOUSELEAVE:
        SetWindowSubclass(w,control,token,data&~HOVER);
        InvalidateRect(w,NULL,FALSE);break;
    case WM_ERASEBKGND:return 1;
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc=BeginPaint(w,&ps);
        paint(w,dc,kind,data);
        EndPaint(w,&ps);return 0;
    }
    case WM_PRINTCLIENT:paint(w,(HDC)wp,kind,data);return 0;
    case WM_NCDESTROY:
        RemoveWindowSubclass(w,control,token);break;
    case WM_SETTEXT:case WM_SETFONT:case WM_SETFOCUS:case WM_KILLFOCUS:
    case WM_ENABLE:case BM_SETSTYLE: {
        /* BUTTON may draw its stock frame synchronously on enable changes.
           Keep the notification and paired native state; repaint our actual
           disabled/enabled state before the next page frame is presented. */
        LRESULT r=DefSubclassProc(w,msg,wp,lp);
        RedrawWindow(w,NULL,NULL,RDW_INVALIDATE|RDW_UPDATENOW);
        return r;
    }
    case BM_SETCHECK:case BM_SETSTATE:case WM_UPDATEUISTATE:
    case WM_LBUTTONUP:case WM_LBUTTONDOWN:case WM_KEYUP:case WM_KEYDOWN:
    case WM_CAPTURECHANGED: {
        LRESULT r=DefSubclassProc(w,msg,wp,lp);
        InvalidateRect(w,NULL,FALSE);return r;
    }
    }
    return DefSubclassProc(w,msg,wp,lp);
}
/* Keep NSIS in charge of the real progress state and accessibility provider.
   Only paint the progress HWND differently; no animation clock or synthetic
   counter. A marquee style or invalid range is explicitly indeterminate. */
static void paintProgress(HWND w,HDC dc) {
    RECT r,track,fill,label;
    PBRANGE range={0,0};
    WCHAR title[32];
    const COLORREF accent=RGB(52,120,246), card=RGB(19,30,45);
    LRESULT pos=SendMessageW(w,PBM_GETPOS,0,0);
    int dpi=GetDeviceCaps(dc,LOGPIXELSX), h=px(8,dpi), percent=-1;
    HBRUSH base=CreateSolidBrush(card);
    GetClientRect(w,&r);
    if(base){FillRect(dc,&r,base);DeleteObject(base);}
    SendMessageW(w,PBM_GETRANGE,TRUE,(LPARAM)&range);
    if(!(GetWindowLongPtrW(w,GWL_STYLE)&PBS_MARQUEE) && range.iHigh>range.iLow &&
        pos>=range.iLow && pos<=range.iHigh)
        percent=(int)(((LONGLONG)pos-range.iLow)*100/((LONGLONG)range.iHigh-range.iLow));
    track=r;
    track.top=r.bottom>h ? r.bottom-h : 0;
    if(r.right>0&&r.bottom>0) {
        panel(dc,track,RGB(16,25,37),RGB(41,57,77),h);
        if(percent>0) {
            fill=track;
            fill.right=MulDiv(r.right,percent,100);
            if(fill.right>0) {
                int clip=SaveDC(dc);
                if(clip) {
                    IntersectClipRect(dc,track.left,track.top,fill.right,track.bottom);
                    panel(dc,track,accent,accent,h);
                    RestoreDC(dc,clip);
                }
            }
        }
    }
    if(r.bottom>=px(36,dpi)) {
        HFONT f=CreateFontW(-px(percent>=0?30:14,dpi),0,0,0,FW_SEMIBOLD,FALSE,FALSE,FALSE,
          DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,CLEARTYPE_QUALITY,DEFAULT_PITCH,L"Segoe UI");
        HGDIOBJ old=f?SelectObject(dc,f):NULL;
        if(percent>=0) wsprintfW(title,L"%d%%",percent);
        else lstrcpyW(title,L"In progress");
        SetBkMode(dc,TRANSPARENT);
        SetTextColor(dc,RGB(241,245,249));
        label=r; label.bottom=track.top-px(3,dpi);
        DrawTextW(dc,title,-1,&label,DT_SINGLELINE|DT_RIGHT|DT_VCENTER|DT_NOPREFIX);
        if(old)SelectObject(dc,old);
        if(f)DeleteObject(f);
    }
}
static void paintOutcome(HWND w,HDC dc,DWORD_PTR kind) {
    RECT r;
    int x,y,d,s;
    COLORREF accent=(kind==6)?RGB(54,201,139):RGB(240,100,112);
    HBRUSH bg=CreateSolidBrush(RGB(13,20,32));
    HPEN pen;
    HGDIOBJ old;
    GetClientRect(w,&r);
    if(bg){FillRect(dc,&r,bg);DeleteObject(bg);}
    d=min(r.right,r.bottom); x=(r.right-d)/2; y=(r.bottom-d)/2;
    if(d<=0)return;
    r.left=x; r.top=y; r.right=x+d; r.bottom=y+d;
    panel(dc,r,(kind==6)?RGB(21,51,48):RGB(54,33,45),(kind==6)?RGB(30,75,60):RGB(89,48,62),d);
    s=max(1,d/20); pen=CreatePen(PS_SOLID,s,accent); old=SelectObject(dc,pen);
    if(kind==6) {
        MoveToEx(dc,x+d*30/100,y+d*52/100,NULL);LineTo(dc,x+d*44/100,y+d*66/100);
        LineTo(dc,x+d*71/100,y+d*36/100);
    } else {
        MoveToEx(dc,x+d*50/100,y+d*31/100,NULL);LineTo(dc,x+d*50/100,y+d*56/100);
        MoveToEx(dc,x+d*50/100,y+d*66/100,NULL);LineTo(dc,x+d*50/100,y+d*71/100);
    }
    SelectObject(dc,old); DeleteObject(pen);
}
static void paintProgressOrOutcome(HWND w,HDC dc,DWORD_PTR role) {
    if(role==4)paintProgress(w,dc);
    else paintOutcome(w,dc,role);
}
static LRESULT CALLBACK progressControl(HWND w,UINT msg,WPARAM wp,LPARAM lp,UINT_PTR token,DWORD_PTR role) {
    switch(msg) {
    case WM_ERASEBKGND:return 1;
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc=BeginPaint(w,&ps);
        paintProgressOrOutcome(w,dc,role);
        EndPaint(w,&ps);
        return 0;
    }
    case WM_PRINTCLIENT:paintProgressOrOutcome(w,(HDC)wp,role);return 0;
    case WM_NCDESTROY:RemoveWindowSubclass(w,progressControl,token);break;
    case PBM_SETPOS: case PBM_DELTAPOS: case PBM_STEPIT: case PBM_SETRANGE: case PBM_SETRANGE32:
    case PBM_SETMARQUEE: case WM_STYLECHANGED: case WM_SIZE: {
        LRESULT result=DefSubclassProc(w,msg,wp,lp);
        InvalidateRect(w,NULL,FALSE);
        return result;
    }
    }
    return DefSubclassProc(w,msg,wp,lp);
}

/* The NSIS root remains the real dialog and continues to own the system
   menu and close/minimize behavior. Add native child HWNDs for its chrome. */
enum { NOVA_CAPTION=4700, NOVA_MINIMIZE=4701, NOVA_CLOSE=4702 };
static const WCHAR captionIconProperty[]=L"YWD.Nova.CaptionIcon";
static int captionDpi(HWND w) {
    HDC dc=GetDC(w);
    int dpi=dc?GetDeviceCaps(dc,LOGPIXELSX):96;
    if(dc)ReleaseDC(w,dc);
    return dpi>0?dpi:96;
}
static void captionPaint(HWND w,HDC dc,DWORD_PTR data) {
    RECT r,tr;
    int dpi=GetDeviceCaps(dc,LOGPIXELSX), id=GetDlgCtrlID(w), x,y;
    HWND root=GetParent(w);
    COLORREF background=RGB(13,20,32), color=RGB(241,245,249);
    HBRUSH b;
    GetClientRect(w,&r);
    if(id!=NOVA_CAPTION) {
        UINT state=(UINT)SendMessageW(w,BM_GETSTATE,0,0);
        if(state&BST_PUSHED)background=id==NOVA_CLOSE?RGB(154,48,66):RGB(38,59,86);
        else if(data&HOVER)background=id==NOVA_CLOSE?RGB(133,40,58):RGB(26,42,62);
    }
    b=CreateSolidBrush(background);
    if(b){FillRect(dc,&r,b);DeleteObject(b);}
    if(id==NOVA_CAPTION) {
        WCHAR title[160];
        HICON icon=(HICON)GetPropW(w,captionIconProperty);
        HFONT font=CreateFontW(-px(12,dpi),0,0,0,FW_MEDIUM,FALSE,FALSE,FALSE,
          DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,CLEARTYPE_QUALITY,DEFAULT_PITCH,L"Segoe UI");
        HGDIOBJ old=font?SelectObject(dc,font):NULL;
        if(!icon)icon=(HICON)SendMessageW(root,WM_GETICON,ICON_SMALL2,0);
        if(!icon)icon=(HICON)GetClassLongPtrW(root,GCLP_HICONSM);
        if(!icon)icon=(HICON)SendMessageW(root,WM_GETICON,ICON_BIG,0);
        if(icon)DrawIconEx(dc,px(16,dpi),(r.bottom-px(20,dpi))/2,icon,px(20,dpi),px(20,dpi),0,NULL,DI_NORMAL);
        GetWindowTextW(root,title,ARRAYSIZE(title));
        SetBkMode(dc,TRANSPARENT); SetTextColor(dc,color);
        tr=r; tr.left=px(icon?44:16,dpi); tr.right-=px(12,dpi);
        DrawTextW(dc,title,-1,&tr,DT_LEFT|DT_VCENTER|DT_SINGLELINE|DT_END_ELLIPSIS|DT_NOPREFIX);
        if(old)SelectObject(dc,old);
        if(font)DeleteObject(font);
    } else {
        HPEN pen=CreatePen(PS_SOLID,max(1,px(1,dpi)),color);
        HGDIOBJ old=SelectObject(dc,pen);
        int d=max(4,px(5,dpi));
        x=r.right/2; y=r.bottom/2;
        if(id==NOVA_CLOSE) {
            MoveToEx(dc,x-d,y-d,NULL);LineTo(dc,x+d+1,y+d+1);
            MoveToEx(dc,x+d,y-d,NULL);LineTo(dc,x-d-1,y+d+1);
        } else {
            MoveToEx(dc,x-d,y+px(2,dpi),NULL);LineTo(dc,x+d+1,y+px(2,dpi));
        }
        SelectObject(dc,old); DeleteObject(pen);
        if(GetFocus()==w && !(SendMessageW(w,WM_QUERYUISTATE,0,0)&UISF_HIDEFOCUS)) {
            InflateRect(&r,-px(4,dpi),-px(4,dpi));
            DrawFocusRect(dc,&r);
        }
    }
}
static LRESULT CALLBACK captionChild(HWND w,UINT msg,WPARAM wp,LPARAM lp,UINT_PTR token,DWORD_PTR data) {
    switch(msg) {
    case WM_MOUSEMOVE:
        if(!(data&HOVER)) {
            TRACKMOUSEEVENT t={sizeof(t),TME_LEAVE,w,0};
            TrackMouseEvent(&t);
            SetWindowSubclass(w,captionChild,token,data|HOVER);
            InvalidateRect(w,NULL,FALSE);
        }
        break;
    case WM_MOUSELEAVE:
        SetWindowSubclass(w,captionChild,token,data&~HOVER);
        InvalidateRect(w,NULL,FALSE);
        break;
    case WM_NCHITTEST:
        if(GetDlgCtrlID(w)==NOVA_CAPTION)return HTTRANSPARENT;
        break;
    case WM_ERASEBKGND:return 1;
    case WM_PAINT: {
        PAINTSTRUCT ps; HDC dc=BeginPaint(w,&ps);
        captionPaint(w,dc,data); EndPaint(w,&ps);return 0;
    }
    case WM_PRINTCLIENT:captionPaint(w,(HDC)wp,data);return 0;
    case WM_NCDESTROY: {
        HICON icon=(HICON)RemovePropW(w,captionIconProperty);
        if(icon)DestroyIcon(icon);
        RemoveWindowSubclass(w,captionChild,token);
        break;
    }
    case WM_SETFOCUS:case WM_KILLFOCUS:case WM_ENABLE:case WM_UPDATEUISTATE:
    case BM_SETSTATE:case WM_LBUTTONUP:case WM_LBUTTONDOWN:
    case WM_KEYUP:case WM_KEYDOWN:case WM_CAPTURECHANGED: {
        LRESULT r=DefSubclassProc(w,msg,wp,lp);
        InvalidateRect(w,NULL,FALSE);return r;
    }
    }
    return DefSubclassProc(w,msg,wp,lp);
}
/* The caption uses the same plain approved Y mark on both workflows.
   Keep the package-specific PE/group icons and Windows taskbar identity
   unchanged. The native high-contrast fallback never enters this path. */
int WINAPI NovaCaptionIcon(HWND root,LPCWSTR path) {
    HWND caption=GetDlgItem(root,NOVA_CAPTION);
    HICON icon,old;
    int size;
    if(!IsWindow(caption)||!path)return 0;
    size=px(20,captionDpi(caption));
    icon=(HICON)LoadImageW(NULL,path,IMAGE_ICON,size,size,LR_LOADFROMFILE);
    if(!icon)return 0;
    old=(HICON)GetPropW(caption,captionIconProperty);
    if(!SetPropW(caption,captionIconProperty,icon)){DestroyIcon(icon);return 0;}
    if(old)DestroyIcon(old);
    InvalidateRect(caption,NULL,FALSE);
    return 1;
}
static void captionLayout(HWND w) {
    RECT r;
    int dpi=captionDpi(w), h=px(40,dpi), b=px(46,dpi);
    UINT flags=SWP_NOACTIVATE|SWP_SHOWWINDOW;
    GetClientRect(w,&r);
    SetWindowPos(GetDlgItem(w,NOVA_CAPTION),HWND_TOP,0,0,max(0,r.right-b*2),h,flags);
    SetWindowPos(GetDlgItem(w,NOVA_MINIMIZE),HWND_TOP,max(0,r.right-b*2),0,b,h,flags);
    SetWindowPos(GetDlgItem(w,NOVA_CLOSE),HWND_TOP,max(0,r.right-b),0,b,h,flags);
}
static LRESULT CALLBACK captionRoot(HWND w,UINT msg,WPARAM wp,LPARAM lp,UINT_PTR token,DWORD_PTR data) {
    (void)data;
    switch(msg) {
    case WM_NCCALCSIZE:
    case WM_NCPAINT:
        if(!IsIconic(w))return 0;
        break;
    case WM_NCACTIVATE:
        if(!IsIconic(w))return TRUE;
        break;
    case WM_NCHITTEST: {
        RECT r;
        POINT p={(SHORT)LOWORD(lp),(SHORT)HIWORD(lp)};
        int dpi=captionDpi(w);
        ScreenToClient(w,&p);GetClientRect(w,&r);
        if(p.x>=0&&p.x<r.right&&p.y>=0&&p.y<r.bottom) {
            if(p.y<px(40,dpi)&&p.x<r.right-px(92,dpi))return HTCAPTION;
            return HTCLIENT;
        }
        break;
    }
    case WM_NCLBUTTONDBLCLK:
        if(wp==HTCAPTION)return 0; /* The fixed dialog never maximizes. */
        break;
    case WM_NCRBUTTONUP:
        if(wp==HTCAPTION) {
            HMENU menu=GetSystemMenu(w,FALSE);
            UINT cmd=menu?TrackPopupMenu(menu,TPM_RETURNCMD|TPM_RIGHTBUTTON,
                         (SHORT)LOWORD(lp),(SHORT)HIWORD(lp),0,w,NULL):0;
            if(cmd)PostMessageW(w,WM_SYSCOMMAND,cmd,0);
            return 0;
        }
        break;
    case WM_COMMAND:
        if(HIWORD(wp)==BN_CLICKED && lp &&
           (LOWORD(wp)==NOVA_MINIMIZE||LOWORD(wp)==NOVA_CLOSE) &&
           (HWND)lp==GetDlgItem(w,LOWORD(wp))) {
            PostMessageW(w,WM_SYSCOMMAND,LOWORD(wp)==NOVA_CLOSE?SC_CLOSE:SC_MINIMIZE,0);
            return 0;
        }
        break;
    case WM_SIZE:case WM_WINDOWPOSCHANGED: {
        LRESULT r=DefSubclassProc(w,msg,wp,lp);
        if(!IsIconic(w))captionLayout(w);
        return r;
    }
    case WM_NCDESTROY:RemoveWindowSubclass(w,captionRoot,token);break;
    }
    return DefSubclassProc(w,msg,wp,lp);
}
static int prepareCaption(HWND w) {
    HWND h[3];
    RECT oldClient,oldWindow;
    int i;
    const DWORD button=WS_CHILD|WS_TABSTOP|BS_PUSHBUTTON;
    UINT f=SWP_NOACTIVATE|SWP_NOZORDER|SWP_FRAMECHANGED;
    if(GetDlgItem(w,NOVA_CAPTION))return 1;
    if(!GetClientRect(w,&oldClient)||!GetWindowRect(w,&oldWindow)||
       oldClient.right<=0||oldClient.bottom<=0)return 0;
    h[0]=CreateWindowExW(0,L"Static",L"",WS_CHILD,0,0,0,0,w,(HMENU)(INT_PTR)NOVA_CAPTION,NULL,NULL);
    h[1]=CreateWindowExW(0,L"Button",L"Minimize",button,0,0,0,0,w,(HMENU)(INT_PTR)NOVA_MINIMIZE,NULL,NULL);
    h[2]=CreateWindowExW(0,L"Button",L"Close window",button,0,0,0,0,w,(HMENU)(INT_PTR)NOVA_CLOSE,NULL,NULL);
    for(i=0;i<3;i++)if(!h[i]||!SetWindowSubclass(h[i],captionChild,1,0))goto fail;
    if(!SetWindowSubclass(w,captionRoot,1,0))goto fail;
    /* Save the pre-existing logical client geometry, not the old dialog's
       outer size: the custom caption consumes part of that same client. */
    if(!SetWindowPos(w,NULL,oldWindow.left+(oldWindow.right-oldWindow.left-oldClient.right)/2,
          oldWindow.top+(oldWindow.bottom-oldWindow.top-oldClient.bottom)/2,
          oldClient.right,oldClient.bottom,f)) {
        RemoveWindowSubclass(w,captionRoot,1);
        goto fail;
    }
    captionLayout(w);
    return 1;
fail:
    for(i=0;i<3;i++)if(h[i])DestroyWindow(h[i]);
    return 0;
}

/* There is no legitimate Back action on any of YWD's three wizard states.
   NSIS retains the legacy HWND and can call ShowWindow during its automatic
   transition into the terminal custom page. Block visibility before it is
   applied rather than racing the next page callback or delaying the engine. */
static LRESULT CALLBACK unusedBack(HWND w,UINT msg,WPARAM wp,LPARAM lp,UINT_PTR token,DWORD_PTR data) {
    (void)data;
    switch(msg) {
    case WM_WINDOWPOSCHANGING: {
        WINDOWPOS *pos=(WINDOWPOS *)lp;
        LRESULT r=DefSubclassProc(w,msg,wp,lp);
        if(pos && (pos->flags&SWP_SHOWWINDOW)) {
            pos->flags=(pos->flags&~SWP_SHOWWINDOW)|SWP_HIDEWINDOW;
        }
        return r;
    }
    case WM_STYLECHANGING:
        if(wp==(WPARAM)GWL_STYLE && lp) {
            LRESULT r=DefSubclassProc(w,msg,wp,lp);
            ((STYLESTRUCT *)lp)->styleNew&=~WS_VISIBLE;
            return r;
        }
        break;
    case WM_NCDESTROY:RemoveWindowSubclass(w,unusedBack,token);break;
    }
    return DefSubclassProc(w,msg,wp,lp);
}

/* The stock NSIS instfiles page writes "Completed" when script instructions
   finish, even if YWD's recorded outcome is a failure. Only the terminal
   outcome page communicates success/failure. Keep the authentic engine
   progress value and log unchanged; neutralize that intermediate caption. */
static LRESULT CALLBACK progressStatus(HWND w,UINT msg,WPARAM wp,LPARAM lp,UINT_PTR token,DWORD_PTR data) {
    (void)data;
    if(msg==WM_SETTEXT && lp && lstrcmpiW((LPCWSTR)lp,L"Completed")==0)
        return DefSubclassProc(w,msg,wp,(LPARAM)L"Showing result...");
    if(msg==WM_NCDESTROY)RemoveWindowSubclass(w,progressStatus,token);
    return DefSubclassProc(w,msg,wp,lp);
}

#define NOVA_COPY_PROGRESS_ID 0x6A03
/* Copy the complete current native log, not a reconstruction or an excerpt.
   Read on the owner UI thread and bound allocation; report failure rather than
   silently truncate. The underlying ListView and its provider stay stock. */
static int copyProgressLog(HWND page,HWND log) {
    int count=(int)SendMessageW(log,LVM_GETITEMCOUNT,0,0),i,ok=0;
    SIZE_T length=0,capacity=65536,limit=16777216;
    WCHAR *output,*line;
    if(count<=0)return 0;
    output=(WCHAR*)HeapAlloc(GetProcessHeap(),0,capacity*sizeof(WCHAR));
    line=(WCHAR*)HeapAlloc(GetProcessHeap(),0,32768*sizeof(WCHAR));
    if(!output||!line)goto done;
    for(i=0;i<count;++i) {
        LVITEMW item;
        LRESULT n;
        SIZE_T required;
        ZeroMemory(&item,sizeof(item));
        item.iSubItem=0;item.pszText=line;item.cchTextMax=32768;
        n=SendMessageW(log,LVM_GETITEMTEXTW,(WPARAM)i,(LPARAM)&item);
        if(n<0||n>=32767)goto done;
        required=length+(SIZE_T)n+3;
        if(required>limit)goto done;
        if(required>capacity){
            WCHAR *next;
            while(capacity<required)capacity*=2;
            if(capacity>limit)capacity=limit;
            next=(WCHAR*)HeapReAlloc(GetProcessHeap(),0,output,capacity*sizeof(WCHAR));
            if(!next)goto done;
            output=next;
        }
        CopyMemory(output+length,line,(SIZE_T)n*sizeof(WCHAR));
        length+=(SIZE_T)n;output[length++]=L'\r';output[length++]=L'\n';
    }
    output[length]=0;
    ok=NovaCopyText(page,output);
done:
    if(output)HeapFree(GetProcessHeap(),0,output);
    if(line)HeapFree(GetProcessHeap(),0,line);
    return ok;
}
/* NSIS's original Show details command is one-way: it hides its own
   button. Retain the real engine-owned list view and logs, but intercept
   only the explicit user disclosure command to permit both directions.
   No timer, synthetic progress, added extraction or installation delay. */
static LRESULT CALLBACK detailsToggleParent(HWND page,UINT msg,WPARAM wp,LPARAM lp,UINT_PTR token,DWORD_PTR data) {
    HWND button=(HWND)data;
    if(msg==WM_COMMAND && LOWORD(wp)==NOVA_COPY_PROGRESS_ID && HIWORD(wp)==BN_CLICKED) {
        HWND log=GetDlgItem(page,1016),copy=GetDlgItem(page,NOVA_COPY_PROGRESS_ID);
        if(IsWindow(log)&&IsWindow(copy)&&IsWindowVisible(log)&&(HWND)lp==copy) {
            SetWindowTextW(copy,copyProgressLog(page,log)?L"Copied details":L"Retry copy");
            return 0;
        }
    }
    if(msg==WM_COMMAND && LOWORD(wp)==1027 && HIWORD(wp)==BN_CLICKED && (HWND)lp==button) {
        HWND log=GetDlgItem(page,1016);
        if(IsWindow(button)&&IsWindow(log)) {
            BOOL expanded=(GetWindowLongPtrW(log,GWL_STYLE)&WS_VISIBLE)!=0;
            HWND copy=GetDlgItem(page,NOVA_COPY_PROGRESS_ID);
            ShowWindow(log,expanded?SW_HIDE:SW_SHOW);
            if(IsWindow(copy)){
                SetWindowTextW(copy,L"Copy details");
                ShowWindow(copy,expanded?SW_HIDE:SW_SHOW);
            }
            SetWindowTextW(button,expanded?L"Show details":L"Hide details");
            // Focus remains on the same live HWND; stock TAB and Space work.
            if(!expanded) {
                LRESULT count=SendMessageW(log,LVM_GETITEMCOUNT,0,0);
                if(count>0)SendMessageW(log,LVM_ENSUREVISIBLE,count-1,FALSE);
            }
            InvalidateRect(page,NULL,TRUE);
            InvalidateRect(button,NULL,TRUE);
            return 0;
        }
    }
    if(msg==WM_NCDESTROY)RemoveWindowSubclass(page,detailsToggleParent,token);
    return DefSubclassProc(page,msg,wp,lp);
}
static int prepareDetailsToggle(HWND button) {
    HWND page=GetParent(button),log=GetDlgItem(page,1016),copy;
    RECT rect;
    HINSTANCE instance=(HINSTANCE)GetWindowLongPtrW(page,GWLP_HINSTANCE);
    DWORD_PTR previousStyle=0;
    if(GetDlgCtrlID(button)!=1027||!IsWindow(log))return 0;
    if(!SetWindowSubclass(page,detailsToggleParent,3,(DWORD_PTR)button))return 0;
    SetWindowTextW(button,(GetWindowLongPtrW(log,GWL_STYLE)&WS_VISIBLE)?L"Hide details":L"Show details");
    if(GetWindowRect(button,&rect)&&!IsWindow(GetDlgItem(page,NOVA_COPY_PROGRESS_ID))){
        int width=rect.right-rect.left,height=rect.bottom-rect.top;
        MapWindowPoints(NULL,page,(POINT*)&rect,2);
        copy=CreateWindowExW(0,L"BUTTON",L"Copy details",WS_CHILD|WS_TABSTOP|BS_PUSHBUTTON,
            rect.right+max(8,height/3),rect.top,width,height,page,(HMENU)(INT_PTR)NOVA_COPY_PROGRESS_ID,instance,NULL);
        if(IsWindow(copy)){
            SendMessageW(copy,WM_SETFONT,SendMessageW(button,WM_GETFONT,0,0),TRUE);
            if(GetWindowSubclass(button,control,1,&previousStyle))SetWindowSubclass(copy,control,1,(DWORD_PTR)SECONDARY);
            SetWindowPos(copy,button,0,0,0,0,SWP_NOMOVE|SWP_NOSIZE|SWP_NOACTIVATE);
            ShowWindow(copy,(GetWindowLongPtrW(log,GWL_STYLE)&WS_VISIBLE)?SW_SHOW:SW_HIDE);
        }
    }
    return 1;
}

int WINAPI NovaStyle(HWND w, int kind) {
    HMODULE module;
    if(!IsWindow(w) || kind<SECONDARY || kind>12)return 0;
    if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_PIN,
                         (LPCWSTR)(ULONG_PTR)NovaStyle,&module))return 0;
    if(kind==12)return prepareDetailsToggle(w);
    if(kind==11) {
        WCHAR current[32];
        if(!SetWindowSubclass(w,progressStatus,1,0))return 0;
        if(GetWindowTextW(w,current,32)>0 && lstrcmpiW(current,L"Completed")==0)
            SetWindowTextW(w,L"Showing result...");
        return 1;
    }
    if(kind==10) {
        ShowWindow(w,SW_HIDE);
        return SetWindowSubclass(w,unusedBack,1,0);
    }
    if(kind==9)return prepareCard(w);
    if(kind==8)return prepareCaption(w);
    if(kind==5)return prepareEdit(w);
    if(!SetWindowSubclass(w,kind>=4?progressControl:control,1,(DWORD_PTR)kind))return 0;
    if(kind==4) {
        /* The native progress HWND remains responsible for the engine value.
           Its old non-client edge must not surround the custom 8px track. */
        SetWindowLongPtrW(w,GWL_STYLE,GetWindowLongPtrW(w,GWL_STYLE)&~WS_BORDER);
        SetWindowLongPtrW(w,GWL_EXSTYLE,GetWindowLongPtrW(w,GWL_EXSTYLE)&~(WS_EX_CLIENTEDGE|WS_EX_STATICEDGE|WS_EX_DLGMODALFRAME));
        SetWindowPos(w,NULL,0,0,0,0,SWP_NOMOVE|SWP_NOSIZE|SWP_NOZORDER|SWP_NOACTIVATE|SWP_FRAMECHANGED);
    }
    InvalidateRect(w,NULL,TRUE);return 1;
}
