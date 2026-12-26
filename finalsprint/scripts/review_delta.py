"""Reuse unchanged specialist records, never infer a review decision."""
import argparse
import csv
import json
from pathlib import Path

import check_answers as answers
import check_links as links
import figure_review as figures
from full_review import digest
from validate_and_pack import normalized, list_assets, parse_json


def read(path):
    return parse_json(path.read_text("utf-8-sig"))


def write(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def format_guard(old,new,course):
    """只读本次作答要求，模板或逐题依据变化时不得沿用旧签审。"""
    from author_rows import lines
    def formats(root):
        path=root/"format-plan.json"
        if path.is_symlink():
            raise ValueError("格式依据不能是链接")
        data=read(path) if path.exists() else None
        if data is not None and not isinstance(data,dict):
            raise ValueError("格式依据须为按条目索引的对象")
        methods=root/"methods.txt"
        rules={}
        if methods.exists() or methods.is_symlink():
            for where,cells in lines(methods):
                if len(cells)!=3 or not all(cells) or cells[0] in rules:
                    raise ValueError(where+" 缺格式参数或模板编号重复")
                rules[cells[0]]=cells[1:]
        return data,rules
    old_plan,old_rules=formats(old)
    plan,rules=formats(new)
    templates={"题目/"+q["id"]:q.get("linked_template_id") for q in course["quiz_items"]}
    for c in course["derivation_chains"]:
        for g in c.get("check_ids",{}).values():
            templates["自测/"+g]=c["id"]
    def unchanged(key,entry):
        source=entry.get("format_source")
        template=templates.get(key,key.split("/",1)[1])
        if (old_plan is not None or plan is not None) and (plan is None or key not in plan or plan[key]!=source):
            return False
        return rules.get(key,rules.get(template))==old_rules.get(key,old_rules.get(template))
    return unchanged


def prepare(old, new):
    """Both workspaces use the standard course.json, assets and chunks layout."""
    if new.resolve() == old.resolve():
        raise ValueError("请选择新的工作目录，原始签审记录保持只读")
    course = normalized(read(new/"course.json"))
    assets = new/"assets"
    hashes = {k:digest(v) for k,v in list_assets(assets if assets.exists() else None).items()}
    targets = [new/"review.tsv",new/"answers.json",new/"chunks/figures.json",new/"delta.json"]
    if any(p.exists() or p.is_symlink() for p in targets):
        raise ValueError("新目录已有审查文件，禁止覆盖")
    with (old/"review.tsv").open(encoding="utf-8-sig",newline="") as f:
        reader = csv.reader(f,delimiter="\t")
        if next(reader,None)!=links.HEADER:
            raise ValueError("原承接表头无效")
        previous = {r[1]:r for r in reader if len(r)==len(links.HEADER)}
    old_ids=list(previous)
    def sources(root):
        folder=root/"chunks"
        return {f.relative_to(folder).as_posix():digest(f) for f in folder.rglob("*")
                if f.is_file() and f!=folder/"figures.json" and not f.relative_to(folder).parts[0]=="papers"}
    changed_sources = sources(old)!=sources(new)
    cards = []
    changes = {"承接":[],"验算":[],"配图":[]}
    if changed_sources:
        changes["资料"]=["原件或分片变化，重新核实专项记录"]
    def options(root):
        obj=read(root/"player.json") if (root/"player.json").exists() else {}
        return {k:v for k,v in obj.items() if k!="sections"}
    if options(old)!=options(new):
        changes["播放器配置"]=["逐课设置已变化"]
    last = None
    for n,row in enumerate(links.rows(course),1):
        prior = previous.get(row[1])
        idx = n-1
        same = (not changed_sources and prior and prior[:-2]==row and prior[-1]=="通过" and prior[-2].strip()
                and idx<len(previous) and old_ids[idx]==row[1]
                and (not idx or (last==old_ids[idx-1] and previous[last][0]==cards[-1][0])))
        if not same:
            changes["承接"].append(n)
        cards.append(row+(prior[-2:] if same else ["",""]))
        last=row[1]
    old_a = {r["id"]:r for r in read(old/"answers.json")} if (old/"answers.json").exists() else {}
    calc = answers.init(course,hashes)
    unchanged=format_guard(old,new,course)
    for i,row in enumerate(calc):
        entry=old_a.get(row["id"],{})
        if (not changed_sources and entry.get("content")==row["content"] and entry.get("decision")=="通过"
                and unchanged(row["id"],entry)
                and all(answers.nonempty(entry.get(f)) for f in ("author","reviewer","blind_result","format_check","verification"))
                and entry["reviewer"].strip().casefold()!=entry["author"].strip().casefold()
                and entry.get("fingerprint")==answers.digest([row["id"],row["content"],entry.get("format_source"),entry.get("author")])):
            calc[i]=entry
        else:
            changes["验算"].append(i+1)
    old_fig = read(old/"chunks/figures.json")
    images = figures.inventory(course,hashes)
    for key,row in images.items():
        prior=old_fig.get(key,{})
        if not changed_sources and prior.get("指纹")==row["指纹"] and prior.get("等级"):
            images[key]=prior
        else:
            changes["配图"].append(key)
    old_course=read(old/"course.json")
    for field in ("outline_nodes","concept_cards","contrast_matrices","derivation_chains","quiz_items","mock_papers","sections"):
        if field=="sections":
            def sections(root):
                return read(root/"player.json").get("sections",[]) if (root/"player.json").exists() else []
            before,after=sections(old),sections(new)
        else:
            before,after=old_course.get(field,[]),course.get(field,[])
        prior={x["id"]:(i,x) for i,x in enumerate(before,1)}
        changes[field]=[i for i,x in enumerate(after,1) if prior.pop(x["id"],None)!=(i,x)]
        if prior:
            changes["移除/"+field]=list(prior)
    (new/"chunks").mkdir(exist_ok=True)
    with targets[0].open("x",encoding="utf-8-sig",newline="") as f:
        csv.writer(f,delimiter="\t").writerows([links.HEADER]+cards)
    for path,data in zip(targets[1:],(calc,images,changes)):
        write(path,data)
    return {k:len(v) for k,v in changes.items() if v}


def seal(root, output):
    """Seal only fresh author entries. Old reviewed entries must still verify."""
    data=read(root/"answers.json")
    for row in data:
        if row.get("fingerprint"):
            continue
        if any(row.get(k) for k in ("reviewer","blind_result","verification","decision","format_check")):
            raise ValueError("新增项先锁定依据，再独立验算")
        src=row.get("format_source",{})
        if not answers.nonempty(row.get("author")) or not all(answers.nonempty(src.get(f)) for f in ("source","location","pattern")):
            raise ValueError(row["id"]+" 缺编写者或格式依据")
        row["fingerprint"]=answers.digest([row["id"],row["content"],src,row["author"]])
    write(output,data)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("workspace",type=Path)
    group=cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--from-workspace",type=Path)
    group.add_argument("--seal",type=Path)
    args=cli.parse_args()
    if args.seal:
        seal(args.workspace,args.seal)
    else:
        print(prepare(args.from_workspace,args.workspace))
