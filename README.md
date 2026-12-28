# 抖音 / 小红书去水印下载 · Douyin & Xiaohongshu (XHS) Watermark Downloader

抖音去水印、小红书去水印下载器。粘贴分享链接，下载无水印视频，纯本地运行，带网页界面和下载进度，不需要登录，也不需要 cookies。

> 仅供个人学习和技术研究使用，请尊重原创版权，完整声明见文末。

## 功能

- 粘贴链接即可下载，支持短链接、分享文案原文和完整网页链接
- 下载的是无水印视频：抖音取无水印播放地址，小红书取作者上传的原片
- 下载时显示进度条、已下载大小和速度
- 可以选择保存目录，下载后在线播放，或在 Finder 中显示
- 可以打包成 macOS 应用

## 使用方法

需要 Python 3.10 或更高版本，目前只在 macOS 和 Python 3.14 上测试过。

### 直接运行

```bash
pip install -r requirements.txt
python3 run.py
```

浏览器会自动打开 http://localhost:8000 。把抖音或小红书的分享内容粘进输入框，点“解析并下载”。视频默认保存到 `~/Downloads`，保存目录可以在页面上改。

### 打包成 macOS 应用

```bash
pip install pyinstaller
pyinstaller build.spec
```

应用在 `dist/` 目录里。`build.spec` 会把本机的 yt-dlp 一起打包，所以打包前要先安装它。

### 支持的链接

| 平台 | 链接形式 |
|---|---|
| 抖音 | `https://v.douyin.com/xxxx/` 短链接、带链接的分享文案、`https://www.douyin.com/video/...` |
| 小红书 | `http://xhslink.com/xxxx` 短链接、带链接的分享文案、`https://www.xiaohongshu.com/explore/...` 等完整链接 |

## 工作原理

两个平台都只读取公开的分享页面，不调用需要登录的接口。

- 抖音：请求分享页 `https://www.iesdouyin.com/share/video/<id>/`，从页面内嵌的数据里取出播放地址，把地址中的 `playwm` 换成 `play` 就是无水印地址。
- 小红书：用手机版浏览器的身份请求笔记页，从页面内嵌的数据里取出 `originVideoKey`，拼出原片地址。

## 已知限制

- 抖音在短时间内请求过多时会返回人机验证页面，这时要等几分钟再试，工具会给出提示。
- 小红书下载的是原片，体积可能远大于播放版本，例如 22 秒的视频有 50MB。
- 下载历史只保存在内存里，重启服务就清空。
- 分享页解析不到时会退回 yt-dlp。这条退路没有进度显示，对抖音目前通常也下不了。
- 两个平台的页面结构随时可能变化。最近一次确认可用是 2026 年 12 月。

## 声明

本工具仅供个人学习和技术研究使用。视频的版权归原作者所有，下载或使用他人作品前请先取得作者同意，请勿用于商业用途或侵权传播。因使用本工具产生的一切后果由使用者自行承担。

<details>
<summary>English</summary>

A watermark remover and downloader for Douyin and Xiaohongshu (XHS) videos. Paste a share link to save the watermark-free video. It runs locally with a web UI and download progress, and needs no login or cookies.

> For personal learning and technical research only. Please respect the original creators. See the disclaimer at the end.

## Features

- Works with short links, copied share text and full web links
- Downloads watermark-free videos: the watermark-free play address for Douyin, the original upload for Xiaohongshu
- Shows a progress bar, downloaded size and speed
- Lets you choose the save folder, play the result and reveal it in Finder
- Can be packaged as a macOS app

## Getting started

Requires Python 3.10 or later. Tested only on macOS with Python 3.14.

### Run from source

```bash
pip install -r requirements.txt
python3 run.py
```

Your browser opens http://localhost:8000 . Paste a share link and click the button. Videos are saved to `~/Downloads` by default, and you can change the folder in the page.

### Build a macOS app

```bash
pip install pyinstaller
pyinstaller build.spec
```

The app bundle is written to `dist/`. `build.spec` bundles your local yt-dlp, so install it first.

### Supported links

| Site | Link types |
|---|---|
| Douyin | `https://v.douyin.com/xxxx/` short links, copied share text, `https://www.douyin.com/video/...` |
| Xiaohongshu | `http://xhslink.com/xxxx` short links, copied share text, full links such as `https://www.xiaohongshu.com/explore/...` |

## How it works

Both sites are handled by reading their public share pages. No login-only API is used.

- Douyin: fetch `https://www.iesdouyin.com/share/video/<id>/`, read the play address embedded in the page, and replace `playwm` with `play` in it.
- Xiaohongshu: request the note page as a mobile browser, read `originVideoKey` from the embedded data, and build the original video address from it.

## Known limitations

- After too many requests in a short time, Douyin returns a human-verification page. Wait a few minutes and try again.
- Xiaohongshu downloads are the original uploads, which can be far larger than the playback version.
- The download history lives in memory and is cleared when the service restarts.
- When the share page cannot be parsed, the tool falls back to yt-dlp. That path has no progress display and currently fails for most Douyin videos.
- Either site can change its pages at any time. Last verified in December 2026.

## Disclaimer

This tool is for personal learning and technical research only. Downloaded videos belong to their original creators. Get the creator's permission before downloading or using their work, and do not use it commercially or redistribute it in violation of their rights. You are responsible for how you use this tool.

</details>
