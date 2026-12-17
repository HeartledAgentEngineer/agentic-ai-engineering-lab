# -*- mode: python ; coding: utf-8 -*-
# PyInstaller Build-Rezept für OrbitDesk (Standalone Windows EXE)
import os
import sys

# Basisverzeichnis
src_dir = os.path.join(SPECPATH, 'src')
sys.path.insert(0, src_dir)

a = Analysis(
    ['src/orbitdesk/orbitdesk_starter.py'],
    pathex=[src_dir],
    binaries=[],
    datas=[],
    hiddenimports=[
        'orbitdesk',
        'orbitdesk.uebersicht',
        'orbitdesk.leiste',
        'orbitdesk.cli',
        'orbitdesk.ziele',
        'orbitdesk.kosten_budget',
        'orbitdesk.sprach_zentrale',
        'orbitdesk.mcp_server',
        'orbitdesk.agy_senden',
        'orbitdesk.assistent',
        'orbitdesk.modi',
        'orbitdesk.signale',
        'orbitdesk.rollen',
        'orbitdesk.zustand',
        'pystray',
        'PIL',
        'PIL.Image',
        'PIL.ImageDraw',
        'tkinter',
        'tkinter.ttk',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'pandas', 'scipy', 'sympy', 'sklearn', 'tensorflow', 'torch',
        'matplotlib', 'cv2', 'flask', 'django', 'fastapi',
        'pytest', 'unittest',
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='orbitdesk',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,   # Windows GUI Application (kein störendes Terminalfenster)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
