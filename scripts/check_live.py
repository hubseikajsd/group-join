"""Check the exact URL encoded on paper, then compare published files."""

from hashlib import sha256
from pathlib import Path
import time
from urllib.request import HTTPRedirectHandler, Request, build_opener


BASE = "https://hubseikajsd.github.io/group-join/"


class DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def check(dest: Path):
    opener = build_opener(DirectOnly())
    version = (dest / "version.txt").read_text(encoding="ascii")
    checks = {"": "index.html", f"version.txt?t={version}": "version.txt",
              f"personal.png?v={version}": "personal.png"}
    if (dest / "group.png").is_file():
        checks[f"group.png?v={version}"] = "group.png"
    for path, filename in checks.items():
        url = BASE + path
        reference = (dest / filename).read_bytes()
        req = Request(url, headers={"Cache-Control": "no-cache", "Accept-Encoding": "identity"})
        with opener.open(req, timeout=12) as response:
            if response.status != 200 or response.geturl() != url:
                raise ValueError(f"{filename} 不能直接访问")
            data = response.read(len(reference) + 1)
            if sha256(data).digest() != sha256(reference).digest():
                raise ValueError(f"{filename} 与构建内容不同，可能仍有缓存")
    print(f"已验证 {BASE} · HTTP 200 · {version}")


if __name__ == "__main__":
    for attempt in range(20):
        try:
            check(Path("_site"))
            break
        except (OSError, ValueError) as error:
            if attempt == 19:
                raise SystemExit(f"发布后核对未通过，请检查入口及缓存。{error}")
            print(f"等待 Pages 同步，第 {attempt+1} 次。{error}", flush=True)
            time.sleep(15)
