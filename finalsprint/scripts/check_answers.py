"""计算题逐题格式依据、独立验算与审读记录。脚本不代替模型审查。"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def tasks(course, assets):
    templates = {t["id"]:t for t in course["derivation_chains"]}
    def fingerprint(parts):
        paths = {img["path"] for p in parts for field in ("images","solution_images") for img in p.get(field, [])}
        return digest([parts, {k:assets[k] for k in paths}])
    for q in course["quiz_items"]:
        if q.get("track")=="compute" or q.get("q_type")=="calculation" or q.get("task_kind")=="pseudocode":
            linked = templates.get(q.get("linked_template_id"), {})
            yield "题目/"+q["id"],fingerprint([q,linked])
    for group in ("concept_cards","contrast_matrices","derivation_chains"):
        for card in course[group]:
            if group!="derivation_chains" and card.get("track")!="compute":
                continue
            key = fingerprint([card])
            if group=="derivation_chains" or card.get("lesson",{}).get("example"):
                yield "例题/"+card["id"],key
            for goal in card.get("lesson",{}).get("goals",[]):
                yield "自测/"+card["check_ids"][goal["action"]],key


def need(ok, msg):
    if not ok:
        raise ValueError("计算题审查："+msg)


def nonempty(x):
    return isinstance(x,str) and x.strip() not in {"","无","待补","待核","略","通过","同上","N/A","..."}


def init(course, assets):
    return [dict(id=k,content=h,format_source=dict(kind="",source="",location="",pattern="",local_gap=""),
                 author="",reviewer="",blind_result="",format_check="",verification="",decision="")
            for k,h in tasks(course,assets)]


def verify(course, assets, rows, seal=False):
    expected = dict(tasks(course,assets))
    need(isinstance(rows,list),"需要逐题 JSON 数组")
    seen=set()
    for row in rows:
        need(isinstance(row,dict) and isinstance(row.get("id"),str),"缺少条目 ID")
        k=row["id"]
        need(k in expected and k not in seen,k+" 重复或不属于本课")
        seen.add(k)
        need(row.get("content")==expected[k],k+" 题目、模板或配图已变，需要重新审查")
        src=row.get("format_source")
        need(isinstance(src,dict) and src.get("kind") in ("local","web") and
             all(nonempty(src.get(f)) for f in ("source","location","pattern")),k+" 缺格式出处、位置或具体写法")
        link=urlsplit(src["source"].strip())
        if src["kind"]=="web":
            need(link.scheme in ("https","http") and link.hostname and "." in link.hostname and
                 not link.username and nonempty(src.get("local_gap")),k+" 缺可定位 URL 或本地依据缺口")
        else:
            need(link.scheme not in ("https","http"),k+" 网络资料须标 web")
        signed=digest([k,row["content"],src,row.get("author")])
        need(nonempty(row.get("author")),k+" 缺编写会话")
        if seal:
            need(not row.get("fingerprint") and not any(row.get(f) for f in ("reviewer","blind_result","format_check","verification","decision")),k+" 请在独立复核前锁定，禁止沿用旧结论")
            row["fingerprint"]=signed
            continue
        need(row.get("fingerprint")==signed,k+" 格式依据变动或未锁定")
        for f in ("reviewer","blind_result","format_check","verification"):
            need(nonempty(row.get(f)),k+" 缺 "+f)
        need(row["author"].strip().casefold()!=row["reviewer"].strip().casefold(),k+" 必须由第二个独立 LLM 会话复核")
        need(row.get("decision")=="通过",k+" 复核未通过")
    need(seen==set(expected),"缺记录 "+", ".join(sorted(set(expected)-seen)[:5]))


def audit_answers(course, assets, sheet):
    if sheet is None:
        need(not any(tasks(course,assets)),"须提供 --answer-review，先运行 check_answers.py --init")
        return
    verify(course,assets,json.loads(Path(sheet).read_text("utf-8-sig")))


if __name__=="__main__":
    from validate_and_pack import normalized, list_assets, parse_json
    parser=argparse.ArgumentParser()
    parser.add_argument("course",type=Path)
    parser.add_argument("sheet",type=Path)
    parser.add_argument("--assets",type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--init",action="store_true")
    mode.add_argument("--seal",type=Path,metavar="NEW_SHEET")
    args=parser.parse_args()
    course=normalized(parse_json(args.course.read_text("utf-8-sig")))
    auto=args.course.parent/"assets"
    files=list_assets(args.assets or (auto if auto.exists() else None))
    assets={name:hashlib.sha256(path.read_bytes()).hexdigest() for name,path in files.items()}
    rows=init(course,assets) if args.init else json.loads(args.sheet.read_text("utf-8-sig"))
    if not args.init:
        verify(course,assets,rows,bool(args.seal))
    if args.init or args.seal:
        with (args.seal or args.sheet).open("x",encoding="utf8") as out:
            json.dump(rows,out,ensure_ascii=False,indent=2)
    print("计算题审查记录",len(rows))
