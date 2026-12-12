# Changelog

All notable changes to AudioFlip will be documented in this file.

## [3.1.0] - 2026-12-13

### Added
- Native Windows 11 per-app audio output routing: send any single app to Headphones while the system stays on Speakers, or vice versa.
- Smart 3-state per-app button (Speaker / Headphone / Mute) with sticky user control and exact previous-volume restore on unmute.
- Single-device intelligence: auto-skips a disconnected device and toggles directly between the active device and Mute.
- Multi-process tracking for Chromium browsers, so newly spawned tabs follow the pinned route.
- Dedicated teal equalizer app icon for the dashboard/settings taskbar.
- Updated tutorial presentation (`AudioFlip_Tutorial.pdf`).

## [1.0.0] - 2026-12-11

### Added
- Initial public release of AudioFlip for Windows.
- One-click Speakers ↔ Headphones switching from the task tray, plus a global `Ctrl + Alt + S` hotkey.
- Mouse-wheel master volume control on the tray icon with a mini volume HUD.
- Smart App Volume Mixer (`Shift + Left Click` / Right-Click → Option) with per-app volume and mute, shown with real app icons.
- Separate per-device volume profiles for Speakers and Headphones.
- Dark and White-Gray Light themes, customizable hotkey, and optional auto-startup with Windows.
- Step-by-step tutorial presentation (`AudioFlip_Tutorial.pdf`).
