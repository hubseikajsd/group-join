"""Select a single upload from the checked-out main commit and its first parents."""

from pathlib import Path
import re
import subprocess
import unicodedata


ACCEPTED = {".jpg", ".jpeg", ".png"}
IMAGE_TYPES = ACCEPTED | {".gif", ".bmp", ".webp", ".heic", ".avif", ".tiff", ".tif", ".svg"}


def latest_image() -> Path | None:
    """Select by commit order, never by filename, checkout mtime or author date."""
    if any(p.suffix.lower() in IMAGE_TYPES and not p.is_dir() for p in Path(".").iterdir()):
        raise ValueError("仓库根目录发现图片，请将群码移到 qr/ 目录。")
    if Path("qr").is_symlink():
        raise ValueError("qr/ 必须是普通目录。")

    # A merge represents its net changes against main. Disable rename detection
    # so replacing one file with another is an explicit deletion plus addition.
    # Raw records contain the Git file mode even on systems without symlinks.
    try:
        raw = subprocess.check_output([
            "git", "log", "-1", "--first-parent", "--diff-merges=first-parent",
            "--no-renames", "--format=", "--raw", "-z", "--",
            "qr", ":(exclude,literal)qr/README.md",
        ], stderr=subprocess.PIPE).decode("utf-8")
    except (OSError, subprocess.CalledProcessError, UnicodeError):
        raise ValueError("无法读取上传历史，请检查 Git 仓库和文件名编码。") from None
    if not raw:
        return None

    records = raw.removesuffix("\0").split("\0")
    uploads = []
    for header, path in zip(records[::2], records[1::2], strict=True):
        _, mode, _, _, status = header.split()
        if status == "D":
            continue
        if status not in {"A", "M"} or mode not in {"100644", "100755"}:
            raise ValueError("请上传普通图片文件，不能使用链接或子模块。")
        if not path.startswith("qr/") or path.count("/") != 1:
            raise ValueError("请将群码直接上传到 qr/，不要放入子目录。")
        name = path[3:]
        if (name.startswith(".") or name != name.strip() or re.search(r'[<>:"/\\|?*]', name)
                or any(unicodedata.category(c) in {"Cc", "Cf"} for c in name)
                or re.match(r"(?i)^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])\.", name)):
            raise ValueError("图片文件名含有不支持的字符或名称，请重命名后上传。")
        image = Path(path)
        if image.suffix.lower() not in ACCEPTED:
            raise ValueError("请只上传 JPG、JPEG 或 PNG 群码原图。")
        if image.is_symlink() or not image.is_file():
            raise ValueError("找不到提交的群码原图，请重新上传。")
        uploads.append(image)
    if not uploads:
        raise ValueError("请勿单独删除群码，请重新上传一张原图。")
    if len(uploads) != 1:
        raise ValueError("一次只能上传一张群码原图，请单独上传最新图片。")
    return uploads[0]
