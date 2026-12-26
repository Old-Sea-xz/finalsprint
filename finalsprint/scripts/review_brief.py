"""只读审查入口。只输出所需证据，不读取会话或复审历史，不生成审查结论。"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

GROUPS = ("outline_nodes","concept_cards","contrast_matrices","derivation_chains","quiz_items","mock_papers")


def read(path):
    def unique(pairs):
        row = {}
        for key, value in pairs:
            if key in row:
                raise ValueError(f"{path.name} 重复键 {key}")
            row[key] = value
        return row
    return json.loads(path.read_text("utf-8-sig"), object_pairs_hook=unique)


def parts(chunks, index):
    for i, row in enumerate(index, 1):
        for name in row["parts"]:
            path = chunks/name
            if not name or Path(name).name != name or path.is_symlink() or path.resolve().parent != chunks.resolve():
                raise ValueError("分片路径无效")
            data = read(path)
            if data["source"] != row["source"]:
                raise ValueError(f"{name} 来源不一致")
            for item in data["parts"]:
                yield f"{i}:{item.get('page',item.get('section'))}", item


def find(chunks, index, terms, pages, limit):
    """一次读取，多个字面量检索。短摘录仅做导航，原页另取。"""
    hits = {t:[] for t in terms}
    counts = Counter()
    requested = set(pages)
    originals = {}
    for loc, unit in parts(chunks,index):
        if loc in requested:
            if loc in originals:
                raise ValueError(f"重复页码 {loc}")
            originals[loc] = unit
        text = unit["text"]
        lower = text.lower()
        for term, rows in hits.items():
            offset = lower.find(term.lower())
            if offset >= 0:
                counts[term] += 1
                if len(rows) < limit:
                    rows.append([loc, text[max(0,offset-36):offset+len(term)+52]])
    missing = requested - originals.keys()
    if missing:
        raise ValueError("未找到原页 "+", ".join(sorted(missing)))
    used = {loc.split(":")[0] for loc in originals}
    used.update(loc.split(":")[0] for matches in hits.values() for loc,_ in matches)
    return {"来源":{str(i):r["source"] for i,r in enumerate(index,1) if str(i) in used},
            "命中页数":{t:counts[t] for t in hits},"首批定位":hits,"原页":originals}


def select(course, ids, blind):
    result = {}
    wanted = set(ids)
    for group in GROUPS:
        for obj in course.get(group,[]):
            key = obj["id"]
            if key not in wanted:
                continue
            if key in result:
                raise ValueError(f"不唯一的编号 {key}")
            if blind:
                if group != "quiz_items":
                    raise ValueError("盲算仅接受独立题号")
                result[key] = {k:obj[k] for k in ("q_type","stem","options","drawing") if k in obj}
                if obj.get("images"):
                    result[key]["题图路径"] = [i["path"] for i in obj["images"]
                        if not re.match(r"^assets/paper-[a-f0-9]{32}\.",i["path"],re.I)
                        and not any(x in i["caption"] for x in ("试卷原图","原卷扫描","整卷照片"))]
            else:
                result[key] = obj
    missing = wanted - result.keys()
    if missing:
        raise ValueError("缺少编号 "+", ".join(sorted(missing)))
    return {k:result[k] for k in ids}


def navigation(course):
    nodes = {n["id"]:{"标题":n["title"]} for n in course["outline_nodes"]}
    for group in GROUPS[1:5]:
        for row in course[group]:
            label = group if group!="quiz_items" else row["track"]+"/"+row["q_type"]
            if row.get("drawing"):
                label += "/作图"
            if row.get("images") or row.get("solution_images"):
                label += "/含图"
            nodes[row["node_id"]].setdefault(label,[]).append(row["id"])
    return nodes



def packet(chunks, index, names):
    """按指定分片紧凑输出，保留图形定位、空页和源页编号。"""
    wanted = set(names)
    if not wanted or len(wanted) > 6:
        raise ValueError("每批选择 1 至 6 个分片")
    result = {}
    for row in index:
        for name in row["parts"]:
            if name not in wanted:
                continue
            if name in result:
                raise ValueError("分片重名")
            pages = []
            for loc, unit in parts(chunks, [dict(source=row["source"], parts=[name])]):
                meta = {k:v for k,v in unit.items() if k not in ("page","section","text") and v != []}
                pages.append([loc.split(":")[1],unit["text"],meta] if meta else [loc.split(":")[1],unit["text"]])
            result[name] = [row["source"],pages]
    if wanted != result.keys():
        raise ValueError("分片未列入索引")
    return result


def bare_reason(reason):
    return re.sub(r'^(?:题面|解析|题干|自测|讲解)[“「"][^”」"]{1,35}[”」"][，、,:： ]*',"",reason.strip())


def repeated_evidence(rows):
    grouped = {}
    for key, row in rows.items():
        reason = bare_reason(row.get("依据") or "")
        reason = re.sub(r"（对应条目[^）]+）$", "", reason.strip())
        reason = re.sub(r"\s+", "", reason)
        if reason:
            grouped.setdefault(reason, []).append(key)
    return [ids for ids in grouped.values() if len(ids) >= 3]


def clipped_evidence(course,rows):
    """以连续照抄开头且至少三处后缀一致定位截句套话。"""
    grouped={}
    def compact(s):
        return re.sub(r"[\s，、,。;；：:]","",s)
    for q in course.get("quiz_items",[]):
        for side,field in (("解析","explanation"),("解析","answer"),("题面","stem")):
            key=side+"/"+q["id"]
            reason=compact(bare_reason(rows.get(key,{}).get("依据","")))
            body=compact(str(q.get(field,"")))
            i=0
            while i<min(len(body),len(reason)) and body[i]==reason[i]:
                i+=1
            if i>=6 and i<len(body) and len(reason)-i>=4:
                tail=reason[i:]
                if len(tail)>=4:
                    grouped.setdefault((side,tail),{})[key]=None
    return [list(keys) for keys in grouped.values() if len(keys)>=3]


def code_task(prompt):
    """识别实际写、改和跟踪任务，允许询问伪代码本身的概念。"""
    if "伪代码" not in prompt:
        return False
    text=re.sub(r"\s+","",prompt)
    action=r"(?:跟踪|追踪|模拟(?:执行)?|执行下列|补全|补写|填补|改正|修改|修正|纠正|调试|纠错|改错|找错|排错|修复)"
    if re.search(action+r"[^。？！；]{0,24}伪代码|伪代码[^。？！；]{0,24}"+action,text):
        return True
    if re.search(r"(?:找出|指出|定位|修复|检查|纠正)[^。？！；]{0,20}伪代码[^。？！；]{0,16}(?:错|漏洞|问题|缺陷|缺失)|伪代码[^。？！；]{0,20}(?:求|写出|给出|列出|计算)[^。？！；]{0,12}(?:结果|输出|值|序列|次数)",text):
        return True
    return bool(re.search(r"(?:写[出下]?|设计|给出|完成|编制|实现)[^。？！；]{0,24}伪代码(?!(?:的)?(?:定义|概念|含义|作用|用途|优缺点|优点|缺点|特点|书写规范|意义|区别))",text))


def needs_template(prompt,solution):
    """明显要求求值或写程序才阻断。单独的日期、编号或范围仅作参考。"""
    arithmetic = re.search(r"\d\s*(?:[+＋×*÷]|\\(?:times|div))\s*\d",prompt)
    if arithmetic and (re.search(r"计算|求|运算|多少|等于|几|结果|值|[=＝?？]",prompt)
                       or re.fullmatch(r"[\s\d.＋+*×÷=＝()（）]+",prompt)):
        return True
    if (re.search(r"计算\s*[\d(（]|求值|等于(?:几|多少)|(?:共|一共|总计|合计|需要|还剩|剩余|应付|需要支付)(?:为|有|是|需)?(?:多少|几)",prompt)
            and re.search(r"\d",prompt) and (re.search(r"\d",solution) or arithmetic)):
        return True
    return bool(code_task(prompt) or re.search(r"手算|列式求",prompt)
                or re.search(r"(?:^|[。！？；，、：\n]|请)\s*(?:试|用[^，。]{1,10})?(?:推导出?|证明|逐步跟踪|手工(?:跟踪|模拟|执行))(?!(?:题|法|过程|方法|思路|有何|是指|是什么))[^？?。，\n]",prompt)
                or re.search(r"\d+\s*[＋×*/÷+\-−]\s*\d+(?:\.\d+)?\s*(?:[=＝]|≈|得)",solution)
                or (re.search(r"\d",prompt) and
                    re.search(r"(?:计算(?:出|下列|该|其|平均|总|结果)|求(?:出|其|该|平均|总)|按.{1,15}算法.{0,8}求|(?:应付|合计|共需|总共|总价|总计|平均|费用|结果|数值).{0,8}(?:多少|为|是|几))",prompt)
                    and re.search(r"\d",solution)))


def focus_hint(q):
    """题前可见的教师引文。只定位可能泄题的条目，由编写者对照原话复查。"""
    def compact(s):
        return re.sub(r"\s+","",s).casefold()
    quote=compact((q.get("teacher_focus") or {}).get("quote",""))
    if not quote:
        return False
    stem=compact(q["stem"])
    if q.get("options"):
        answers=q["answer"] if isinstance(q["answer"],list) else [q["answer"]]
        fragments=[re.sub(r"^[A-Z][、.．]\s*","",text) for i,text in enumerate(q["options"]) if chr(65+i) in answers]
    elif q.get("q_type")=="cloze":
        fragments=re.split(r"[；;，、\n]",str(q["answer"]))
    else:
        return False
    return any(len(word)>=3 and word not in stem and word in quote for word in map(compact,fragments))


def risks(course):
    groups = {}
    flags = {}
    dependent = re.compile(r"同上|上题|同前|如右|上述数据|上面的分区表|承上数据|参照上例")
    correction = re.compile(r"按此答案为准|以本解析为准|(?:所给|原|标准|参考)答案(?:有误|错误|应改为)")
    for q in course["quiz_items"]:
        stem = q["stem"]
        if focus_hint(q):
            flags.setdefault("题前重点引文疑似提示答案",[]).append(q["id"])
        key = re.sub(r"\s+", "", stem)
        groups.setdefault(key, []).append(q["id"])
        if dependent.search(stem):
            flags.setdefault("上下文依赖",[]).append(q["id"])
        if correction.search(str(q.get("explanation",""))):
            flags.setdefault("解析疑似改判",[]).append(q["id"])
        if q["track"]=="memory" and needs_template(stem,"\n".join([str(q["answer"]),q.get("explanation",""),*q.get("options",[])])):
            flags.setdefault("须绑定计算模板",[]).append(q["id"])
        if q["track"] == "memory" and re.search(r"\d\s*[×÷+\-−]\s*\d",str(q.get("explanation",""))+str(q["answer"])):
            flags.setdefault("核对计算轨",[]).append(q["id"])
        elif q["track"]=="memory" and (re.search(r"伪代码|手算|列式求|计算(?:出|下列|该|其|平均|总|结果)|求(?:出|其|该|平均|总)|按.{1,15}算法.{0,8}求",stem)
                or re.search(r"\d+\s*[/＋*/×÷+\-−]\s*\d+\s*[=＝]",str(q["answer"]))):
            flags.setdefault("核对计算轨",[]).append(q["id"])
        if (code_task(stem) and re.search(r"(写[出下]?|补全|设计|给出|完成).{0,18}伪代码",stem)
                and not q.get("options") and not re.search(r"(?i)(?:[;\n{}←:=]|while|for |if |P\(|V\(|wait\(|signal\()",str(q["answer"]))):
            flags.setdefault("伪代码可能只有文字步骤",[]).append(q["id"])
    duplicates = [g for g in groups.values() if len(g)>1]
    if duplicates:
        flags["重复题干"] = duplicates
    paper_ids = {a["quiz_id"] for paper in course.get("mock_papers",[]) for a in paper["questions"]}
    practice = [q for q in course["quiz_items"] if q["id"] not in paper_ids and q.get("q_type")=="mcq_multi"]
    if len(practice) >= 5:
        fixed = set.intersection(*(set(q["answer"]) for q in practice))
        if fixed:
            flags["练习多选固定项"] = {"选项":sorted(fixed),"题号":[q["id"] for q in practice]}
    by_id = {q["id"]:q for q in course["quiz_items"]}
    nodes = {q["node_id"] for q in course["quiz_items"] if q["id"] not in paper_ids and "node_id" in q}
    teaching = {card["node_id"] for key in GROUPS[1:4] for card in course.get(key,[])}
    if teaching - nodes:
        flags["专题无普通练习"] = sorted(teaching - nodes)
    for key in GROUPS[1:4]:
        for card in course.get(key,[]):
            lesson = card.get("lesson",{})
            if not any(i in by_id and i not in paper_ids for i in lesson.get("quiz_ids",[])):
                flags.setdefault("无独立练习关联",[]).append(card["id"])
            example=lesson.get("example","")
            question=re.search(r"([^。；！\n]*[?？])",example)
            if card.get("track")=="memory" and needs_template(question[0] if question else "",example):
                flags.setdefault("须绑定计算模板",[]).append(card["id"])
            for number, goal in enumerate(lesson.get("goals",[]),1):
                ref = card.get("check_ids",{}).get(goal.get("action")) or goal.get("id") or f'{card["id"]}.lesson.goals[{number-1}]'
                if dependent.search(goal.get("check","")):
                    flags.setdefault("自测依赖上下文",[]).append(ref)
                if card.get("track")=="memory" and needs_template(goal.get("check",""),str(goal.get("answer",""))):
                    flags.setdefault("须绑定计算模板",[]).append(ref)
                if correction.search(str(goal.get("answer",""))):
                    flags.setdefault("自测疑似改判",[]).append(ref)
    for paper in course.get("mock_papers",[]):
        qs = [by_id[a["quiz_id"]] for a in paper["questions"]]
        covered = {q["node_id"] for q in qs}
        if nodes and not covered & nodes:
            flags.setdefault("卷目独立需核对考点映射",[]).append(paper["id"])
        if covered & (nodes|teaching) and (nodes|teaching)-covered:
            flags.setdefault("按题目专题编号未覆盖",{})[paper["id"]] = sorted((nodes|teaching)-covered)
        choices = [set(q["answer"]) for q in qs if q["q_type"]=="mcq_multi"]
        if len(choices)>=3 and set.intersection(*choices):
            flags.setdefault("多选答案有固定选项",[]).append(paper["id"])
    return flags

def inspect(work, chunks, course, index, answers, sources):
    from full_review import digest
    import validate_and_pack as vp
    import check_links, check_answers, figure_review
    assets = work/"assets"
    paths = vp.list_assets(assets if assets.exists() else None)
    hashes = {name:digest(path) for name,path in paths.items()}
    course = vp.normalized(course)
    report = {"条数":{k:len(course.get(k,[])) for k in GROUPS},
              "轨道":dict(Counter(q["track"] for q in course["quiz_items"])),
              "资料":len(index),"分片":sum(len(x["parts"]) for x in index),
              "图片":len(paths),"验算项":len(list(check_answers.tasks(course,hashes))),
              "配图项":len(figure_review.inventory(course,hashes))}
    if (work/"delta.json").is_file():
        delta = read(work/"delta.json")
        report["变化项数"] = {k:len(v) for k,v in delta.items() if isinstance(v,list) and v}

    def verify_inputs():
        from inspect_inputs import input_files
        actual = {p.name if sources.is_file() else p.relative_to(sources).as_posix():digest(p)
                  for p in input_files(sources) if chunks.resolve() not in p.resolve().parents}
        recorded = read(chunks/"sources.json")
        if not actual or actual != recorded or sorted(actual)!=sorted(row["source"] for row in index):
            raise ValueError("原件清单、索引或哈希变化，重新分片")
    def verify_structure():
        vp.check_course(course,paths,True)
        vp.check_recall_pairs(course)
        vp.check_resolved_answers(course)
        for name,path in paths.items():
            with path.open("rb") as f:
                vp.image_signature(name,f.read(12))
        if not any("sequence" in x for k in GROUPS[1:4] for x in course[k]):
            raise ValueError("缺少排序")
        if (work/"player.json").exists():
            vp.check_player({"player":read(work/"player.json")},course)

    checks = {"结构与答案完整性":verify_structure,
              "教学承接":lambda:check_links.audit(course,work/"review.tsv"),
              "验算记录":lambda:check_answers.audit_answers(course,hashes,answers),
              "配图判定":lambda:figure_review.verify(course,hashes,chunks/"figures.json")}
    if sources:
        checks["原件指纹"] = verify_inputs
    else:
        report["未检查"] = "原件指纹，需 --sources"
    report["检查范围"] = list(checks)
    errors = {}
    for name,check in checks.items():
        try:
            check()
        except (ValueError,OSError,KeyError,TypeError,IndexError) as e:
            errors[name] = str(e)[:400]
    report["阻塞"] = errors
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("workspace",type=Path)
    cli.add_argument("--chunks",type=Path)
    cli.add_argument("--answers",type=Path)
    cli.add_argument("--sources",type=Path)
    cli.add_argument("--packet",nargs="+")
    cli.add_argument("--risks",action="store_true")
    cli.add_argument("--map",action="store_true",help="按专题、轨道和题型列出编号")
    cli.add_argument("--ids",nargs="+")
    cli.add_argument("--blind",action="store_true")
    cli.add_argument("--find",nargs="+")
    cli.add_argument("--pages",nargs="+")
    cli.add_argument("--limit",type=int,default=3,choices=range(1,21))
    args=cli.parse_args()
    if args.blind and (not args.ids or args.packet or args.risks or args.find or args.pages or args.map):
        cli.error("盲算仅限 --ids，不与资料检索混用")
    work = args.workspace
    chunks = args.chunks or work/"chunks"
    result = {}
    if args.packet:
        result["分片"] = packet(chunks,read(chunks/"index.json"),args.packet)
    if args.risks:
        course=read(work/"course.json")
        result["复查提示"] = risks(course)
        if (chunks/"figures.json").is_file():
            figs=read(chunks/"figures.json")
            repeated = repeated_evidence(figs)
            if repeated:
                result["复查提示"]["配图依据重复"] = repeated
            clipped=clipped_evidence(course,figs)
            if clipped:
                result["复查提示"]["图判截取题解套话"] = clipped
    if args.map:
        result["专题"] = navigation(read(work/"course.json"))
    if args.ids:
        result["条目"] = select(read(work/"course.json"),args.ids,args.blind)
    if args.find or args.pages:
        result["检索"] = find(chunks,read(chunks/"index.json"),args.find or [],args.pages or [],args.limit)
    if not result:
        answers = args.answers or work/"answers.json"
        result = inspect(work,chunks,read(work/"course.json"),read(chunks/"index.json"),
                         answers if args.answers or answers.exists() else None,args.sources)
    print(json.dumps(result,ensure_ascii=False,separators=(",",":")))
    return int(bool(result.get("阻塞")))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError,OSError,KeyError,TypeError,IndexError) as error:
        sys.exit(f"审查输入错误：{str(error)[:400]}")
