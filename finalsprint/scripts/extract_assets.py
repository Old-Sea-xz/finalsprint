"""提取选定 PDF 原页、Office 内嵌位图或用户提供的原图，供离线课程包引用。"""

import argparse
from io import BytesIO
from pathlib import Path
import re
import sys
from zipfile import ZipFile

import pdf_reader
from PIL import Image, ImageOps, UnidentifiedImageError


def selection(text, count):
    if not text:
        return range(1, count + 1)
    nums = set()
    for token in text.split(","):
        first, sep, last = token.strip().partition("-")
        a, b = int(first), int(last if sep else first)
        if not 1 <= a <= b <= count:
            raise ValueError(f"页码超出范围：{token}，共 {count} 页")
        nums.update(range(a, b + 1))
    return sorted(nums)


def save_image(picture, target):
    picture = ImageOps.exif_transpose(picture)
    picture.thumbnail((3200, 3200))
    if picture.mode not in ("RGB", "RGBA"):
        picture = picture.convert("RGBA" if "transparency" in picture.info else "RGB")
    picture.save(target, "WEBP", quality=92, method=3)


def extract(source, out, key, pages):
    out.mkdir(parents=True, exist_ok=True)
    ext = source.suffix.lower()
    if ext == ".pdf":
        with pdf_reader.PdfDocument(source) as doc:
            for page_no in selection(pages, len(doc)):
                page = doc[page_no - 1]
                scale = min(3, 2800 / max(page.get_size()))
                pix = pdf_reader.raster(page, scale)
                dest = out / f"{key}-p{page_no:03}.webp"
                save_image(pix, dest)
                print(f"第 {page_no} 页　assets/{dest.name}")
        return
    if pages:
        raise ValueError("页码范围用于 PDF，请删除 --pages。")
    if ext in {".pptx", ".docx"}:
        prefix = "ppt/media/" if ext == ".pptx" else "word/media/"
        with ZipFile(source) as archive:
            for i, name in enumerate(sorted(n for n in archive.namelist() if n.startswith(prefix) and not n.endswith("/")), 1):
                try:
                    with Image.open(BytesIO(archive.read(name))) as picture:
                        dest = out / f"{key}-img{i:03}.webp"
                        save_image(picture, dest)
                except (OSError, ValueError, NotImplementedError):
                    print(f"未能还原图片，记录缺口并继续　{name}", file=sys.stderr)
                    continue
                print(f"{name}　assets/{dest.name}")
        return
    with Image.open(source) as picture:
        dest = out / f"{key}.webp"
        save_image(picture, dest)
        print(f"原图　assets/{dest.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--key", required=True, help="图片文件名使用的短标识")
    parser.add_argument("--pages", help="PDF 页码，如 2,5-7")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.key):
        parser.error("--key 仅支持字母、数字、下划线和连字符")
    try:
        extract(args.source, args.out, args.key, args.pages)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{args.source.name}：{error}\n")
