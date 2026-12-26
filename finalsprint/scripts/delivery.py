"""将同一份校验后的课程包交付为 .frev 和可离线打开的单文件网页。"""
import argparse
import base64
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import io
import json
import os
from pathlib import Path
import re
import tempfile
from zipfile import BadZipFile, ZipFile

SLOT = b'window.finalSprintDemo="data:application/zip;base64,'
PREVIEW = b'window.finalSprintPreview=true;'
MARK = b'<!-- finalsprint-course-html-v1 -->'


def local_player():
    skill = Path(__file__).resolve().parents[1]
    bundled = skill / 'player/FinalSprint.html'
    digest = bundled.with_suffix('.sha256')
    if bundled.parent.exists() or bundled.parent.is_symlink():
        if bundled.parent.is_symlink() or any(p.is_symlink() or not p.is_file() or
                not p.resolve().is_relative_to(skill) for p in (bundled, digest)):
            raise ValueError("分享版模板缺失，请重新解压完整的 finalsprint.zip")
        page = bundled.read_bytes()
        if sha256(page).hexdigest() != digest.read_text('ascii').strip():
            raise ValueError("分享版模板校验失败，请重新解压完整的 finalsprint.zip")
        check_shell(page)
        return bundled
    root = skill.parent
    for path in (root/'release/FinalSprint.html', root/'web/FinalSprint.html',
                 Path.home()/'.workbuddy/FinalSprint/FinalSprint.html'):
        if path.is_file():
            return path
    raise ValueError("缺少独立播放器 FinalSprint.html。请用 --html-template 指定可信的本机播放器。")


def check_shell(page):
    required = (b'<div id="root">', b'<script type="module">', b'const offlineWorker=',
                SLOT, b'FinalSprintPreview', b'</script></body></html>')
    if not all(tag in page for tag in required) or page.count(SLOT)!=1:
        raise ValueError("播放器不完整或版本不兼容")
    if not page.index(b'<script type="module">') < page.index(SLOT) < page.index(b'</script>'):
        raise ValueError("课程数据没有放在播放器模块中")


def make_html(template, package, title):
    """只替换固定数据槽，标题作 HTML 转义，课程数据只用 Base64。"""
    page = template.read_bytes()
    check_shell(page)
    if PREVIEW in page or MARK in page:
        raise ValueError("须使用通用单文件播放器，不能使用带课预览或普通网页")
    head, tail = page.split(SLOT)
    demo, end, tail = tail.partition(b'";')
    try:
        with ZipFile(io.BytesIO(base64.b64decode(demo,validate=True))) as archive:
            if not end or not {"manifest.json","course.json"} <= set(archive.namelist()):
                raise ValueError("缺少原始示例")
    except (BadZipFile,ValueError) as exc:
        raise ValueError("播放器课程数据槽损坏") from exc
    head, count = re.subn(rb"<title>[^<]*</title>", lambda _:
                         b"<title>"+escape(title).encode()+b"</title>"+MARK, head, count=1)
    if count != 1:
        raise ValueError("播放器缺少标题")
    payload = base64.b64encode(package)
    key = sha256(payload).hexdigest()[:20].encode()
    return b"".join([head,PREVIEW,b'window.finalSprintPreviewKey="',key,b'";\n',SLOT,payload,end,tail])


def verify_html(path, package):
    page = path.read_bytes()
    check_shell(page)
    if page.count(PREVIEW)!=1 or page.count(MARK)!=1:
        raise ValueError("轻量 HTML 的离线播放器或课程数据缺失")
    payload, end, _ = page.partition(SLOT)[2].partition(b'";')
    if not end or base64.b64decode(payload, validate=True) != package:
        raise ValueError("轻量 HTML 与 .frev 内容不一致")


def replace_group(pairs, folder):
    saved, written = [], []
    try:
        for src,dst in pairs:
            if dst.is_symlink() or (dst.exists() and not dst.is_file()):
                raise ValueError("交付目标不能是链接或目录")
            if dst.exists():
                backup = folder/("old"+dst.suffix)
                os.replace(dst,backup)
                saved.append((backup,dst))
            os.replace(src,dst)
            written.append(dst)
    except Exception:
        for dst in reversed(written):
            dst.unlink(missing_ok=True)
        for backup,dst in saved:
            os.replace(backup,dst)
        raise


def publish(archive, output, manifest, template=None, report=None):
    """先验证包和网页，再一起发布。文件占用等失败时恢复原文件。"""
    import validate_and_pack as vp
    template = Path(template) if template else local_player()
    output = Path(output)
    if output.suffix.lower() != ".frev":
        raise ValueError("交付文件须以 .frev 结尾")
    web = output.with_suffix(".html")
    if web.resolve()==template.resolve() or web.name.lower()=="finalsprint.html":
        raise ValueError("保留通用播放器 FinalSprint.html，请用课程 ID 命名输出")
    if web.exists():
        if not output.is_file() or web.is_symlink() or output.is_symlink():
            raise ValueError(f"拒绝覆盖现有网页 {web}")
        verify_html(web,output.read_bytes())
    if output.exists():
        try:
            old = vp.check_archive(output)
        except (ValueError,BadZipFile) as exc:
            raise ValueError("目标文件已存在且不是有效课程包") from exc
        if old["course_id"] != manifest["course_id"]:
            raise ValueError("拒绝覆盖另一门课程，请换用独立输出目录")
    if vp.check_archive(archive,teaching=True)!=manifest:
        raise ValueError("课程包清单与交付记录不一致")
    package = archive.read_bytes()
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)
        html = folder/"course.html"
        html.write_bytes(make_html(template,package,manifest["title"]))
        verify_html(html,package)
        pairs = [(html,web),(archive,output)]
        if report is not None:
            note = folder/"pending.json"
            note.write_bytes(vp.json_bytes(report))
            target = output.with_suffix(".json")
            if target.exists():
                previous = json.loads(target.read_text("utf-8-sig"))
                if (not output.exists() or not isinstance(previous,dict)
                        or previous.get("课程包SHA256")!=sha256(output.read_bytes()).hexdigest()):
                    raise ValueError("拒绝覆盖无对应课程包的现有报告")
            pairs.append((note,target))
        replace_group(pairs,folder)
    print(f"课程包 {output}\n轻量网页 {web}")


def preview(work, expected_papers=2, template=None):
    """只生成隔离的试用材料，正式封包仍须独立审读和完整复审。"""
    from first_build import verify_handoff_inputs
    from review_brief import read
    import validate_and_pack as vp
    work = Path(work)
    verify_handoff_inputs(work)
    course = vp.normalized(read(work/"course.json"))
    player = read(work/"player.json") if (work/"player.json").is_file() else None
    assets = vp.list_assets(work/"assets" if (work/"assets").is_dir() else None)
    vp.check_course(course,assets,True)
    vp.require_papers(course,expected_papers)
    vp.check_recall_pairs(course)
    vp.check_resolved_answers(course)
    intake = work/"chunks/intake.json"
    name = (read(intake).get("course") if intake.is_file() else "") or "期末复习"
    name = " ".join(name.split())[:80] or "期末复习"
    slug = re.sub(r'[<>:"/\\|?*\x00-\x1f]',"_",name)[:50].strip(". ") or "课程"
    folder = work/"delivery"
    if folder.is_symlink():
        raise ValueError("交付目录不能是链接")
    dest = folder/(slug+"-试用-待复核.frev")
    title = name+"（试用·待复核）"
    uid = "preview-"+sha256(name.encode()).hexdigest()[:20]
    created = datetime.fromtimestamp((work/"course.json").stat().st_mtime,timezone.utc).isoformat(timespec="seconds")
    hashes = read(work/"handoff-inputs.json")
    manifest,payload = vp._manifest(course,uid,title,"0.1.0",created,"finalsprint-preview-unreviewed",player)
    vp._write_course(assets,dest,manifest,payload,hashes,None,template)
    return {p.suffix[1:]:p.relative_to(work).as_posix() for p in (dest,dest.with_suffix(".html"))}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work",type=Path)
    parser.add_argument("--html-template",type=Path)
    parser.add_argument("--expected-papers",type=int,default=2)
    args=parser.parse_args()
    try:
        print(json.dumps(preview(args.work,args.expected_papers,args.html_template),ensure_ascii=False))
    except (ValueError,OSError,KeyError) as exc:
        parser.error(str(exc))
