---
name: audioflip
description: >-
  Build, customize, rebuild, troubleshoot, or create presentations for AudioFlip (v3.1) —
  a lightweight native Windows 11 Smart Audio Control tray utility with instant Speakers/Headphones
  switching, glassmorphic dark/light flyout UI, tray wheel volume OSD, and native Windows 11
  per-app audio output routing (sticky 3-state Speaker/Headphone/Mute mixer). Use when the user
  asks to update, re-icon, rebuild, package, compare versions (v2.9.0 vs v3.0 vs v3.1), or
  generate a presentation/showcase for AudioFlip.
---

# AudioFlip Skill (v3.1)

## Project Location

`C:\Users\Mamun\.gemini\antigravity\scratch\Sound\Sound\`

Key files:
- `audio_switcher_pro.py` — Complete single-file Python/Tkinter/Core Audio app (tray switcher, glassmorphic flyout UI, `AudioMixerCache`, Windows 11 `IAudioPolicyConfigFactory` per-app routing, hotkey manager, tray scroll `MiniVolumeOSD`).
- `audio_switcher_pro.spec` — PyInstaller 6 spec (strips unused Tcl/Tk demos/tzdata for fast launch & tiny footprint, outputs `dist/AudioFlip/AudioFlip.exe`).
- `installer.iss` — Inno Setup 6 script producing `installer_output/AudioFlip_v3.1_Setup.exe` (auto-kills older running instances before overwrite, optional Desktop shortcut & Windows Startup).
- `requirements.txt` — `pystray`, `pillow`, `keyboard`, `pycaw`, `pyinstaller` (plus `psutil` in `.venv`).
- `dist/icon/speaker.png` & `dist/icon/headphone.png` — System tray icons (original icons kept intact).
- `dist/icon/app.ico` — Multi-resolution (16, 24, 32, 48, 64, 128, 256px) glowing teal equalizer badge used for the `.exe`, installer, and open dashboard/settings taskbar icon.
- Source backup zip: `C:\Users\Mamun\.gemini\antigravity\scratch\Sound\AudioFlip_v3.1_SourceCode.zip`.

---

## Version Evolution & Comparison (`v2.9.0` vs `v3.0` vs `v3.1`)

| Feature / Area | v2.9.0 (Audio Switcher Pro v2) | v3.0 (AudioFlip v3) | v3.1 (AudioFlip v3.1 — Latest) |
| :--- | :--- | :--- | :--- |
| **App Identity & UI** | Basic tray utility + simple status window | Full **AudioFlip** redesign: Abyssal Teal glassmorphic flyout UI, Dark & Light themes, DWM rounded corners | Same sleek v3 glassmorphic UI, branded **`v3.1`**, plus dedicated teal equalizer **`app.ico`** taskbar icon when dashboard/options are open |
| **System Output Switch** | One-click tray toggle + `Ctrl+Alt+S` | `<5ms` non-blocking COM switching (`IMMDeviceEnumerator` + `IPolicyConfig`), glowing cyan segmented pill (`Speakers \| Headphones`), customizable hotkeys | Same instant switching + respects user-pinned per-app routes without overriding them |
| **Master Volume & OSD** | Standard Windows volume only | Master volume card with glowing cyan slider, percentage pill badge, mute toggle, and **tray mouse-wheel volume scroll** with `MiniVolumeOSD` | Same fast master control + OSD |
| **App Volume Mixer** | Not available | Full **App Volume Mixer** with real `.exe` icons, hover tooltips, independent Speaker/Headphone volume profiles, simple Mute/Unmute, `Reset to 100%` | **Smart 3-State Per-App Output & Mute Button** on every app row with live hover tooltips |
| **Per-App Audio Routing** | Not available | Not available (all apps followed system default) | **Native Windows 11 Per-App Routing** (`IAudioPolicyConfigFactory::SetPersistedDefaultAudioEndpoint`) — send any single app (Chrome, Edge, Opera, etc.) to Headphones while main system stays on Speakers (or vice versa) |
| **Sticky User Control** | N/A | N/A | Once clicked by the user, an app stays locked to its chosen state (`Speaker`, `Headphone`, or `Muted`) even if the main tray toggle flips — until clicked again or reset |
| **Mute & Volume Restore** | N/A | Basic mute toggle | Cross/Mute (`🔇`) silences **both** Speaker & Headphone sessions (`0%`) and **restores the exact previous volume** (e.g. `28%`) on the next click |
| **Single-Device Intelligence** | Basic fallback notification | Basic fallback notification | **Auto-adapts to connected hardware:** if only Speakers (or only Headphones) are connected, skips the missing device and toggles directly `Active Device ↔ Mute (0%)` |
| **Multi-Process Browsers** | N/A | Grouped by `.exe` name | Tracks **all active PIDs** per app (audio utility + child processes) and auto-routes newly spawned tabs/processes for pinned apps |
| **Installer Output** | `AudioSwitcherPro_Setup_v.2.exe` | `AudioFlip_v3_Setup.exe` | `AudioFlip_v3.1_Setup.exe` (cleanly upgrades v3.0 via shared `AppId`) |

---

## Critical Engineering Rules (Do Not Regress)

1. **Windows 11 Per-App Routing COM/WinRT Contract:**
   - Uses `combase.dll` → `RoGetActivationFactory("Windows.Media.Internal.AudioPolicyConfig", IID)` with `IAudioPolicyConfigFactoryVariantFor21H2` (`{AB3D4648-E242-459F-B02F-541C70306324}`, fallback `{2A59116D-6C4F-45E0-A74F-707E3FEF9258}`).
   - Vtable index `25` = `SetPersistedDefaultAudioEndpoint(pid, flow=0, role, hstring)` (apply to roles `0, 1, 2` for Console, Multimedia, Communications); vtable index `26` = `GetPersistedDefaultAudioEndpoint`.
   - Format device IDs as `\\?\SWD#MMDEVAPI#<endpoint_id>#{e6327cad-dcec-4949-ae8a-991e976a79d2}`, and pass `None` (NULL `HSTRING`) to clear back to system default.
   - **COM Threading:** `pycaw`/`comtypes` initializes STA on the main thread — never call `RoInitialize(1)` (MTA) on the main thread.
2. **Per-App Cycle & Sticky Override Rules:**
   - Unclicked apps auto-follow `active_mode` (`speaker` or `headphone`).
   - Both devices connected: `origin → other → muted (0% on both devices) → origin (restores previous volume)`.
   - Only one device connected (`has_spk ^ has_hp`): `active_device ↔ muted (0%, restores previous volume)` — never offer a disconnected device.
   - `System Sounds` (`__system_sounds__`, PID 0) cannot be per-app routed by Windows; keep simple Mute/Unmute with previous volume restore.
   - `Reset to 100%` clears all persisted endpoints (`None`), clears sticky overrides, unmutes all sessions, and restores `100%`.
3. **Icon Separation Policy:**
   - **System Tray icons:** Keep original `dist/icon/speaker.png` and `dist/icon/headphone.png`.
   - **App Volume Mixer buttons:** Keep crisp vector icons (`speaker`, `headphone`, `speaker_mute`) with cyan accent for user-pinned state and red for muted.
   - **Open Dashboard / Settings Taskbar Icon & Exe Icon:** Use multi-size `dist/icon/app.ico` (teal equalizer badge) applied via `_apply_window_icon(win)` on `root`, `AudioFlipFlyout.win`, and `HotkeySettingsDialog.win`.

---

## Build, Package & Re-Icon Commands

### 1. Syntax Check & Build Exe + Installer (PowerShell)
```powershell
$root = "C:\Users\Mamun\.gemini\antigravity\scratch\Sound"
& "$root\.venv\Scripts\python.exe" -m py_compile "$root\Sound\audio_switcher_pro.py"
Set-Location "$root\Sound"
& "$root\.venv\Scripts\pyinstaller.exe" --noconfirm audio_switcher_pro.spec
& "C:\Users\Mamun\AppData\Local\Programs\Inno Setup 6\ISCC.exe" "$root\Sound\installer.iss"
```

### 2. Rebuild Multi-Size `app.ico` from a 256×256 PNG
```powershell
& "C:\Users\Mamun\.gemini\antigravity\scratch\Sound\.venv\Scripts\python.exe" -c "
from PIL import Image
img = Image.open(r'PATH_TO_256.png').convert('RGBA')
img.save(r'C:\Users\Mamun\.gemini\antigravity\scratch\Sound\Sound\dist\icon\app.ico',
         format='ICO', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
"
```

---

## Presentation Guide (How to Present AudioFlip v3.1)

Use this **8-slide blueprint** in PowerPoint, Canva, Google Slides, or an interactive HTML deck to showcase AudioFlip v3.1 professionally:

### Slide 1 — Title Slide
- **Title:** AudioFlip v3.1 — Smart Audio Control for Windows 11
- **Visual:** Glowing teal equalizer logo (`app.ico`) + screenshot of the v3.1 dark glassmorphic flyout UI.
- **Tagline:** *"Switch devices in 5ms. Route any app independently. Zero clutter."*

### Slide 2 — The Problem
- Windows 11 buries per-app audio routing 4 clicks deep inside *Settings → System → Sound → Volume Mixer*.
- Switching between Speakers and Headphones interrupts workflow; muting one noisy browser tab shouldn't affect calls or music.

### Slide 3 — Meet AudioFlip v3.1 (Core Solution)
- Lives silently in the Windows System Tray.
- **1-click** system audio flip + **tray scroll** master volume + **instant glassmorphic mixer** with per-app routing.

### Slide 4 — Version Evolution: `v2.9.0` → `v3.0` → `v3.1`
- Use a **3-column comparison visual** highlighting the leap:
  - **v2.9.0:** Basic 1-click tray switcher & hotkey.
  - **v3.0:** Modern glassmorphic UI, Dark/Light mode, App Volume Mixer, Tray Wheel OSD, Custom Hotkeys.
  - **v3.1:** **Per-App Smart Routing** (route individual apps to Headphones while system stays on Speakers), sticky user control, smart single-device auto-skip, previous-volume restore on unmute, and dedicated teal taskbar icon.

### Slide 5 — Deep Dive: The 3-State Smart Mixer Button (v3.1 Highlight)
- Show a clean horizontal flow diagram:
  - **Default (`🔊` / `🎧`)** → **1st Click (Flip App to Other Device)** → **2nd Click (`🔇` Mute Both Devices at 0%)** → **3rd Click (Restore Device & Previous Volume)**.
- Callout box: *"Only 1 device plugged in? AudioFlip automatically skips the missing device and toggles directly to Mute!"*

### Slide 6 — Real-World Use Cases
- **Work + Music:** Keep YouTube/Spotify on **Headphones** while system notifications or a meeting play on **Speakers**.
- **Instant Silence:** Double-click a noisy browser row to drop both outputs to `0%`, then one click brings back the exact `28%` volume.
- **Zero-Interruption Gaming/Editing:** Control volume with the mouse wheel right over the tray icon with a sleek mini OSD.

### Slide 7 — Under the Hood (Lightweight Native Architecture)
- Direct Windows Core Audio COM (`IMMDeviceEnumerator`, `IPolicyConfig`) — **no external `nircmd.exe`**, `<5ms` switch latency.
- Native Windows 11 WinRT `AudioPolicyConfig` (`SetPersistedDefaultAudioEndpoint`) with multi-PID tracking for Chromium browsers.
- Packaged as a clean single-file Inno Setup installer (`AudioFlip_v3.1_Setup.exe`) with auto-upgrade support.

### Slide 8 — Live Demo & Closing
- **30-Second Live Demo Script:**
  1. Scroll over tray icon → show Mini Volume OSD.
  2. Click tray icon → flip Speakers ↔ Headphones instantly.
  3. Open Dashboard → route Edge to Headphones while system stays on Speakers → click again to Mute (`0%`) → click again to restore exact volume.
  4. Toggle Dark/Light mode & hit `Reset to 100%`.
- **Closing:** Download/Install `AudioFlip_v3.1_Setup.exe` + MIT Open Source badge.
