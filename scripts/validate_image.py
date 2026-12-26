"""Offline validation for the public group invitation. Never log or open QR links."""

from pathlib import Path
import re
import struct
import zlib

import cv2
import numpy as np


MAX_BYTES = 8 * 1024 * 1024
MAX_SIDE = 4096
MAX_PIXELS = 12_000_000
INVALID = "群码图片损坏或不支持，请上传微信保存的 PNG 或 JPEG 原图。"
GROUP = re.compile(r"https?://weixin[.]qq[.]com/g[0-9]*/[a-zA-Z0-9_~-][!-~]*")


def _dimensions(data: bytes) -> tuple[int, int]:
    """Bound allocations before decoding. Check for truncation tolerated by codecs."""
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data[8:16] == b"\0\0\0\rIHDR":
        pos = 8
        while pos + 12 <= len(data):
            size = int.from_bytes(data[pos:pos + 4], "big")
            end = pos + 8 + size
            if end + 4 > len(data):
                break
            if zlib.crc32(data[pos + 4:end]) != int.from_bytes(data[end:end + 4], "big"):
                break
            kind = data[pos + 4:pos + 8]
            if kind == b"acTL":
                raise ValueError("请使用静态群二维码图片。")
            if kind == b"IEND" and not size and end + 4 == len(data):
                return struct.unpack(">II", data[16:24])
            pos = end + 4
    elif data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"):
        # Walk segments to the first baseline, extended or progressive frame.
        pos = 2
        while pos + 9 <= len(data) and data[pos] == 0xff:
            marker = data[pos + 1]
            if marker == 0xff:
                pos += 1
                continue
            size = int.from_bytes(data[pos + 2:pos + 4], "big")
            if size < 2 or pos + 2 + size > len(data) or marker == 0xda:
                break
            if marker in (0xc0, 0xc1, 0xc2) and size >= 8:
                height, width = struct.unpack(">HH", data[pos + 5:pos + 9])
                return width, height
            pos += 2 + size
    raise ValueError(INVALID)


def _read_code(image: np.ndarray) -> str:
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    detector = cv2.QRCodeDetector()
    # A white margin helps with tight crops, multiple scales with large screenshots.
    side = max(gray.shape)
    for target in dict.fromkeys((min(side, 1600), 880, 520)):
        scale = target / side
        sample = cv2.resize(gray, None, fx=scale, fy=scale,
                            interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_NEAREST)
        sample = cv2.copyMakeBorder(sample, 32, 32, 32, 32, cv2.BORDER_CONSTANT, value=255)
        _, codes, points, _ = detector.detectAndDecodeMulti(sample)
        if len(codes) > 1 or (points is not None and len(points) > 1):
            raise ValueError("图片里有多个二维码，请只保留一个微信群二维码。")
        code = codes[0] if codes else ""
        if not code:
            code, _, _ = detector.detectAndDecode(sample)
        if code:
            if not GROUP.fullmatch(code) or "\\" in code:
                raise ValueError("识别出的内容不是支持的微信群链接，请核对群码。")
            return code
    raise ValueError("未能识别二维码，请使用微信保存的清晰群码原图。")


def validate_image(source: Path) -> bytes:
    """Return a metadata-free PNG, or raise ValueError without exposing the QR payload."""
    if source.is_symlink() or not source.is_file():
        raise ValueError("请选择一个群二维码图片文件。")
    with source.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("群码图片不能超过 8 MiB。")
    width, height = _dimensions(data)
    if min(width, height) < 64 or max(width, height) > MAX_SIDE or width * height > MAX_PIXELS:
        raise ValueError("图片的每边应为 64 至 4096 像素，总像素不超过 1200 万。")
    try:
        pixels = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
        if pixels is None or pixels.shape[:2] != (height, width):
            raise ValueError(INVALID)
        if pixels.dtype == np.uint16:
            pixels = (pixels >> 8).astype(np.uint8)
        if pixels.ndim == 3 and pixels.shape[2] == 4:
            # Match the white background on the page, including transparent margins.
            alpha = pixels[:, :, 3:4].astype(np.uint16)
            pixels = (255 - ((255 - pixels[:, :, :3]) * alpha + 127) // 255).astype(np.uint8)
        code = _read_code(pixels)
        ok, png = cv2.imencode(".png", pixels, [cv2.IMWRITE_PNG_COMPRESSION, 6])
        if not ok or png.size > MAX_BYTES:
            raise ValueError("输出图片过大或编码失败，请使用微信保存的原图。")
        exported = cv2.imdecode(png, cv2.IMREAD_UNCHANGED)
        if exported is None or _read_code(exported) != code:
            raise ValueError("导出图片的二维码校验失败。")
        return png.tobytes()
    except (cv2.error, UnicodeError):
        raise ValueError(INVALID) from None
