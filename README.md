# AudioFlip v3.1

**AudioFlip** is a lightweight native Windows 11 Smart Audio Control tray utility: instant Speakers/Headphones switching, a glassmorphic dark/light flyout UI, tray wheel volume with OSD, and native Windows 11 per-app audio output routing.

Switch devices in 5ms. Route any app independently. Zero clutter.

## Tutorial

See the [tutorial presentation](AudioFlip_Tutorial.pdf) for a visual walkthrough.

## What's New in v3.1

- **Per-App Smart Routing** - send any single app (Chrome, Edge, Opera, etc.) to Headphones while the system stays on Speakers, or vice versa, using native Windows 11 `AudioPolicyConfig`
- **3-State Mixer Button** - every app row cycles Speaker → Headphone → Mute (0% on both) → restore exact previous volume
- **Sticky User Control** - a pinned app stays on its chosen state even when the main tray toggle flips
- **Single-Device Intelligence** - if only one device is connected, the missing device is skipped automatically
- **Multi-Process Tracking** - all PIDs of Chromium browsers are tracked, so new tabs follow the pinned route
- **Teal Equalizer Icon** - dedicated app icon for the dashboard/settings taskbar

## Features

- **Instant switching** - one-click tray toggle and customizable hotkeys, under 5ms via Core Audio COM
- **Tray wheel volume** - scroll over the tray icon for master volume with a mini OSD
- **App Volume Mixer** - real app icons, per-device volume profiles, mute with previous-volume restore, Reset to 100%
- **Glassmorphic UI** - Abyssal Teal flyout with Dark and Light themes and DWM rounded corners
- **Auto-startup** - optional start with Windows

## Installation

1. Download **[AudioFlip_v3.1_Setup.exe](https://github.com/almamuni/audioflip/releases/download/v3.1.0/AudioFlip_v3.1_Setup.exe)** from the [latest release](https://github.com/almamuni/audioflip/releases/latest).
2. Run the installer. It cleanly upgrades older versions and offers optional Desktop shortcut and Windows Startup.

## Source Code

The full source code is available in this repository (`audio_switcher_pro.py`, `audio_switcher_pro.spec`, `installer.iss`, `requirements.txt`) and as [AudioFlip_v3.1_SourceCode.zip](AudioFlip_v3.1_SourceCode.zip). See [SKILL.md](SKILL.md) for architecture and build details.

## Requirements

- Windows 11

## License

MIT License. See [LICENSE](LICENSE).
