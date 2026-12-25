"""将本地 FinalReview 课程资料迁入独立的 FinalSprint 课程包。"""
import argparse
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import tempfile
from zipfile import ZipFile

from PIL import Image
import pdf_reader


def read_only(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only = ON")
    db.execute("BEGIN")
    return db


def as_image(path, caption):
    return {"path": "assets/" + path, "caption": caption}


def load_blocks(db, course_id):
    return {row[0]: json.loads(row[1]) for row in db.execute("""
        SELECT knowledge_point_id, content_json FROM knowledge_contents
        JOIN knowledge_points ON id = knowledge_point_id
        WHERE course_id = ? ORDER BY knowledge_contents.rowid
    """, (course_id,))}


def recover_goals(current, older, snapshot):
    restored = {}
    for node, blocks in current.items():
        lesson = next((b for b in blocks if b["block_id"] == "knowledge-lesson"), None)
        if not lesson:
            continue
        old = {b["block_id"]: b for b in older.get(node, [])}
        existing = {g["id"] for g in lesson["learning_goals"]}
        for goal in old.get("knowledge-lesson", {}).get("learning_goals", []):
            if goal["id"] in existing:
                continue
            key = goal["check_block_id"]
            card = old[key].copy()
            if any(b["block_id"] == key for b in blocks):
                # 两代课件可对同一个块名指派不同目标，保留两份原文。
                key = key + "-historical-" + goal["id"]
                card["block_id"] = key
            blocks.append(card)
            lesson["learning_goals"].append({**goal, "check_block_id": key})
            restored[(node, goal["id"])] = {"snapshot": snapshot, "original_goal": goal}
        lesson["learning_goals"].sort(key=lambda goal: int(goal["id"]))
    return restored


def write_source_images(db, doc_rows, upload_dir, assets):
    from io import BytesIO

    pages = {}
    sources = {}
    for doc in doc_rows:
        did, filename = doc["id"], doc["filename"]
        original = upload_dir / did
        sources[did] = {"filename": filename, "pages": {}, "embedded_images": []}
        if doc["file_format"] in {".jpg", ".jpeg", ".png"}:
            ext = doc["file_format"]
            out = f"paper-{did}{ext}"
            (assets / out).write_bytes(original.read_bytes())
            pages[(did, 1)] = as_image(out, filename)
            sources[did]["pages"]["1"] = pages[(did, 1)]
        if doc["file_format"] != ".pptx":
            continue
        with ZipFile(original) as ppt:
            for name in sorted(ppt.namelist()):
                if not name.startswith("ppt/media/") or Path(name).suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
                    continue
                out = f"slide-{did}-{Path(name).name}"
                (assets / out).write_bytes(ppt.read(name))
                sources[did]["embedded_images"].append(as_image(out, name))
        row = db.execute("SELECT content FROM document_previews WHERE document_id = ? AND media_type = 'application/pdf'", (did,)).fetchone()
        if row is None:
            raise ValueError(f"课件 {filename} 缺少离线 PDF 预览")
        with pdf_reader.PdfDocument(bytes(row[0])) as pdf:
            if len(pdf) != doc["page_count"]:
                raise ValueError(f"课件 {filename} 登记的页数与预览不一致")
            for pos, page in enumerate(pdf, 1):
                out = f"page-{did}-{pos:03d}.webp"
                pix = pdf_reader.raster(page, 2)
                pix.save(assets / out, quality=92, method=2)
                pages[(did, pos)] = as_image(out, f"{filename} · 第 {pos} 页")
                sources[did]["pages"][str(pos)] = pages[(did, pos)]
    for did, page, data in db.execute("SELECT document_id, page_number, content FROM page_previews ORDER BY document_id,page_number"):
        if did not in sources:
            continue
        with Image.open(BytesIO(data)) as pic:
            suffix = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}[pic.format]
        out = f"preview-{did}-{page}{suffix}"
        (assets / out).write_bytes(data)
        sources[did].setdefault("original_previews", []).append(as_image(out, f"{sources[did]['filename']} · 第 {page} 页预览"))
    return pages, sources


def visual_cards(block, node, doc_ref, assets, old_root):
    matrices, pictures = [], []
    for i, visual in enumerate(block.get("visuals", []), 1):
        title = visual["caption"]
        if visual.get("svg"):
            from svg_raster import rasterize_svg

            out = f"diagram-{node}-{i}.png"
            rasterize_svg(visual["svg"], assets / out, old_root)
            caption = "\n".join(filter(None, (title, visual.get("note"))))
            pictures.append(as_image(out, caption))
        elif visual.get("headers") and visual.get("rows"):
            headings = visual["headers"]
            items = [{"name": str(row[0]), "diff_point": "；".join(f"{col}：{value}" for col, value in zip(headings[1:], row[1:]))}
                     for row in visual["rows"] if len(row) >= 2]
            if items:
                matrices.append({"id": f"table-{node}-{i}", "node_id": node, "track": "memory", "title": title,
                                 "dimensions": [{"heading": "、".join(headings), "items": items}],
                                 "summary": block.get("quick_review") or title, "source_ref": doc_ref,
                                 "legacy": {"visual_index": i, "visual": visual}})
    return matrices, pictures


def make_study_quiz(node, goal, card_block, source, previous, templates):
    from legacy_questions import classify_study_card

    card = card_block["study_card"]
    stem, answer = card["checkpoint"], card["answer"]
    method = classify_study_card(node, stem, answer, templates)
    qtype = "calculation" if method else "short_answer"
    options = []
    if "填空" in stem[:25] or "____" in stem:
        qtype = "cloze"
    choices = list(re.finditer(r"(?:^|\n)\s*([A-H])[.．、]\s*(.+)", stem))
    if choices and len(choices) >= 2:
        code = re.match(r"(?:选项?|答案[为是：:]?\s*)?([A-H])(?:[。．.、，：:\s]|$)", answer)
        if code and code[1] in [c[1] for c in choices]:
            qtype, answer = "mcq_single", code[1]
            options = [f"{c[1]}. {c[2].strip()}" for c in choices]
            stem = stem[:choices[0].start()].strip()
    legacy = {"goal": goal, "self_check": card_block, "source": previous or "current"}
    return {"id": f"goal-{node}-{goal['id']}", "node_id": node, "q_type": qtype, "stem": stem,
            "answer": answer, "options": options, "explanation": card["answer"], "images": [],
            "source_ref": source, "track": "compute" if method else "memory", "legacy": legacy,
            **({"linked_template_id": method} if method else {})}


def course_emphasis(db, course_id, scope):
    # 保留旧项目 backend/teacher_emphasis.py 的来源、日期、证据强度及原话顺序。
    rows = db.execute("""
        SELECT e.knowledge_point_id,e.exam_priority,e.evidence_quote,src.name,s.page_number,e.id
        FROM knowledge_emphasis e JOIN teacher_segments s ON s.id=e.teacher_segment_id
        JOIN teacher_sources src ON src.id=s.teacher_source_id
        WHERE e.course_id=? AND src.course_id=? AND src.exam_scope_id=?
        ORDER BY CASE src.source_type WHEN 'exam_scope' THEN 3 WHEN 'transcript' THEN 2 ELSE 1 END DESC,
                 COALESCE(src.source_date,'') <> '' DESC,
                 COALESCE(NULLIF(src.source_date,''), substr(src.created_at,1,10)) DESC,
                 CASE e.exam_priority WHEN 'explicit_exam' THEN 3 WHEN 'excluded' THEN 3
                     WHEN 'high' THEN 2 WHEN 'low' THEN 2 WHEN 'normal' THEN 1 ELSE 0 END DESC,
                 e.claim_uncertainty='explicit_teacher_statement' DESC,e.mapping_confidence='high' DESC,
                 src.created_at DESC,s.segment_index,e.rowid
        """, (course_id, course_id, scope))
    evidence = defaultdict(list)
    for row in rows:
        evidence[row["knowledge_point_id"]].append(row)
    overrides = {row["knowledge_point_id"]: dict(row) for row in db.execute("""
        SELECT knowledge_point_id,exam_scope_id,exam_priority,study_depth,note FROM teacher_emphasis_overrides
        WHERE course_id=? AND exam_scope_id=?
        """, (course_id, scope))}
    return evidence, overrides


def migrate(database, snapshot, output, old_root=None, course_id=None, exam_scope="current"):
    from legacy_notes import attach_notes
    from legacy_questions import convert_questions
    from validate_and_pack import pack_course

    old_root = old_root or database.parent.parent
    with closing(read_only(database)) as db, tempfile.TemporaryDirectory(prefix="finalsprint-os-") as work:
        assets = Path(work) / "assets"
        assets.mkdir()
        courses = db.execute("SELECT id,title FROM courses ORDER BY id").fetchall()
        if course_id is None and len(courses) != 1:
            raise ValueError("请用 --course-id 指定要迁移的课程")
        course_id = course_id or courses[0]["id"]
        title = next(row["title"] for row in courses if row["id"] == course_id)
        node_rows = {row["id"]: row for row in db.execute("SELECT * FROM knowledge_points WHERE course_id=? ORDER BY sort_order,rowid", (course_id,))}
        doc_rows = db.execute("SELECT id,filename,file_format,page_count FROM documents WHERE course_id=? ORDER BY rowid", (course_id,)).fetchall()
        docs = {row["id"]: row["filename"] for row in doc_rows}
        blocks = load_blocks(db, course_id)
        restored = {}
        if snapshot:
            with closing(read_only(snapshot)) as previous:
                restored = recover_goals(blocks, load_blocks(previous, course_id), snapshot.name)
        source_pages, sources = write_source_images(db, doc_rows, database.parent / "uploads", assets)
        quiz, templates = convert_questions(db, course_id, node_rows, docs, assets, old_root / "backend" / "study_content.json")
        stored_checks = {(item["node_id"], item["legacy"]["stem_md"].strip()): item for item in reversed(quiz)}
        for item in quiz:
            for source in db.execute("SELECT document_id,page_number FROM question_source_spans WHERE question_id=? ORDER BY segment_order", (item["id"],)):
                page = source_pages.get(tuple(source))
                if page and page not in item["images"]:
                    item["images"].append(page)
        course = {"outline_nodes": [], "concept_cards": [], "contrast_matrices": [], "derivation_chains": templates,
                  "quiz_items": quiz, "legacy": {"documents": sources, "source_database": database.name, "exam_scope_id": exam_scope}}
        evidence, overrides = course_emphasis(db, course_id, exam_scope)
        priorities = {"explicit_exam": "high", "high": "high", "low": "low", "excluded": "low"}
        recovered = []
        for node, row in node_rows.items():
            quotes = []
            for ev in evidence[node]:
                q = {"quote": ev["evidence_quote"], "source": ev["name"], "page": ev["page_number"]}
                if q["quote"].strip() and q not in quotes:
                    quotes.append(q)
            override = overrides.get(node, {})
            original_priority = override.get("exam_priority") or (evidence[node][0]["exam_priority"] if evidence[node] else "unknown")
            priority = priorities.get(original_priority, "mid")
            course["outline_nodes"].append({"id": node, "title": row["title"], "parent_id": row["parent_id"],
                "order": row["sort_order"], "priority": priority, "teacher_quotes": quotes,
                "legacy": {"description": row["description"], "content": blocks[node],
                           "exam_priority": original_priority, **({"teacher_override": override} if override else {})}})
            checks = {b["block_id"]: b for b in blocks[node] if b.get("study_card")}
            for b in blocks[node]:
                if b.get("study_card"):
                    continue
                refs = b.get("source_refs") or []
                source_names = list(dict.fromkeys(docs[r["document_id"]] for r in refs if r.get("document_id") in docs))
                doc_ref = "、".join(source_names) or "课程学习资料"
                images = [source_pages[(r["document_id"], r["page_number"])] for r in refs if r.get("page_number") and (r["document_id"],r["page_number"]) in source_pages]
                contrasts, graphics = visual_cards(b, node, doc_ref, assets, old_root)
                course["contrast_matrices"].extend(contrasts)
                study = b["block_id"] == "knowledge-lesson"
                text = b.get("definition") or b.get("body_markdown") or row["title"]
                core = [b["quick_review"]] if b.get("quick_review") else []
                if study and b.get("body_markdown") != text:
                    core.append(b["body_markdown"])
                    core.extend(f"{t['term']}：{t['meaning']}" for t in b.get("terms", []) if t.get("meaning"))
                course["concept_cards"].append({"id": f"card-{node}-{b['block_id']}", "node_id": node,
                    "track": "memory", "term": row["title"] if study else b["title"], "definition": text,
                    "key_points": core, "images": graphics + images, "source_ref": doc_ref})
                for goal in b.get("learning_goals", []):
                    prior = restored.get((node,goal["id"]))
                    check = checks[goal["check_block_id"]]
                    item = make_study_quiz(node, goal, check, doc_ref, prior, templates)
                    stored = stored_checks.get((node, check["study_card"]["checkpoint"].strip()))
                    if stored is not None:
                        stored["legacy"].update(item["legacy"])
                        if stored["answer"] is None:
                            for field in ("stem", "answer", "q_type", "options", "explanation", "track"):
                                stored[field] = item[field]
                            if item.get("linked_template_id"):
                                stored["linked_template_id"] = item["linked_template_id"]
                            stored.pop("answer_status", None)
                        elif not prior and not stored["q_type"].startswith("mcq_") and stored["answer"] != item["answer"]:
                            stored.update(answer=item["answer"], explanation=item["explanation"])
                        item = stored
                    else:
                        course["quiz_items"].append(item)
                    if prior:
                        recovered.append(item["id"])
        synth = {row[0]: {"content":json.loads(row[1]), "manual":json.loads(row[2]), "stale":bool(row[3])}
                 for row in db.execute("SELECT chapter_id,content_json,manual_json,stale FROM chapter_synthesis WHERE course_id=? ORDER BY chapter_id", (course_id,))}
        course["legacy"]["chapter_synthesis"] = synth
        for node, chapter in synth.items():
            doc = chapter["content"]
            text = doc.get("synthesis") or doc.get("core")
            if text:
                course["concept_cards"].append({"id": f"chapter-{node}", "node_id": node, "track":"memory",
                    "term": f"{node_rows[node]['title']} · 章节串讲", "definition":text, "key_points": [doc["core"]],
                    "images": [], "source_ref":"原课程章节讲解"})
        attach_notes(course, old_root)
        course["legacy"]["restored_goal_ids"] = recovered
        output.parent.mkdir(parents=True, exist_ok=True)
        created_at = datetime.fromtimestamp(database.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
        pack_course(course, assets, output, course_id=course_id, title=title, teaching=False, generator="finalsprint-legacy-v1", created_at=created_at)
        print(f"{output}：{len(node_rows)} 个节点，{len(quiz)} 道练习，其中 {len(recovered)} 项自测来自历史版本。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--snapshot", type=Path, help="同课程历史资料库，可补回当前库缺少的目标与自测")
    parser.add_argument("--old-root", type=Path, help="旧项目源码目录")
    parser.add_argument("--course-id")
    parser.add_argument("--exam-scope", default="current", help="旧库教师考纲范围，默认为 current")
    args = parser.parse_args()
    migrate(args.database, args.snapshot, args.output, args.old_root, args.course_id, args.exam_scope)
