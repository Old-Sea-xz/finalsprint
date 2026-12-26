"""Merge independent chapter drafts, then preflight before requesting signatures."""
import argparse
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from review_brief import GROUPS, read, risks, parts
from order_lessons import plan


def combine(paths):
    result = {k: [] for k in GROUPS}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for path, row in zip(paths, pool.map(read, paths)):
            if not isinstance(row, dict) or not row or set(row)-set(GROUPS):
                raise ValueError(f"{path.name} 需要课程分组字段")
            for k, v in row.items():
                if not isinstance(v, list):
                    raise ValueError(f"{path.name} {k} 需要数组")
                result[k].extend(v)
    if not result["mock_papers"]:
        result.pop("mock_papers")
    return result


def measure(course):
    cards = [x for k in GROUPS[1:4] for x in course[k]]
    papers = course.get("mock_papers", [])
    exam = [q["quiz_id"] for p in papers for q in p["questions"]]
    questions = {q["id"]:q for q in course["quiz_items"]}
    if len(exam)!=len(set(exam)) or set(exam)-questions.keys() or len(questions)!=len(course["quiz_items"]):
        raise ValueError("重复题号、重复编卷或试卷缺题")
    practice = questions.keys()-set(exam)
    return dict(units=len(cards), checks=sum(len(x["lesson"]["goals"]) for x in cards),
                templates=len(course["derivation_chains"]), practice=len(practice),
                papers=len(papers), per_paper=min((len(x["questions"]) for x in papers),default=0),
                points=min((x["total"] for x in papers),default=0))


def minimum_gaps(stats, requirements):
    gaps = {}
    for item in requirements:
        k, v = item.split("=")
        if k not in stats or not v.isdecimal():
            raise ValueError("最低规模参数无效")
        if stats[k] < int(v):
            gaps[k] = max(gaps.get(k,0),int(v)-stats[k])
    return gaps


def checked_pages(root, src=None):
    from inspect_inputs import input_files, hashes
    chunks = root/"chunks"
    index = read(chunks/"index.json")
    if src:
        src = src.resolve()
        actual = hashes({p.relative_to(src).as_posix() if src.is_dir() else p.name:p for p in input_files(src)})
        if not actual or actual != read(chunks/"sources.json") or sorted(actual)!=sorted(x["source"] for x in index):
            raise ValueError("原件与分片不符")
        cache = root/".chunks.inspect-v1.json"
        if cache.exists():
            snapshot = read(cache)
            selected = [chunks/"index.json",chunks/"sources.json"] + list(chunks.glob("[0-9]*-*.json"))
            fingerprints = hashes({x.name:x for x in selected})
            if snapshot["inputs"] != actual or any(snapshot["outputs"].get(k)!=h
                    for k,h in fingerprints.items()):
                raise ValueError("分片内容与提取快照不符")
    pages = {}
    for i,row in enumerate(index,1):
        if not row["parts"]:
            if row.get("not_used") or row.get("replaced_by"):
                continue
            raise ValueError("来源缺少分片 "+row["source"])
        data = []
        for n,(_,page) in enumerate(parts(chunks,[row]),1):
            pos = page.get("page",page.get("section"))
            if type(pos)!=int or pos!=n:
                raise ValueError(f"{row['source']} 第{n}页缺失、重复或错序")
            data.append(page)
        if len(data)!=row["units"]:
            raise ValueError("分片数量不一致 "+row["source"])
        pages[i]=data
    return index,pages


def run(args):
    root = args.work
    if args.merge:
        paths = sorted(args.merge.glob("*.json"))
        if not paths or any(p.is_symlink() for p in paths):
            raise ValueError("缺少有效的章节 JSON")
        course = combine(paths)
    else:
        course = read(root/"course.json")
    stats = measure(course)
    print(json.dumps(stats))
    gaps = minimum_gaps(stats,args.minimum)
    if args.sources:
        checked_pages(root,args.sources)
    flags = risks(course)
    if flags:
        print(json.dumps(flags,ensure_ascii=False)[:1500])
    if gaps:
        raise ValueError("尚缺 "+json.dumps(gaps,ensure_ascii=False))
    import validate_and_pack as vp
    course = vp.normalized(course)
    plan(course, assign=bool(args.merge))
    assets = root/"assets"
    vp.check_course(course, vp.list_assets(assets if assets.exists() else None), True)
    vp.require_papers(course,args.expected_papers)
    from exam_plan import check_plan
    check_plan(course,root/"chunks")
    vp.check_recall_pairs(course)
    vp.check_resolved_answers(course)
    if args.merge:
        with (root/"course.json").open("x",encoding="utf8") as out:
            json.dump(course,out,ensure_ascii=False,indent=2)
    print("结构预检完成，仍需独立复审")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("work",type=Path)
    cli.add_argument("--merge",type=Path)
    cli.add_argument("--sources",type=Path)
    cli.add_argument("--expected-papers",type=int,default=2,help="完整课程默认两套，仅按用户明确指定的套数调整，明确免卷填 0")
    cli.add_argument("--minimum",nargs="+",default=[])
    try:
        run(cli.parse_args())
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        cli.error(str(exc)[:500])
