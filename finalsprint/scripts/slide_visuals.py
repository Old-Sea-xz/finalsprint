"""非交互式整页渲染与按幻灯片关系提取。"""
from io import BytesIO
import os
from pathlib import Path
import shutil
import subprocess
import tempfile



def office():
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found and Path(found).resolve().parent != Path.cwd():
            return found
    for root in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        if root in os.environ:
            for sub in ("LibreOffice", "Programs/LibreOffice"):
                exe = Path(os.environ[root]) / sub / "program/soffice.exe"
                if exe.is_file():
                    return str(exe)
    mac = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    return str(mac) if mac.exists() else None


def render(path, out, dest, count):
    import pdf_reader
    binary = office()
    if not binary:
        return None, "未检测到 LibreOffice"
    try:
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            source = tmp / "deck.pptx"
            shutil.copyfile(path, source)
            subprocess.run([binary, "-env:UserInstallation=" + (tmp / "profile").as_uri(),
                            "--headless", "--norestore", "--convert-to",
                            'pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}',
                            "--outdir", str(tmp), str(source)], check=True, timeout=150,
                           cwd=tmp, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            pdf = tmp / "deck.pdf"
            with pdf_reader.PdfDocument(pdf) as doc:
                if len(doc) != count or not pdf_reader.valid_index(doc):
                    return None, "PDF 页数不符或文件损坏"
                images = []
                for i, page in enumerate(doc, 1):
                    img = dest / f"p{i:04}.png"
                    pix = pdf_reader.raster(page, 200 / 72)
                    if all(a == b for a,b in pix.getextrema()):
                        return None, "存在空白渲染页"
                    pix.save(img, dpi=(200, 200))
                    images.append(img.relative_to(out).as_posix())
            shutil.copyfile(pdf, dest / "deck.pdf")
            return images, None
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        return None, "整页转换失败 " + type(exc).__name__


def visuals(path, slides, units, issues, out, key):
    from PIL import Image
    dest = out / key
    dest.mkdir(parents=True, exist_ok=True)
    if issues:
        pages, reason = render(path, out, dest, len(units))
        for item in issues:
            item["result"] = "整页已渲染，需视觉核对" if pages else reason
        if pages:
            for unit, page in zip(units, pages):
                unit.update(visual="page", png=page, dpi=200)
            return
    complex_pages = {item["page"] for item in issues}
    for unit, slide in zip(units, slides):
        number = unit["page"]
        media, missing, seen = [], [], set()
        for el in slide._element.iter():
            if el.tag.rsplit("}", 1)[-1] not in ("blip", "svgBlip", "imagedata"):
                continue
            for attr, rid in el.attrib.items():
                if attr.rsplit("}", 1)[-1] not in ("embed", "link", "id") or rid in seen:
                    continue
                seen.add(rid)
                try:
                    rel = slide.part.rels[rid]
                    if rel.is_external or not rel.reltype.endswith("/image"):
                        missing.append("跳过外链或非图片关系")
                        continue
                    part = rel.target_part
                    img = dest / f"p{number:04}-{len(seen):03}.png"
                    with Image.open(BytesIO(part.blob)) as im:
                        if im.width * im.height > 50_000_000:
                            raise ValueError("图片过大")
                        im.convert("RGBA").save(img)
                    media.append({"png": img.relative_to(out).as_posix(), "source": str(part.partname)})
                except Exception as exc:
                    missing.append(f"素材 {rid} 未还原（{type(exc).__name__}）")
        if number in complex_pages:
            missing.append("未还原整页图形布局或对象，素材仅供局部核对")
        unit.update(visual="partial" if missing else "media" if media else "text",
                    media=media, unresolved=missing)
