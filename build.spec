# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

# yt-dlp 二进制路径（用系统安装的 yt-dlp 作为打包源）
import shutil
_yt_dlp_path = shutil.which('yt-dlp')
if not _yt_dlp_path:
    raise SystemExit('未找到 yt-dlp，请先安装：brew install yt-dlp')

a = Analysis(
    ['run.py'],
    pathex=[],
    binaries=[(_yt_dlp_path, 'bin')],
    datas=[
        ('templates', 'templates'),
    ],
    hiddenimports=[
        'uvicorn.logging',
        'uvicorn.loops',
        'uvicorn.loops.auto',
        'uvicorn.protocols',
        'uvicorn.protocols.http',
        'uvicorn.protocols.http.auto',
        'uvicorn.protocols.websockets',
        'uvicorn.protocols.websockets.auto',
        'uvicorn.lifespan',
        'uvicorn.lifespan.on',
        'httpx',
        'h11',
        'anyio',
        'sniffio',
    ],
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
    name='抖音小红书去水印下载',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='抖音小红书去水印下载',
)

app = BUNDLE(
    coll,
    name='抖音小红书去水印下载.app',
    icon=None,
    bundle_identifier='com.douyin.xhs.downloader',
    info_plist={
        'CFBundleShortVersionString': '1.0.0',
        'CFBundleName': '抖音小红书去水印下载',
        'LSMinimumSystemVersion': '10.15',
        'NSHighResolutionCapable': True,
    },
)
