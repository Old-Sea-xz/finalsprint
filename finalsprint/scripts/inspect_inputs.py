"""按文件和页整理课程资料，并自动解析复杂幻灯片。"""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import pdf_reader
from PIL import Image


SUPPORTED = {".pdf", ".pptx", ".docx", ".txt", ".md", ".png", ".jpeg", ".jpg", ".webp", ".gif"}
SLICE_SIZE = 36


def input_files(root):
    paths = [root] if root.is_file() else sorted(root.rglob("*"))
    return [p for p in paths if p.is_file() and p.suffix.lower() in SUPPORTED
            and not p.name.startswith(("~$", "."))]


def slides(path):
    # python-pptx（MIT）读取演示顺序、文本框、表格和分组，无需 Office。
    from pptx import Presentation

    return Presentation(path).slides


def drawing_reasons(slide):
    counts = Counter(e.tag.rsplit("}", 1)[-1] for e in slide._element.iter())
    reasons = []
    for key, limit, label in (("cxnSp", 6, "连接线"), ("grpSp", 4, "组合图形"),
                              ("oleObj", 1, "OLE 对象"), ("oMath", 1, "公式"), ("relIds", 1, "SmartArt"), ("chart", 1, "图表")):
        if counts[key] >= limit:
            reasons.append(f"{counts[key]} 个{label}")
    drawings = sum(1 for el in slide._element.iter()
                   if el.tag.endswith(("}custGeom", "}prstGeom"))
                   and el.get("prst") not in {"rect", "roundRect"})
    if drawings >= 10 or counts["sp"] >= 30:
        reasons.append(f"{max(drawings, counts['sp'])} 个矢量形状或文本图形")
    return reasons


def slide_text(shapes):
    for shape in shapes:
        if shape.has_text_frame:
            yield shape.text
        if shape.has_table:
            for row in shape.table.rows:
                yield " | ".join(cell.text for cell in row.cells)
        children = getattr(shape, "shapes", None)
        if children:
            yield from slide_text(children)


def read_docx(path):
    # python-docx（MIT）按原顺序读段落和表格，长文采用段号定位。
    from docx import Document
    from docx.table import Table

    document = Document(path)
    for index, block in enumerate(document.iter_inner_content(), 1):
        text = ("\n".join(" | ".join(cell.text for cell in row.cells) for row in block.rows)
                if isinstance(block, Table) else block.text)
        yield {"section": index, "text": text}


def source_parts(path, out, key):
    extension = path.suffix.lower()
    if extension == ".pptx":
        units, issues = [], []
        from slide_visuals import visuals
        deck = slides(path)
        for i, slide in enumerate(deck, 1):
            reasons = drawing_reasons(slide)
            if reasons:
                issues.append({"page": i, "reasons": reasons})
            units.append({"page": i, "text": "\n".join(slide_text(slide.shapes))})
        visuals(path, deck, units, issues, out, key)
        return units, issues
    if extension == ".pdf":
        with pdf_reader.PdfDocument(path) as doc:
            return [{"page": i, "text": pdf_reader.text(page)} for i, page in enumerate(doc, 1)], []
    if extension == ".docx":
        return list(read_docx(path)), []
    if extension in {".md", ".txt"}:
        return [{"section": i, "text": line} for i, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1)], []
    with Image.open(path) as picture:
        return [{"page": 1, "text": "", "image_size": list(picture.size)}], []


def inspect(root, out):
    out = out.resolve()
    if not root.exists():
        raise ValueError(f"资料路径不存在：{root}")
    files = [p for p in input_files(root) if out not in p.resolve().parents]
    if not files:
        raise ValueError(f"资料中找不到支持的文件：{root}")
    out.mkdir(parents=True, exist_ok=True)
    from full_review import digest
    inputs = {p.name if root.is_file() else p.relative_to(root).as_posix():digest(p) for p in files}
    (out / "sources.json").write_text(json.dumps(inputs, ensure_ascii=False, indent=2), encoding="utf8")
    report = []
    excluded = {}
    for deck in files:
        pdf = deck.with_suffix(".pdf")
        if deck.suffix.lower() != ".pptx" or pdf not in files:
            continue
        try:
            with pdf_reader.PdfDocument(pdf) as doc:
                if not pdf_reader.valid_index(doc) or not len(doc) or len(doc) != len(slides(deck)):
                    raise ValueError("页数或文档状态异常")
                for page in doc:
                    pdf_reader.text(page)
        except Exception:
            excluded[pdf] = {"not_used": "同名 PDF 不可读或页数不符，已使用 PPTX"}
        else:
            excluded[deck] = {"replaced_by": pdf.relative_to(root).as_posix()}
    for i, path in enumerate(files, 1):
        name = path.name if root.is_file() else path.relative_to(root).as_posix()
        if path in excluded:
            report.append({"source": name, **excluded[path], "parts": [], "complex": []})
            continue
        try:
            parts, issues = source_parts(path, out, f"slides-{i:03}")
        except Exception as error:
            raise ValueError(f"读取《{name}》失败：{error}") from error
        chunk_names = []
        for start in range(0, len(parts), SLICE_SIZE):
            chunk = f"{i:03}-{start // SLICE_SIZE + 1:03}.json"
            (out / chunk).write_text(json.dumps(
                {"source": name, "parts": parts[start:start + SLICE_SIZE]}, ensure_ascii=False, indent=2), encoding="utf-8")
            chunk_names.append(chunk)
        report.append({"source": name, "units": len(parts), "parts": chunk_names, "complex": issues})
    (out / "index.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已整理 {len(files)} 个资料文件。读取 {out / 'index.json'} 开始分片编译。")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("-o", "--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        sys.exit(inspect(args.source.resolve(), args.out))
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
