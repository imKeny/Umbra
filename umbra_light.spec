# -*- mode: python ; coding: utf-8 -*-
# Recette de build : umbra.exe.
# Proxy SEUL — rien d'autre : pas de fichiers d'injection embarqués (drvload,
# inject_driver.sys, kdmapper, dbd_probe.dll, trampoline.bin), pas de mémoire,
# pas d'ESP. Ces éléments restent dans le projet principal (DBD-Unlocker.spec).
# Seuls dbd_market/ (données de déblocage) + icon.ico sont embarqués.

a = Analysis(
    ['umbra_light.py'],
    pathex=[],
    binaries=[],
    datas=[('dbd_market', 'dbd_market'), ('icon.ico', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # numpy n'est PAS nécessaire : les avatars utilisent PIL ImageOps.fit (pas de
    # numpy). On l'exclut pour garder l'exe léger (~14 Mo au lieu de ~33 Mo). PIL
    # tolère l'absence de numpy (interop conditionnelle). (demande « minimal »)
    excludes=['numpy'],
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
    name='umbra',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='icon.ico',
)