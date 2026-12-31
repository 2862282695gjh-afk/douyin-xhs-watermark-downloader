"""抖音 / 小红书 去水印视频下载工具 - FastAPI 后端

抖音：解析分享页里的播放地址（playwm 换成 play 即无水印），拿不到再用 yt-dlp
小红书：用手机版 UA 请求笔记页，从 __INITIAL_STATE__ 里取 originVideoKey
"""

import json
import logging
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, Response, FileResponse
from pydantic import BaseModel

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
app = FastAPI(title="抖音/小红书去水印下载")

# 默认下载目录
DEFAULT_SAVE_DIR = str(Path.home() / "Downloads")

log = logging.getLogger("douyin-downloader")


def get_yt_dlp_bin() -> str:
    """返回 yt-dlp 可执行文件路径。

    打包环境下用内置的二进制（bin/yt-dlp），
    开发环境下用 PATH 中的系统 yt-dlp。
    """
    if getattr(sys, "frozen", False):
        bundled = BASE_DIR / "bin" / "yt-dlp"
        if bundled.exists():
            return str(bundled)
    return "yt-dlp"

# aweme_id -> 本地文件路径
_parsed_files: dict[str, Path] = {}

# 下载历史记录（内存，最新在前）
_history: list[dict] = []

# 当前这次解析/下载的进度（stage 为 parsing 或 downloading），前端轮询 /api/progress 用
_progress: dict = {}

# 手机版 UA：桌面版 UA 会被小红书带到登录页，抖音网页也不返回视频数据
MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)

# 小红书 XHS 请求头（网页端解析需要）
XHS_HEADERS = {
    "User-Agent": MOBILE_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://www.xiaohongshu.com/",
}

DOUYIN_HEADERS = {"User-Agent": MOBILE_UA}
DOUYIN_CHALLENGED = {"success": False, "error": "抖音返回了人机验证页面，请过几分钟再试"}

# 当前下载目录
_save_dir: str = DEFAULT_SAVE_DIR


class ParseRequest(BaseModel):
    url: str
    save_dir: str = DEFAULT_SAVE_DIR


def sanitize_filename(name: str) -> str:
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r'[\\/:*?"<>|\n\r\t]', "_", name)
    return name.strip()[:100] or "douyin_video"


def clean_share_text(raw: str) -> str:
    m = re.search(r"https?://[^\s]+", raw.strip())
    url = m.group(0) if m else raw.strip()
    return url.rstrip("/")


def extract_xhs_note_id(text: str) -> str | None:
    """从小红书链接/分享文本中提取 note_id（24 位十六进制）。"""
    m = re.search(r"explore/([0-9a-f]{24})", text)
    if not m:
        m = re.search(r"discovery/item/([0-9a-f]{24})", text)
    if not m:
        m = re.search(r"/note/([0-9a-f]{24})", text)
    if not m:
        m = re.search(r"\b([0-9a-f]{24})\b", text)
    return m.group(1) if m else None


def page_state(html: str, var: str) -> dict:
    """取页面里 `window.<var> = {...}` 这段内联数据，取不到返回空字典。

    它是 JS 字面量而不是严格 JSON，值可能写成 undefined，解析前要换成 null。
    """
    m = re.search(r"window\." + re.escape(var) + r"\s*=\s*(.*?)</script>", html, re.S)
    if not m:
        return {}
    raw = re.sub(r"([:,\[]\s*)undefined(?=\s*[,}\]])", r"\1null", m.group(1).strip().rstrip(";"))
    try:
        state = json.loads(raw)
    except ValueError:
        return {}
    return state if isinstance(state, dict) else {}


def dig(obj, *keys):
    """按路径取嵌套字典里的值，中途缺键或类型不对返回 None。"""
    for key in keys:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def new_client() -> httpx.AsyncClient:
    """直连，不走系统代理：国内站点经代理节点访问更慢，还容易被要求登录或安全验证。"""
    return httpx.AsyncClient(timeout=30, follow_redirects=True, trust_env=False)


def set_progress(stage: str, **fields) -> None:
    _progress.clear()
    _progress.update(stage=stage, **fields)


async def download_to_file(client: httpx.AsyncClient, url: str, save_path: Path, headers: dict) -> int:
    """边下边写盘，返回字节数。原片可能有几十 GB，不能整个读进内存。"""
    size = 0
    set_progress("downloading", received=0, total=None)
    try:
        async with client.stream("GET", url, headers=headers, timeout=120) as resp:
            resp.raise_for_status()
            # 服务器不给 Content-Length 时 total 保持为 None，前端只显示已下载大小
            length = resp.headers.get("Content-Length")
            _progress["total"] = int(length) if length and length.isdigit() else None
            with open(save_path, "wb") as f:
                async for chunk in resp.aiter_bytes(1 << 20):
                    f.write(chunk)
                    size += len(chunk)
                    _progress["received"] = size
    except BaseException:
        save_path.unlink(missing_ok=True)  # 不留半截文件
        raise
    return size


def parse_xhs_note(html: str) -> dict | None:
    """从笔记页里提取无水印视频地址和元信息；不是视频笔记时返回 None。"""
    note = dig(page_state(html, "__INITIAL_STATE__"), "noteData", "data", "noteData")
    key = dig(note, "video", "consumer", "originVideoKey")
    if not key:
        return None
    return {
        "title": (note.get("title") or "").strip() or "xiaohongshu_video",
        "author": dig(note, "user", "nickName") or "小红书用户",
        "nwm_video_url": "https://sns-video-bd.xhscdn.com/" + key,
        "no_watermark": True,
        "description": note.get("desc") or "",
    }


def parse_douyin_share(html: str) -> dict | None:
    """从抖音分享页里提取视频信息；页面没有视频数据时返回 None。"""
    pages = dig(page_state(html, "_ROUTER_DATA"), "loaderData")
    for page in pages.values() if isinstance(pages, dict) else []:
        items = dig(page, "videoInfoRes", "item_list") or []
        if items:
            return items[0]
    return None


async def resolve_xhs_url(client: httpx.AsyncClient, url: str) -> httpx.Response:
    """解析短链/分享文本，返回重定向后的页面响应（含 xsec_token）。"""
    # 分享文本里先抠出 URL
    url = clean_share_text(url)
    resp = await client.get(url, headers=XHS_HEADERS, follow_redirects=True, timeout=20)
    return resp


@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse(content=(BASE_DIR / "templates" / "index.html").read_text("utf-8"))


@app.get("/api/save_dir")
async def get_save_dir():
    return {"save_dir": _save_dir}


@app.post("/api/save_dir")
async def set_save_dir(body: dict):
    global _save_dir
    d = body.get("save_dir", "").strip()
    if not d:
        return {"success": False, "error": "路径不能为空"}
    p = Path(d).expanduser()
    try:
        p.mkdir(parents=True, exist_ok=True)
        _save_dir = str(p)
        return {"success": True, "save_dir": _save_dir}
    except Exception as e:
        return {"success": False, "error": f"无法创建目录: {e}"}


def is_xhs_url(text: str) -> bool:
    """判断是否为小红书链接。"""
    return any(k in text for k in ("xiaohongshu.com", "xhslink.com", "小红书"))


@app.post("/api/parse")
async def parse_video(req: ParseRequest):
    """解析抖音/小红书视频链接，下载无水印视频到指定目录。"""
    url = clean_share_text(req.url)
    if not url:
        return {"success": False, "error": "请输入视频链接"}
    set_progress("parsing")

    # 设置保存目录
    save_dir = Path(req.save_dir).expanduser() if req.save_dir else Path(DEFAULT_SAVE_DIR)
    save_dir.mkdir(parents=True, exist_ok=True)

    # 路由分发：小红书 or 抖音
    if is_xhs_url(url):
        return await _parse_xhs(req, url, save_dir)
    return await _parse_douyin(req, url, save_dir, platform="douyin")


async def _parse_xhs(req: ParseRequest, url: str, save_dir: Path):
    """解析并下载小红书笔记视频。"""
    async with new_client() as client:
        # 解析短链，跟随重定向拿到带 xsec_token 的页面（一次性，HTML 复用）
        try:
            resp = await resolve_xhs_url(client, url)
        except httpx.HTTPError as e:
            return {"success": False, "error": f"请求小红书失败: {e}"}
        final_url = str(resp.url)
        note_id = extract_xhs_note_id(final_url) or extract_xhs_note_id(url)
        if not note_id:
            return {"success": False, "error": "小红书没有返回笔记页面，笔记可能已删除，或需要登录后才能查看"}

        info = parse_xhs_note(resp.text)
        if not info:
            return {"success": False, "error": "没有找到无水印视频地址，该笔记可能不是视频或已被删除"}

        # 下载视频
        filename = sanitize_filename(info["title"]) + ".mp4"
        save_path = save_dir / filename
        try:
            size = await download_to_file(
                client,
                info["nwm_video_url"],
                save_path,
                headers={"Referer": "https://www.xiaohongshu.com/", "User-Agent": MOBILE_UA},
            )
        except Exception as e:
            return {"success": False, "error": f"下载失败: {e}"}

        log.info(f"Saved {save_path} ({size} bytes)")
        _parsed_files[note_id] = save_path

    result = {
        "success": True,
        "data": {
            "aweme_id": note_id,
            "title": info["title"],
            "author": info["author"],
            "duration": 0,
            "no_watermark": info["no_watermark"],
            "platform": "xhs",
            "statistics": {},
            "file_size": save_path.stat().st_size,
            "save_path": str(save_path),
        },
    }
    _record_history(result["data"])
    return result


async def _parse_douyin(req: ParseRequest, url: str, save_dir: Path, platform: str = "douyin"):
    """下载抖音视频：先解析分享页里的无水印地址（不需要 cookies），拿不到再用 yt-dlp。"""
    url = clean_share_text(url)

    if "douyin.com" in url:
        try:
            shared = await _parse_douyin_share(url, save_dir, platform)
        except httpx.HTTPError as e:
            log.info(f"抖音分享页请求失败，改用 yt-dlp: {e}")
            shared = None
        if shared is not None:
            return shared

    # 用 yt-dlp 下载并获取标题/时长（文件名用标题）
    out_template = str(save_dir / f"%(title).80s.%(ext)s")
    cmd = [
        get_yt_dlp_bin(), "--no-playlist", "--no-warnings",
        "--print", "after_move:filepath",
        "--print", "title",
        "--print", "duration",
        "--print", "id",
        "-o", out_template,
        url,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "下载超时，请重试"}
    if result.returncode != 0:
        err = (result.stderr or "未知错误").strip().split("\n")[-1][:200]
        return {"success": False, "error": f"下载失败: {err}"}

    lines = [l for l in result.stdout.strip().split("\n") if l]
    if not lines:
        return {"success": False, "error": "未获取到下载结果"}
    # --print 输出顺序：title, duration, id, filepath（filepath 含完整路径）
    title = lines[0]
    duration = int(lines[1]) if len(lines) > 1 and lines[1].isdigit() else 0
    aweme_id = lines[2] if len(lines) > 2 else ""
    file_path = lines[-1]  # filepath 可能有空格，取最后一行最稳妥

    save_path = Path(file_path)
    if not save_path.exists():
        return {"success": False, "error": "文件保存失败"}

    # yt-dlp 下载的是无水印原始流
    _parsed_files[aweme_id] = save_path
    log.info(f"Saved {save_path} ({save_path.stat().st_size} bytes)")

    result = {
        "success": True,
        "data": {
            "aweme_id": aweme_id,
            "title": title,
            "author": "",
            "duration": duration * 1000,
            "no_watermark": True,
            "platform": platform,
            "statistics": {},
            "file_size": save_path.stat().st_size,
            "save_path": str(save_path),
        },
    }
    _record_history(result["data"])
    return result


async def _parse_douyin_share(url: str, save_dir: Path, platform: str) -> dict | None:
    """解析抖音分享页并下载无水印视频；分享页里没有视频数据时返回 None。"""
    async with new_client() as client:
        resp = await client.get(url, headers=DOUYIN_HEADERS, timeout=20)
        item = parse_douyin_share(resp.text)
        if not item:
            # 请求太频繁时，抖音会返回带 JS 验证的 "Please wait..." 页面
            if "waf-jschallenge" in resp.text:
                return DOUYIN_CHALLENGED
            # 完整网页链接不会跳到分享页，按视频 ID 再请求一次
            m = re.search(r"/(?:video|note)/(\d+)", str(resp.url))
            if not m:
                return None
            resp = await client.get(f"https://www.iesdouyin.com/share/video/{m.group(1)}/", headers=DOUYIN_HEADERS, timeout=20)
            item = parse_douyin_share(resp.text)
            if not item:
                if "waf-jschallenge" in resp.text:
                    return DOUYIN_CHALLENGED
                return None

        play_urls = dig(item, "video", "play_addr", "url_list") or []
        if not play_urls:
            return {"success": False, "error": "这条内容没有视频地址，可能是图文笔记"}
        video = item.get("video") or {}
        title = (item.get("desc") or "").split("\n")[0].strip()
        aweme_id = str(item.get("aweme_id") or "")
        save_path = save_dir / (sanitize_filename(title) + ".mp4")
        try:
            # 分享页给的是带水印的 playwm 地址，换成 play 就是无水印
            size = await download_to_file(client, play_urls[0].replace("/playwm/", "/play/"), save_path, DOUYIN_HEADERS)
        except httpx.HTTPStatusError as e:
            return {"success": False, "error": f"视频地址返回 {e.response.status_code}，可能已被删除或下架"}
        except Exception as e:
            return {"success": False, "error": f"下载失败: {e}"}
        log.info(f"Saved {save_path} ({size} bytes)")
        _parsed_files[aweme_id] = save_path

    result = {
        "success": True,
        "data": {
            "aweme_id": aweme_id,
            "title": title,
            "author": (item.get("author") or {}).get("nickname") or "",
            "duration": video.get("duration") or 0,
            "no_watermark": True,
            "platform": platform,
            "statistics": item.get("statistics") or {},
            "file_size": size,
            "save_path": str(save_path),
        },
    }
    _record_history(result["data"])
    return result


def _record_history(data: dict) -> None:
    """记录一次下载到历史（最新在前，去重同 ID）。"""
    _history.insert(0, {
        "aweme_id": data.get("aweme_id", ""),
        "title": data.get("title", "无标题"),
        "author": data.get("author", ""),
        "platform": data.get("platform", ""),
        "no_watermark": data.get("no_watermark", False),
        "file_size": data.get("file_size", 0),
        "save_path": data.get("save_path", ""),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    })
    # 去重：同一 aweme_id 只保留最新一条
    seen, deduped = set(), []
    for item in _history:
        if item["aweme_id"] in seen:
            continue
        seen.add(item["aweme_id"])
        deduped.append(item)
    _history[:] = deduped[:100]  # 最多保留 100 条


@app.get("/api/history")
async def get_history():
    """获取下载历史记录。"""
    return {"history": _history}


@app.get("/api/progress")
async def get_progress():
    """当前这次解析/下载的进度，前端轮询用。"""
    return _progress


@app.get("/api/video/{aweme_id}")
async def serve_video(aweme_id: str):
    """播放已下载的视频。"""
    path = _parsed_files.get(aweme_id)
    if not path or not path.exists():
        return Response(content="视频不存在", status_code=404)
    return FileResponse(path, media_type="video/mp4")


@app.get("/api/play")
async def play_by_path(path: str):
    """按文件路径播放视频（历史记录用）。"""
    p = Path(path)
    if not p.exists():
        return Response(content="视频不存在", status_code=404)
    return FileResponse(p, media_type="video/mp4")


@app.post("/api/open")
async def open_in_finder(body: dict):
    """在 Finder 中显示文件。"""
    path = body.get("path", "")
    if not path or not Path(path).exists():
        return {"success": False, "error": "文件不存在"}
    # 路径原样作为一个参数传入，不能拼进 shell 命令串，否则文件名里的 $(...) 会被执行
    subprocess.run(["open", "-R", path])
    return {"success": True}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
