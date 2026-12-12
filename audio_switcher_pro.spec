# -*- mode: python ; coding: utf-8 -*-

EXCLUDES = [
    'unittest', 'test', 'doctest', 'pydoc', 'pdb',
    'sqlite3', 'tkinter.test', 'turtle', 'turtledemo', 'idlelib',
    'distutils', 'setuptools', 'pkg_resources', 'pip', 'ensurepip',
    'numpy', 'scipy', 'matplotlib', 'cv2',
]

a = Analysis(
    ['audio_switcher_pro.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('dist/icon/speaker.png', 'icon'),
        ('dist/icon/headphone.png', 'icon'),
        ('dist/icon/app.ico', 'icon'),
    ],
    hiddenimports=[
        'pystray._win32',
        'pycaw.pycaw',
        'comtypes',
        'comtypes.stream',
        'psutil',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=2,
)

# Strip unused Tcl/Tk tzdata, demos, messages, images to keep size tiny and launch instant
_DROP_PREFIXES = (
    '_tcl_data\\tzdata\\',
    '_tcl_data\\msgs\\',
    '_tcl_data\\encoding\\',
    '_tk_data\\demos\\',
    '_tk_data\\msgs\\',
    '_tk_data\\images\\',
    'tcl\\tzdata\\',
    'tcl\\msgs\\',
    'tk\\demos\\',
    'tk\\msgs\\',
    'tk\\images\\',
)
a.datas = [
    entry for entry in a.datas
    if not entry[0].replace('/', '\\').lower().startswith(_DROP_PREFIXES)
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AudioFlip',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon='dist/icon/app.ico',
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='AudioFlip',
)
