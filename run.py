"""抖音小红书去水印下载 - macOS .app 启动入口"""

import os
import sys
import threading
import webbrowser
import traceback
from pathlib import Path

LOG_FILE = Path.home() / "抖音去水印_error.log"


def log_error(msg: str):
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        f.write(msg)


def start_server():
    try:
        from main import app
        import uvicorn
        uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
    except Exception:
        log_error(f"服务器启动失败:\n{traceback.format_exc()}")
        os._exit(1)


def main():
    try:
        print("=" * 50)
        print("  🎬 抖音小红书去水印下载工具")
        print("  http://localhost:8000")
        print("  关闭此窗口即可停止服务")
        print("=" * 50)
        print()

        server_thread = threading.Thread(target=start_server, daemon=True)
        server_thread.start()

        import time
        import urllib.request
        for _ in range(30):
            try:
                urllib.request.urlopen("http://localhost:8000/", timeout=1)
                break
            except Exception:
                time.sleep(0.5)

        webbrowser.open("http://localhost:8000")
        print("✅ 浏览器已打开")
        print("   关闭此窗口即可停止服务\n")

        # 保持主线程
        while True:
            time.sleep(1)

    except KeyboardInterrupt:
        print("\n服务已停止")
        os._exit(0)
    except Exception:
        log_error(f"启动失败:\n{traceback.format_exc()}")
        os._exit(1)


if __name__ == "__main__":
    main()
