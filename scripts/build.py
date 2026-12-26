"""Build the static WeChat contact page and its independent recovery page."""

from base64 import b64encode, b64decode
from hashlib import sha256
from html import escape
import os
from pathlib import Path
from source_image import latest_image


def personal_png() -> bytes:
    # The verified personal symbol lives outside Git and is independent of group uploads.
    data = b64decode(os.environ.get("PERSONAL_PNG", "").strip(), validate=True)
    if sha256(data).hexdigest() != "b2710afd89b4744d039c9cb8c0e378ac0f440b0701dd9f5e8fdd955c8a1e2643":
        raise ValueError("个人二维码缺失或校验失败。")
    return data


def image(name: str, png: bytes, alt: str, version: str) -> str:
    backup = b64encode(png).decode("ascii")
    return (f'<img class="qr" id="{name}" src="./{name}.png?v={version}" alt="{alt}" '
            f'data-backup="data:image/png;base64,{backup}">')


def render(group: bytes | None, dest: Path, *, personal: bytes | None = None):
    if personal is None:
        personal = personal_png()
    title = Path("course-title.txt").read_text(encoding="utf-8-sig").strip()
    if not title or len(title.splitlines()) != 1:
        raise ValueError("请在 course-title.txt 中填写一行课程标题。")
    group_name = Path("group-name.txt").read_text(encoding="utf-8-sig").strip()
    if not group_name or len(group_name.splitlines()) != 1:
        raise ValueError("请在 group-name.txt 中填写一行群名。")
    template = Path("templates/index.html").read_text(encoding="utf-8")
    recovery = Path("templates/404.html").read_text(encoding="utf-8")
    if 'data-site="wechat-group-entry"' not in template or 'href="/group-join/"' not in recovery:
        raise ValueError("缺少入群首页或错误恢复入口。")
    version = sha256((title + "\n" + group_name + "\n" + template + recovery).encode()
                     + personal + (group or b"")).hexdigest()[:12]
    if group and group == personal:
        raise ValueError("两张二维码不能相同。")
    values = {
        "TITLE": escape(title),
        "HEADING": escape(title),
        "GROUP_NAME": escape(group_name),
        "VERSION": version,
        "STATE": "ready" if group else "waiting",
        "PERSONAL": image("personal", personal, "个人微信二维码", version),
        "GROUP": image("group", group, "微信群二维码", version) if group else (
            '<div id="group-pending"><svg aria-hidden="true" viewBox="0 0 24 24">'
            '<circle cx="12" cy="12" r="9"/><path d="M12 6.7V12l3.5 2"/></svg>群二维码待更新</div>'),
    }
    for key, value in values.items():
        marker = f"@@{key}@@"
        if template.count(marker) != 1:
            raise ValueError(f"模板标记异常 {key}")
        template = template.replace(marker, value)
    if "@@" in template or '<html lang="zh-CN"' not in template or "</html>" not in template:
        raise ValueError("首页不完整。")
    files = {"index.html": template.encode(), "version.txt": version.encode(),
             "404.html": recovery.encode(), "personal.png": personal}
    if group:
        files["group.png"] = group
    dest.mkdir(exist_ok=True)
    if {p.name for p in dest.iterdir()} - set(files):
        raise ValueError("输出目录有旧文件，请在干净的工作区中构建。")
    for name, data in files.items():
        (dest / name).write_bytes(data)
    print(f"静态首页检查通过 · {version} · {values['STATE']}")


if __name__ == "__main__":
    try:
        source = latest_image()
        group = None
        if source is not None:
            from validate_image import validate_image
            group = validate_image(source)
        render(group, Path("_site"))
    except ValueError as error:
        raise SystemExit(f"停止发布，保留线上页面。{error}")
