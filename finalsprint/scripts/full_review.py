"""Track independent, consecutive course audits. Only humans or models supply evidence."""
from pathlib import Path
import hashlib
import json
import re
import unicodedata

MAX_ROUNDS = 3
CHECKS = ("范围与遗漏", "知识准确性与承接", "必背闪卡和自测", "题目答案与计算格式",
          "来源和高频依据", "图表公式", "逐课模块和交互", "导入与版本兼容")


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def snapshot(course, player, identity, assets, review, answers, chunks, fast=False):
    if not chunks:
        raise ValueError("须提供 --chunks 指向本课分片目录")
    root = Path(chunks).resolve()
    from exam_plan import check_plan
    check_plan(course,root)
    from course_lint import recheck
    source_contracts=recheck(root.parent,course)
    index = json.loads((root/'index.json').read_text('utf-8-sig'))
    if not isinstance(index, list) or not all(isinstance(row,dict) and isinstance(row.get("parts"),list) and isinstance(row.get("source"),str) for row in index) or not any(row["parts"] for row in index):
        raise ValueError("缺少资料分片")
    sources = json.loads((root/"sources.json").read_text("utf-8-sig"))
    if (not isinstance(sources,dict) or set(sources) != {row["source"] for row in index}
            or any(not isinstance(h,str) or len(h)!=64 or set(h)-set("0123456789abcdef") for h in sources.values())):
        raise ValueError("原件指纹清单不全，请重新分片")
    from figure_review import verify
    targets = ["全课/"+x for x in CHECKS]
    targets.extend(verify(course, assets, root/"figures.json"))
    for row in index:
        targets.append("资料/"+row['source'])
        for name in row["parts"]:
            if Path(name).name != name or not (root/name).is_file():
                raise ValueError("分片缺失或路径无效")
            targets.append("分片/"+name)
    for group in ("outline_nodes","concept_cards","contrast_matrices","derivation_chains","quiz_items"):
        for item in course[group]:
            targets.append(group+"/"+item["id"])
            if group == "quiz_items" and (item.get("drawing") or item.get("images") or item.get("solution_images")):
                targets.append("题图、作图与答案隔离/"+item["id"])
            targets.extend("自测/"+key for key in item.get("check_ids",{}).values())
    for i,paper in enumerate(course.get("mock_papers",[]),1):
        for label in ("试卷","参考答案及评分标准"):
            pdf = root/"papers"/f"{i:02d}-{label}.pdf"
            if not pdf.is_file() or pdf.is_symlink() or not pdf.resolve().is_relative_to(root):
                raise ValueError(f"未找到模拟卷审查文件 {pdf.name}")
            import pdf_reader
            with pdf_reader.PdfDocument(pdf) as doc:
                if not len(doc) or not pdf_reader.valid_index(doc):
                    raise ValueError("试卷或答案 PDF 损坏")
                targets.extend(f"{pdf.name}/第{page+1}页" for page in range(len(doc)))
        targets.extend(paper["id"]+"/"+x for x in ("范围与套数、逐卷章节权重及跨卷去重", "命题依据与变式", "试卷排版", "答案与采分点", "电子交卷和错题本"))
    targets.extend("模块/"+s["id"] for s in (player or {}).get("sections",[]))
    targets.extend(sorted(assets))
    files = {p.relative_to(root).as_posix():digest(p) for p in root.rglob("*") if p.is_file() and not p.is_symlink()}
    data = [course,player,identity,assets,digest(review),digest(answers) if answers else None,files]
    if source_contracts:
        data.append(source_contracts)
    if fast:
        data.append("fast-review-v1")
        targets = ["快速复审/"+x for x in CHECKS]
        if course.get("mock_papers"):
            targets.extend(["快速复审/试卷与答案隔离及排版","快速复审/跨卷变式与采分"])
        if assets:
            targets.append("快速复审/原图可读性与隐私")
        targets.append("快速复审/本次变更及待核项")
    targets.extend(p["id"]+"/教师原始说明、题型题量与分值、排除范围及难度" for p in course.get("mock_papers",[]))
    fingerprint = hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return fingerprint, set(targets)


def canonical(value):
    return "".join(unicodedata.normalize("NFKC",value).casefold().split())


def meaningful(s):
    return isinstance(s,str) and len(canonical(s)) >= 6 and canonical(s) not in {"未发现任何问题","没有发现任何错误"}


def audit(path, state, append=False):
    if not path:
        raise ValueError("缺少全课程复审 --course-review")
    file = Path(path)
    fingerprint, targets = state
    if file.is_symlink():
        raise ValueError("复审记录不能使用链接")
    from review_brief import read
    history = read(file) if file.exists() else {"author":"","rounds":[]}
    if not isinstance(history,dict) or not isinstance(history.get("rounds"),list):
        raise ValueError("全课复审记录格式错误")
    rounds = history["rounds"]
    if "repairs" in history and (append or len(rounds)!=MAX_ROUNDS):
        raise ValueError("定点修正须在三轮后进行且不得新增轮次")
    if len(rounds) > MAX_ROUNDS or (append and len(rounds) == MAX_ROUNDS):
        raise ValueError(f"已达 {MAX_ROUNDS} 轮复审上限，停止追加，保留记录")
    if not rounds and append:
        rounds.append(blank(fingerprint,targets))
    else:
        author = history.get("author")
        if not isinstance(author,str) or not author.strip():
            raise ValueError("缺少编写会话 ID")
        seen = {canonical(author)}
        evidence = set()
        clean = 0
        for number, row in enumerate(rounds,1):
            if not isinstance(row,dict):
                raise ValueError("复审轮次格式错误")
            reviewer = row.get("reviewer")
            if not isinstance(reviewer,str) or not reviewer.strip() or canonical(reviewer) in seen:
                raise ValueError(f"第 {number} 轮须独立新会话")
            seen.add(canonical(reviewer))
            fp=row.get("fingerprint")
            if not isinstance(fp,str) or not fp.strip() or (len(fingerprint)==64 and not re.fullmatch("[a-f0-9]{64}",fp)):
                raise ValueError(f"第 {number} 轮缺少有效快照指纹")
            checks, issues = row.get("checks"),row.get("issues")
            if (not isinstance(checks,dict) or not checks or not all(meaningful(s) for s in checks.values())
                    or len({canonical(s) for s in checks.values()}) != len(checks)
                    or not isinstance(issues,list) or not all(meaningful(s) for s in issues)):
                raise ValueError(f"第 {number} 轮逐项填写具体证据和问题，不能批量复制")
            fresh={canonical(s) for s in checks.values()}
            if evidence.intersection(fresh):
                raise ValueError(f"第 {number} 轮须独立核查，存在跨项或跨轮复用证据")
            evidence.update(fresh)
            if fp != fingerprint:
                clean = 0
                continue
            if set(checks) != targets:
                raise ValueError(f"第 {number} 轮审查覆盖不完整")
            if issues:
                if number == MAX_ROUNDS:
                    clean = 0
                    break
                raise ValueError(f"第 {number} 轮发现问题，须先修订课程或依据再重审")
            clean += 1
        if "repairs" in history:
            # 三轮用尽后允许纠正最后一轮的问题。永不计为新轮次或放行。
            changes=history["repairs"]
            if (len(rounds)!=MAX_ROUNDS or not rounds[-1]["issues"] or clean or not isinstance(changes,dict)
                    or set(changes)!={"before","after","reviewer","resolutions"}
                    or changes["before"]!=rounds[-1]["fingerprint"] or changes["after"]!=fingerprint
                    or any(fingerprint==r["fingerprint"] for r in rounds)):
                raise ValueError("定点修正须对应第三轮问题和新的待复核快照")
            who=changes["reviewer"]
            fixes=changes["resolutions"]
            if (not isinstance(who,str) or not who.strip() or canonical(who) in seen
                    or not isinstance(fixes,list) or len(fixes)!=len(rounds[-1]["issues"])
                    or not all(meaningful(v) for v in fixes)
                    or len({canonical(v) for v in fixes}-evidence)!=len(fixes)):
                raise ValueError("第三轮定点修正须独立逐项核实，不能复用先前的证据")
            return {"状态":"待复核","连续通过轮数":0,"本轮问题":rounds[-1]["issues"],
                    "定点修正":changes,"说明":"三轮已用完。仅完成问题修正核对，未重新进行全课审查。"}
        if len(rounds) == MAX_ROUNDS and clean < 2:
            if rounds[-1].get("fingerprint") != fingerprint:
                raise ValueError("课程与第 3 轮快照不符，不能使用过期复审记录")
            return {"状态":"待复核", "连续通过轮数":clean,
                    "本轮问题":rounds[-1]["issues"], "说明":"已达 3 轮，未连续两轮通过"}
        if append and clean >= 2:
            raise ValueError("已连续两轮通过，请去掉 --next-review 正式打包")
        if not append:
            if clean < 2:
                raise ValueError("当前版本须连续两轮独立复审均无问题")
            return
        rounds.append(blank(fingerprint,targets))
    file.write_text(json.dumps(history,ensure_ascii=False,indent=2),encoding="utf8")


def blank(fingerprint,targets):
    return dict(fingerprint=fingerprint,reviewer="",checks={k:"" for k in sorted(targets)},issues=[])
