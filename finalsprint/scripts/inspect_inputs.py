"""按文件和页整理课程资料，并自动解析复杂幻灯片。"""

import argparse
from collections import Counter
import json
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
import sys

import hashlib
from concurrent.futures import ThreadPoolExecutor


SUPPORTED = {".pdf", ".ppt", ".pptx", ".docx", ".txt", ".md", ".png", ".jpeg", ".jpg", ".webp", ".gif"}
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
    if extension == ".ppt":
        from ppt_text import slides as legacy_slides
        return legacy_slides(path)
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
        import pdf_reader
        with pdf_reader.PdfDocument(path) as doc:
            return [{"page": i, "text": pdf_reader.text(page)} for i, page in enumerate(doc, 1)], []
    if extension == ".docx":
        return list(read_docx(path)), []
    if extension in {".md", ".txt"}:
        return [{"section": i, "text": line} for i, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1)], []
    from PIL import Image
    with Image.open(path) as picture:
        return [{"page": 1, "text": "", "image_size": list(picture.size)}], []


def engine_key(files):
    from full_review import digest
    modules = ["pypdfium2", "Pillow", "python-docx", "python-pptx", "lxml", "olefile"]
    key = {"python": sys.version, "size": SLICE_SIZE}
    for module in modules:
        try:
            key[module] = version(module)
        except PackageNotFoundError:
            key[module] = None
    for name in ("inspect_inputs.py", "pdf_reader.py", "slide_visuals.py", "ppt_text.py"):
        key[name] = digest(Path(__file__).with_name(name))
    if any(p.suffix.lower() == ".pptx" for p in files):
        from slide_visuals import office
        binary = office()
        key["office"] = [str(binary), digest(binary) if Path(binary).is_file() else None] if binary else None
    return key


def hashes(paths):
    def calculate(path):
        h = hashlib.sha256()
        buf = memoryview(bytearray(128 * 1024))
        with path.open("rb", buffering=0) as stream:
            while n := stream.readinto(buf):
                h.update(buf[:n])
        return h.hexdigest()
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(paths, pool.map(calculate, paths.values())))


def product_paths(out):
    paths = {}
    for path in (out/"index.json", out/"sources.json", *out.glob("[0-9]*-*.json"),
                 *out.glob("slides-*"), *out.glob("slides-*/**/*")):
        if path.is_symlink() or (path.is_dir() and not path.resolve().is_relative_to(out)):
            raise ValueError("分片产物不能指向外部路径")
        if not path.is_dir():
            paths[path.relative_to(out).as_posix()] = path
    return paths


def inspect(root, out, refresh=False):
    out = out.resolve()
    if not root.exists():
        raise ValueError(f"资料路径不存在：{root}")
    files = [p for p in input_files(root) if out not in p.resolve().parents]
    if not files:
        raise ValueError(f"资料中找不到支持的文件：{root}")
    out.mkdir(parents=True, exist_ok=True)
    single = root.is_file()
    inputs = hashes({p.name if single else p.relative_to(root).as_posix():p for p in files})
    outputs = product_paths(out)
    cache = out.with_name("."+out.name+".inspect-v1.json")
    key = engine_key(files)
    if not refresh and cache.is_file() and not cache.is_symlink():
        try:
            prior = json.loads(cache.read_text("utf8"))
            if (isinstance(prior, dict) and prior.get("engine") == key
                    and prior.get("inputs") == inputs and prior.get("outputs") == hashes(outputs)
                    and json.loads((out/"sources.json").read_text("utf8")) == inputs):
                print(f"已核验并复用 {len(files)} 份资料的分片，仅跳过重复解析。")
                return 0
        except (OSError, ValueError):
            pass
    report = []
    excluded = {}
    for deck in files:
        pdf = deck.with_suffix(".pdf")
        if deck.suffix.lower() != ".pptx" or pdf not in files:
            continue
        try:
            import pdf_reader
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
    (out / "sources.json").write_text(json.dumps(inputs, ensure_ascii=False, indent=2), encoding="utf8")
    if not any(issue.get("result") not in {"未检测到 LibreOffice", "整页已渲染，需视觉核对", "仅提取文字"}
               for row in report for issue in row["complex"]):
        import tempfile
        try:
            data = {"engine": key, "inputs": inputs, "outputs": hashes(product_paths(out))}
            with tempfile.NamedTemporaryFile("w", dir=out.parent, delete=False, encoding="utf8") as tmp:
                json.dump(data, tmp, ensure_ascii=False)
            Path(tmp.name).replace(cache)
        except OSError:
            print("未能写入加速索引，下一次将重新解析。", file=sys.stderr)
    print(f"已整理 {len(files)} 个资料文件。读取 {out / 'index.json'} 开始分片编译。")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("-o", "--out", type=Path, required=True)
    parser.add_argument("--refresh", action="store_true", help="不使用缓存，重新解析所有来源")
    args = parser.parse_args()
    try:
        sys.exit(inspect(args.source.resolve(), args.out, args.refresh))
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
