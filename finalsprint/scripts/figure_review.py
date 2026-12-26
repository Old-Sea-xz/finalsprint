"""Inventory every learning unit before two independent whole-course reviews."""
import argparse
import hashlib
import json
from pathlib import Path
import re

SOURCES = ("教师原图", "原图校正裁剪", "据数据重绘", "据原理构建", "外部核验")
QUESTIONS = ("缺图影响理解或作答", "配图减少推理步骤", "需要脑补结构或过程", "图文核对", "答案隔离")
PAPER = re.compile(r"试卷原图|原卷扫描|整卷照片")
REFERENCE = re.compile(r"如图所示|[上下左右]图中|(?:如|见|根据|观察|阅读|按|读|结合|参照|参见)[上下左右]?图(?:中|所示|可知|判断|[，。：、\s]|$)|如下图|见下图|根据下图|根据图中|按图中|读下图")


def inventory(course, hashes):
    result = {}

    def add(key, content, images=()):
        if key in result:
            raise ValueError(f"{key} 配图审查编号重复")
        for im in images:
            if im["path"] not in hashes:
                raise ValueError(f"{key} 缺少图片 {im['path']}")
        assets = {im["path"]: hashes[im["path"]] for im in images}
        if len(assets) != len(images):
            raise ValueError(f"{key} 重复挂载同一张图")
        payload = json.dumps([content, assets], sort_keys=True, ensure_ascii=False).encode()
        result[key] = {"指纹": hashlib.sha256(payload).hexdigest(), "等级": "", "依据": "",
                       **{q: None for q in QUESTIONS},
                       "图片": {p: {"用途": "", "来源": "", "定位": ""} for p in assets}}

    for group in ("concept_cards", "contrast_matrices", "derivation_chains"):
        for card in course[group]:
            add("讲解/"+card["id"], card, card.get("images", []))
            for goal in card.get("lesson", {}).get("goals", []):
                qid = card.get("check_ids", {}).get(goal["action"])
                if not qid:
                    raise ValueError(f'{card["id"]} 缺少自测编号，请先完成排序')
                add("自测/"+qid, [card["id"], goal])
    for q in course["quiz_items"]:
        front, back = q.get("images", []), q.get("solution_images", [])
        add("题面/"+q["id"], q, front)
        add("解析/"+q["id"], q, back)
        if {hashes[x["path"]] for x in front} & {hashes[x["path"]] for x in back}:
            raise ValueError(f'{q["id"]} 题面或原卷与答案图内容相同')
    return result


def evidence(value):
    return isinstance(value, str) and len(value.strip()) >= 6


def verify(course, hashes, path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("缺少配图判定表，请运行 figure_review.py --init 并逐项填写")
    rows = json.loads(path.read_text("utf-8-sig"))
    expected = inventory(course, hashes)
    if not isinstance(rows, dict) or rows.keys() != expected.keys():
        diff = set(expected).symmetric_difference(rows if isinstance(rows, dict) else {})
        raise ValueError("配图判定覆盖不完整或多余："+", ".join(sorted(diff)[:5]))
    quizzes = {q["id"]: q for q in course["quiz_items"]}
    goals = {card["check_ids"][goal["action"]]: goal
             for group in ("concept_cards", "contrast_matrices", "derivation_chains")
             for card in course[group] for goal in card.get("lesson", {}).get("goals", [])}
    for key, template in expected.items():
        row = rows[key]
        if not isinstance(row, dict) or row.get("指纹") != template["指纹"]:
            raise ValueError(f"{key} 内容或图片已变更，请刷新并重判")
        kind, uid = key.split("/", 1)
        level = row.get("等级")
        if level not in ("必须", "建议", "无需") or not evidence(row.get("依据")):
            raise ValueError(f"{key} 缺少配图等级或具体依据")
        dependent, simpler, mental, accurate, safe = (row.get(q) for q in QUESTIONS)
        if any(type(x) is not bool for x in (dependent, simpler, mental)) or accurate is not True or safe is not True:
            raise ValueError(f"{key} 五问未完成、图文不符或答案泄露")
        if dependent and level != "必须":
            raise ValueError(f"{key} 缺图会影响理解或作答，须判为必须")
        if level == "无需" and (simpler or mental):
            raise ValueError(f"{key} 存在可视化需求，至少判为建议并说明取舍")
        if kind == "自测" and any(REFERENCE.search(goals[uid].get(field, "")) for field in ("check", "answer", "criterion")):
            raise ValueError(f"{key} 自测不能引用外部图形，请补全文字条件并将读图任务放入独立练习")
        if not any((dependent, simpler, mental)) and level != "无需":
            raise ValueError(f"{key} 前三问全否，须判无需或重新核实图形依赖")
        pictures = row.get("图片")
        if not isinstance(pictures, dict) or pictures.keys() != template["图片"].keys():
            raise ValueError(f"{key} 图片清单不一致")
        used = 0
        for name, meta in pictures.items():
            if not isinstance(meta, dict) or meta.get("来源") not in SOURCES or not evidence(meta.get("定位")):
                raise ValueError(f"{key} {name} 缺少图源或定位")
            role = meta.get("用途")
            if kind == "题面":
                pic = next(im for im in quizzes[uid]["images"] if im["path"] == name)
                paper = PAPER.search(pic["caption"]) or re.match(r"^assets/paper-[a-f0-9]{32}\.", name, re.I)
                if role != ("原卷" if paper else "题图"):
                    raise ValueError(f"{key} 题图与原卷用途不符")
            elif kind == "讲解" and role not in ("讲解图", "课件溯源"):
                raise ValueError(f"{key} 须区分讲解图与课件溯源")
            elif kind == "解析" and role != "答案图":
                raise ValueError(f"{key} 答案图位置错误")
            used += role not in ("原卷", "课件溯源")
        if kind == "解析" and quizzes[uid].get("drawing") and level != "必须":
            raise ValueError(f"{key} 作图题必须配参考图")
        if kind == "题面" and REFERENCE.search(quizzes[uid]["stem"]) and level != "必须":
            raise ValueError(f"{key} 题干指向图形，须判为必须并提供题内图")
        if level == "必须" and not used:
            raise ValueError(f"{key} 缺少必要图形，溯源页不能抵扣")
        if level == "无需" and used:
            raise ValueError(f"{key} 存在多余配图")
        if level == "建议" and not used and not evidence(row.get("替代说明")):
            raise ValueError(f"{key} 建议配图但未采用，须说明替代表达")
    return ["配图判定/"+key for key in expected]


def main():
    from validate_and_pack import normalized, list_assets
    from full_review import digest
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("course", type=Path)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--init", action="store_true")
    actions.add_argument("--refresh", action="store_true")
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--chunks", type=Path)
    args = parser.parse_args()
    course = normalized(json.loads(args.course.read_text("utf-8-sig")))
    assets = args.assets or args.course.parent/"assets"
    hashes = {k:digest(v) for k,v in list_assets(assets if assets.exists() else None).items()}
    path = (args.chunks or args.course.parent/"chunks")/"figures.json"
    if not args.init and not args.refresh:
        print("配图清单通过",len(verify(course, hashes, path)))
        return
    if path.is_symlink():
        raise ValueError("配图判定表不能使用链接")
    rows = inventory(course, hashes)
    if args.refresh:
        prior = json.loads(path.read_text("utf-8-sig"))
        if not isinstance(prior, dict) or not prior or not all(isinstance(v, dict) and "指纹" in v for v in prior.values()):
            raise ValueError("配图判定表损坏，无法刷新")
        for key, row in rows.items():
            if prior.get(key, {}).get("指纹") == row["指纹"]:
                rows[key] = prior[key]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w" if args.refresh else "x", encoding="utf-8") as output:
        json.dump(rows, output, ensure_ascii=False, indent=2)
    print(path, len(rows))


if __name__ == "__main__":
    main()
