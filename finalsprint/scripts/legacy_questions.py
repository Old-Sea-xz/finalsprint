"""将 FinalReview 的题库和同项目教学讲义转换成只读 frev 内容。"""
import json
import re
from collections import defaultdict
from pathlib import Path


# 来自旧项目 backend/study_content.json 的计算与伪代码专题，以首个知识点作稳定键。
def _topic_id(family, point):
    return f"method-{family}-{point}"


def _methods(con, course_id, node_rows, method_source):
    db = Path(con.execute("PRAGMA database_list").fetchone()[2])
    candidates = [Path(method_source)] if method_source else [
        db.parent.parent / "backend" / "study_content.json",
        db.parent / "backend" / "study_content.json",
    ]
    config = next((p for p in candidates if p.is_file()), None)
    if not config:
        raise ValueError("请提供旧项目 backend/study_content.json 的路径，以读取题目关联的原始教学专题。")
    content = json.loads(config.read_text(encoding="utf-8-sig"))
    chains = []
    for family in ("calculation", "pseudocode"):
        for topic in content[family]:
            nodes = [f"{course_id}-{slug}" for slug in topic["points"]]
            owner = next((node for node in nodes if node in node_rows), None)
            if not owner:
                raise ValueError(f"专题《{topic['title']}》找不到对应的旧知识点")
            rules = topic["rules"]
            steps = [{"step_no": i + 1, "label": label,
                      "formula_or_rule": rules[i] if i < len(rules) else label,
                      "trap_note": ""} for i, label in enumerate(topic["steps"])]
            if len(rules) > len(steps):
                steps[-1]["trap_note"] = "\n".join(rules[len(steps):])
            else:
                steps[-1]["trap_note"] = rules[-1]
            chains.append({
                "id": _topic_id(family, topic["points"][0]), "node_id": owner,
                "title": topic["title"], "track": "compute", "trigger_signals": [topic["intro"]],
                "steps": steps, "images": [], "source_ref": "旧课程「计算与伪代码」 · " + topic["title"],
                "legacy": {"topic": topic, "family": family, "source": "backend/study_content.json"},
            })
    # 这些考法只在旧知识点正文中讲解，按原文规则整理步骤，保留正文出处。
    additions = [
        ("segment", "exam-review-segment-translation", "段表与合法访问",
         "给出段号、偏移、段基址、段长或读写权限。",
         [("定位段表项", "检查段号是否有效，取出段长、基址和权限。"),
          ("检查偏移和权限", "偏移应满足 0 ≤ 偏移 < 段长，访问操作也要符合段权限。"),
          ("换算物理地址", "全部检查通过后，物理地址等于段基址加偏移。")], "偏移恰好等于段长已越界。"),
        ("relocation", "audit-address-concepts", "基址与界限换算",
         "给出连续分区基址、长度和逻辑偏移。",
         [("统一单位", "以同一单位表示分区长度、基址和偏移。"),
          ("检查界限", "合法偏移从 0 到分区长度减 1。"), ("加上基址", "合法物理地址 = 基址 + 逻辑偏移。")],
         "先检查界限；越界时不能继续访存。"),
        ("bitmap", "exam-review-free-space-bitmap", "位示图与连续空闲块",
         "给出位串、块号起点、占用标记和需要的连续块数。",
         [("对齐块号", "由题设确定第一位的块号和空闲标记。"),
          ("扫描空闲段", "逐位寻找长度足够的连续空闲段。"), ("更新位串", "只将本次分配的块改为占用。")],
         "先看题中的 0、1 约定和编号起点。"),
        ("threads", "exam-review-thread-mapping", "线程映射与并行上限",
         "给出用户线程数、内核执行实体数和核心数，要求判断能同时运行几个线程。",
         [("识别映射关系", "先数出这些用户线程可以使用的内核线程。"),
          ("确定可运行实体", "扣除因阻塞而无法执行的内核线程，统计就绪用户线程。"),
          ("求并行上限", "最多同时运行的线程数取就绪用户线程数、可用内核线程数和可用核心数中的最小值。")],
         "多个用户线程映射到同一内核线程时，增加核心数无法突破该执行实体的限制。"),
        ("paths", "exam-review-directory-hierarchy", "路径逐级解析",
         "给出当前目录、目录树与路径，要求定位文件或判断能否到达。",
         [("选定起点", "绝对路径从根目录开始，相对路径从题设的当前工作目录开始。"),
          ("逐段定位", "普通名称查找子项；点保留当前目录，双点返回上一级。"),
          ("核对访问", "沿途目录必须允许搜索，操作目标文件还要核对相应权限。")],
         "文件名相同、路径起点不同，最终可能指向不同的文件。"),
        ("resource-graph", "audit-deadlock-detect", "资源分配图化简与当前死锁检测",
         "已给当前请求边、分配边或一张资源分配图，要求判断现有进程是否死锁。",
         [("标明当前持有与等待", "进程→资源表示尚未满足的当前请求，资源→进程表示已占用。用每类总实例数减去已分配数，得到可用量。"),
          ("逐个化简", "找到当前请求各分量都不超过可用量的进程。假定它取得资源并结束，移去相连的边，将原本占用的资源加回可用量。重复到没有可消去的进程。"),
          ("判断剩余等待", "能把分配图完全化简则当前没有死锁；否则，仍持有资源且等待无法解除的进程构成死锁。")],
         "单实例资源可以用等待环判定。多实例资源要逐项比较当前请求与可用量，不能见环就断定死锁。"),
        ("resource-bound", "deadlock", "进程最大需求与资源数量界限",
         "已知各进程最大需求，问至少配备多少同类资源或最多可容许多少进程。",
         [("检查资源与需求条件", "确认是否只有一类可复用资源，数清参与竞争的进程及各自最大需求。"),
          ("构造最坏持有量", "设第 i 个进程的最大需求为 dᵢ。所有进程都只差一个资源时，可能已占用 Σ(dᵢ−1) 个。"),
          ("求保证界限", "再多一个资源即可让至少一个进程完成并释放。相同最大需求 d 时，使用 R ≥ n(d−1)+1 求所需资源数或进程数上限。")],
         "多个资源类别或只有需求下界时，要先检查条件是否足够；单类资源的保证公式不能直接套用。"),
        ("suspend", "audit-suspend", "进程挂起、事件完成与激活",
         "题干同时出现换出或挂起、等待事件、激活或调度，要求沿时间线追踪进程。",
         [("标出两个条件", "分别记录进程是否仍在等事件、是否处于挂起状态；活动阻塞被挂起后变为挂起阻塞，运行进程被挂起后让出处理器。"),
          ("处理等待与换入", "挂起阻塞进程等到事件，转为挂起就绪。先激活但事件还没完成时，转为活动阻塞；挂起就绪被激活时，转为活动就绪。"),
          ("区分激活和运行", "活动就绪进程在调度器选中后才转为运行。沿题干时刻记录每步结果。")],
         "事件完成不会自动解除挂起。激活也不会让仍在等待事件的进程直接就绪。"),
        ("contiguous-file", "audit-file-contiguous", "连续文件的定位与扩展",
         "给出文件连续占用的起始块、长度、逻辑块号，要求定位或判断能否扩展。",
         [("检查逻辑块号", "长度为 L 块时，从 0 编号的有效逻辑块范围为 0 至 L−1。"),
          ("换算物理块", "设当前起始块为 S，逻辑块 k 对应物理块 S+k，整个文件覆盖 S 至 S+L−1。"),
          ("检查相邻空间", "原地扩展时检查紧接文件末尾的连续空闲块；不足时需移动文件或调整分配。")],
         "长度是块数，所占最后一个块的编号为 S+L−1。"),
        ("multilevel-paging", "audit-multi-paging", "多级页表的地址拆分与开销",
         "已知地址位数、页大小、页表级数或索引位数，要求拆分地址或计算页表开销。",
         [("确定页内偏移", "页大小为 2ᵇ 字节时，地址最低 b 位是页内偏移；从剩余位数中按题意划分各级索引。"),
          ("计算表项与大小", "每级索引含 k 位时可选 2ᵏ 个表项。整张表字节数为表项数乘每项字节数。"),
          ("逐级寻址", "用高位索引找到下级页表，依次定位页框，然后保留原页内偏移。计算实际开销时只计已分配的表。")],
         "页表项的字节数与页面大小需分别代入。稀疏地址空间可省去未用的下级页表。"),
        ("fixed-partition", "audit-fixed-partition", "固定分区选择与内碎片",
         "内存预先划成固定分区，给出作业大小、分区容量及占用情况。",
         [("标记可用分区", "排除已占用的分区，只考虑空闲且容量足够的分区。"),
          ("按题设规则分配", "每个分区容纳一个作业；装入作业后将整个分区标为占用。"),
          ("累计内碎片", "对已装入作业计算分区容量减作业大小；题目要求总量时再求和。")],
         "分区内余量不能另装一个作业，两个固定空闲分区也不能临时拼合。"),
    ]
    for key, slug, title, signal, rules, trap in additions:
        node = f"{course_id}-{slug}"
        if node in node_rows:
            chains.append({"id": f"method-lesson-{key}", "node_id": node, "title": title,
                           "track": "compute", "trigger_signals": [signal],
                           "steps": [{"step_no": i+1, "label": label, "formula_or_rule": rule,
                                      "trap_note": trap if i == len(rules)-1 else ""}
                                     for i, (label, rule) in enumerate(rules)],
                           "source_ref": "旧知识点 · " + node_rows[node]["title"], "images": [],
                           "legacy": {"knowledge_point_id": node, "block_id": "knowledge-lesson"}})
    return chains


# 这些题即使被旧库记作“简答”或“选择”，也需要实际代数或手动执行算法。
_SIGNALS = [
    (r"所给资源分配图判断|写出环.{0,13}能否化简", "lesson-resource-graph"),
    (r"台磁带机供|类资源.{0,12}个.{0,28}供", "lesson-resource-bound"),
    (r"按课件的进程状态图依次判断|阻塞进程被换出.{0,80}激活|磁盘完成.{0,80}换出.{0,65}激活", "lesson-suspend"),
    (r"连续分配.{0,16}起始物理块|文件从物理块\s*\d+", "lesson-contiguous-file"),
    (r"外层索引\s*\d+\s*位|两级页表.{0,35}外层", "lesson-multilevel-paging"),
    (r"\d+\s*KiB.{0,55}固定分区|空闲固定分区为", "lesson-fixed-partition"),
    (r"按基本 CLOCK 处理一次缺页", "pseudocode-clock"),
    (r"每个索引块.{0,12}\d+\s*个块号|二级间接最多覆盖|额外读取几个索引块", "calculation-audit-file-contiguous"),
    (r"段长\s*\d+\s*B.{0,60}偏移.{0,14}能否访问", "lesson-segment"),
    (r"位依次为.{0,30}(?:空闲|一起分配)|选.{0,10}相邻.{0,10}空闲块", "lesson-bitmap"),
    (r"最多.{0,12}占用几个核心|能同时在两个核上运行吗", "lesson-threads"),
    (r"当前工作目录为\s*/.{0,220}(?:解析|各自|访问|权限)|目录树中有\s*/.{0,150}当前工作目录", "lesson-paths"),
    (r"运行数和就绪数分别是多少|非阻塞进程数为 N", "calculation-states"),
    (r"依次写出换出、完成和激活后的状态|进入____态.{0,75}进入____态|依次判断.{0,55}静止阻塞进程", "calculation-states"),
    (r"第一轮按顺序扫描\s*[A-Z][（(]", "calculation-audit-enhanced-clock"),
    (r"LRU 会淘汰谁", "calculation-replacement"),
    (r"四个任务同时拿到左侧工具", "pseudocode-audit-philosophers"),
    (r"用 AND 型信号量申请时.{0,18}先扣减", "pseudocode-and"),
    (r"段表条目|某段式系统的段表|段长.{0,18}(?:偏移|访问).{0,12}(?:合法|物理地址)|段号.{0,30}偏移.{0,30}求", "lesson-segment"),
    (r"物理基址为|基址.{0,20}(?:长度|界限).{0,16}[0-9].{0,35}偏移", "lesson-relocation"),
    (r"位[串图].{0,15}[01]{4,}", "lesson-bitmap"),
    (r"读位置.{0,10}写位置|读指针.{0,14}写指针.{0,23}[0-9]", "pseudocode-exam-review-ring-buffer"),
    (r"(?:记录型信号量|S[.]value).{0,160}(?:初值为\s*\d|[=＝]\s*[-−]?\d|取值范围|\d+\s*个相同名额)|\d+ 台相同的打印机.{0,120}S[.]value", "calculation-audit-record-semaphore"),
    (r"筷子|米线|拿起.{0,5}叉子.{0,30}(?:编号|顺序)", "pseudocode-audit-philosophers"),
    (r"写出.{0,14}(?:P/V|empty、full|三种信号量)|(?:有界缓冲区|工位存放|邮箱|草莓|容量为.{0,5}缓冲区).{0,100}(?:初始|初值|写出|发送进程|放入)|盘中.{0,22}水果", "pseudocode-audit-producer-consumer"),
    (r"同步设计题|睡眠理发师|进程的关键操作|P1 执行 B|三人协作完成|画出.{0,8}前驱", "pseudocode-pv"),
    (r"(?:Available|Allocation)\s*[=＝（(]|Max 分别为|写出 Need 的计算式", "pseudocode-banker"),
    (r"FAT\s*\[|FAT32.{0,42}(?:每扇区|每簇).{0,15}[0-9]|(?:第\s*\d+\s*个块).{0,50}要额外做哪些访问", "pseudocode-audit-fat-chain"),
    (r"缺页时.{0,45}耗时|无缺页时.{0,45}耗时|命中率.{0,10}[0-9]|查快表.{0,10}[0-9]", "calculation-audit-tlb"),
    (r"初始为空.{0,35}页|个物理块.{0,15}页面引用串|[0-9三四五六] 个?页框.{0,36}(?:初始|序列)|行优先连续存放|每行独占|手算.{0,10}(?:FIFO|LRU|CLOCK)", "calculation-replacement"),
    (r"页表(?:映射)?为|物理块.{0,10}[0-9]、|逻辑地址.{0,10}[0-9A-F]{3,}|虚拟地址.{0,12}[0-9]+\s*KiB|页长为 P|页面大小为\s*[0-9]", "calculation-address"),
    (r"服务时间.{0,32}[0-9]|到达.{0,15}运行时间.{0,25}[0-9]|两道作业可进入内存|到达时刻分别为|按到达顺序.{0,20}计算", "calculation-scheduling"),
    (r"(?:空闲区|固定分区|空闲分区).{0,62}(?:\d{2}|分配作业)|依序有.{0,35}空闲分区", "calculation-partition"),
    (r"每条记录固定为?\s*\d|块号占\s*[0-9]|起始物理块\s*\d|每块输入.{0,18}[0-9]|磁头.{0,15}[0-9]+.{0,4}号磁道", None),
    (r"三种状态.{0,30}(?:最多|最少)|个进程.{0,35}台处理机|状态序列正确|按顺序写出.{0,20}状态变化", "calculation-states"),
]
_SLUG_METHOD = {
    "audit-record-stream": "calculation-audit-sequence-index", "audit-sequence-index": "calculation-audit-sequence-index",
    "audit-file-contiguous": "calculation-audit-file-contiguous", "audit-indexed-blocks": "calculation-audit-file-contiguous",
    "audit-buffer-timing": "calculation-audit-buffer-timing", "buffer": "calculation-audit-buffer-timing",
    "disk": "calculation-disk", "audit-scan-disk": "calculation-disk",
}


def classify_study_card(node_id, stem, answer, existing_templates):
    slug = node_id.split("-", 1)[-1]
    ids = {t["id"] for t in existing_templates}
    flat = " ".join(stem.split())
    for pattern, target in _SIGNALS:
        if re.search(pattern, flat, re.IGNORECASE):
            if "每扇区" in flat and "FAT32" in flat:
                target = "calculation-audit-fat-layout"
            candidate = "method-" + (target or _SLUG_METHOD.get(slug, ""))
            if candidate in ids:
                return candidate
    if re.search(r"计算题|公式题|手算题|演算题|编程题|伪代码题|写.{0,10}伪代码|逐步模拟", flat):
        return _node_method(node_id, existing_templates)
    return None


def _node_method(node_id, templates):
    slug = node_id.split("-", 1)[-1]
    return next((t["id"] for t in templates if
                 t["node_id"] == node_id or slug in t.get("legacy", {}).get("topic", {}).get("points", [])), None)


_OPTIONS = re.compile(r"(?<![A-Za-z0-9])([A-H])[.．、]\s*")


def _split_options(stem):
    options = list(_OPTIONS.finditer(stem))
    if len(options) < 2 or [m[1] for m in options] != list("ABCDEFGH"[:len(options)]):
        return stem, []
    values = [stem[m.end():options[i+1].start() if i+1 < len(options) else len(stem)].strip(" \n\t；;")
              for i, m in enumerate(options)]
    if not all(values):
        return stem, []
    return stem[:options[0].start()].rstrip(), [{"key": m[1], "text": value} for m, value in zip(options, values)]


def _choice_keys(raw, options):
    mapped = []
    for value in raw:
        match = re.match(r"^([A-Z])(?:$|[（(。．，,：:])", str(value).strip())
        if not match:
            return []
        key = next((i for i, opt in enumerate(options) if opt["key"] == match[1]), None)
        if key is None:
            return []
        mapped.append(chr(65+key))
    return mapped


def convert_questions(con, course_id, node_rows, docs, assets_dir, method_source=None):
    chains = _methods(con, course_id, node_rows, method_source)
    by_id = {t["id"]: t for t in chains}
    links, images, spans = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in con.execute("SELECT * FROM question_knowledge_points WHERE course_id=? ORDER BY role, knowledge_point_id", (course_id,)):
        links[r["question_id"]].append({"node_id": r["knowledge_point_id"], "role": r["role"]})
    for r in con.execute("SELECT s.* FROM question_source_spans s JOIN questions q ON s.question_id=q.id WHERE q.course_id=? ORDER BY s.segment_order,s.id", (course_id,)):
        spans[r["question_id"]].append(dict(r))
    assets_dir = Path(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)
    for r in con.execute("SELECT a.* FROM question_assets a JOIN questions q ON a.question_id=q.id WHERE q.course_id=? ORDER BY a.display_order,a.id", (course_id,)):
        if not r["content"].startswith(b"\x89PNG\r\n\x1a\n") or not re.fullmatch(r"[\w-]+", r["id"]):
            raise ValueError(f"旧图无法识别：{r['id']}")
        name = r["id"] + ".png"
        (assets_dir / name).write_bytes(r["content"])
        images[r["question_id"]].append({"path": "assets/" + name, "caption": r["description"] or "原题配图"})
    quizzes = []
    for row in con.execute("SELECT * FROM questions WHERE course_id=? ORDER BY rowid", (course_id,)):
        qid, kind = row["id"], row["type"]
        node = links[qid][0]["node_id"]
        stem = row["stem_md"].strip()
        options = json.loads(row["options_json"] or "[]") or []
        raw = json.loads(row["official_answer_json"] or "null") or json.loads(row["ai_answer_json"] or "null") or []
        if not isinstance(raw, list):
            raw = [raw]
        answer = "\n".join(map(str, raw)) or None
        explanation = row["explanation_md"] or ""
        shown_stem, embedded = _split_options(stem) if not options else (stem, [])
        options = options or embedded
        keys = _choice_keys(raw, options) if options else []
        q_type = {"fill_blank": "cloze", "calculation": "calculation", "programming": "calculation"}.get(kind, "short_answer")
        source_options = [chr(65+i) + ". " + o["text"] for i, o in enumerate(options)]
        graded_format = keys and (len(keys) == 1 or kind == "multiple_choice")
        original_choice = kind in {"single_choice", "multiple_choice", "true_false"}
        if options and (graded_format or original_choice):
            q_type = "mcq_multi" if kind == "multiple_choice" else "mcq_single"
            reference_only = row["verification_status"] == "reference_only"
            answer = (keys if q_type == "mcq_multi" else keys[0]) if graded_format and not reference_only else None
            if raw and (answer is None or any(len(str(a)) > 1 for a in raw)):
                reference = "\n".join(map(str, raw))
                if answer is None:
                    reference = "旧题库参考：" + reference
                explanation = "\n".join(dict.fromkeys(filter(None, [reference, explanation])))
            stem = shown_stem
        elif options and not embedded:
            stem += "\n" + "\n".join(source_options)
        template = classify_study_card(node, stem, answer, chains)
        if not template and kind in {"calculation", "programming"}:
            template = _node_method(node, chains)
            if not template:
                raise ValueError(f"计算题 {qid} 缺少适用的原始专题（{node}）")
        if template and q_type == "short_answer":
            q_type = "calculation"
        refs = json.loads(row["source_json"] or "[]") or []
        source = "；".join(dict.fromkeys(docs.get(r["document_id"], r["document_id"]) + (f" P{r['page_number']}" if r.get("page_number") else "") for r in refs if r.get("document_id")))
        if not source:
            source = ("旧课程自测 · " if qid.startswith("study-card:") else "旧课程练习 · ") + node_rows[node]["title"]
        if row["answer_source"] == "ai_verified" and not json.loads(row["official_answer_json"] or "null"):
            source += "（旧库推算参考）"
        legacy = {key: row[key] for key in ("type", "stem_md", "options_json", "official_answer_json", "ai_answer_json",
                  "explanation_md", "source_key", "source_json", "question_number", "year", "import_status",
                  "reconstruction_status", "answer_source", "answer_mapping_status", "verification_status")}
        legacy.update({"question_id": qid, "nodes": links[qid], "source_spans": spans[qid]})
        quiz = {"id": qid, "node_id": node, "track": "compute" if template else "memory", "q_type": q_type,
                "stem": stem, "answer": answer, "explanation": explanation, "source_ref": source,
                "images": images[qid], "legacy": legacy}
        if q_type.startswith("mcq"):
            quiz["options"] = source_options
        if answer is None:
            quiz["answer_status"] = "unavailable"
        if template:
            quiz["linked_template_id"] = template
            if answer is not None:
                by_id[template].setdefault("worked_example_ref", qid)
        quizzes.append(quiz)
    return quizzes, chains
