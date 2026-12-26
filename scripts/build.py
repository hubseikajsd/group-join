"""Build a single static invitation and its recovery page. Run from the repo root."""

from base64 import b64encode, b64decode
from hashlib import sha256
import os
from pathlib import Path
from source_image import latest_image


def temporary_png() -> bytes:
    # Only this locally decoded and verified preview may precede the first group upload.
    # Its bytes are published on Pages, never stored in the Git tree.
    data = b64decode(os.environ.get("PREVIEW_PNG", "").strip(), validate=True)
    if sha256(data).hexdigest() != "14cb21a3d0c8e4496300e7d65729ce39be4cedbeb9a61f8c79b9a6e1536a532e":
        raise ValueError("临时码未配置或校验失败，请上传正式群码。")
    return data


def render(png: bytes | None, dest: Path):
    template = Path("templates/index.html").read_text(encoding="utf-8")
    recovery = Path("templates/404.html").read_text(encoding="utf-8")
    if 'data-site="wechat-group-entry"' not in template or 'href="/group-join/"' not in recovery:
        raise ValueError("缺少入群首页或错误恢复入口。")
    version = sha256((template + recovery).encode() + (png or b"")).hexdigest()[:12]
    if png:
        data = b64encode(png).decode("ascii")
        values = {
            "STATE": "ready",
            "IMAGE": (f'<img class="qr" id="group" src="./group.png?v={version}" '
                      f'alt="微信二维码" data-backup="data:image/png;base64,{data}">'),
        }
    else:
        values = {
            "STATE": "waiting",
            "IMAGE": "<p>群二维码更新中</p>",
        }
    for key, value in {**values, "VERSION": version}.items():
        marker = f"@@{key}@@"
        if template.count(marker) != 1:
            raise ValueError(f"模板标记异常 {key}")
        template = template.replace(marker, value)
    if "@@" in template or '<html lang="zh-CN"' not in template or "</html>" not in template:
        raise ValueError("首页不完整。")
    dest.mkdir(exist_ok=True)
    files = {"index.html": template.encode(), "version.txt": version.encode(),
             "404.html": recovery.encode()}
    if png:
        files["group.png"] = png
    for name, data in files.items():
        (dest / name).write_bytes(data)
    if {path.name for path in dest.iterdir()} != set(files):
        raise ValueError("输出目录有旧文件，请在干净的工作区中构建。")
    print(f"静态首页检查通过 · {version} · {values['STATE']}")


if __name__ == "__main__":
    try:
        source = latest_image()
        png = None
        if source is not None:
            from validate_image import validate_image
            png = validate_image(source)
        else:
            png = temporary_png()
        render(png, Path("_site"))
    except ValueError as error:
        raise SystemExit(f"停止发布，保留线上页面。{error}")
