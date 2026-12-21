/* Native presentation only. Keep BUTTON windows, text, styles, notifications,
   tabindex, check state and stock MSAA/UIA providers intact. */
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#define _UNICODE
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <commctrl.h>

#pragma comment(linker, "/EXPORT:NovaStyle=_NovaStyle@8")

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
        HBRUSH base=CreateSolidBrush(GetParent(w)!=GetAncestor(w,GA_ROOT) ? RGB(13,20,32):RGB(19,30,45));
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
        } else DrawFocusRect(dc,&focus);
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
    case WM_ENABLE: {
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
int WINAPI NovaStyle(HWND w, int kind) {
    HMODULE module;
    if(!IsWindow(w) || kind<SECONDARY || kind>CHECKBOX)return 0;
    if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_PIN,
                         (LPCWSTR)(ULONG_PTR)NovaStyle,&module))return 0;
    if(!SetWindowSubclass(w,control,1,(DWORD_PTR)kind))return 0;
    InvalidateRect(w,NULL,TRUE);return 1;
}
