"""核对每套电子卷与命题前记录的教师要求。"""
import json
from pathlib import Path
from itertools import groupby


def check_plan(course, chunks, *, partial=False):
    import intake
    decision = intake.load(chunks, inspect=not partial) if chunks else {}
    index = json.loads((Path(chunks)/"index.json").read_text("utf-8-sig")) if decision else []
    if not course.get("mock_papers"):
        intake.check(decision, None, course, index, partial=partial)
        return set()
    path = Path(chunks) / "exam-plan.json" if chunks else None
    if not path or path.is_symlink() or not path.is_file():
        raise ValueError("缺少 chunks/exam-plan.json，先按 papers.md 核实教师要求")
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("exam-plan.json 存在重复字段")
        return result

    plan = json.loads(path.read_text("utf-8-sig"), object_pairs_hook=unique)

    def check(ok, msg):
        if not ok:
            raise ValueError("exam-plan.json " + msg)

    def match(rule, key, actual, label):
        if key in rule:
            value = rule[key]
            check(type(value) is int and value > 0 and actual == value,
                  f"{label} {key} 要求 {value}，实际 {actual}")

    check(isinstance(plan, dict) and set(plan) <= {"teacher","inferred","excluded","sections","total","minutes"},
          "命题表字段错误")
    check(all(isinstance(plan.get(k),str) and plan[k].strip() for k in ("teacher","inferred")),
          "须分别记录教师要求及来源、推断依据")
    nodes = {n["id"] for n in course["outline_nodes"]}
    excluded = plan.get("excluded",[])
    check(isinstance(excluded,list) and all(isinstance(x,str) and x in nodes for x in excluded),
          "排除专题编号错误")
    excluded = set(excluded)
    rules = plan.get("sections")
    check(isinstance(rules,list) and rules, "须按出卷顺序列出分区")
    bank = {q["id"]:q for q in course["quiz_items"]}
    for paper in course["mock_papers"]:
        label = paper["title"]
        for key in ("minutes","total"):
            match(plan,key,paper[key],label)
        parts = [(k,list(v)) for k,v in groupby(paper["questions"],lambda x:x["section"])]
        check(len(parts)==len(rules), label+" 分区数量不符")
        for (title,items),rule in zip(parts,rules):
            where = label+" "+title
            check(isinstance(rule,dict) and set(rule) <= {"name","types","count","each","points"}
                  and rule.get("name")==title, where+" 分区名称或顺序不符")
            types = rule.get("types")
            check(isinstance(types,list) and types and all(t in ("mcq_single","mcq_multi","cloze","short_answer","calculation") for t in types),
                  where+" 缺少有效题型")
            match(rule,"count",len(items),where)
            match(rule,"points",sum(i["points"] for i in items),where)
            for item in items:
                q = bank[item["quiz_id"]]
                ref = where+" "+q["id"]
                match(rule,"each",item["points"],ref)
                check(q["q_type"] in types, ref+" 题型不符")
                check(q["node_id"] not in excluded, ref+" 属于排除范围")
    intake.check(decision, plan, course, index, partial=partial)
    return excluded
