"""启动本机上的 FinalSprint 正式网页。"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import urllib.request
import webbrowser


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=17741)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "dist"
    if not (root / "index.html").is_file():
        raise SystemExit("请先在项目目录运行 npm run build。")
    url = f"http://127.0.0.1:{args.port}/"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), partial(SimpleHTTPRequestHandler, directory=str(root)))
    except OSError:
        with urllib.request.urlopen(url, timeout=2) as response:
            if b"FinalSprint" not in response.read(2000):
                raise SystemExit(f"端口 {args.port} 已由其他程序使用。")
        if not args.no_browser:
            webbrowser.open(url)
        return
    print(f"FinalSprint 已在 {url} 打开。按 Ctrl+C 可关闭本机服务。", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
