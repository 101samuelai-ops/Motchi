"""Optional passive mouse shortcut. Never suppresses or injects clicks."""
import ctypes as c
import json
import math
import os
import sys
import threading
import time


class DoubleClick:
    def __init__(self, emit, clock=time.monotonic):
        self.emit, self.clock = emit, clock
        self.previous = None

    def click(self, x, y):
        now = self.clock()
        if self.previous:
            when, px, py = self.previous
            if 0 <= now-when <= .45 and math.hypot(x-px, y-py) <= 12:
                self.previous = None
                self.emit({"event":"double-right-click"})
                return
        self.previous = now, x, y


def emit(value):
    print(json.dumps(value), flush=True)


def mac():
    cg = c.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    cf = c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    class Point(c.Structure):
        _fields_ = [('x', c.c_double), ('y', c.c_double)]
    callback_type = c.CFUNCTYPE(c.c_void_p, c.c_void_p, c.c_uint32, c.c_void_p, c.c_void_p)
    detector = DoubleClick(emit)
    cg.CGEventGetLocation.argtypes = [c.c_void_p]
    cg.CGEventGetLocation.restype = Point
    def event(proxy, kind, value, ref):
        if kind == 3:
            p = cg.CGEventGetLocation(value)
            detector.click(p.x, p.y)
        elif kind in (0xfffffffe, 0xffffffff):
            cg.CGEventTapEnable(tap, True)
        return value
    callback = callback_type(event)
    cg.CGEventTapCreate.argtypes = [c.c_uint32,c.c_uint32,c.c_uint32,c.c_uint64,callback_type,c.c_void_p]
    cg.CGEventTapCreate.restype = c.c_void_p
    cg.CGEventTapEnable.argtypes = [c.c_void_p,c.c_bool]
    tap = cg.CGEventTapCreate(1, 0, 1, 1 << 3, callback, None)
    if not tap:
        emit({"event":"permission-needed", "message":"Allow Motchi Desktop in macOS Input Monitoring for double right-click. Ctrl/Cmd+Shift+M remains available."})
        return
    cf.CFMachPortCreateRunLoopSource.argtypes = [c.c_void_p,c.c_void_p,c.c_long]
    cf.CFMachPortCreateRunLoopSource.restype = c.c_void_p
    cf.CFRunLoopGetCurrent.restype = c.c_void_p
    cf.CFRunLoopAddSource.argtypes = [c.c_void_p,c.c_void_p,c.c_void_p]
    source = cf.CFMachPortCreateRunLoopSource(None, tap, 0)
    mode = c.c_void_p.in_dll(cf, 'kCFRunLoopCommonModes')
    cf.CFRunLoopAddSource(cf.CFRunLoopGetCurrent(), source, mode)
    cg.CGEventTapEnable(tap, True)
    emit({"event":"shortcut-ready"})
    cf.CFRunLoopRun()


def windows():
    from ctypes import wintypes as w
    user, kernel = c.WinDLL('user32', use_last_error=True), c.WinDLL('kernel32', use_last_error=True)
    class Mouse(c.Structure):
        _fields_ = [('point', w.POINT), ('data',w.DWORD), ('flags',w.DWORD), ('time',w.DWORD), ('extra',c.c_size_t)]
    callback_type = c.WINFUNCTYPE(c.c_ssize_t, c.c_int, w.WPARAM, w.LPARAM)
    detector = DoubleClick(emit)
    user.CallNextHookEx.argtypes = [w.HHOOK,c.c_int,w.WPARAM,w.LPARAM]
    user.CallNextHookEx.restype = c.c_ssize_t
    def event(code, message, data):
        if code >= 0 and message == 0x204:
            p = c.cast(data, c.POINTER(Mouse)).contents.point
            detector.click(p.x,p.y)
        return user.CallNextHookEx(None,code,message,data)
    callback = callback_type(event)
    user.SetWindowsHookExW.argtypes = [c.c_int,callback_type,w.HINSTANCE,w.DWORD]
    user.SetWindowsHookExW.restype = w.HHOOK
    user.GetMessageW.argtypes = [c.POINTER(w.MSG),w.HWND,w.UINT,w.UINT]
    user.GetMessageW.restype = c.c_int
    user.TranslateMessage.argtypes = [c.POINTER(w.MSG)]
    user.DispatchMessageW.argtypes = [c.POINTER(w.MSG)]
    user.DispatchMessageW.restype = c.c_ssize_t
    user.UnhookWindowsHookEx.argtypes = [w.HHOOK]
    kernel.GetModuleHandleW.argtypes = [w.LPCWSTR]
    kernel.GetModuleHandleW.restype = w.HMODULE
    hook = user.SetWindowsHookExW(14,callback,kernel.GetModuleHandleW(None),0)
    if not hook:
        emit({"event":"permission-needed","message":"Windows mouse shortcut unavailable. Use Ctrl+Shift+M."})
        return
    emit({"event":"shortcut-ready"})
    message = w.MSG()
    while user.GetMessageW(c.byref(message),None,0,0) > 0:
        user.TranslateMessage(c.byref(message))
        user.DispatchMessageW(c.byref(message))
    user.UnhookWindowsHookEx(hook)


if __name__ == '__main__':
    # Parent owns this helper; EOF releases the hook even after a host crash.
    threading.Thread(target=lambda:(sys.stdin.buffer.read(),os._exit(0)),daemon=True).start()
    if sys.platform == 'darwin':
        mac()
    elif sys.platform == 'win32':
        windows()
