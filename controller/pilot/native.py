"""Client-area screenshot helper for Hollow Knight 1 only."""
import time,ctypes as ct,sys,os,json,datetime,re
from pathlib import Path
from ctypes import wintypes as wt
u=ct.windll.user32
u.SetProcessDPIAware()
import win32gui as gui,win32process as proc,win32ui,win32api
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
END=datetime.datetime.fromisoformat('2027-01-01T07:59:00+08:00').timestamp()
def window():
    h=gui.FindWindow(None,'Hollow Knight')
    if not h or gui.IsIconic(h): raise RuntimeError('game window unavailable')
    pid=proc.GetWindowThreadProcessId(h)[1]
    hp=win32api.OpenProcess(0x1000,False,pid)
    try:
        path=ct.create_unicode_buffer(2048); n=wt.DWORD(2048)
        if not ct.windll.kernel32.QueryFullProcessImageNameW(int(hp),0,path,ct.byref(n)) or Path(path.value).name.casefold()!='hollow_knight.exe': raise RuntimeError('wrong application')
    finally: hp.Close()
    return h
def snap(h):
    x,y,w,b=gui.GetClientRect(h)
    dc=gui.GetDC(h);wdc=win32ui.CreateDCFromHandle(dc);mem=wdc.CreateCompatibleDC()
    bm=win32ui.CreateBitmap();bm.CreateCompatibleBitmap(wdc,w,b);prev=mem.SelectObject(bm)
    try:
        if not u.PrintWindow(h,mem.GetSafeHdc(),3): raise RuntimeError('no frame')
        return Image.frombuffer('RGB',(w,b),bm.GetBitmapBits(True),'raw','BGRX',0,1).copy()
    finally:
        mem.SelectObject(prev);gui.DeleteObject(bm.GetHandle());mem.DeleteDC();wdc.DeleteDC();gui.ReleaseDC(h,dc)
