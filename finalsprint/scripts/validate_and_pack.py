"""构建或检查 FinalSprint V1 课程包。协议结构共用 references 中的 JSON Schema。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo

from jsonschema import Draft7Validator
from order_lessons import plan


SCHEMA_FILE = Path(__file__).resolve().parents[1] / "references" / "frev_schema_v1.json"
SCHEMA = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
COURSE_RULES = Draft7Validator(SCHEMA)
MANIFEST_RULES = Draft7Validator({"$ref": "#/definitions/manifest", "definitions": SCHEMA["definitions"]},
                                 format_checker=Draft7Validator.FORMAT_CHECKER)
BLOCKS = tuple(SCHEMA["required"])
ASSET_PATH = re.compile(SCHEMA["definitions"]["assetPath"]["pattern"])
MAX_EXPANDED = 1024 * 1024 * 1024


class CourseError(ValueError):
    def __init__(self, location, message, document="course.json"):
        self.location = tuple(location)
        self.document = document
        pointer = "".join("/" + str(x).replace("~", "~0").replace("/", "~1") for x in location)
        super().__init__(f"{document}#{pointer}　{message}")


class DuplicateKey(ValueError):
    pass


def pairs_to_dict(pairs):
    result = {}
    for key, val in pairs:
        if key in result:
            raise DuplicateKey(key)
        result[key] = val
    return result


def locate_duplicate(source, document):
    decoder = json.JSONDecoder()
    spaces = re.compile(r"\s*")

    def visit(start, path):
        start = spaces.match(source, start).end()
        symbol = source[start]
        if symbol not in "{[":
            return decoder.raw_decode(source, start)[1]
        pos = spaces.match(source, start + 1).end()
        keys = set()
        index = 0
        while source[pos] not in "}]":
            if symbol == "{":
                key, end = decoder.raw_decode(source, pos)
                if key in keys:
                    line = source.count("\n", 0, pos) + 1
                    err = CourseError((*path, key), f"第 {line} 行重复声明此字段", document)
                    err.line = line
                    raise err
                keys.add(key)
                pos = spaces.match(source, end).end() + 1
            else:
                key = index
            end = visit(pos, (*path, key))
            pos = spaces.match(source, end).end()
            if source[pos] == ",":
                pos = spaces.match(source, pos + 1).end()
            index += 1
        return pos + 1

    visit(0, ())


def parse_json(source, document="course.json"):
    try:
        return json.loads(source, object_pairs_hook=pairs_to_dict)
    except DuplicateKey:
        text = source.decode("utf-8-sig") if isinstance(source, bytes) else source
        locate_duplicate(text, document)
        raise


def schema_check(rules, value, document):
    err = next(rules.iter_errors(value), None)
    if err:
        if err.validator == "required":
            key = next(key for key in err.validator_value if key not in err.instance)
            raise CourseError((*err.absolute_path, key), "缺少必填字段", document)
        raise CourseError(err.absolute_path, err.message, document)


def source_line(source, location):
    """只在出错时定位对应值，不为整门课的每个字段常驻行号表。"""
    decoder = json.JSONDecoder()
    whitespace = re.compile(r"\s*")
    pos = whitespace.match(source, 0).end()
    for target in location:
        parent_start = pos
        obj = source[pos] == "{"
        pos = whitespace.match(source, pos + 1).end()
        index = 0
        while pos < len(source) and source[pos] not in "}]":
            if obj:
                key, end = decoder.raw_decode(source, pos)
                colon = whitespace.match(source, end).end()
                pos = whitespace.match(source, colon + 1).end()
            else:
                key = index
            if key == target:
                break
            _, end = decoder.raw_decode(source, pos)
            sep = whitespace.match(source, end).end()
            if source[sep] != ",":
                return source.count("\n", 0, parent_start) + 1
            pos = whitespace.match(source, sep + 1).end()
            index += 1
    return source.count("\n", 0, pos) + 1


def normalized(value, field=None):
    if isinstance(value, str):
        return value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if isinstance(value, list):
        items = [normalized(item) for item in value]
        if field in {"key_points", "trigger_signals"} and all(isinstance(s, str) for s in items):
            return list(dict.fromkeys(items))
        return items
    if isinstance(value, dict):
        return {key: item if key == "legacy" else normalized(item, key) for key, item in value.items()}
    return value


def text_values(value, path):
    if isinstance(value, dict):
        for key, item in value.items():
            if key not in {"legacy", "path", "source_ref", "source", "id", "node_id", "linked_template_id"}:
                yield from text_values(item, (*path, key))
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            yield from text_values(item, (*path, idx))
    elif isinstance(value, str):
        yield path, value


CODE_SPANS = re.compile(r"(" + chr(96) + r"+)[\s\S]*?\1")


def math_delimiters(value):
    value = CODE_SPANS.sub("", value)
    current = None
    for token in re.finditer(r"\\[\s\S]|\$\$|\$", value):
        delimiter = token.group()
        if delimiter.startswith("\\"):
            continue
        if current and current != delimiter:
            return False
        current = None if current else delimiter
    return current is None


EDITORIAL = re.compile(r"(?:按(?:照)?|根据|依照|参照)(?:本|原|该)?(?:题库|课件|教材|考纲)|(?:题库|课件|教材|考纲)(?:中)?(?:指出|提到|认为|要求|给出)|题库中的|按(?:照)?原题|本题(?:主要)?考查|表述恰好相反")

def check_recall_pairs(course):
    """只约束新编教学包，历史包继续可读。"""
    for group in BLOCKS[1:4]:
        for i, card in enumerate(course[group]):
            question = card.get("prompt", "").strip()
            if not question.endswith(("？", "?")) or len(question) < 4:
                raise CourseError((group, i, "prompt"), "闪卡正面须直接提问必背知识点")
            if not card.get("recall") or any(x.strip().endswith(("？","?")) for x in card["recall"]):
                raise CourseError((group, i, "recall"), "闪卡背面须提供对应的必背回答")
            boundary = card.get("lesson", {}).get("boundary", "")
            if not boundary.strip() or any(ch in boundary for ch in "？?\n"):
                raise CourseError((group, i, "lesson", "boundary"), "易错提醒须为一段陈述")


FILE_LABEL = re.compile(r"[a-f0-9]{24,}\.(?:jpe?g|png|gif|webp|bmp|tiff?|pdf|pptx?|docx?)(?![a-z0-9])",re.I)

def check_display_sources(obj, path=()):
    if isinstance(obj, dict):
        for name, value in obj.items():
            if name == "legacy":
                continue
            if name in {"source_ref","source","caption"} and isinstance(value,str) and FILE_LABEL.search(value):
                raise CourseError((*path,name),"来源与图注必须可读，原始文件名保留在 legacy")
            check_display_sources(value,(*path,name))
    elif isinstance(obj,list):
        for index,value in enumerate(obj):
            check_display_sources(value,(*path,index))

def check_teaching(course,partial=False,*,external_paper_ids=()):
    templates = {t["id"]: t for t in course["derivation_chains"]}
    for i,node in enumerate(course["outline_nodes"]):
        if node["priority"] == "high" and not node.get("teacher_quotes"):
            raise CourseError(("outline_nodes",i,"priority"), "教师重点需附原话及出处")
    for i,q in enumerate(course["quiz_items"]):
        if q.get("task_kind") == "pseudocode":
            template = templates.get(q.get("linked_template_id"), {})
            if partial and not template and q.get("linked_template_id"):
                continue
            if q["track"] != "compute" or not template.get("pseudocode","").strip():
                raise CourseError(("quiz_items",i,"task_kind"), "伪代码任务须绑定含伪代码的计算模板")
    for group in BLOCKS:
        for i, row in enumerate(course[group]):
            for path, value in text_values(row, (group, i)):
                if path[2] in {"teacher_quotes", "teacher_focus", "exam_refs", "stem", "answer", "options"}:
                    continue
                if EDITORIAL.search(re.sub(r"\s+", "", value)):
                    raise CourseError(path, "讲解应直接给出判断依据，出处放入 source_ref")
    lessons = [(group, i, item) for group in BLOCKS[1:4] for i, item in enumerate(course[group])]
    if not lessons:
        raise CourseError(("concept_cards",), "没有可检验的知识点")
    # 分章预检可能含跨章卷题。只认编译时已解析到外章单元的卷题，整编仍须逐题匹配。
    paper_ids = {r["quiz_id"] for p in course.get("mock_papers",[]) for r in p["questions"]}
    used = (paper_ids.intersection(external_paper_ids) if partial else set())
    quizzes = {q["id"]: q for q in course["quiz_items"]}
    ids = {x["id"] for group in BLOCKS for x in course[group]}
    titles = set()
    compact = lambda s: "".join(s.split()).casefold()
    checks = {compact(q["stem"]) for q in quizzes.values()}
    for i, node in enumerate(course["outline_nodes"]):
        if not node.get("focus"):
            raise CourseError(("outline_nodes", i, "focus"), "缺少专题主线")
    for group, i, item in lessons:
        path = (group, i)
        lesson = item.get("lesson")
        if not lesson:
            raise CourseError((*path, "lesson"), "缺少能力单元及目标自测")
        if not item.get("source_ref", "").strip():
            raise CourseError((*path, "source_ref"), "缺少可回查出处")
        key = item["node_id"], compact(item.get("term") or item["title"])
        if key in titles:
            raise CourseError(path, "同一专题内知识点重名")
        titles.add(key)
        # 旧版纯讲授包允许没有题库。存在题库时，卷题不能抵扣单元的普通练习。
        if quizzes and "sequence" in item and not set(lesson["quiz_ids"])-paper_ids:
            raise CourseError((*path, "lesson", "quiz_ids"), "单元缺少独立的普通练习，模拟卷不能抵扣")
        for j, qid in enumerate(lesson["quiz_ids"]):
            if qid not in quizzes:
                raise CourseError((*path, "lesson", "quiz_ids", j), "关联题不存在")
            used.add(qid)
        if "sequence" in item:
            recall = item.get("recall", [])
            if not recall or any(line.strip().endswith(("？","?")) for line in recall):
                raise CourseError((*path, "recall"), "须填写独立可背的定义或原理")
        check_ids = item.get("check_ids", {})
        if ("sequence" in item or check_ids) and set(check_ids) != {g["action"] for g in lesson["goals"]}:
            raise CourseError((*path,"check_ids"), "每个目标须对应一道自测 ID")
        for j, goal in enumerate(lesson["goals"]):
            if check_ids:
                qid = check_ids[goal["action"]]
                if qid in ids:
                    raise CourseError((*path,"check_ids"), "自测 ID 与其他条目冲突")
                ids.add(qid)
            prompt = compact(goal["check"])
            if prompt in checks:
                raise CourseError((*path, "lesson", "goals", j, "check"), "目标自测重复或直接照搬题库")
            checks.add(prompt)
    for i, q in enumerate(course["quiz_items"]):
        if q["id"] not in used or not q.get("source_ref", "").strip():
            raise CourseError(("quiz_items", i), "练习缺出处或未关联知识点")


def require_papers(course, expected=2):
    papers = course.get("mock_papers", [])
    if type(expected) is not int or expected < 0:
        raise ValueError("模拟卷套数必须是非负整数")
    if len(papers) != expected:
        raise CourseError(("mock_papers",), f"完整课程要求 {expected} 套原创模拟卷，实际 {len(papers)} 套。请按 papers.md 补齐全课命题，默认 A、B 各一套。")
    if len({p["title"].strip().casefold() for p in papers}) != expected:
        raise CourseError(("mock_papers",), "请用独立卷名区分各套模拟卷")
    if not papers and any(q.get("source_ref","").startswith("模拟卷") for q in course.get("quiz_items", [])):
        raise CourseError(("mock_papers",), "存在未编入试卷的模拟题")


def check_course(course, assets, teaching=False):
    schema_check(COURSE_RULES, course, "course.json")
    papers, used = set(), set()
    bank = {q['id']:q for q in course['quiz_items']}
    for i, paper in enumerate(course.get('mock_papers', [])):
        if paper['id'] in papers or sum(row['points'] for row in paper['questions']) != paper['total']:
            raise CourseError(('mock_papers',i), '卷号重复或分值合计错误')
        papers.add(paper['id'])
        for j, row in enumerate(paper['questions']):
            key = row['quiz_id']
            q = bank.get(key)
            if (not q or (not q['q_type'].startswith('mcq_') and q.get('options')) or key in used or not q.get('answer') or not q.get('explanation','').strip()
                or q.get('exam_refs') or q.get('answer_status')=='unavailable'
                or not q.get('source_ref','').startswith('模拟卷') or q.get('legacy',{}).get('verification_status')=='reference_only'):
                raise CourseError(('mock_papers',i,'questions',j), '题目缺失、跨卷重复、缺答案解析或来源未标模拟卷')
            used.add(key)
    if papers and any(q.get('source_ref','').startswith('模拟卷') and q['id'] not in used for q in bank.values()):
        raise CourseError(('mock_papers',), '存在未编入试卷的模拟题')
    if any(t.get('worked_example_ref') in used for t in course['derivation_chains']):
        raise CourseError(('derivation_chains',), '模拟题不能作为考纲例题')
    if teaching:
        check_display_sources(course)
    if teaching or any("lesson" in row for key in BLOCKS[1:4] for row in course[key]):
        check_teaching(course)
    if any("sequence" in row for key in BLOCKS[1:4] for row in course[key]):
        plan(course)
    node_ids = {row["id"] for row in course["outline_nodes"]}
    template_ids = {row["id"] for row in course["derivation_chains"]}
    quiz_ids = {row["id"] for row in course["quiz_items"]}
    parents = {row["id"]: row["parent_id"] for row in course["outline_nodes"]}
    visited_nodes = set()
    seen = set()
    documents = course.get("legacy", {}).get("documents", {})
    for doc_id, source in documents.items():
        for field in ("pages", "embedded_images", "original_previews"):
            records = source.get(field, {})
            for index, image in (records.items() if isinstance(records, dict) else enumerate(records)):
                ref = image.get("path") if isinstance(image, dict) else None
                if ref not in assets:
                    raise CourseError(("legacy", "documents", doc_id, field, index, "path"), f"找不到来源页或原图：{ref}")
    for group in BLOCKS:
        prior_content = {}
        for idx, item in enumerate(course[group]):
            path = (group, idx)
            item_id = item["id"]
            if item_id in seen:
                raise CourseError((*path, "id"), f"条目 ID 重复：{item_id}")
            seen.add(item_id)
            if not item.get("legacy") and group != "outline_nodes":
                content = {key: val for key, val in item.items() if key != "id"}
                key = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                if key in prior_content:
                    raise CourseError(path, f"内容及来源与 {prior_content[key]} 完全相同，请保留一个条目")
                prior_content[key] = item_id
            if group == "outline_nodes":
                ancestors = set()
                parent = item_id
                while parent is not None and parent not in visited_nodes:
                    if parent not in parents or parent in ancestors:
                        raise CourseError((*path, "parent_id"), f"父节点不存在或出现循环：{parent}")
                    ancestors.add(parent)
                    parent = parents[parent]
                visited_nodes.update(ancestors)
            for field, targets in (("node_id", node_ids), ("linked_template_id", template_ids), ("worked_example_ref", quiz_ids)):
                ref = item.get(field)
                if ref is not None and ref not in targets:
                    raise CourseError((*path, field), f"找不到引用：{ref}")
            if group == "quiz_items":
                if item.get("drawing") and (item["q_type"].startswith("mcq_") or not item.get("solution_images")):
                    raise CourseError((*path, "drawing"), "新编作图题须为非选择题且提供独立参考图")
                visible = {img["path"] for img in item.get("images", [])}
                for n, pic in enumerate(item.get("solution_images", [])):
                    if pic["path"] not in assets or pic["path"] in visible:
                        raise CourseError((*path, "solution_images", n, "path"), "答案图缺失或与题图重复")
            for n, pic in enumerate(item.get("images", [])):
                if pic["path"] not in assets:
                    raise CourseError((*path, "images", n, "path"), f"缺少原图：{pic['path']}")
            if group == "derivation_chains":
                if not item["trigger_signals"]:
                    raise CourseError((*path, "trigger_signals"), "至少需要一条题型识别信号")
                for n, step in enumerate(item["steps"], 1):
                    if step["step_no"] != n:
                        raise CourseError((*path, "steps", n - 1, "step_no"), f"此处应为第 {n} 步")
            if group == "quiz_items":
                if item["q_type"] == "calculation" and item["track"] != "compute":
                    raise CourseError((*path, "track"), "计算题应归入计算轨")
                if item["q_type"].startswith("mcq_") and item["answer"] is not None:
                    answer = item["answer"]
                    choices = [chr(65 + n) for n in range(len(item["options"]))]
                    letters = answer if isinstance(answer, list) else [answer]
                    if (any(x not in choices for x in letters) or len(set(letters)) != len(letters)
                            or (item["q_type"] == "mcq_single" and not isinstance(answer, str))
                            or (item["q_type"] == "mcq_multi" and not isinstance(answer, list))):
                        raise CourseError((*path, "answer"), f"答案与选项或题型不符，有效选项为 {','.join(choices)}")
            for field, string in text_values(item, path):
                if "$" in string and not math_delimiters(string):
                    raise CourseError(field, "公式的 $ 或 $$ 未成对闭合，正文美元符号请写为 \\$")


def metrics(course):
    quizzes = course["quiz_items"]
    counts = dict(nodes=len(course["outline_nodes"]), templates=len(course["derivation_chains"]), quizzes=len(quizzes))
    ratio = {track: round(sum(q["track"] == track for q in quizzes) / len(quizzes), 6) if quizzes else 0
             for track in ("compute", "memory")}
    return counts, ratio


def json_bytes(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")


def image_path(name):
    return bool(ASSET_PATH.fullmatch(name)) and all(x not in {".", ".."} for x in name.split("/"))


def list_assets(directory):
    result = {}
    if directory is None:
        return result
    root = Path(directory).resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"图片目录不存在：{root}")
    for file in root.rglob("*"):
        if file.is_file():
            name = "assets/" + file.relative_to(root).as_posix()
            if not image_path(name) or not file.resolve(strict=True).is_relative_to(root):
                raise ValueError(f"图片路径或格式无效：{name}")
            result[name] = file
    return result


def image_signature(name, data):
    ext = name.rsplit(".", 1)[1]
    head = data[:12]
    valid = {
        "png": head.startswith(b"\x89PNG\r\n\x1a\n"),
        "webp": head[:4] == b"RIFF" and head[8:] == b"WEBP",
        "gif": head[:6] in {b"GIF87a", b"GIF89a"},
        "jpg": head.startswith(b"\xff\xd8\xff"),
        "jpeg": head.startswith(b"\xff\xd8\xff"),
    }
    if not valid[ext]:
        raise ValueError(f"图片内容与扩展名不符：{name}")


def write_member(archive, name, data):
    entry = ZipInfo(name)
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=6)


def check_player(manifest, course):
    seen = set()
    nodes = {x["id"] for x in course["outline_nodes"]}
    for i, section in enumerate(manifest.get("player", {}).get("sections", [])):
        path = ("player","sections",i)
        if section["id"] in seen or ("node_id" in section and section["node_id"] not in nodes):
            raise CourseError(path, "内容模块 ID 重复或专题不存在", "manifest.json")
        seen.add(section["id"])
        for j, block in enumerate(section["blocks"]):
            if block["kind"] == "table" and any(len(row) != len(block["headers"]) for row in block["rows"]):
                raise CourseError((*path,"blocks",j), "表头与内容列数不同", "manifest.json")


def check_resolved_answers(course):
    for i, item in enumerate(course["quiz_items"]):
        answer = item.get("answer")
        if (not answer or isinstance(answer, str) and (not answer.strip() or answer.strip() in {"待核","待定","暂无答案","缺参考答案","略"})
                or any(str(item.get(f,"")).strip(" 。.！!，,\n\t") in {"待核","待定","待确认","略","待补"} for f in ("answer","explanation"))
                or item.get("answer_status") == "unavailable"
                or item["q_type"].startswith("mcq_") and item.get("legacy",{}).get("verification_status") == "reference_only"
                or any(marker in str(item.get(field, "")) for field in ("stem","source_ref","explanation","answer")
                       for marker in ("缺参考答案","缺确定答案","按条件自评","暂无确定答案","暂无答案","待核：","待核:"))):
            raise CourseError(("quiz_items",i,"answer"), "请补题、独立求解并复核答案，不能提交未解决的题目")


def pack_course(course, assets_dir, output, *, course_id, title, version="1.0.0", created_at=None,
                generator="finalsprint-skill-v1", teaching=True, review=None, player=None, answer_review=None,
                course_review=None, chunks=None, next_review=False, fast_review=False, expected_papers=2, html_template=None):
    if not teaching and not (generator == "finalsprint-legacy-v1" or
                             (generator == "finalsprint-demo-v1" and course_id == "finalsprint-demo")):
        raise ValueError("新编课程不可关闭全量复审")
    assets = list_assets(assets_dir)
    course = normalized(course)
    check_course(course, assets, teaching)
    if teaching:
        require_papers(course, expected_papers)
    if teaching and (not isinstance(version,str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",version)):
        raise CourseError(("version",),"新编课程版本号须采用 1.0.0 等三段数字","manifest.json")
    if teaching and not any("sequence" in row for key in BLOCKS[1:4] for row in course[key]):
        raise CourseError(("concept_cards",), "新编课程须先执行 order_lessons.py 并审查排序")
    if teaching:
        check_recall_pairs(course)
        check_resolved_answers(course)
        from check_links import audit
        if not review:
            raise CourseError((), "新编课程须提供独立审读清单 --review")
        audit(course, Path(review))
        from check_answers import audit_answers
        import full_review
        hashes = {name:full_review.digest(path) for name,path in assets.items()}
        audit_answers(course,hashes,answer_review)
    manifest,payload = _manifest(course,course_id,title,version,created_at,generator,player)
    pending = None
    if teaching:
        if chunks and course_review and Path(course_review).resolve().is_relative_to(Path(chunks).resolve()):
            raise ValueError("复审记录须保存在分片目录之外")
        state = full_review.snapshot(course,player,[course_id,title,version],hashes,review,answer_review,chunks,fast=fast_review)
        pending = full_review.audit(course_review,state,next_review)
        if next_review:
            return None
    return _write_course(assets,output,manifest,payload,hashes if teaching else None,pending,html_template)


def _manifest(course,course_id,title,version,created_at,generator,player):
    payload = json_bytes(course)
    counts, ratio = metrics(course)
    manifest = dict(schema_version=1, course_id=course_id, title=title, version=version,
                    created_at=created_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    track_ratio=ratio, counts=counts, generator=generator,
                    files={"course.json": hashlib.sha256(payload).hexdigest()})
    if player is not None:
        if not isinstance(player, dict) or not set(player) <= {"compute","favorites","flashcards","sections"}:
            raise CourseError(("player",), "未知的课程模块选项", "manifest.json")
        manifest["player"] = player
    schema_check(MANIFEST_RULES, manifest, "manifest.json")
    check_player(manifest, course)
    return manifest,payload


def _write_course(assets,output,manifest,payload,hashes,pending,html_template):
    if len(payload) + sum(p.stat().st_size for p in assets.values()) > MAX_EXPANDED:
        raise ValueError("课程包展开超过 1 GiB，请按学期拆分")
    output = Path(output)
    if pending:
        output = output.with_name(output.stem + "-待复核.frev")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".part", delete=False) as tmp:
        temp_path = Path(tmp.name)
    try:
        with ZipFile(temp_path, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
            write_member(archive, "course.json", payload)
            for name, path in sorted(assets.items()):
                data = path.read_bytes()
                image_signature(name, data)
                if hashes is not None and hashlib.sha256(data).hexdigest() != hashes[name]:
                    raise ValueError("审核后素材已变化")
                write_member(archive, name, data)
                manifest["files"][name] = hashlib.sha256(data).hexdigest()
            write_member(archive, "manifest.json", json_bytes(manifest))
        if hashes is not None:
            from delivery import publish
            if pending:
                from full_review import digest
                pending["课程包SHA256"] = digest(temp_path)
            publish(temp_path,output,manifest,html_template,pending)
        else:
            os.replace(temp_path,output)
        if pending:
            print(f"未连续两轮通过，已生成 {output} 和 {output.with_suffix('.json')}", file=sys.stderr)
    finally:
        temp_path.unlink(missing_ok=True)
    return manifest


def check_archive(filename, teaching=False):
    with ZipFile(filename) as archive:
        names = set(archive.namelist())
        if len(names) != len(archive.infolist()) or not {"course.json", "manifest.json"} <= names:
            raise ValueError("课程包缺少必需文件或含同名文件")
        if any(not image_path(x) for x in names - {"course.json", "manifest.json"}):
            raise ValueError("课程包含未知路径")
        if sum(member.file_size for member in archive.infolist()) > MAX_EXPANDED:
            raise ValueError("课程包展开超过 1 GiB")
        manifest = parse_json(archive.read("manifest.json"), "manifest.json")
        schema_check(MANIFEST_RULES, manifest, "manifest.json")
        if set(manifest["files"]) != names - {"manifest.json"}:
            raise CourseError(("files",), "文件清单与实际内容不符", "manifest.json")
        for name, expected in manifest["files"].items():
            data = archive.read(name)
            if hashlib.sha256(data).hexdigest() != expected:
                raise CourseError(("files", name), "文件内容与清单不符", "manifest.json")
            if name == "course.json":
                course = parse_json(data)
            else:
                image_signature(name, data)
        check_course(course, names, teaching)
        check_player(manifest,course)
        counts, ratio = metrics(course)
        for field, actual in (("counts", counts), ("track_ratio", ratio)):
            if any(manifest[field].get(key) != n for key, n in actual.items()):
                raise CourseError((field,), "统计结果与课程内容不符", "manifest.json")
        return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("course", nargs="?", type=Path, help="course.json 路径")
    parser.add_argument("--check", type=Path, help="检查已生成的 .frev")
    parser.add_argument("--assets", type=Path, help="图片目录，默认取 course.json 旁的 assets")
    parser.add_argument("--html-template",type=Path,help="本机通用播放器 FinalSprint.html，供输出同名离线课程网页")
    parser.add_argument("--course-id")
    parser.add_argument("--title")
    parser.add_argument("--version", default="1.0.0")
    parser.add_argument("--created-at", help="可选的 ISO 8601 创建时间")
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--player", type=Path, help="课程功能默认配置 JSON")
    parser.add_argument("--chunks",type=Path,help="资料分片目录")
    parser.add_argument("--course-review",type=Path,help="全课程复审记录")
    parser.add_argument("--fast-review",action="store_true",help="专项校验不变，两轮按风险分组记录，须明确授权")
    parser.add_argument("--next-review",action="store_true",help="追加空白复审轮次，不打包")
    parser.add_argument("--answer-review",type=Path,help="计算题逐题依据和第二 LLM 验算清单")
    parser.add_argument("--review", type=Path, help="已独立审读通过的排序与教学清单")
    parser.add_argument("--expected-papers",type=int,default=2,help="完整课程默认两套，仅按用户明确指定的套数调整，明确免卷填 0")
    parser.add_argument("--teaching", action="store_true", help="新编课程必须验证教学结构和目标自测")
    args = parser.parse_args()
    source = None
    try:
        if args.check:
            manifest = check_archive(args.check, args.teaching)
        else:
            if not (args.course and args.course_id and args.title and args.output):
                parser.error("打包需要 course.json、--course-id、--title、-o")
            if not args.teaching:
                parser.error("新课打包必须使用 --teaching 并执行全课复审")
            source = args.course.read_text(encoding="utf-8-sig")
            auto_assets = args.course.parent / "assets"
            assets = args.assets or (auto_assets if auto_assets.is_dir() else None)
            course = parse_json(source)
            player = parse_json(args.player.read_text(encoding="utf-8-sig"), "player.json") if args.player else None
            if args.player and not isinstance(player, dict):
                parser.error("player.json 必须为对象")
            manifest = pack_course(course, assets, args.output,
                                   course_id=args.course_id, title=args.title, version=args.version, created_at=args.created_at, teaching=args.teaching, review=args.review, answer_review=args.answer_review,
                                   player=player, course_review=args.course_review, chunks=args.chunks, next_review=args.next_review, fast_review=args.fast_review, expected_papers=args.expected_papers, html_template=args.html_template)
            if args.next_review:
                print("已追加一轮待独立复审记录，未打包")
                return 0
        print(json.dumps({"course_id": manifest["course_id"], **manifest["counts"]}, ensure_ascii=False))
        return 0
    except (ValueError, OSError, BadZipFile, RuntimeError) as err:
        if isinstance(err, CourseError):
            if args.check and not hasattr(err, "line"):
                with ZipFile(args.check) as archive:
                    source = archive.read(err.document).decode("utf-8-sig")
            if not hasattr(err, "line") and source is not None and (args.check or err.document == "course.json"):
                print(f"第 {source_line(source, err.location)} 行", file=sys.stderr)
        print(err, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
