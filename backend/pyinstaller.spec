# -*- mode: python ; coding: utf-8 -*-

import os

block_cipher = None

backend_root = os.path.abspath(os.getcwd())

a = Analysis(
    ['server.py'],
    pathex=[backend_root],
    binaries=[],
    datas=[('app/maps/builtin/*.json', 'app/maps/builtin')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='trackscribe-backend',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='trackscribe-backend',
)
