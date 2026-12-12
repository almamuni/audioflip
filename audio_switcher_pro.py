import ctypes
from ctypes import wintypes
import math
import os
import sys
import threading
import time
import tkinter as tk
import winreg

import keyboard
import psutil
import pystray
from PIL import Image, ImageDraw, ImageFilter, ImageTk
from pycaw.constants import AudioDeviceState
from pycaw.pycaw import AudioSession, AudioUtilities, IAudioSessionControl2

# =====================================================
# DPI AWARENESS & TASKBAR APP ID (SHARP WINDOWS 11 RENDERING)
# =====================================================

try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Mamun.AudioFlip.v3.1")
except Exception:
    pass

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# =====================================================
# SINGLE INSTANCE LOCK (WINDOWS NAMED MUTEX)
# =====================================================

_kernel32 = ctypes.windll.kernel32
_ERROR_ALREADY_EXISTS = 183
_mutex_handle = _kernel32.CreateMutexW(None, False, "Local\\AudioFlip_v3_SingleInstance")
if _kernel32.GetLastError() == _ERROR_ALREADY_EXISTS:
    sys.exit(0)

# =====================================================
# WINDOWS 11 DWM ROUNDED CORNERS & GLASS
# =====================================================

_user32 = ctypes.windll.user32
_dwmapi = ctypes.windll.dwmapi
_shell32 = ctypes.windll.shell32
_gdi32 = ctypes.windll.gdi32


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


def _get_work_area():
    rect = _RECT()
    if _user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right, rect.bottom
    return 0, 0, 1920, 1040


def _apply_win11_window_style(tk_win, is_dark=True, alpha=0.96):
    try:
        tk_win.update_idletasks()
        hwnd = _user32.GetParent(tk_win.winfo_id()) or tk_win.winfo_id()

        dark = ctypes.c_int(1 if is_dark else 0)
        _dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))

        # Native Windows 11 rounded corners (DWMWCP_ROUND = 2)
        corner = ctypes.c_int(2)
        _dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))

        # Crisp teal-glass outer border (COLORREF 0x00BBGGRR)
        border = ctypes.c_uint32(0x004E4524 if is_dark else 0x00D8D2CC)
        _dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border), ctypes.sizeof(border))

        tk_win.wm_attributes("-alpha", alpha)
    except Exception:
        try:
            tk_win.wm_attributes("-alpha", alpha)
        except Exception:
            pass


# =====================================================
# THEME PALETTES (EXACT MOCKUP DARK TEAL + WHITE-GRAY LIGHT)
# =====================================================

THEMES = {
    "dark": {
        "is_dark": True,
        "bg": "#071117",
        "bg_rgb": (7, 17, 23),
        "card": "#0c1920",
        "card_rgba": (12, 25, 32, 225),
        "mother": "#0a161c",
        "mother_rgba": (10, 22, 28, 255),
        "subcard": "#102028",
        "subcard_rgba": (16, 32, 40, 255),
        "icon_tile_rgba": (19, 39, 49, 255),
        "icon_tile_border": (56, 125, 145, 90),
        "badge_rgba": (14, 34, 43, 255),
        "badge_border": (45, 125, 145, 120),
        "master_badge_rgba": (14, 44, 54, 255),
        "master_badge_border": (34, 170, 195, 150),
        "border_rgba": (72, 165, 185, 70),
        "pill_bg_rgba": (11, 27, 34, 235),
        "accent": "#1ee3f5",
        "accent_hover": "#4ef0ff",
        "text": "#f1f7fa",
        "text_sec": "#8ea5b0",
        "track": "#263a44",
        "thumb_fill": "#ffffff",
        "thumb_ring": "#7df3ff",
        "mute_red": (248, 113, 113, 255),
        "btn_bg": "#0d1f28",
        "btn_hover": "#16313f",
        "btn_border": "#2a4e5b",
        "scroll_track": "#12242d",
        "scroll_thumb": "#1ee3f5",
        "scroll_hover": "#5ef2ff",
    },
    "light": {
        "is_dark": False,
        "bg": "#eceef2",
        "bg_rgb": (236, 238, 242),
        "card": "#e2e6ed",
        "card_rgba": (226, 230, 237, 255),
        "mother": "#e2e6ed",
        "mother_rgba": (226, 230, 237, 255),
        "subcard": "#f6f8fa",
        "subcard_rgba": (246, 248, 250, 255),
        "icon_tile_rgba": (234, 238, 244, 255),
        "icon_tile_border": (148, 163, 184, 95),
        "badge_rgba": (236, 240, 246, 255),
        "badge_border": (148, 163, 184, 110),
        "master_badge_rgba": (219, 238, 246, 255),
        "master_badge_border": (14, 165, 233, 130),
        "border_rgba": (100, 116, 139, 55),
        "pill_bg_rgba": (222, 226, 235, 255),
        "accent": "#0891b2",
        "accent_hover": "#0e7490",
        "text": "#17202a",
        "text_sec": "#5c6b7a",
        "track": "#cbd4e0",
        "thumb_fill": "#ffffff",
        "thumb_ring": "#0891b2",
        "mute_red": (220, 38, 38, 255),
        "btn_bg": "#dfe4ec",
        "btn_hover": "#cfd6e2",
        "btn_border": "#b8c2d1",
        "scroll_track": "#d5dbe6",
        "scroll_thumb": "#0891b2",
        "scroll_hover": "#0e7490",
    },
}

_PREF_KEY = r"Software\AudioFlip"


def _load_pref(name, default):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _PREF_KEY, 0, winreg.KEY_READ) as key:
            val = winreg.QueryValueEx(key, name)[0]
            if val:
                return val
    except OSError:
        pass
    return default


def _save_pref(name, value):
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _PREF_KEY) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, str(value))
    except OSError:
        pass


def _load_saved_theme():
    val = _load_pref("Theme", "dark")
    return val if val in THEMES else "dark"


def _save_theme(theme_name):
    _save_pref("Theme", theme_name)


DEFAULT_OPEN_HOTKEY = "shift+left_click"
DEFAULT_SWITCH_HOTKEY = "ctrl+alt+s"


def _format_hotkey_label(hk):
    if hk == "shift+left_click":
        return "Shift + Left Click (Tray)"
    return " + ".join(part.capitalize() for part in hk.split("+"))


# =====================================================
# REAL WINDOWS .EXE APP ICON EXTRACTOR
# =====================================================


class _SHFILEINFOW(ctypes.Structure):
    _fields_ = [
        ("hIcon", wintypes.HICON),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", wintypes.DWORD),
        ("szDisplayName", wintypes.WCHAR * 260),
        ("szTypeName", wintypes.WCHAR * 80),
    ]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


def _get_exe_path_from_pid(pid):
    if not pid:
        return ""
    hproc = _kernel32.OpenProcess(0x1000, False, int(pid))
    if not hproc:
        return ""
    try:
        buf_len = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if _kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(buf_len)):
            return buf.value
    finally:
        _kernel32.CloseHandle(hproc)
    return ""


_exe_icon_cache = {}


def _extract_exe_icon(exe_path, size=22):
    if not exe_path or not os.path.isfile(exe_path):
        return None
    cache_key = (exe_path.lower(), size)
    if cache_key in _exe_icon_cache:
        return _exe_icon_cache[cache_key]

    hicon = None
    try:
        sfi = _SHFILEINFOW()
        if _shell32.SHGetFileInfoW(exe_path, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), 0x100):
            hicon = sfi.hIcon

        if not hicon:
            large = (wintypes.HICON * 1)()
            if _shell32.ExtractIconExW(exe_path, 0, large, None, 1) > 0:
                hicon = large[0]

        if not hicon:
            return None

        raw_size = 32
        bmi = _BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(bmi)
        bmi.biWidth = raw_size
        bmi.biHeight = -raw_size
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0

        bits_ptr = ctypes.c_void_p()
        hdc_screen = _user32.GetDC(0)
        hdc_mem = _gdi32.CreateCompatibleDC(hdc_screen)
        hbmp = _gdi32.CreateDIBSection(
            hdc_mem, ctypes.byref(bmi), 0, ctypes.byref(bits_ptr), None, 0
        )
        old_bmp = _gdi32.SelectObject(hdc_mem, hbmp)

        ctypes.memset(bits_ptr, 0, raw_size * raw_size * 4)
        _user32.DrawIconEx(hdc_mem, 0, 0, hicon, raw_size, raw_size, 0, 0, 3)

        buf = ctypes.string_at(bits_ptr, raw_size * raw_size * 4)

        _gdi32.SelectObject(hdc_mem, old_bmp)
        _gdi32.DeleteObject(hbmp)
        _gdi32.DeleteDC(hdc_mem)
        _user32.ReleaseDC(0, hdc_screen)
        _user32.DestroyIcon(hicon)

        img = Image.frombuffer("RGBA", (raw_size, raw_size), buf, "raw", "BGRA", 0, 1).copy()
        if img.getbbox() is None:
            return None

        if size != raw_size:
            img = img.resize((size, size), Image.LANCZOS)
        _exe_icon_cache[cache_key] = img
        return img
    except Exception:
        if hicon:
            try:
                _user32.DestroyIcon(hicon)
            except Exception:
                pass
        return None


# =====================================================
# EXACT MOCKUP GRAPHICS ENGINE (TEAL WAVE + GLOW PILLS + VECTOR ICONS)
# =====================================================


def _make_backdrop(width, height, theme_name="dark"):
    """Render the deep abyssal teal backdrop with luminous flowing cyan wave ribbon (exact mockup)."""
    if theme_name != "dark":
        return Image.new("RGB", (width, height), (236, 238, 242))

    sw, sh = max(80, width // 3), max(100, height // 3)
    img = Image.new("RGB", (sw, sh), (6, 15, 20))
    px = img.load()

    for y in range(sh):
        ny = y / max(1, sh - 1)
        for x in range(sw):
            nx = x / max(1, sw - 1)
            r, g, b = 6.0, 15.0, 21.0

            # Soft cyan-teal aurora glow behind top-right header
            d_top = math.hypot((nx - 0.72) * 1.15, (ny - 0.11) * 2.2)
            gt = max(0.0, 1.0 - d_top * 1.35) ** 2.1
            r += 10.0 * gt
            g += 72.0 * gt
            b += 86.0 * gt

            # Subtle flowing wave curve across y ~ 0.145 + 0.025*sin(...)
            wave_y = 0.145 - 0.025 * math.sin((nx - 0.35) * 4.8)
            dw = abs(ny - wave_y)
            if nx > 0.25:
                fade_x = min(1.0, (nx - 0.25) / 0.35)
                gw = math.exp(-((dw / 0.014) ** 2)) * fade_x
                r += 30.0 * gw
                g += 150.0 * gw
                b += 165.0 * gw

            # Subtle teal glow near top-left brand icon
            d_logo = math.hypot((nx - 0.13) * 1.6, (ny - 0.09) * 2.4)
            gl = max(0.0, 1.0 - d_logo * 1.5) ** 2.2
            r += 6.0 * gl
            g += 44.0 * gl
            b += 58.0 * gl

            # Gentle ambient teal glow along bottom edge
            d_bot = math.hypot((nx - 0.35) * 1.0, (ny - 0.98) * 3.0)
            gb = max(0.0, 1.0 - d_bot * 1.25) ** 2.2
            r += 6.0 * gb
            g += 46.0 * gb
            b += 56.0 * gb

            px[x, y] = (
                max(0, min(255, int(r))),
                max(0, min(255, int(g))),
                max(0, min(255, int(b))),
            )

    out = img.resize((width, height), Image.BICUBIC).filter(ImageFilter.GaussianBlur(radius=2))
    return out


def _make_app_logo_badge(size=44):
    """Draw the glowing rounded-square cyan AudioFlip waveform icon badge from the mockup."""
    s = 4
    w = size * s
    img = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Vertical cyan -> deep teal gradient fill
    grad = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    for y in range(w):
        t = y / max(1, w - 1)
        r = int(16 + (8 - 16) * t)
        g = int(172 + (68 - 172) * t)
        b = int(204 + (94 - 204) * t)
        gdraw.line([(0, y), (w, y)], fill=(r, g, b, 255))

    mask = Image.new("L", (w, w), 0)
    mdraw = ImageDraw.Draw(mask)
    rad = int(w * 0.25)
    mdraw.rounded_rectangle((2, 2, w - 3, w - 3), radius=rad, fill=255)
    grad.putalpha(mask)
    img = Image.alpha_composite(img, grad)

    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((2, 2, w - 3, w - 3), radius=rad, outline=(95, 238, 255, 210), width=s)

    # 5 crisp white centered waveform bars
    bar_heights = [0.24, 0.44, 0.62, 0.42, 0.24]
    bar_w = w * 0.072
    gap = w * 0.068
    total_w = len(bar_heights) * bar_w + (len(bar_heights) - 1) * gap
    start_x = (w - total_w) / 2
    for i, bh in enumerate(bar_heights):
        x1 = start_x + i * (bar_w + gap)
        x2 = x1 + bar_w
        h_px = w * bh
        y1 = (w - h_px) / 2
        y2 = y1 + h_px
        draw.rounded_rectangle((x1, y1, x2, y2), radius=bar_w / 2, fill=(255, 255, 255, 255))

    return img.resize((size, size), Image.LANCZOS)


def _make_rounded_box(width, height, radius=14, fill=(12, 25, 32, 225), border=(72, 165, 185, 70)):
    s = 2
    img = Image.new("RGBA", (width * s, height * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (1, 1, width * s - 2, height * s - 2),
        radius=radius * s,
        fill=fill,
        outline=border,
        width=s,
    )
    return img.resize((width, height), Image.LANCZOS)


def _make_cyan_glow_pill(width, height, is_dark=True):
    """Create the glowing cyan-to-teal active pill from the mockup."""
    s = 2
    w, h = width * s, height * s
    rad = h // 2
    grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    if is_dark:
        c1, c2 = (14, 218, 232), (8, 126, 146)
        rim = (130, 250, 255, 215)
    else:
        c1, c2 = (14, 165, 200), (8, 118, 148)
        rim = (125, 230, 245, 200)

    for y in range(h):
        t = y / max(1, h - 1)
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        gdraw.line([(0, y), (w, y)], fill=(r, g, b, 255))

    mask = Image.new("L", (w, h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle((1, 1, w - 2, h - 2), radius=rad, fill=255)
    grad.putalpha(mask)

    draw = ImageDraw.Draw(grad)
    draw.rounded_rectangle((1, 1, w - 2, h - 2), radius=rad, outline=rim, width=s)
    return grad.resize((width, height), Image.LANCZOS)


def _draw_vector_icon(kind, size=18, color=(255, 255, 255, 255)):
    s = 4
    w = size * s
    img = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lw = max(2, int(w * 0.082))

    if kind == "speaker":
        poly = [
            (w * 0.16, w * 0.37),
            (w * 0.34, w * 0.37),
            (w * 0.54, w * 0.20),
            (w * 0.54, w * 0.80),
            (w * 0.34, w * 0.63),
            (w * 0.16, w * 0.63),
        ]
        d.polygon(poly, fill=color)
        d.arc((w * 0.52, w * 0.31, w * 0.76, w * 0.69), start=-52, end=52, fill=color, width=lw)
        d.arc((w * 0.56, w * 0.18, w * 0.90, w * 0.82), start=-55, end=55, fill=color, width=lw)

    elif kind == "speaker_mute":
        poly = [
            (w * 0.14, w * 0.37),
            (w * 0.32, w * 0.37),
            (w * 0.52, w * 0.20),
            (w * 0.52, w * 0.80),
            (w * 0.32, w * 0.63),
            (w * 0.14, w * 0.63),
        ]
        d.polygon(poly, fill=color)
        d.line([(w * 0.64, w * 0.36), (w * 0.88, w * 0.64)], fill=color, width=lw)
        d.line([(w * 0.88, w * 0.36), (w * 0.64, w * 0.64)], fill=color, width=lw)

    elif kind == "speaker_box":
        # Vertical speaker cabinet icon from the mockup!
        d.rounded_rectangle((w * 0.22, w * 0.12, w * 0.78, w * 0.88), radius=w * 0.12, outline=color, width=lw)
        d.ellipse((w * 0.43, w * 0.27, w * 0.57, w * 0.41), fill=color)
        d.ellipse((w * 0.38, w * 0.52, w * 0.62, w * 0.76), outline=color, width=lw)

    elif kind == "headphone":
        d.arc((w * 0.16, w * 0.16, w * 0.84, w * 0.84), start=180, end=360, fill=color, width=lw)
        d.rounded_rectangle((w * 0.14, w * 0.48, w * 0.31, w * 0.82), radius=w * 0.08, fill=color)
        d.rounded_rectangle((w * 0.69, w * 0.48, w * 0.86, w * 0.82), radius=w * 0.08, fill=color)

    elif kind == "sliders":
        # 3-row mixer sliders icon from "App Volume Mixer" header in the mockup!
        for row_y, knob_x in ((0.26, 0.36), (0.50, 0.66), (0.74, 0.42)):
            y = w * row_y
            d.line([(w * 0.14, y), (w * 0.86, y)], fill=color, width=max(2, int(w * 0.065)))
            kx = w * knob_x
            kr = w * 0.085
            d.ellipse((kx - kr, y - kr, kx + kr, y + kr), fill=color)

    elif kind == "system":
        # 3-color equalizer bars matching the mockup's bottom row!
        bar_w = w * 0.15
        r = bar_w / 2
        d.rounded_rectangle((w * 0.15, w * 0.44, w * 0.15 + bar_w, w * 0.82), radius=r, fill=(56, 189, 248, 255))
        d.rounded_rectangle((w * 0.425, w * 0.20, w * 0.425 + bar_w, w * 0.82), radius=r, fill=(139, 92, 246, 255))
        d.rounded_rectangle((w * 0.70, w * 0.36, w * 0.70 + bar_w, w * 0.82), radius=r, fill=(244, 114, 182, 255))

    elif kind == "refresh":
        d.arc((w * 0.18, w * 0.18, w * 0.82, w * 0.82), start=45, end=325, fill=color, width=lw)
        d.polygon([(w * 0.78, w * 0.18), (w * 0.84, w * 0.40), (w * 0.62, w * 0.34)], fill=color)

    elif kind == "close":
        m = w * 0.27
        d.line([(m, m), (w - m, w - m)], fill=color, width=lw)
        d.line([(w - m, m), (m, w - m)], fill=color, width=lw)

    elif kind == "sun":
        d.ellipse((w * 0.32, w * 0.32, w * 0.68, w * 0.68), fill=color)
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            x1 = w * 0.5 + math.cos(rad) * w * 0.27
            y1 = w * 0.5 + math.sin(rad) * w * 0.27
            x2 = w * 0.5 + math.cos(rad) * w * 0.40
            y2 = w * 0.5 + math.sin(rad) * w * 0.40
            d.line([(x1, y1), (x2, y2)], fill=color, width=max(2, int(w * 0.07)))

    elif kind == "moon":
        d.ellipse((w * 0.20, w * 0.20, w * 0.80, w * 0.80), fill=color)
        d.ellipse((w * 0.38, w * 0.15, w * 0.90, w * 0.67), fill=(0, 0, 0, 0))

    return img.resize((size, size), Image.LANCZOS)


# =====================================================
# WINDOWS CORE AUDIO COM (DEVICE SWITCHING)
# =====================================================

_ole32 = ctypes.windll.ole32


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_string(cls, guid_str):
        guid = cls()
        _ole32.CLSIDFromString(ctypes.c_wchar_p(guid_str), ctypes.byref(guid))
        return guid


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", wintypes.DWORD)]


class _PROPVARIANT(ctypes.Structure):
    _fields_ = [
        ("vt", wintypes.WORD),
        ("wReserved1", wintypes.WORD),
        ("wReserved2", wintypes.WORD),
        ("wReserved3", wintypes.WORD),
        ("pwszVal", ctypes.c_wchar_p),
        ("pad", ctypes.c_void_p),
    ]


_CLSCTX_ALL = 23
_EDATAFLOW_ERENDER = 0
_EROLE_CONSOLE = 0
_EROLE_MULTIMEDIA = 1
_EROLE_COMMUNICATIONS = 2
_DEVICE_STATE_ACTIVE = 1
_STGM_READ = 0
_VT_LPWSTR = 31

_CLSID_MMDeviceEnumerator = _GUID.from_string("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
_IID_IMMDeviceEnumerator = _GUID.from_string("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
_CLSID_CPolicyConfigClient = _GUID.from_string("{870AF99C-171D-4F9E-AF0D-E63DF40C2BC9}")
_IID_IPolicyConfig = _GUID.from_string("{F8679F50-850A-41CF-9C72-430F290290C8}")

_PKEY_Device_FriendlyName = _PROPERTYKEY(_GUID.from_string("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 14)
_PKEY_Device_DeviceDesc = _PROPERTYKEY(_GUID.from_string("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 2)


def _com_call(ptr, vtable_index, restype, *argtypes):
    vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn_type = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    fn = fn_type(vtable[vtable_index])
    return lambda *args: fn(ptr, *args)


def _com_release(ptr):
    if ptr:
        _com_call(ptr, 2, wintypes.ULONG)()


def _get_active_render_devices():
    devices = []
    co_hr = _ole32.CoInitializeEx(None, 0)
    should_uninit = co_hr in (0, 1)

    enumerator = ctypes.c_void_p()
    collection = ctypes.c_void_p()
    try:
        hr = _ole32.CoCreateInstance(
            ctypes.byref(_CLSID_MMDeviceEnumerator),
            None,
            _CLSCTX_ALL,
            ctypes.byref(_IID_IMMDeviceEnumerator),
            ctypes.byref(enumerator),
        )
        if hr != 0 or not enumerator:
            return devices

        default_id = None
        default_dev = ctypes.c_void_p()
        hr_def = _com_call(
            enumerator, 4, ctypes.HRESULT, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)
        )(_EDATAFLOW_ERENDER, _EROLE_CONSOLE, ctypes.byref(default_dev))
        if hr_def == 0 and default_dev:
            try:
                pid = ctypes.c_wchar_p()
                if _com_call(default_dev, 5, ctypes.HRESULT, ctypes.POINTER(ctypes.c_wchar_p))(
                    ctypes.byref(pid)
                ) == 0:
                    default_id = pid.value
                    _ole32.CoTaskMemFree(pid)
            finally:
                _com_release(default_dev)

        hr_enum = _com_call(
            enumerator, 3, ctypes.HRESULT, ctypes.c_int, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)
        )(_EDATAFLOW_ERENDER, _DEVICE_STATE_ACTIVE, ctypes.byref(collection))
        if hr_enum != 0 or not collection:
            return devices

        count = wintypes.UINT()
        if _com_call(collection, 3, ctypes.HRESULT, ctypes.POINTER(wintypes.UINT))(
            ctypes.byref(count)
        ) != 0:
            return devices

        for i in range(count.value):
            dev = ctypes.c_void_p()
            if _com_call(collection, 4, ctypes.HRESULT, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p))(
                i, ctypes.byref(dev)
            ) != 0 or not dev:
                continue

            store = ctypes.c_void_p()
            try:
                pid = ctypes.c_wchar_p()
                dev_id = None
                if _com_call(dev, 5, ctypes.HRESULT, ctypes.POINTER(ctypes.c_wchar_p))(
                    ctypes.byref(pid)
                ) == 0:
                    dev_id = pid.value
                    _ole32.CoTaskMemFree(pid)

                full_name = ""
                desc_name = ""
                if _com_call(dev, 4, ctypes.HRESULT, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p))(
                    _STGM_READ, ctypes.byref(store)
                ) == 0 and store:
                    pv_full = _PROPVARIANT()
                    if _com_call(
                        store, 5, ctypes.HRESULT, ctypes.POINTER(_PROPERTYKEY), ctypes.POINTER(_PROPVARIANT)
                    )(ctypes.byref(_PKEY_Device_FriendlyName), ctypes.byref(pv_full)) == 0:
                        if pv_full.vt == _VT_LPWSTR and pv_full.pwszVal:
                            full_name = pv_full.pwszVal
                        _ole32.PropVariantClear(ctypes.byref(pv_full))

                    pv_desc = _PROPVARIANT()
                    if _com_call(
                        store, 5, ctypes.HRESULT, ctypes.POINTER(_PROPERTYKEY), ctypes.POINTER(_PROPVARIANT)
                    )(ctypes.byref(_PKEY_Device_DeviceDesc), ctypes.byref(pv_desc)) == 0:
                        if pv_desc.vt == _VT_LPWSTR and pv_desc.pwszVal:
                            desc_name = pv_desc.pwszVal
                        _ole32.PropVariantClear(ctypes.byref(pv_desc))

                if dev_id:
                    devices.append(
                        {
                            "id": dev_id,
                            "desc": desc_name,
                            "full": full_name,
                            "is_default": dev_id == default_id,
                        }
                    )
            finally:
                _com_release(store)
                _com_release(dev)
    finally:
        _com_release(collection)
        _com_release(enumerator)
        if should_uninit:
            _ole32.CoUninitialize()

    return devices


def _set_default_endpoint(device_id):
    co_hr = _ole32.CoInitializeEx(None, 0)
    should_uninit = co_hr in (0, 1)
    pc = ctypes.c_void_p()
    try:
        hr = _ole32.CoCreateInstance(
            ctypes.byref(_CLSID_CPolicyConfigClient),
            None,
            _CLSCTX_ALL,
            ctypes.byref(_IID_IPolicyConfig),
            ctypes.byref(pc),
        )
        if hr != 0 or not pc:
            return False

        ok = False
        for role in (_EROLE_CONSOLE, _EROLE_MULTIMEDIA, _EROLE_COMMUNICATIONS):
            hr_set = _com_call(pc, 13, ctypes.HRESULT, ctypes.c_wchar_p, ctypes.c_int)(
                device_id, role
            )
            if hr_set == 0:
                ok = True
        return ok
    finally:
        _com_release(pc)
        if should_uninit:
            _ole32.CoUninitialize()


# =====================================================
# WINDOWS 11 PER-APP AUDIO ROUTING (IAudioPolicyConfigFactory)
# =====================================================

try:
    _combase = ctypes.WinDLL("combase.dll")
    _combase.WindowsCreateString.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    _combase.WindowsCreateString.restype = ctypes.c_long
    _combase.WindowsDeleteString.argtypes = [ctypes.c_void_p]
    _combase.WindowsDeleteString.restype = ctypes.c_long
    _combase.WindowsGetStringRawBuffer.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint32),
    ]
    _combase.WindowsGetStringRawBuffer.restype = ctypes.c_wchar_p
    _combase.RoGetActivationFactory.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(_GUID),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    _combase.RoGetActivationFactory.restype = ctypes.c_long
except Exception:
    _combase = None

_IID_IAudioPolicyConfigFactory_21H2 = _GUID.from_string("{AB3D4648-E242-459F-B02F-541C70306324}")
_IID_IAudioPolicyConfigFactory_Legacy = _GUID.from_string("{2A59116D-6C4F-45E0-A74F-707E3FEF9258}")
_MMDEV_AUDIO_RENDER_GUID = "{e6327cad-dcec-4949-ae8a-991e976a79d2}"


def _format_mmdev_interface_id(device_id):
    if not device_id:
        return ""
    if device_id.startswith("\\\\?\\SWD#MMDEVAPI#"):
        return device_id
    return f"\\\\?\\SWD#MMDEVAPI#{device_id}#{_MMDEV_AUDIO_RENDER_GUID}"


def _open_audio_policy_factory():
    if _combase is None:
        return None
    h_class = ctypes.c_void_p()
    cls_name = "Windows.Media.Internal.AudioPolicyConfig"
    if _combase.WindowsCreateString(cls_name, len(cls_name), ctypes.byref(h_class)) != 0:
        return None
    factory = ctypes.c_void_p()
    try:
        for iid in (_IID_IAudioPolicyConfigFactory_21H2, _IID_IAudioPolicyConfigFactory_Legacy):
            hr = _combase.RoGetActivationFactory(h_class, ctypes.byref(iid), ctypes.byref(factory))
            if hr == 0 and factory.value:
                return factory
        return None
    finally:
        _combase.WindowsDeleteString(h_class)


def _set_app_persisted_endpoint(pids, device_id=None):
    """Route specific process ID(s) to a target audio endpoint without changing system default.
    Pass device_id=None or '' to reset back to system default."""
    if _combase is None or not pids:
        return False
    valid_pids = [int(p) for p in pids if p and int(p) > 0]
    if not valid_pids:
        return False

    factory = _open_audio_policy_factory()
    if not factory:
        return False

    h_dev = ctypes.c_void_p()
    iface_id = _format_mmdev_interface_id(device_id) if device_id else ""
    try:
        if iface_id:
            if _combase.WindowsCreateString(iface_id, len(iface_id), ctypes.byref(h_dev)) != 0:
                return False
        dev_arg = h_dev if iface_id else None
        set_fn = _com_call(
            factory, 25, ctypes.c_long, ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.c_void_p
        )
        ok = False
        for pid in valid_pids:
            for role in (_EROLE_CONSOLE, _EROLE_MULTIMEDIA, _EROLE_COMMUNICATIONS):
                try:
                    hr = set_fn(pid, _EDATAFLOW_ERENDER, role, dev_arg)
                    if hr == 0:
                        ok = True
                except Exception:
                    continue
        return ok
    finally:
        if h_dev.value:
            _combase.WindowsDeleteString(h_dev)
        _com_release(factory)


def _find_device(devices, mode):
    if mode == "headphone":
        exact_names = ("headphones", "headset", "headset earphone")
        keywords = ("headphone", "headset", "earphone", "earbud")
    else:
        exact_names = ("speakers", "speaker")
        keywords = ("speaker",)

    for dev in devices:
        if dev["desc"].strip().lower() in exact_names:
            return dev

    for dev in devices:
        text = f"{dev['desc']} {dev['full']}".lower()
        if any(kw in text for kw in keywords):
            return dev

    return None


def _detect_current_mode(devices=None):
    if devices is None:
        devices = _get_active_render_devices()
    for dev in devices:
        if dev["is_default"]:
            text = f"{dev['desc']} {dev['full']}".lower()
            if any(kw in text for kw in ("headphone", "headset", "earphone", "earbud")):
                return "headphone"
            return "speaker"
    return "speaker"


def _get_default_device_label(devices=None):
    if devices is None:
        devices = _get_active_render_devices()
    for dev in devices:
        if dev["is_default"]:
            return dev["full"] or dev["desc"] or "Default Output"
    return "Default Output"


# =====================================================
# FAST MULTI-DEVICE AUDIO MIXER CACHE
# =====================================================

_FRIENDLY_APP_NAMES = {
    "chrome.exe": "Google Chrome",
    "msedge.exe": "Microsoft Edge",
    "firefox.exe": "Mozilla Firefox",
    "brave.exe": "Brave Browser",
    "opera.exe": "Opera Browser",
    "vivaldi.exe": "Vivaldi",
    "vlc.exe": "VLC Media Player",
    "potplayermini64.exe": "PotPlayer",
    "potplayermini.exe": "PotPlayer",
    "mpv.exe": "mpv Player",
    "wmplayer.exe": "Windows Media Player",
    "microsoft.media.player.exe": "Media Player",
    "spotify.exe": "Spotify",
    "discord.exe": "Discord",
    "telegram.exe": "Telegram",
    "whatsapp.exe": "WhatsApp",
    "zoom.exe": "Zoom",
    "teams.exe": "Microsoft Teams",
    "ms-teams.exe": "Microsoft Teams",
    "obs64.exe": "OBS Studio",
    "kmplayer.exe": "KMPlayer",
    "mpc-hc64.exe": "MPC-HC",
    "mpc-be64.exe": "MPC-BE",
    "foobar2000.exe": "foobar2000",
    "aimp.exe": "AIMP",
    "winamp.exe": "Winamp",
    "musicbee.exe": "MusicBee",
    "itunes.exe": "iTunes",
    "steam.exe": "Steam",
}

_KNOWN_MEDIA_APPS = set(_FRIENDLY_APP_NAMES.keys())


def _parse_exe_from_identifier(identifier):
    if not identifier or ".exe" not in identifier.lower():
        return ""
    try:
        before_marker = identifier.split("%b")[0]
        if "|" in before_marker:
            before_marker = before_marker.split("|", 1)[1]
        name = os.path.basename(before_marker)
        if name.lower().endswith(".exe"):
            return name
    except Exception:
        pass
    return ""


def _friendly_app_name(proc_name):
    if not proc_name:
        return "System Sounds"
    lower = proc_name.lower()
    if lower in _FRIENDLY_APP_NAMES:
        return _FRIENDLY_APP_NAMES[lower]
    base = os.path.splitext(proc_name)[0]
    return base.replace("_", " ").replace("-", " ").title()


class AudioMixerCache:
    """
    Maintains INDEPENDENT per-app volume, mute, and sticky per-app output routing
    (Speakers / Headphones / Muted-Cross) across all active render devices.
    """

    def __init__(self):
        self.master_ep = None
        self.device_name = "Default Output"
        self.active_mode = "speaker"
        self.device_ids = {"speaker": None, "headphone": None}
        self.app_volumes = {}  # key -> [SimpleAudioVolume, ...] for effective device
        self.app_handles = {}  # key -> {"speaker": [sav, ...], "headphone": [sav, ...]}
        self.app_pids = {}     # key -> set of ints (PIDs)
        self._desired_state = {"speaker": {}, "headphone": {}}
        # Sticky user-controlled per-app routing:
        # key not in dict => auto-follow main device
        # value in ("speaker", "headphone", "muted") => pinned by user until clicked again
        self._app_route_override = {}
        self._cycle_origin = {}      # key -> "speaker" or "headphone" (starting device when first clicked)
        self._pre_mute_state = {}    # key -> {"route": "speaker"|"headphone", "volume": int}
        self._applied_pid_route = {} # pid -> device_id string already applied

    @staticmethod
    def _classify_device_name(name):
        lower = (name or "").lower()
        if any(kw in lower for kw in ("headphone", "headset", "earphone", "earbud")):
            return "headphone"
        return "speaker"

    def _enumerate_render_sessions(self):
        """Return sessions grouped by device mode ('speaker' / 'headphone') and update device_ids."""
        sessions_by_mode = {"speaker": [], "headphone": []}
        dev_ids = {"speaker": None, "headphone": None}

        # Use reliable COM device list for accurate Speaker/Headphone endpoint IDs
        try:
            active_devs = _get_active_render_devices()
            spk_dev = _find_device(active_devs, "speaker")
            hp_dev = _find_device(active_devs, "headphone")
            if spk_dev:
                dev_ids["speaker"] = spk_dev["id"]
            if hp_dev:
                dev_ids["headphone"] = hp_dev["id"]
        except Exception:
            pass

        render_devs = []
        try:
            enumerator = AudioUtilities.GetDeviceEnumerator()
            collection = enumerator.EnumAudioEndpoints(0, 1)
            count = collection.GetCount()
            for i in range(count):
                try:
                    raw_dev = collection.Item(i)
                    wrapped = AudioUtilities.CreateDevice(raw_dev)
                    if wrapped:
                        render_devs.append(wrapped)
                except Exception:
                    continue
        except Exception:
            try:
                render_devs = [
                    d for d in AudioUtilities.GetAllDevices()
                    if d.state == AudioDeviceState.Active and str(getattr(d, "id", "")).startswith("{0.0.0.")
                ]
            except Exception:
                render_devs = []

        for dev in render_devs:
            did = getattr(dev, "id", None)
            fname = getattr(dev, "FriendlyName", "") or ""
            if did and did == dev_ids["headphone"]:
                dmode = "headphone"
            elif did and did == dev_ids["speaker"]:
                dmode = "speaker"
            else:
                dmode = self._classify_device_name(fname)
                if dev_ids[dmode] is None and did:
                    dev_ids[dmode] = did

            try:
                mgr = dev.AudioSessionManager
                if not mgr:
                    continue
                enum = mgr.GetSessionEnumerator()
                count = enum.GetCount()
                for i in range(count):
                    try:
                        ctl = enum.GetSession(i)
                        if not ctl:
                            continue
                        ctl2 = ctl.QueryInterface(IAudioSessionControl2)
                        sess = AudioSession(ctl2)
                        sessions_by_mode[dmode].append(sess)
                    except Exception:
                        continue
            except Exception:
                continue

        if not sessions_by_mode["speaker"] and not sessions_by_mode["headphone"]:
            try:
                sessions_by_mode[self.active_mode] = list(AudioUtilities.GetAllSessions())
            except Exception:
                pass

        self.device_ids = dev_ids
        return sessions_by_mode

    def _extract_session_meta(self, s):
        pid = getattr(s, "ProcessId", 0) or 0
        disp = getattr(s, "DisplayName", "") or ""
        ident = getattr(s, "Identifier", "") or ""

        is_sys = (pid == 0) or ("audiosrv.dll" in disp.lower()) or ("|#%b" in ident.lower())
        proc_name = ""
        exe_path = ""

        if not is_sys:
            try:
                proc = s.Process
                if proc:
                    try:
                        proc_name = proc.name()
                    except Exception:
                        pass
                    try:
                        exe_path = proc.exe()
                    except Exception:
                        pass
            except Exception:
                pass

            if not exe_path and pid:
                exe_path = _get_exe_path_from_pid(pid)
            if not proc_name and exe_path:
                proc_name = os.path.basename(exe_path)
            if not proc_name:
                proc_name = _parse_exe_from_identifier(ident)

        if is_sys:
            return "__system_sounds__", "System Sounds", "", 0
        if proc_name:
            return proc_name.lower(), _friendly_app_name(proc_name), exe_path, pid
        label = disp if disp and not disp.startswith("@") else f"App ({pid})"
        return f"pid_{pid}", label, exe_path, pid

    def _available_modes(self):
        has_spk = bool(self.device_ids.get("speaker"))
        has_hp = bool(self.device_ids.get("headphone"))
        return has_spk, has_hp

    def _effective_route(self, app_key):
        if app_key == "__system_sounds__":
            return self.active_mode
        override = self._app_route_override.get(app_key)
        if override is None:
            return self.active_mode
        if override == "muted":
            return "muted"
        has_spk, has_hp = self._available_modes()
        if override == "headphone" and not has_hp:
            return "speaker" if has_spk else self.active_mode
        if override == "speaker" and not has_spk:
            return "headphone" if has_hp else self.active_mode
        return override

    def _next_cycle_state(self, app_key):
        if app_key == "__system_sounds__":
            return "muted"
        cur = self._effective_route(app_key)
        has_spk, has_hp = self._available_modes()

        # Single-device connected: skip disconnected device, toggle directly between active device <-> muted!
        if has_spk and not has_hp:
            return "muted" if cur != "muted" else "speaker"
        if has_hp and not has_spk:
            return "muted" if cur != "muted" else "headphone"
        if not has_spk and not has_hp:
            return "muted" if cur != "muted" else self.active_mode

        # Both Speaker & Headphone connected: full 3-state cycle (origin -> other -> muted -> origin)
        origin = self._cycle_origin.get(app_key, self.active_mode)
        other = "headphone" if origin == "speaker" else "speaker"
        if cur == origin:
            return other
        if cur == other:
            return "muted"
        return origin

    def _apply_route_to_pids(self, app_key, target_mode):
        dev_id = self.device_ids.get(target_mode)
        if not dev_id:
            return
        pids = self.app_pids.get(app_key, set())
        pending_pids = [p for p in pids if p > 0 and self._applied_pid_route.get(p) != dev_id]
        if pending_pids:
            if _set_app_persisted_endpoint(pending_pids, dev_id):
                for p in pending_pids:
                    self._applied_pid_route[p] = dev_id

    def refresh(self):
        master_pct, master_muted = 100, False
        try:
            dev = AudioUtilities.GetSpeakers()
            self.master_ep = dev.EndpointVolume
            master_pct = int(round(self.master_ep.GetMasterVolumeLevelScalar() * 100))
            master_muted = bool(self.master_ep.GetMute())
            self.device_name = getattr(dev, "FriendlyName", None) or _get_default_device_label()
        except Exception:
            self.master_ep = None
            self.device_name = _get_default_device_label()

        mode = self._classify_device_name(self.device_name)
        self.active_mode = mode

        sessions_by_mode = self._enumerate_render_sessions()
        handles_by_app = {}   # key -> {"speaker": [sav], "headphone": [sav]}
        pids_by_app = {}      # key -> set(pid)
        meta_by_app = {}      # key -> {"label", "exe_path"}
        vol_by_app_mode = {}  # (key, dmode) -> (vol, muted)

        # 1. Collect all sessions from BOTH Speaker & Headphone endpoints
        for dmode in ("speaker", "headphone"):
            for s in sessions_by_mode[dmode]:
                try:
                    key, label, exe_path, pid = self._extract_session_meta(s)
                    sav = s.SimpleAudioVolume
                    vol = max(0, min(100, int(round(sav.GetMasterVolume() * 100))))
                    muted = bool(sav.GetMute())

                    if key not in meta_by_app:
                        meta_by_app[key] = {"label": label, "exe_path": exe_path}
                    elif not meta_by_app[key]["exe_path"] and exe_path:
                        meta_by_app[key]["exe_path"] = exe_path

                    handles_by_app.setdefault(key, {"speaker": [], "headphone": []})[dmode].append(sav)
                    if pid > 0:
                        pids_by_app.setdefault(key, set()).add(pid)
                    if (key, dmode) not in vol_by_app_mode:
                        vol_by_app_mode[(key, dmode)] = (vol, muted)
                except Exception:
                    continue

        # 2. Collect PIDs for open known media apps AND any already-discovered apps (multi-process browsers!)
        known_keys = set(meta_by_app.keys()) | _KNOWN_MEDIA_APPS
        try:
            for proc in psutil.process_iter(["pid", "name", "exe", "cmdline"]):
                try:
                    info = proc.info
                    pname = (info.get("name") or "").lower()
                    if pname not in known_keys:
                        continue
                    pid = info.get("pid") or 0
                    if pname == "msedge.exe" and pname not in meta_by_app:
                        cmdline = " ".join(info.get("cmdline") or []).lower()
                        if "--no-startup-window" in cmdline:
                            continue
                    exe_path = info.get("exe") or ""
                    if not exe_path and pid:
                        exe_path = _get_exe_path_from_pid(pid)

                    if pid > 0:
                        pids_by_app.setdefault(pname, set()).add(pid)
                    if pname in meta_by_app:
                        if not meta_by_app[pname]["exe_path"] and exe_path:
                            meta_by_app[pname]["exe_path"] = exe_path
                    elif pname in _KNOWN_MEDIA_APPS:
                        meta_by_app[pname] = {"label": _friendly_app_name(pname), "exe_path": exe_path}
                        handles_by_app.setdefault(pname, {"speaker": [], "headphone": []})
                except Exception:
                    continue
        except Exception:
            pass

        self.app_handles = handles_by_app
        self.app_pids = pids_by_app

        # 3. Build unified app list respecting sticky per-app routes & mute overrides
        apps = []
        active_dev_handles = {}

        for key, meta in meta_by_app.items():
            hmap = handles_by_app.get(key, {"speaker": [], "headphone": []})
            override = self._app_route_override.get(key) if key != "__system_sounds__" else None

            if key == "__system_sounds__":
                # System sounds follow active device; simple mute/unmute
                eff_handles = hmap.get(mode, [])
                active_dev_handles[key] = eff_handles
                vol, muted = vol_by_app_mode.get((key, mode), (100, False))
                display_vol = 0 if muted else vol
                apps.append({
                    "key": key,
                    "label": meta["label"],
                    "exe_path": meta["exe_path"],
                    "volume": display_vol,
                    "raw_volume": vol,
                    "muted": muted,
                    "route": "muted" if muted else mode,
                    "pinned": False,
                    "next_route": mode if muted else "muted",
                })
                continue

            if override == "muted":
                # Enforce mute on BOTH Speaker & Headphone sessions
                all_h = hmap["speaker"] + hmap["headphone"]
                for sav in all_h:
                    try:
                        if not sav.GetMute():
                            sav.SetMute(1, None)
                    except Exception:
                        pass
                active_dev_handles[key] = all_h
                apps.append({
                    "key": key,
                    "label": meta["label"],
                    "exe_path": meta["exe_path"],
                    "volume": 0,
                    "raw_volume": self._pre_mute_state.get(key, {}).get("volume", 100),
                    "muted": True,
                    "route": "muted",
                    "pinned": True,
                    "next_route": self._next_cycle_state(key),
                })
                continue

            # Target device is either user-pinned override (if still connected) or current system default
            has_spk, has_hp = self._available_modes()
            if override == "headphone" and not has_hp:
                override = None
            elif override == "speaker" and not has_spk:
                override = None
            target_mode = override if override in ("speaker", "headphone") else mode
            if override in ("speaker", "headphone"):
                # Keep newly spawned child PIDs routed to the user's pinned device
                self._apply_route_to_pids(key, target_mode)

            eff_handles = hmap.get(target_mode, [])
            active_dev_handles[key] = eff_handles

            mode_desired = self._desired_state[target_mode]
            if (key, target_mode) in vol_by_app_mode:
                vol, muted = vol_by_app_mode[(key, target_mode)]
                if key in mode_desired and mode_desired[key].get("pending"):
                    des = mode_desired[key]
                    for sav in eff_handles:
                        try:
                            sav.SetMasterVolume(des["volume"] / 100.0, None)
                            sav.SetMute(1 if des["muted"] else 0, None)
                        except Exception:
                            pass
                    vol = des["volume"]
                    muted = des["muted"]
                    des["pending"] = False
            else:
                des = mode_desired.get(key)
                if des:
                    vol, muted = des["volume"], des["muted"]
                else:
                    other_m = "headphone" if target_mode == "speaker" else "speaker"
                    vol, muted = vol_by_app_mode.get((key, other_m), (100, False))

            # If user explicitly pinned to speaker/headphone (not muted), ensure unmuted
            if override in ("speaker", "headphone") and muted:
                for sav in eff_handles:
                    try:
                        sav.SetMute(0, None)
                    except Exception:
                        pass
                muted = False

            display_vol = 0 if muted else vol
            apps.append({
                "key": key,
                "label": meta["label"],
                "exe_path": meta["exe_path"],
                "volume": display_vol,
                "raw_volume": vol,
                "muted": muted,
                "route": "muted" if muted else target_mode,
                "pinned": override is not None,
                "next_route": self._next_cycle_state(key),
            })

        self.app_volumes = active_dev_handles
        apps.sort(key=lambda x: (x["key"] == "__system_sounds__", x["label"].lower()))
        return max(0, min(100, master_pct)), master_muted, self.device_name, apps

    def set_master_volume(self, percent):
        scalar = max(0.0, min(1.0, percent / 100.0))
        try:
            if self.master_ep is None:
                self.master_ep = AudioUtilities.GetSpeakers().EndpointVolume
            self.master_ep.SetMasterVolumeLevelScalar(scalar, None)
        except Exception:
            try:
                self.master_ep = AudioUtilities.GetSpeakers().EndpointVolume
                self.master_ep.SetMasterVolumeLevelScalar(scalar, None)
            except Exception:
                pass

    def set_master_mute(self, muted):
        flag = 1 if muted else 0
        try:
            if self.master_ep is None:
                self.master_ep = AudioUtilities.GetSpeakers().EndpointVolume
            self.master_ep.SetMute(flag, None)
        except Exception:
            pass

    def set_app_volume(self, app_key, percent):
        pct = max(0, min(100, int(percent)))
        scalar = pct / 100.0

        # If user drags slider > 0 on a muted app, smoothly unmute it back to its device
        if app_key != "__system_sounds__" and self._app_route_override.get(app_key) == "muted" and pct > 0:
            prev = self._pre_mute_state.get(app_key, {})
            restore_route = prev.get("route", self._cycle_origin.get(app_key, self.active_mode))
            self._app_route_override[app_key] = restore_route
            hmap = self.app_handles.get(app_key, {"speaker": [], "headphone": []})
            for sav in hmap["speaker"] + hmap["headphone"]:
                try:
                    sav.SetMute(0, None)
                except Exception:
                    pass
            self._apply_route_to_pids(app_key, restore_route)

        eff = self._effective_route(app_key)
        target_mode = eff if eff in ("speaker", "headphone") else self.active_mode
        hmap = self.app_handles.get(app_key, {"speaker": [], "headphone": []})
        handles = hmap.get(target_mode, []) or self.app_volumes.get(app_key, [])

        mode_desired = self._desired_state[target_mode]
        cur = mode_desired.get(app_key, {"volume": pct, "muted": False, "pending": False})
        cur["volume"] = pct
        cur["muted"] = False if pct > 0 else cur.get("muted", False)
        cur["pending"] = len(handles) == 0
        mode_desired[app_key] = cur

        for sav in handles:
            try:
                sav.SetMasterVolume(scalar, None)
            except Exception:
                pass

    def set_app_mute(self, app_key, muted):
        flag = 1 if muted else 0
        hmap = self.app_handles.get(app_key, {"speaker": [], "headphone": []})
        handles = (hmap["speaker"] + hmap["headphone"]) if muted else (
            hmap.get(self._effective_route(app_key), []) or self.app_volumes.get(app_key, [])
        )
        eff = self._effective_route(app_key)
        target_mode = eff if eff in ("speaker", "headphone") else self.active_mode
        mode_desired = self._desired_state[target_mode]
        cur = mode_desired.get(app_key, {"volume": 100, "muted": bool(muted), "pending": False})
        cur["muted"] = bool(muted)
        cur["pending"] = len(handles) == 0
        mode_desired[app_key] = cur
        for sav in handles:
            try:
                sav.SetMute(flag, None)
            except Exception:
                pass

    def cycle_app_output(self, app_key, current_vol=100, current_muted=False):
        """
        3-state sticky per-app output cycle:
          - If System Sounds: simple mute/unmute toggle restoring previous volume.
          - If normal app:
              Default (e.g. Speaker) -> Click 1: Headphone (pinned)
              -> Click 2: Muted/Cross (both devices 0% & muted, saves previous volume)
              -> Click 3: Back to Speaker (pinned, unmuted, restores previous volume)
            (And symmetrically Headphone -> Speaker -> Muted -> Headphone when started on Headphone.)
        Returns dict: {route, pinned, muted, volume, next_route}.
        """
        hmap = self.app_handles.get(app_key, {"speaker": [], "headphone": []})

        if app_key == "__system_sounds__":
            new_muted = not current_muted
            if new_muted:
                if current_vol > 0:
                    self._pre_mute_state[app_key] = {"route": self.active_mode, "volume": current_vol}
                self.set_app_mute(app_key, True)
                return {
                    "route": "muted",
                    "pinned": False,
                    "muted": True,
                    "volume": 0,
                    "next_route": self.active_mode,
                }
            else:
                restore_vol = self._pre_mute_state.get(app_key, {}).get("volume", 100)
                self.set_app_mute(app_key, False)
                self.set_app_volume(app_key, restore_vol)
                return {
                    "route": self.active_mode,
                    "pinned": False,
                    "muted": False,
                    "volume": restore_vol,
                    "next_route": "muted",
                }

        # Remember which device this app started on before first click
        has_spk, has_hp = self._available_modes()
        both_connected = has_spk and has_hp
        if app_key not in self._cycle_origin:
            self._cycle_origin[app_key] = self.active_mode

        cur_route = self._effective_route(app_key)
        next_state = self._next_cycle_state(app_key)

        if next_state == "muted":
            # Save current non-zero volume so next click restores it cleanly
            save_vol = current_vol if current_vol > 0 else self._pre_mute_state.get(app_key, {}).get("volume", 100)
            self._pre_mute_state[app_key] = {"route": cur_route, "volume": save_vol}
            self._app_route_override[app_key] = "muted"

            # Mute BOTH Speaker & Headphone sessions immediately
            for sav in hmap["speaker"] + hmap["headphone"]:
                try:
                    sav.SetMute(1, None)
                except Exception:
                    pass
            for m in ("speaker", "headphone"):
                cur_d = self._desired_state[m].get(app_key, {"volume": save_vol, "muted": True, "pending": False})
                cur_d["muted"] = True
                cur_d["pending"] = len(hmap[m]) == 0
                self._desired_state[m][app_key] = cur_d

            return {
                "route": "muted",
                "pinned": True,
                "muted": True,
                "volume": 0,
                "next_route": self._next_cycle_state(app_key),
            }

        # Switching to "speaker" or "headphone"
        was_muted = cur_route == "muted"
        restore_vol = (
            self._pre_mute_state.get(app_key, {}).get("volume", 100)
            if was_muted
            else (current_vol if current_vol > 0 else 100)
        )
        if both_connected:
            self._app_route_override[app_key] = next_state
        else:
            # Single connected device: unmute cleanly back to the active device
            self._app_route_override.pop(app_key, None)

        # Route all PIDs of this app to target device (Windows 11 native per-app routing)
        dev_id = self.device_ids.get(next_state)
        pids = self.app_pids.get(app_key, set())
        if dev_id and pids:
            _set_app_persisted_endpoint(pids, dev_id)
            for p in pids:
                self._applied_pid_route[p] = dev_id

        # Unmute & apply volume to target device (and mark pending in case session moves moments later)
        target_handles = hmap.get(next_state, [])
        self._desired_state[next_state][app_key] = {
            "volume": restore_vol,
            "muted": False,
            "pending": True,
        }
        for sav in hmap["speaker"] + hmap["headphone"]:
            try:
                sav.SetMute(0, None)
            except Exception:
                pass
        for sav in target_handles:
            try:
                sav.SetMasterVolume(restore_vol / 100.0, None)
                sav.SetMute(0, None)
            except Exception:
                pass

        return {
            "route": next_state,
            "pinned": True,
            "muted": False,
            "volume": restore_vol,
            "next_route": self._next_cycle_state(app_key),
        }

    def reset_all_apps(self):
        """Reset all apps to 100%, unmuted, and clear per-app device overrides back to system default."""
        all_pids = set()
        for pids in self.app_pids.values():
            all_pids.update(pids)
        if all_pids:
            _set_app_persisted_endpoint(all_pids, None)

        self._app_route_override.clear()
        self._cycle_origin.clear()
        self._pre_mute_state.clear()
        self._applied_pid_route.clear()

        for key, hmap in self.app_handles.items():
            for sav in hmap["speaker"] + hmap["headphone"]:
                try:
                    sav.SetMute(0, None)
                    sav.SetMasterVolume(1.0, None)
                except Exception:
                    pass
            for m in ("speaker", "headphone"):
                self._desired_state[m][key] = {"volume": 100, "muted": False, "pending": False}


# =====================================================
# PORTABLE RESOURCE PATHS (TRAY ICONS)
# =====================================================


def _get_resource_path(filename):
    search_dirs = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            search_dirs.extend([os.path.join(meipass, "icon"), meipass])
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        search_dirs.extend(
            [
                os.path.join(exe_dir, "icon"),
                os.path.join(exe_dir, "_internal", "icon"),
                os.path.join(exe_dir, "dist", "icon"),
            ]
        )
    else:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        search_dirs.extend([os.path.join(script_dir, "icon"), os.path.join(script_dir, "dist", "icon")])

    for folder in search_dirs:
        candidate = os.path.join(folder, filename)
        if os.path.isfile(candidate):
            return candidate
    return None


def _load_tray_icon(filename, kind):
    path = _get_resource_path(filename)
    if path:
        try:
            with Image.open(path) as img:
                return img.convert("RGBA").copy()
        except Exception:
            pass
    return _draw_vector_icon(kind, size=64, color=(255, 255, 255, 255))


def _load_mixer_icon(filename, fallback_kind, size=22, fallback_color=(255, 255, 255, 255)):
    path = _get_resource_path(filename)
    if path:
        try:
            with Image.open(path) as img:
                return img.convert("RGBA").resize((size, size), Image.LANCZOS)
        except Exception:
            pass
    return _draw_vector_icon(fallback_kind, size=size, color=fallback_color)


_app_icon_photo_ref = None


def _apply_window_icon(win):
    global _app_icon_photo_ref
    try:
        ico = _get_resource_path("app.ico")
        if not ico:
            return
        try:
            win.iconbitmap(default=ico)
        except Exception:
            try:
                win.iconbitmap(ico)
            except Exception:
                pass
        try:
            if _app_icon_photo_ref is None:
                with Image.open(ico) as im:
                    _app_icon_photo_ref = ImageTk.PhotoImage(im.convert("RGBA").resize((64, 64), Image.LANCZOS), master=win)
            win.iconphoto(True, _app_icon_photo_ref)
        except Exception:
            pass
        # Also force Win32 WM_SETICON (BIG + SMALL) on both window & outer frame HWND
        try:
            win.update_idletasks()
            hwnd = win.winfo_id()
            parent = _user32.GetParent(hwnd)
            targets = [h for h in (hwnd, parent) if h]
            hicon_big = _user32.LoadImageW(None, ico, 1, 32, 32, 0x0010)
            hicon_sm = _user32.LoadImageW(None, ico, 1, 16, 16, 0x0010)
            for h in targets:
                if hicon_big:
                    _user32.SendMessageW(h, 0x0080, 1, hicon_big)
                if hicon_sm:
                    _user32.SendMessageW(h, 0x0080, 0, hicon_sm)
        except Exception:
            pass
    except Exception:
        pass


SPEAKER_IMG = _load_tray_icon("speaker.png", "speaker")
HEADPHONE_IMG = _load_tray_icon("headphone.png", "headphone")

# =====================================================
# STATE & INSTANT AUDIO SWITCHING (<5ms, NON-BLOCKING)
# =====================================================

_switch_lock = threading.Lock()
_cached_devices = _get_active_render_devices()
current_mode = _detect_current_mode(_cached_devices)
tray_icon = None
flyout_ui = None


def _get_cached_device(mode, force_refresh=False):
    global _cached_devices
    if force_refresh or not _cached_devices:
        _cached_devices = _get_active_render_devices()
    dev = _find_device(_cached_devices, mode)
    if dev is None and not force_refresh:
        _cached_devices = _get_active_render_devices()
        dev = _find_device(_cached_devices, mode)
    return dev


def _apply_instant_visuals(mode, dev_name=None):
    tooltip = "AudioFlip v3.1 — Headphones" if mode == "headphone" else "AudioFlip v3.1 — Speakers"
    icon_img = HEADPHONE_IMG if mode == "headphone" else SPEAKER_IMG

    if tray_icon is not None:
        try:
            tray_icon.icon = icon_img
            tray_icon.title = tooltip
        except Exception:
            pass

    if flyout_ui is not None:
        try:
            root.after(0, lambda m=mode, dn=dev_name: flyout_ui.set_mode_instant(m, dn))
        except Exception:
            pass


def _do_switch_worker(target_mode):
    global current_mode, _cached_devices
    with _switch_lock:
        target_dev = _get_cached_device(target_mode, force_refresh=False)
        if target_dev is None:
            missing = "Headphones" if target_mode == "headphone" else "Speakers"
            if tray_icon is not None:
                try:
                    tray_icon.notify(f"{missing} device is not connected.", "AudioFlip v3.1")
                except Exception:
                    pass
            return

        # 1. Switch Windows default endpoint immediately (<5ms)
        switched = _set_default_endpoint(target_dev["id"])
        if not switched:
            # Device list might have changed (re-plugged); refresh once and retry
            target_dev = _get_cached_device(target_mode, force_refresh=True)
            if target_dev is not None:
                switched = _set_default_endpoint(target_dev["id"])

        if switched and target_dev is not None:
            current_mode = target_mode
            dev_label = target_dev["full"] or target_dev["desc"]
            _apply_instant_visuals(current_mode, dev_label)
            # Refresh mixer master volume/sessions asynchronously right after
            if flyout_ui is not None:
                try:
                    root.after(120, flyout_ui.refresh_now)
                except Exception:
                    pass


def _switch_to_mode(target_mode):
    threading.Thread(target=_do_switch_worker, args=(target_mode,), daemon=True).start()


def switch_audio(icon=None, item=None):
    # Default open shortcut: Shift + Left Click on the tray icon toggles the AudioFlip panel!
    if icon is not None and _open_hotkey == "shift+left_click":
        if bool(_user32.GetAsyncKeyState(0x10) & 0x8000):  # VK_SHIFT
            toggle_flyout()
            return
    target_mode = "headphone" if current_mode == "speaker" else "speaker"
    _switch_to_mode(target_mode)


def switch_to_speaker(icon=None, item=None):
    _switch_to_mode("speaker")


def switch_to_headphone(icon=None, item=None):
    _switch_to_mode("headphone")


# =====================================================
# MOCKUP GLOWING CYAN SLIDER & AUTO-HIDE 3x SCROLLBAR
# =====================================================


class CyanGlowSlider(tk.Canvas):
    """Exact mockup slider: luminous cyan fill + crisp white circular thumb + instant wheel control."""

    def __init__(
        self,
        parent,
        theme,
        value=100,
        bg="#102028",
        on_change=None,
        on_drag_start=None,
        on_drag_end=None,
        wheel_step=4,
        height=26,
    ):
        super().__init__(parent, height=height, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self._theme = theme
        self._value = max(0, min(100, int(value)))
        self._muted = False
        self._hover = False
        self._dragging = False
        self._on_change = on_change
        self._on_drag_start = on_drag_start
        self._on_drag_end = on_drag_end
        self._wheel_step = wheel_step
        self._pad = 10

        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_motion)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<MouseWheel>", self._on_wheel)

    @property
    def is_hovered(self):
        return self._hover

    def set(self, value, muted=None):
        v = max(0, min(100, int(round(value))))
        changed = v != self._value
        self._value = v
        if muted is not None and muted != self._muted:
            self._muted = muted
            changed = True
        if changed:
            self._redraw()

    def set_muted(self, muted):
        if self._muted != muted:
            self._muted = muted
            self._redraw()

    def _x_to_val(self, x):
        w = max(1, self.winfo_width() - 2 * self._pad)
        ratio = max(0.0, min(1.0, (x - self._pad) / w))
        return int(round(ratio * 100))

    def _apply_val(self, new_val):
        new_val = max(0, min(100, int(new_val)))
        if new_val != self._value:
            self._value = new_val
            self._redraw()
            if self._on_change:
                self._on_change(new_val)

    def _on_enter(self, event):
        self._hover = True
        self._redraw()

    def _on_leave(self, event):
        self._hover = False
        self._redraw()

    def _on_press(self, event):
        self._dragging = True
        if self._on_drag_start:
            self._on_drag_start()
        self._apply_val(self._x_to_val(event.x))

    def _on_motion(self, event):
        if self._dragging:
            self._apply_val(self._x_to_val(event.x))

    def _on_release(self, event):
        if self._dragging:
            self._dragging = False
            self._apply_val(self._x_to_val(event.x))
            if self._on_drag_end:
                self._on_drag_end()

    def _on_wheel(self, event):
        delta = self._wheel_step if event.delta > 0 else -self._wheel_step
        self._apply_val(self._value + delta)
        return "break"

    def _draw_pill(self, x1, y1, x2, y2, color):
        r = (y2 - y1) / 2
        if x2 - x1 <= y2 - y1:
            self.create_oval(x1, y1, x1 + (y2 - y1), y2, fill=color, outline="")
            return
        self.create_oval(x1, y1, x1 + 2 * r, y2, fill=color, outline="")
        self.create_oval(x2 - 2 * r, y1, x2, y2, fill=color, outline="")
        self.create_rectangle(x1 + r, y1, x2 - r, y2, fill=color, outline="")

    def _redraw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 30 or h < 10:
            return

        cy = h / 2
        x0 = self._pad
        x1 = w - self._pad
        track_h = 5
        ty1 = cy - track_h / 2
        ty2 = cy + track_h / 2

        self._draw_pill(x0, ty1, x1, ty2, self._theme["track"])

        ratio = self._value / 100.0
        tx = x0 + (x1 - x0) * ratio
        fill_col = "#5c707a" if self._muted else (
            self._theme["accent_hover"] if self._hover else self._theme["accent"]
        )
        if self._value > 0:
            self._draw_pill(x0, ty1, max(x0 + track_h, tx), ty2, fill_col)

        # Clean luminous white thumb matching mockup
        r = 8.4 if (self._hover or self._dragging) else 7.4
        ring_col = "#5c707a" if self._muted else self._theme["thumb_ring"]
        self.create_oval(
            tx - r, cy - r, tx + r, cy + r,
            fill=self._theme["thumb_fill"], outline=ring_col, width=1.6,
        )


class AutoHideScrollbar(tk.Canvas):
    """3x wider rounded pill scrollbar that stays completely hidden when all apps fit."""

    def __init__(self, parent, target_canvas, theme, bg="#0a161c", width=24):
        super().__init__(parent, width=width, bg=bg, highlightthickness=0, bd=0)
        self._target = target_canvas
        self._theme = theme
        self._top = 0.0
        self._bot = 1.0
        self._hover = False
        self._dragging = False
        self._drag_offset = 0.0
        self._visible = False

        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<MouseWheel>", self._on_wheel)

    def _set_hover(self, state):
        self._hover = state
        self._redraw()

    def set(self, first, last):
        self._top = max(0.0, min(1.0, float(first)))
        self._bot = max(0.0, min(1.0, float(last)))
        self._visible = (self._bot - self._top) < 0.995
        self.config(cursor="hand2" if self._visible else "")
        self._redraw()

    def _on_wheel(self, event):
        if self._visible:
            self._target.yview_scroll(int(-1 * (event.delta / 120)), "units")
        return "break"

    def _on_press(self, event):
        if not self._visible:
            return
        h = max(1, self.winfo_height())
        y_frac = event.y / h
        if self._top <= y_frac <= self._bot:
            self._dragging = True
            self._drag_offset = y_frac - self._top
        else:
            span = self._bot - self._top
            self._target.yview_moveto(max(0.0, min(1.0 - span, y_frac - span / 2)))
            self._dragging = True
            self._drag_offset = span / 2

    def _on_drag(self, event):
        if not self._dragging or not self._visible:
            return
        h = max(1, self.winfo_height())
        y_frac = event.y / h
        self._target.yview_moveto(max(0.0, min(1.0, y_frac - self._drag_offset)))

    def _on_release(self, event):
        self._dragging = False

    def _redraw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if h < 24 or not self._visible:
            return

        pad_x = 5
        tx1, tx2 = pad_x, w - pad_x
        r_tr = (tx2 - tx1) / 2
        tr_col = self._theme["scroll_track"]
        self.create_oval(tx1, 4, tx2, 4 + 2 * r_tr, fill=tr_col, outline="")
        self.create_oval(tx1, h - 4 - 2 * r_tr, tx2, h - 4, fill=tr_col, outline="")
        self.create_rectangle(tx1, 4 + r_tr, tx2, h - 4 - r_tr, fill=tr_col, outline="")

        ty1 = max(6, int(self._top * (h - 12)) + 6)
        ty2 = min(h - 6, max(ty1 + 36, int(self._bot * (h - 12)) + 6))
        col = self._theme["scroll_hover"] if (self._hover or self._dragging) else self._theme["scroll_thumb"]

        bx1, bx2 = pad_x + 2, w - pad_x - 2
        r = (bx2 - bx1) / 2
        self.create_oval(bx1, ty1, bx2, ty1 + 2 * r, fill=col, outline="")
        self.create_oval(bx1, ty2 - 2 * r, bx2, ty2, fill=col, outline="")
        if ty2 - ty1 > 2 * r:
            self.create_rectangle(bx1, ty1 + r, bx2, ty2 - r, fill=col, outline="")


# =====================================================
# AUDIOFLIP v3 — EXACT MOCKUP FLYOUT UI
# =====================================================


class AudioFlipFlyout:
    WIDTH = 424
    HEIGHT = 564

    def __init__(self, master):
        self.master = master
        self.win = None
        self.cache = AudioMixerCache()
        self.theme_name = _load_saved_theme()
        self._dragging_key = None
        self._refresh_job = None
        self._app_rows = {}
        self._app_order = []
        self._master_muted = False
        self._drag_origin = None
        self._tk_refs = []
        self._app_tk_icons = {}
        self._tooltip_win = None

    @property
    def theme(self):
        return THEMES[self.theme_name]

    def _position_bottom_right(self):
        left, top, right, bottom = _get_work_area()
        margin = 14
        x = max(left + margin, right - self.WIDTH - margin)
        y = max(top + margin, bottom - self.HEIGHT - margin)
        self.win.geometry(f"{self.WIDTH}x{self.HEIGHT}+{x}+{y}")

    def _keep(self, pil_img):
        ph = ImageTk.PhotoImage(pil_img, master=self.win)
        self._tk_refs.append(ph)
        return ph

    def toggle_theme(self):
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        _save_theme(self.theme_name)
        if self.win is not None and self.win.winfo_exists():
            pos = (self.win.winfo_x(), self.win.winfo_y())
            self._build_ui(preserve_pos=pos)

    def is_visible(self):
        return self.win is not None and self.win.winfo_exists() and self.win.state() == "normal"

    def toggle(self):
        if self.is_visible():
            self.hide()
        else:
            self.open()

    def open(self):
        if self.win is not None and self.win.winfo_exists():
            self._position_bottom_right()
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            self.refresh_now()
            self._schedule_refresh()
            return

        self.win = tk.Toplevel(self.master)
        self.win.title("AudioFlip v3.1")
        _apply_window_icon(self.win)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self._position_bottom_right()
        self._build_ui()

    def _build_ui(self, preserve_pos=None):
        if self._refresh_job is not None:
            try:
                self.master.after_cancel(self._refresh_job)
            except Exception:
                pass
            self._refresh_job = None

        self._hide_tooltip()
        for child in self.win.winfo_children():
            child.destroy()

        t = self.theme
        self._tk_refs.clear()
        self._app_tk_icons.clear()

        ico_fg = (238, 246, 250, 255) if t["is_dark"] else (23, 32, 42, 255)
        ico_muted = (195, 212, 220, 255) if t["is_dark"] else (92, 107, 122, 255)

        self._ph_logo = self._keep(_make_app_logo_badge(44))
        self._ph_spk_w = self._keep(_draw_vector_icon("speaker", 17, (255, 255, 255, 255)))
        self._ph_spk_m = self._keep(_draw_vector_icon("speaker", 17, ico_muted))
        self._ph_hp_w = self._keep(_draw_vector_icon("headphone", 17, (255, 255, 255, 255)))
        self._ph_hp_m = self._keep(_draw_vector_icon("headphone", 17, ico_muted))
        self._ph_dev_spk = self._keep(_draw_vector_icon("speaker_box", 18, ico_fg))
        self._ph_dev_hp = self._keep(_draw_vector_icon("headphone", 18, ico_fg))
        self._ph_sliders = self._keep(_draw_vector_icon("sliders", 16, ico_fg))
        ico_accent = (34, 211, 238, 255) if t["is_dark"] else (8, 145, 178, 255)
        self._ph_vol_on = self._keep(_draw_vector_icon("speaker", 16, ico_fg))
        self._ph_vol_spk_pinned = self._keep(_draw_vector_icon("speaker", 16, ico_accent))
        self._ph_vol_hp = self._keep(_draw_vector_icon("headphone", 16, ico_fg))
        self._ph_vol_hp_pinned = self._keep(_draw_vector_icon("headphone", 16, ico_accent))
        self._ph_vol_mute = self._keep(_draw_vector_icon("speaker_mute", 16, t["mute_red"]))
        self._ph_system = self._keep(_draw_vector_icon("system", 20))
        self._ph_refresh_sm = self._keep(_draw_vector_icon("refresh", 13, ico_fg))
        self._ph_refresh = self._keep(_draw_vector_icon("refresh", 15, ico_fg))
        self._ph_close = self._keep(_draw_vector_icon("close", 13, ico_fg))
        self._ph_theme = self._keep(_draw_vector_icon("sun" if t["is_dark"] else "moon", 15, ico_fg))

        # ---- Full-Window Abyssal Teal Wave Backdrop ----
        self.bg_pil = _make_backdrop(self.WIDTH, self.HEIGHT, self.theme_name)
        self._ph_bg = self._keep(self.bg_pil)

        self.root_canvas = tk.Canvas(
            self.win, width=self.WIDTH, height=self.HEIGHT, bg=t["bg"], highlightthickness=0, bd=0
        )
        self.root_canvas.pack(fill="both", expand=True)
        self.root_canvas.create_image(0, 0, anchor="nw", image=self._ph_bg)

        # ---- Header: [Logo Badge] AudioFlip / Smart Audio Control • v3   (☀️) (⟳) (✕) ----
        self.root_canvas.create_image(20, 20, anchor="nw", image=self._ph_logo)
        self.root_canvas.create_text(
            76, 33, text="AudioFlip", anchor="w",
            fill=t["text"], font=("Segoe UI Semibold", 16),
        )
        self.root_canvas.create_text(
            76, 56, text="Smart Audio Control   •   v3.1", anchor="w",
            fill=t["text_sec"], font=("Segoe UI", 9),
        )

        # Draggable header zone
        drag_zone = self.root_canvas.create_rectangle(0, 0, self.WIDTH - 134, 78, fill="", outline="")
        self.root_canvas.tag_bind(drag_zone, "<ButtonPress-1>", self._start_move)
        self.root_canvas.tag_bind(drag_zone, "<B1-Motion>", self._do_move)

        # 3 Circular glass action buttons on top right
        self._build_circle_btn(self.WIDTH - 108, 40, self._ph_theme, self.toggle_theme)
        self._build_circle_btn(self.WIDTH - 68, 40, self._ph_refresh, self.refresh_now)
        self._build_circle_btn(self.WIDTH - 28, 40, self._ph_close, self.hide)

        # ---- Glowing Cyan Segmented Switcher Pill (Speakers | Headphones) ----
        self._seg_x, self._seg_y = 18, 88
        self._seg_w, self._seg_h = self.WIDTH - 36, 46
        self._seg_canvas = tk.Canvas(
            self.win, width=self._seg_w, height=self._seg_h, highlightthickness=0, bd=0, cursor="hand2"
        )
        self.root_canvas.create_window(self._seg_x, self._seg_y, anchor="nw", window=self._seg_canvas)

        seg_bg_crop = self.bg_pil.crop(
            (self._seg_x, self._seg_y, self._seg_x + self._seg_w, self._seg_y + self._seg_h)
        ).convert("RGBA")
        seg_outer = _make_rounded_box(
            self._seg_w, self._seg_h, radius=23, fill=t["pill_bg_rgba"], border=t["border_rgba"]
        )
        self._ph_seg_base = self._keep(Image.alpha_composite(seg_bg_crop, seg_outer))
        self._ph_seg_active = self._keep(
            _make_cyan_glow_pill((self._seg_w - 8) // 2, self._seg_h - 8, is_dark=t["is_dark"])
        )
        self._seg_canvas.bind("<Button-1>", self._on_segment_click)
        self._draw_segmented_switcher(_detect_current_mode())

        # ---- Master Volume Card ----
        mc_x, mc_y, mc_w, mc_h = 18, 148, self.WIDTH - 36, 90
        mc_crop = self.bg_pil.crop((mc_x, mc_y, mc_x + mc_w, mc_y + mc_h)).convert("RGBA")
        mc_box = _make_rounded_box(mc_w, mc_h, radius=16, fill=t["card_rgba"], border=t["border_rgba"])
        self._ph_master_card = self._keep(Image.alpha_composite(mc_crop, mc_box))
        self.root_canvas.create_image(mc_x, mc_y, anchor="nw", image=self._ph_master_card)

        # Device icon + Device name
        self.master_dev_icon = self.root_canvas.create_image(
            mc_x + 24, mc_y + 26, image=self._ph_dev_spk
        )
        self.master_dev_text = self.root_canvas.create_text(
            mc_x + 44, mc_y + 26, text="Speakers (Realtek(R) Audio)", anchor="w",
            fill=t["text"], font=("Segoe UI Semibold", 10),
        )

        # Rounded percentage pill badge on top right of Master Card
        mb_w, mb_h = 52, 24
        mb_img = _make_rounded_box(
            mb_w, mb_h, radius=12, fill=t["master_badge_rgba"], border=t["master_badge_border"]
        )
        self._ph_master_badge = self._keep(mb_img)
        self.root_canvas.create_image(
            mc_x + mc_w - mb_w - 14, mc_y + 14, anchor="nw", image=self._ph_master_badge
        )
        self.master_pct_text = self.root_canvas.create_text(
            mc_x + mc_w - 14 - mb_w // 2, mc_y + 26, text="100%", anchor="center",
            fill=t["accent"], font=("Segoe UI Semibold", 9),
        )

        # Master mute icon + glowing cyan slider
        self.master_mute_btn = tk.Button(
            self.win,
            image=self._ph_vol_on,
            command=self._toggle_master_mute,
            bg=t["card"],
            activebackground=t["btn_hover"],
            relief="flat",
            bd=0,
            cursor="hand2",
            width=26,
            height=26,
        )
        self.root_canvas.create_window(mc_x + 14, mc_y + 50, anchor="nw", window=self.master_mute_btn)

        self.master_slider = CyanGlowSlider(
            self.win,
            t,
            value=100,
            bg=t["card"],
            on_change=self._on_master_change,
            on_drag_start=lambda: self._set_dragging("__master__"),
            on_drag_end=self._clear_dragging,
            wheel_step=4,
            height=28,
        )
        self.root_canvas.create_window(
            mc_x + 48, mc_y + 49, anchor="nw", width=mc_w - 64, height=28, window=self.master_slider
        )

        # ---- App Volume Mixer Section Header + [⟳ Reset to 100%] Pill ----
        hdr_y = 262
        self.root_canvas.create_image(28, hdr_y, image=self._ph_sliders)
        self.root_canvas.create_text(
            46, hdr_y, text="App Volume Mixer", anchor="w",
            fill=t["text"], font=("Segoe UI Semibold", 10),
        )

        rst_w, rst_h = 114, 28
        rst_x, rst_y = self.WIDTH - 18 - rst_w, hdr_y - rst_h // 2
        rst_crop = self.bg_pil.crop((rst_x, rst_y, rst_x + rst_w, rst_y + rst_h)).convert("RGBA")
        rst_pill = _make_rounded_box(
            rst_w, rst_h, radius=14, fill=t["pill_bg_rgba"], border=t["border_rgba"]
        )
        self._ph_reset_pill = self._keep(Image.alpha_composite(rst_crop, rst_pill))
        rst_bg_id = self.root_canvas.create_image(rst_x, rst_y, anchor="nw", image=self._ph_reset_pill)
        rst_ico_id = self.root_canvas.create_image(rst_x + 16, hdr_y, image=self._ph_refresh_sm)
        rst_txt_id = self.root_canvas.create_text(
            rst_x + 28, hdr_y, text="Reset to 100%", anchor="w",
            fill=t["text"], font=("Segoe UI Semibold", 8),
        )
        for item in (rst_bg_id, rst_ico_id, rst_txt_id):
            self.root_canvas.tag_bind(item, "<Button-1>", lambda e: self._reset_all_apps())
            self.root_canvas.tag_bind(item, "<Enter>", lambda e: self.root_canvas.config(cursor="hand2"))
            self.root_canvas.tag_bind(item, "<Leave>", lambda e: self.root_canvas.config(cursor=""))

        # ---- Seamless Rounded Apps Mother Box + Auto-Hide 3x Scrollbar ----
        area_x, area_y = 18, 286
        area_w, area_h = self.WIDTH - 36, self.HEIGHT - 304
        mother_hex = t["mother"]

        al_crop = self.bg_pil.crop((area_x, area_y, area_x + area_w, area_y + area_h)).convert("RGBA")
        al_box = _make_rounded_box(
            area_w, area_h, radius=16, fill=t["mother_rgba"], border=t["border_rgba"]
        )
        self._ph_apps_bg = self._keep(Image.alpha_composite(al_crop, al_box))
        self.root_canvas.create_image(area_x, area_y, anchor="nw", image=self._ph_apps_bg)

        scroll_w = 24
        inner_x = area_x + 10
        inner_y = area_y + 12
        inner_w = area_w - 20 - scroll_w
        inner_h = area_h - 24

        self.apps_canvas = tk.Canvas(
            self.win, width=inner_w, height=inner_h, bg=mother_hex, highlightthickness=0, bd=0
        )
        self.root_canvas.create_window(
            inner_x, inner_y, anchor="nw", width=inner_w, height=inner_h, window=self.apps_canvas
        )

        self.side_scroll = AutoHideScrollbar(self.win, self.apps_canvas, t, bg=mother_hex, width=scroll_w)
        self.root_canvas.create_window(
            area_x + area_w - scroll_w - 6, inner_y, anchor="nw", width=scroll_w, height=inner_h, window=self.side_scroll
        )
        self.apps_canvas.configure(yscrollcommand=self.side_scroll.set)

        self.apps_container = tk.Frame(self.apps_canvas, bg=mother_hex)
        self.apps_container.bind(
            "<Configure>",
            lambda e: self.apps_canvas.configure(scrollregion=self.apps_canvas.bbox("all")),
        )
        self.apps_canvas.create_window((0, 0), window=self.apps_container, anchor="nw", width=inner_w)

        # Pre-render App Row Card + Icon Tile + Percentage Pill Badge (exact mockup!)
        self._app_card_w = inner_w - 2
        self._app_card_h = 48
        row_img = Image.alpha_composite(
            Image.new("RGBA", (self._app_card_w, self._app_card_h), t["mother_rgba"]),
            _make_rounded_box(
                self._app_card_w, self._app_card_h, radius=12, fill=t["subcard_rgba"], border=t["border_rgba"]
            ),
        )
        # Rounded square icon tile on the left (34x34)
        tile_img = _make_rounded_box(34, 34, radius=9, fill=t["icon_tile_rgba"], border=t["icon_tile_border"])
        row_img.alpha_composite(tile_img, (8, (self._app_card_h - 34) // 2))

        # Rounded percentage pill badge on the right (48x24)
        self._app_badge_w = 48
        badge_img = _make_rounded_box(self._app_badge_w, 24, radius=11, fill=t["badge_rgba"], border=t["badge_border"])
        row_img.alpha_composite(badge_img, (self._app_card_w - self._app_badge_w - 8, (self._app_card_h - 24) // 2))

        self._ph_app_card = self._keep(row_img)

        self.win.bind("<MouseWheel>", self._on_global_wheel)
        self.win.bind("<Escape>", lambda e: self.hide())

        if preserve_pos:
            self.win.geometry(f"{self.WIDTH}x{self.HEIGHT}+{preserve_pos[0]}+{preserve_pos[1]}")

        _apply_win11_window_style(self.win, is_dark=t["is_dark"], alpha=0.96)

        self._app_rows.clear()
        self._app_order.clear()
        self.refresh_now()
        self._schedule_refresh()

    def _build_circle_btn(self, cx, cy, photo, command):
        r = 15
        t = self.theme
        oval = self.root_canvas.create_oval(
            cx - r, cy - r, cx + r, cy + r, fill=t["btn_bg"], outline=t["btn_border"], width=1
        )
        img_id = self.root_canvas.create_image(cx, cy, image=photo)

        def on_enter(e):
            self.root_canvas.itemconfig(oval, fill=t["btn_hover"])
            self.root_canvas.config(cursor="hand2")

        def on_leave(e):
            self.root_canvas.itemconfig(oval, fill=t["btn_bg"])
            self.root_canvas.config(cursor="")

        for item in (oval, img_id):
            self.root_canvas.tag_bind(item, "<Button-1>", lambda e: command())
            self.root_canvas.tag_bind(item, "<Enter>", on_enter)
            self.root_canvas.tag_bind(item, "<Leave>", on_leave)

    def _draw_segmented_switcher(self, mode):
        t = self.theme
        c = self._seg_canvas
        c.delete("all")
        c.create_image(0, 0, anchor="nw", image=self._ph_seg_base)

        half = self._seg_w // 2
        if mode == "headphone":
            c.create_image(half + 2, 4, anchor="nw", image=self._ph_seg_active)
            spk_ico, spk_col = self._ph_spk_m, t["text_sec"]
            hp_ico, hp_col = self._ph_hp_w, "#ffffff"
        else:
            c.create_image(4, 4, anchor="nw", image=self._ph_seg_active)
            spk_ico, spk_col = self._ph_spk_w, "#ffffff"
            hp_ico, hp_col = self._ph_hp_m, t["text_sec"]

        c.create_image(half // 2 - 36, self._seg_h // 2, image=spk_ico)
        c.create_text(
            half // 2 - 20, self._seg_h // 2, text="Speakers", anchor="w",
            fill=spk_col, font=("Segoe UI Semibold", 10),
        )

        c.create_image(half + half // 2 - 44, self._seg_h // 2, image=hp_ico)
        c.create_text(
            half + half // 2 - 28, self._seg_h // 2, text="Headphones", anchor="w",
            fill=hp_col, font=("Segoe UI Semibold", 10),
        )

    def set_mode_instant(self, mode, dev_name=None):
        """Instant 0ms UI update when clicking Speakers or Headphones."""
        if self.win is None or not self.win.winfo_exists():
            return
        self._draw_segmented_switcher(mode)
        self.root_canvas.itemconfig(
            self.master_dev_icon, image=self._ph_dev_hp if mode == "headphone" else self._ph_dev_spk
        )
        if dev_name:
            short_dev = dev_name if len(dev_name) <= 30 else dev_name[:28] + "…"
            self.root_canvas.itemconfig(self.master_dev_text, text=short_dev)

    def _on_segment_click(self, event):
        if event.x < self._seg_w // 2:
            self.set_mode_instant("speaker")
            switch_to_speaker()
        else:
            self.set_mode_instant("headphone")
            switch_to_headphone()

    def _start_move(self, event):
        self._drag_origin = (event.x_root - self.win.winfo_x(), event.y_root - self.win.winfo_y())

    def _do_move(self, event):
        if self._drag_origin:
            x = event.x_root - self._drag_origin[0]
            y = event.y_root - self._drag_origin[1]
            self.win.geometry(f"+{x}+{y}")

    def _on_global_wheel(self, event):
        if self.master_slider.is_hovered:
            return
        for row in self._app_rows.values():
            if row["slider"].is_hovered:
                return
        try:
            self.apps_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except Exception:
            pass

    def hide(self):
        self._hide_tooltip()
        if self._refresh_job is not None:
            try:
                self.master.after_cancel(self._refresh_job)
            except Exception:
                pass
            self._refresh_job = None
        if self.win is not None and self.win.winfo_exists():
            self.win.withdraw()

    def _set_dragging(self, key):
        self._dragging_key = key

    def _clear_dragging(self):
        self._dragging_key = None

    def sync_master_volume_ui(self, pct, muted=None):
        if self.win is None or not self.win.winfo_exists():
            return
        if muted is not None:
            self._master_muted = muted
            self._render_master_mute()
        if self._dragging_key != "__master__":
            self.master_slider.set(pct, muted=self._master_muted)
            self.root_canvas.itemconfig(self.master_pct_text, text=f"{pct}%")

    def _on_master_change(self, pct):
        self.root_canvas.itemconfig(self.master_pct_text, text=f"{pct}%")
        self.cache.set_master_volume(pct)

    def _toggle_master_mute(self):
        self._master_muted = not self._master_muted
        self.cache.set_master_mute(self._master_muted)
        self._render_master_mute()

    def _render_master_mute(self):
        self.master_slider.set_muted(self._master_muted)
        self.master_mute_btn.config(image=self._ph_vol_mute if self._master_muted else self._ph_vol_on)

    def _get_app_btn_icon(self, route, pinned=False):
        if route == "muted":
            return self._ph_vol_mute
        if route == "headphone":
            return self._ph_vol_hp_pinned if pinned else self._ph_vol_hp
        return self._ph_vol_spk_pinned if pinned else self._ph_vol_on

    @staticmethod
    def _get_app_btn_tooltip(route, next_route, is_sys=False):
        names = {"speaker": "Speakers", "headphone": "Headphones", "muted": "Mute (0%)"}
        if is_sys:
            return "Muted (0%) — Click to Unmute" if route == "muted" else "Click to Mute"
        cur_name = names.get(route, "Speakers")
        nxt_name = names.get(next_route, "Headphones")
        return f"{cur_name} — Click for {nxt_name}"

    def _on_app_change(self, app_key, pct):
        row = self._app_rows.get(app_key)
        self.cache.set_app_volume(app_key, pct)
        if row:
            row["volume"] = pct
            if row["muted"] and pct > 0:
                eff = self.cache._effective_route(app_key)
                row["muted"] = False
                row["route"] = eff
                row["slider"].set_muted(False)
                row["mute_btn"].config(image=self._get_app_btn_icon(eff, row.get("pinned", False)))
            row["card"].itemconfig(row["pct_id"], text=f"{pct}%")

    def _cycle_app_output(self, app_key):
        row = self._app_rows.get(app_key)
        if not row:
            return
        cur_vol = row.get("volume", 100)
        cur_muted = row.get("muted", False)
        res = self.cache.cycle_app_output(app_key, current_vol=cur_vol, current_muted=cur_muted)
        row["muted"] = res["muted"]
        row["route"] = res["route"]
        row["pinned"] = res["pinned"]
        row["next_route"] = res["next_route"]
        row["volume"] = res["volume"]
        row["slider"].set(res["volume"], muted=res["muted"])
        row["card"].itemconfig(row["pct_id"], text=f"{res['volume']}%")
        row["mute_btn"].config(image=self._get_app_btn_icon(res["route"], res["pinned"]))
        self._hide_tooltip()

    def _reset_all_apps(self):
        self.cache.reset_all_apps()
        mode = self.cache.active_mode
        other = "headphone" if mode == "speaker" else "speaker"
        for app_key, row in self._app_rows.items():
            row["muted"] = False
            row["route"] = mode
            row["pinned"] = False
            row["next_route"] = "muted" if app_key == "__system_sounds__" else other
            row["volume"] = 100
            row["slider"].set(100, muted=False)
            row["card"].itemconfig(row["pct_id"], text="100%")
            row["mute_btn"].config(image=self._get_app_btn_icon(mode, False))

    def _get_app_tk_icon(self, app):
        key = app["key"]
        if key == "__system_sounds__":
            return self._ph_system
        if key in self._app_tk_icons:
            return self._app_tk_icons[key]
        pil_ico = _extract_exe_icon(app.get("exe_path", ""), size=22)
        if pil_ico is not None:
            ph = ImageTk.PhotoImage(pil_ico, master=self.win)
            self._app_tk_icons[key] = ph
            return ph
        return self._ph_system

    def _show_tooltip(self, text, x_root, y_root):
        self._hide_tooltip()
        t = self.theme
        tw = tk.Toplevel(self.win)
        tw.overrideredirect(True)
        tw.attributes("-topmost", True)
        tw.configure(bg=t["accent"])
        lbl = tk.Label(
            tw, text=text, fg=t["text"], bg=t["bg"], font=("Segoe UI Semibold", 8), padx=8, pady=3
        )
        lbl.pack(padx=1, pady=1)
        tw.geometry(f"+{x_root + 12}+{y_root - 28}")
        self._tooltip_win = tw

    def _hide_tooltip(self):
        if self._tooltip_win is not None:
            try:
                self._tooltip_win.destroy()
            except Exception:
                pass
            self._tooltip_win = None

    def _rebuild_app_list(self, apps):
        t = self.theme
        self._hide_tooltip()
        for child in self.apps_container.winfo_children():
            child.destroy()
        self._app_rows.clear()
        self._app_order = [a["key"] for a in apps]

        if not apps:
            tk.Label(
                self.apps_container,
                text="No active audio apps right now\nPlay audio in a browser or player to control it here",
                fg=t["text_sec"],
                bg=t["mother"],
                font=("Segoe UI", 9),
                justify="center",
                pady=40,
            ).pack(fill="x")
            return

        row_bg = t["subcard"]
        cy = self._app_card_h // 2
        for app in apps:
            key = app["key"]
            card = tk.Canvas(
                self.apps_container,
                width=self._app_card_w,
                height=self._app_card_h,
                bg=t["mother"],
                highlightthickness=0,
                bd=0,
            )
            card.pack(pady=(0, 7))
            card.create_image(0, 0, anchor="nw", image=self._ph_app_card)

            # Real App Icon inside the rounded square tile (x=25, y=cy)
            app_icon = self._get_app_tk_icon(app)
            ico_id = card.create_image(25, cy, image=app_icon)
            card.tag_bind(
                ico_id,
                "<Enter>",
                lambda e, lbl=app["label"]: self._show_tooltip(lbl, e.x_root, e.y_root),
            )
            card.tag_bind(ico_id, "<Leave>", lambda e: self._hide_tooltip())

            # 3-State Output & Mute button (Speakers -> Headphones -> Muted 0%)
            route = app.get("route", "muted" if app["muted"] else self.cache.active_mode)
            pinned = app.get("pinned", False)
            next_route = app.get("next_route", "headphone")
            mute_btn = tk.Button(
                card,
                image=self._get_app_btn_icon(route, pinned),
                command=lambda k=key: self._cycle_app_output(k),
                bg=row_bg,
                activebackground=t["btn_hover"],
                relief="flat",
                bd=0,
                cursor="hand2",
                width=24,
                height=24,
            )
            mute_btn.bind(
                "<Enter>",
                lambda e, k=key: self._show_tooltip(
                    self._get_app_btn_tooltip(
                        self._app_rows[k]["route"],
                        self._app_rows[k]["next_route"],
                        is_sys=(k == "__system_sounds__"),
                    ),
                    e.x_root,
                    e.y_root,
                )
                if k in self._app_rows
                else None,
            )
            mute_btn.bind("<Leave>", lambda e: self._hide_tooltip())
            card.create_window(50, cy, anchor="w", window=mute_btn)

            # Glowing Cyan Pill Slider
            slider_x = 80
            slider_w = max(80, self._app_card_w - slider_x - self._app_badge_w - 16)
            slider = CyanGlowSlider(
                card,
                t,
                value=app["volume"],
                bg=row_bg,
                on_change=lambda v, k=key: self._on_app_change(k, v),
                on_drag_start=lambda k=key: self._set_dragging(k),
                on_drag_end=self._clear_dragging,
                wheel_step=4,
                height=26,
            )
            slider.set_muted(app["muted"])
            card.create_window(slider_x, cy, anchor="w", width=slider_w, height=26, window=slider)

            # Centered percentage inside right rounded pill badge
            pct_id = card.create_text(
                self._app_card_w - 8 - self._app_badge_w // 2,
                cy,
                text=f"{app['volume']}%",
                anchor="center",
                fill=t["text"],
                font=("Segoe UI Semibold", 9),
            )

            self._app_rows[key] = {
                "card": card,
                "pct_id": pct_id,
                "mute_btn": mute_btn,
                "slider": slider,
                "muted": app["muted"],
                "route": route,
                "pinned": pinned,
                "next_route": next_route,
                "volume": app["volume"],
            }

    def refresh_now(self):
        if self.win is None or not self.win.winfo_exists() or self.win.state() != "normal":
            return

        mode = _detect_current_mode()
        self._draw_segmented_switcher(mode)
        self.root_canvas.itemconfig(
            self.master_dev_icon, image=self._ph_dev_hp if mode == "headphone" else self._ph_dev_spk
        )

        pct, muted, dev_name, apps = self.cache.refresh()
        short_dev = dev_name if len(dev_name) <= 30 else dev_name[:28] + "…"
        self.root_canvas.itemconfig(self.master_dev_text, text=short_dev)
        self._master_muted = muted
        self._render_master_mute()
        if self._dragging_key != "__master__":
            self.master_slider.set(pct, muted=muted)
            self.root_canvas.itemconfig(self.master_pct_text, text=f"{pct}%")

        new_order = [a["key"] for a in apps]
        if new_order != self._app_order:
            self._rebuild_app_list(apps)
        else:
            for app in apps:
                key = app["key"]
                row = self._app_rows.get(key)
                if not row:
                    continue
                route = app.get("route", "muted" if app["muted"] else mode)
                pinned = app.get("pinned", False)
                row["muted"] = app["muted"]
                row["route"] = route
                row["pinned"] = pinned
                row["next_route"] = app.get("next_route", "headphone")
                row["mute_btn"].config(image=self._get_app_btn_icon(route, pinned))
                if self._dragging_key != key:
                    row["volume"] = app["volume"]
                    row["slider"].set(app["volume"], muted=app["muted"])
                    row["card"].itemconfig(row["pct_id"], text=f"{app['volume']}%")

    def _schedule_refresh(self):
        if self._refresh_job is not None:
            try:
                self.master.after_cancel(self._refresh_job)
            except Exception:
                pass
        if self.win is not None and self.win.winfo_exists() and self.win.state() == "normal":
            self._refresh_job = self.master.after(500, self._tick_refresh)

    def _tick_refresh(self):
        self._refresh_job = None
        if self.win is not None and self.win.winfo_exists() and self.win.state() == "normal":
            if self._dragging_key is None:
                self.refresh_now()
            self._schedule_refresh()


# =====================================================
# CUSTOMIZABLE HOTKEY MANAGER & SETTINGS POPUP
# =====================================================

_open_hotkey = _load_pref("OpenHotkey", DEFAULT_OPEN_HOTKEY)
_switch_hotkey = _load_pref("SwitchHotkey", DEFAULT_SWITCH_HOTKEY)
_registered_hotkeys = []


def _apply_hotkeys():
    global _registered_hotkeys
    for handle in _registered_hotkeys:
        try:
            keyboard.remove_hotkey(handle)
        except Exception:
            pass
    _registered_hotkeys = []

    if _switch_hotkey and _switch_hotkey != "none":
        try:
            _registered_hotkeys.append(keyboard.add_hotkey(_switch_hotkey, switch_audio))
        except Exception:
            pass

    if _open_hotkey and _open_hotkey not in ("none", "shift+left_click"):
        try:
            _registered_hotkeys.append(keyboard.add_hotkey(_open_hotkey, toggle_flyout))
        except Exception:
            pass


class HotkeySettingsDialog:
    def __init__(self, master):
        self.master = master
        self.win = None
        self._recording_target = None

    def open(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            self._refresh_labels()
            return

        t = flyout_ui.theme
        self.win = tk.Toplevel(self.master)
        self.win.title("AudioFlip v3.1 — Hotkey Settings")
        _apply_window_icon(self.win)
        self.win.geometry("370x270")
        self.win.resizable(False, False)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=t["bg"])
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        # Center near bottom-right
        left, top, right, bottom = _get_work_area()
        x = max(left + 20, right - 370 - 40)
        y = max(top + 20, bottom - 270 - 60)
        self.win.geometry(f"370x270+{x}+{y}")

        pad = tk.Frame(self.win, bg=t["bg"], padx=18, pady=16)
        pad.pack(fill="both", expand=True)

        tk.Label(
            pad, text="Shortcut Settings", fg=t["text"], bg=t["bg"],
            font=("Segoe UI Semibold", 13), anchor="w",
        ).pack(fill="x", pady=(0, 12))

        # --- Open Panel Hotkey ---
        tk.Label(
            pad, text="Open AudioFlip Panel:", fg=t["text_sec"], bg=t["bg"],
            font=("Segoe UI Semibold", 9), anchor="w",
        ).pack(fill="x")

        row1 = tk.Frame(pad, bg=t["bg"])
        row1.pack(fill="x", pady=(4, 12))

        self.open_lbl = tk.Label(
            row1, text=_format_hotkey_label(_open_hotkey), fg=t["accent"], bg=t["card"],
            font=("Segoe UI Semibold", 9), padx=10, pady=6, anchor="w",
        )
        self.open_lbl.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.open_rec_btn = tk.Button(
            row1, text="Change", command=lambda: self._start_record("open"),
            bg=t["btn_bg"], fg=t["text"], activebackground=t["btn_hover"],
            activeforeground=t["text"], font=("Segoe UI Semibold", 8),
            relief="flat", padx=12, pady=5, cursor="hand2", bd=0,
        )
        self.open_rec_btn.pack(side="right")

        # --- Switch Audio Hotkey ---
        tk.Label(
            pad, text="Switch Speakers / Headphones:", fg=t["text_sec"], bg=t["bg"],
            font=("Segoe UI Semibold", 9), anchor="w",
        ).pack(fill="x")

        row2 = tk.Frame(pad, bg=t["bg"])
        row2.pack(fill="x", pady=(4, 14))

        self.switch_lbl = tk.Label(
            row2, text=_format_hotkey_label(_switch_hotkey), fg=t["accent"], bg=t["card"],
            font=("Segoe UI Semibold", 9), padx=10, pady=6, anchor="w",
        )
        self.switch_lbl.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.switch_rec_btn = tk.Button(
            row2, text="Change", command=lambda: self._start_record("switch"),
            bg=t["btn_bg"], fg=t["text"], activebackground=t["btn_hover"],
            activeforeground=t["text"], font=("Segoe UI Semibold", 8),
            relief="flat", padx=12, pady=5, cursor="hand2", bd=0,
        )
        self.switch_rec_btn.pack(side="right")

        # Hint label
        self.hint_lbl = tk.Label(
            pad, text="Default: Shift + Left Click on tray icon opens the panel.",
            fg=t["text_sec"], bg=t["bg"], font=("Segoe UI", 8), anchor="w",
        )
        self.hint_lbl.pack(fill="x", pady=(0, 12))

        # Bottom buttons
        bot = tk.Frame(pad, bg=t["bg"])
        bot.pack(fill="x")

        tk.Button(
            bot, text="Reset Defaults", command=self._reset_defaults,
            bg=t["btn_bg"], fg=t["text"], activebackground=t["btn_hover"],
            activeforeground=t["text"], font=("Segoe UI Semibold", 9),
            relief="flat", padx=12, pady=6, cursor="hand2", bd=0,
        ).pack(side="left")

        tk.Button(
            bot, text="Done", command=self.close,
            bg=t["accent"], fg="#061318", activebackground=t["accent_hover"],
            font=("Segoe UI Semibold", 9), relief="flat", padx=18, pady=6,
            cursor="hand2", bd=0,
        ).pack(side="right")

        self.win.bind("<KeyPress>", self._on_key_press)
        _apply_win11_window_style(self.win, is_dark=t["is_dark"], alpha=0.98)

    def _refresh_labels(self):
        if self.win is None or not self.win.winfo_exists():
            return
        self.open_lbl.config(text=_format_hotkey_label(_open_hotkey))
        self.switch_lbl.config(text=_format_hotkey_label(_switch_hotkey))

    def _start_record(self, target):
        self._recording_target = target
        if target == "open":
            self.open_lbl.config(text="Press keys... (Esc cancels)")
        else:
            self.switch_lbl.config(text="Press keys... (Esc cancels)")
        self.hint_lbl.config(text="Press any key combination (e.g. Ctrl+Alt+M, Alt+V, F9)")
        self.win.focus_force()

    def _on_key_press(self, event):
        global _open_hotkey, _switch_hotkey
        if not self._recording_target:
            return
        ks = (event.keysym or "").lower()
        if ks == "escape":
            self._recording_target = None
            self._refresh_labels()
            self.hint_lbl.config(text="Cancelled.")
            return
        if ks in ("control_l", "control_r", "alt_l", "alt_r", "shift_l", "shift_r", "super_l", "super_r"):
            return

        parts = []
        if event.state & 0x0004:
            parts.append("ctrl")
        if event.state & 0x0001:
            parts.append("shift")
        if event.state & 0x20000 or event.state & 0x0008:
            parts.append("alt")
        parts.append(ks)
        combo = "+".join(parts)

        if self._recording_target == "open":
            _open_hotkey = combo
            _save_pref("OpenHotkey", _open_hotkey)
        else:
            _switch_hotkey = combo
            _save_pref("SwitchHotkey", _switch_hotkey)

        self._recording_target = None
        _apply_hotkeys()
        self._refresh_labels()
        self.hint_lbl.config(text=f"Saved: {_format_hotkey_label(combo)}")

    def _reset_defaults(self):
        global _open_hotkey, _switch_hotkey
        self._recording_target = None
        _open_hotkey = DEFAULT_OPEN_HOTKEY
        _switch_hotkey = DEFAULT_SWITCH_HOTKEY
        _save_pref("OpenHotkey", _open_hotkey)
        _save_pref("SwitchHotkey", _switch_hotkey)
        _apply_hotkeys()
        self._refresh_labels()
        self.hint_lbl.config(text="Restored defaults (Shift + Left Click on Tray).")

    def close(self):
        self._recording_target = None
        if self.win is not None and self.win.winfo_exists():
            self.win.destroy()
            self.win = None


# =====================================================
# TRAY ICON MOUSE-WHEEL MASTER VOLUME CONTROLLER
# =====================================================


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", _POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class _NOTIFYICONIDENTIFIER(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("guidItem", _GUID),
    ]


_WH_MOUSE_LL = 14
_WM_MOUSEWHEEL = 0x020A
_HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

_user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
_user32.CallNextHookEx.restype = ctypes.c_ssize_t
_user32.SetWindowsHookExW.argtypes = [ctypes.c_int, _HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
_user32.SetWindowsHookExW.restype = wintypes.HHOOK
_user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
_user32.UnhookWindowsHookEx.restype = wintypes.BOOL

_shell32.Shell_NotifyIconGetRect.argtypes = [
    ctypes.POINTER(_NOTIFYICONIDENTIFIER),
    ctypes.POINTER(_RECT),
]
_shell32.Shell_NotifyIconGetRect.restype = ctypes.HRESULT

_vol_step_lock = threading.Lock()
_tray_hover_time = 0.0
_tray_hover_pos = (0, 0)
_vol_osd = None


class MiniVolumeOSD:
    """Tiny non-activating teal-glass HUD pill above the taskbar when scrolling over tray icon."""

    def __init__(self, master):
        self.master = master
        self.win = None
        self._hide_job = None

    def show_volume(self, pct, muted=False):
        if self.win is None or not self.win.winfo_exists():
            self.win = tk.Toplevel(self.master)
            self.win.overrideredirect(True)
            self.win.attributes("-topmost", True)
            self.win.configure(bg="#0c1d26")
            self.canvas = tk.Canvas(
                self.win, width=164, height=38, bg="#0c1d26", highlightthickness=1, highlightbackground="#22d3ee"
            )
            self.canvas.pack(fill="both", expand=True)
            _apply_win11_window_style(self.win, is_dark=True, alpha=0.94)

        left, top, right, bottom = _get_work_area()
        self.win.geometry(f"164x38+{right - 178}+{bottom - 50}")
        self.win.deiconify()
        self.win.lift()

        c = self.canvas
        c.delete("all")
        c.create_text(14, 19, text="🔇" if muted else "🔊", anchor="w", fill="#f1f7fa", font=("Segoe UI Emoji", 10))
        # Slim cyan bar
        bx0, bx1, by1, by2 = 38, 120, 16, 22
        c.create_rectangle(bx0, by1, bx1, by2, fill="#243a44", outline="")
        if pct > 0:
            fx = bx0 + int((bx1 - bx0) * (pct / 100.0))
            c.create_rectangle(bx0, by1, max(bx0 + 3, fx), by2, fill="#1ee3f5", outline="")
        c.create_text(154, 19, text=f"{pct}%", anchor="e", fill="#1ee3f5", font=("Segoe UI Semibold", 9))

        if self._hide_job is not None:
            try:
                self.master.after_cancel(self._hide_job)
            except Exception:
                pass
        self._hide_job = self.master.after(1100, self._hide)

    def _hide(self):
        self._hide_job = None
        if self.win is not None and self.win.winfo_exists():
            self.win.withdraw()


def _adjust_master_volume_step(delta_pct):
    """Adjust current default device Master Volume by delta_pct (+/-) instantly."""
    with _vol_step_lock:
        co_hr = _ole32.CoInitializeEx(None, 0)
        should_uninit = co_hr in (0, 1)
        try:
            dev = AudioUtilities.GetSpeakers()
            ep = dev.EndpointVolume
            cur_pct = int(round(ep.GetMasterVolumeLevelScalar() * 100))
            new_pct = max(0, min(100, cur_pct + delta_pct))
            if ep.GetMute() and delta_pct > 0:
                ep.SetMute(0, None)
            ep.SetMasterVolumeLevelScalar(new_pct / 100.0, None)

            if tray_icon is not None:
                mode_lbl = "Headphones" if current_mode == "headphone" else "Speakers"
                try:
                    tray_icon.title = f"AudioFlip v3.1 — {mode_lbl} ({new_pct}%)"
                except Exception:
                    pass
            if flyout_ui is not None and flyout_ui.is_visible():
                try:
                    root.after(0, lambda p=new_pct: flyout_ui.sync_master_volume_ui(p, False))
                except Exception:
                    pass
            elif _vol_osd is not None:
                try:
                    root.after(0, lambda p=new_pct: _vol_osd.show_volume(p, False))
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            if should_uninit:
                _ole32.CoUninitialize()


class TrayWheelVolumeHook:
    """Listens for mouse wheel scroll directly over the AudioFlip tray icon (taskbar or overflow)."""

    def __init__(self, step=4):
        self._step = step
        self._hook = None
        self._thread_id = None
        self._proc = None

    def _is_over_tray_icon(self, x, y):
        global _tray_hover_time
        # 1. Primary: Direct WM_MOUSEMOVE hover tracking from pystray._on_notify (works on ANY DPI & overflow tray!)
        now = time.monotonic()
        if (now - _tray_hover_time) < 3.0:
            hx, hy = _tray_hover_pos
            if abs(x - hx) <= 26 and abs(y - hy) <= 26:
                _tray_hover_time = now  # Keep active while user keeps scrolling!
                return True

        # 2. Secondary: Win32 Shell_NotifyIconGetRect exact bounding box check
        if tray_icon is None:
            return False
        hwnd = getattr(tray_icon, "_hwnd", None)
        if not hwnd:
            return False
        try:
            nii = _NOTIFYICONIDENTIFIER()
            nii.cbSize = ctypes.sizeof(nii)
            nii.hWnd = hwnd
            nii.uID = id(tray_icon) & 0xFFFFFFFF
            rect = _RECT()
            hr = _shell32.Shell_NotifyIconGetRect(ctypes.byref(nii), ctypes.byref(rect))
            if hr == 0:
                pad = 6
                if (rect.left - pad <= x <= rect.right + pad) and (rect.top - pad <= y <= rect.bottom + pad):
                    return True
        except Exception:
            pass
        return False

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        self._thread_id = _kernel32.GetCurrentThreadId()

        def _low_level_mouse_proc(nCode, wParam, lParam):
            if nCode >= 0 and wParam == _WM_MOUSEWHEEL:
                info = ctypes.cast(lParam, ctypes.POINTER(_MSLLHOOKSTRUCT)).contents
                if self._is_over_tray_icon(info.pt.x, info.pt.y):
                    wheel_delta = ctypes.c_short((info.mouseData >> 16) & 0xFFFF).value
                    step = self._step if wheel_delta > 0 else -self._step
                    threading.Thread(target=_adjust_master_volume_step, args=(step,), daemon=True).start()
                    return 1  # Consume wheel event over tray icon
            return _user32.CallNextHookEx(self._hook, nCode, wParam, lParam)

        self._proc = _HOOKPROC(_low_level_mouse_proc)
        self._hook = _user32.SetWindowsHookExW(_WH_MOUSE_LL, self._proc, None, 0)
        if not self._hook:
            return

        msg = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            _user32.TranslateMessage(ctypes.byref(msg))
            _user32.DispatchMessageW(ctypes.byref(msg))

        if self._hook:
            _user32.UnhookWindowsHookEx(self._hook)
            self._hook = None

    def stop(self):
        if self._thread_id:
            try:
                _user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)  # WM_QUIT
            except Exception:
                pass


# =====================================================
# HANDLERS & STARTUP
# =====================================================


def open_flyout(icon=None, item=None):
    root.after(0, flyout_ui.open)


def toggle_flyout(icon=None, item=None):
    root.after(0, flyout_ui.toggle)


def open_hotkey_settings(icon=None, item=None):
    root.after(0, hotkey_dialog.open)


def quit_app(icon=None, item=None):
    try:
        tray_wheel_hook.stop()
    except Exception:
        pass
    if tray_icon is not None:
        try:
            tray_icon.stop()
        except Exception:
            pass
    try:
        root.after(0, root.destroy)
    except Exception:
        pass


_STARTUP_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_STARTUP_NAME = "AudioFlip"


def _is_startup_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _STARTUP_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, _STARTUP_NAME)
            return True
    except OSError:
        return False


def toggle_startup(icon=None, item=None):
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _STARTUP_KEY, 0, winreg.KEY_SET_VALUE | winreg.KEY_READ
        ) as key:
            if _is_startup_enabled():
                try:
                    winreg.DeleteValue(key, _STARTUP_NAME)
                except FileNotFoundError:
                    pass
            else:
                target = sys.executable if getattr(sys, "frozen", False) else os.path.realpath(sys.argv[0])
                winreg.SetValueEx(key, _STARTUP_NAME, 0, winreg.REG_SZ, f'"{os.path.realpath(target)}"')
    except Exception:
        pass


# =====================================================
# HOTKEY & STARTUP
# =====================================================

root = tk.Tk()
_apply_window_icon(root)
root.withdraw()

flyout_ui = AudioFlipFlyout(root)
hotkey_dialog = HotkeySettingsDialog(root)
_vol_osd = MiniVolumeOSD(root)
_apply_hotkeys()


def _prewarm_cache():
    try:
        co_hr = _ole32.CoInitializeEx(None, 0)
        try:
            flyout_ui.cache.refresh()
        finally:
            if co_hr in (0, 1):
                _ole32.CoUninitialize()
    except Exception:
        pass


threading.Thread(target=_prewarm_cache, daemon=True).start()

menu = pystray.Menu(
    pystray.MenuItem("Switch Audio", switch_audio, default=True),
    pystray.MenuItem("Option", open_flyout),
    pystray.MenuItem("Sound & Volume Mixer", open_flyout),
    pystray.MenuItem("Shortcut Settings...", open_hotkey_settings),
    pystray.Menu.SEPARATOR,
    pystray.MenuItem("Speakers", switch_to_speaker),
    pystray.MenuItem("Headphones", switch_to_headphone),
    pystray.Menu.SEPARATOR,
    pystray.MenuItem("Run at Startup", toggle_startup, checked=lambda item: _is_startup_enabled()),
    pystray.MenuItem("Exit", quit_app),
)

tray_icon = pystray.Icon(
    "AudioFlip",
    HEADPHONE_IMG if current_mode == "headphone" else SPEAKER_IMG,
    "AudioFlip v3.1 — Headphones" if current_mode == "headphone" else "AudioFlip v3.1 — Speakers",
    menu,
)

# Hook pystray's _on_notify so WM_MOUSEMOVE over our tray icon records exact cursor position
_orig_on_notify = tray_icon._on_notify


def _tracked_on_notify(wparam, lparam):
    global _tray_hover_time, _tray_hover_pos
    if (lparam & 0xFFFF) == 0x0200:  # WM_MOUSEMOVE over our tray icon
        pt = _POINT()
        if _user32.GetCursorPos(ctypes.byref(pt)):
            _tray_hover_pos = (pt.x, pt.y)
            _tray_hover_time = time.monotonic()
    return _orig_on_notify(wparam, lparam)


tray_icon._on_notify = _tracked_on_notify

tray_wheel_hook = TrayWheelVolumeHook(step=4)
tray_wheel_hook.start()

threading.Thread(target=tray_icon.run, daemon=True).start()
root.mainloop()
