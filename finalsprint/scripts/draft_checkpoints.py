"""首编断点诊断。不保存、生成或复用任何签审结论。正式试编和打包独立执行全部检查。"""
import contextlib
import course_lint
from collections import defaultdict
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import tempfile

from author_rows import Draft, lines, require
from full_review import digest
from review_brief import read
from source_questions import load as originals
import validate_and_pack as vp


def fingerprint(data):
    return sha256(json.dumps(data,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def previous(path):
    require(not path.is_symlink(),"断点清单不能是链接")
    try:
        state=read(path)
        if state["schema_version"]==1 and isinstance(state["chapters"],dict):
            return state["chapters"]
    except (ValueError,TypeError,KeyError,FileNotFoundError):
        pass
    return {}


def cross_chapter(current,include_methods):
    """不把跨章结论写入单章缓存，其他章节变动后每次按当前索引重新计算。"""
    from first_build import combine_methods
    parts=[record["facts"] for record in current.values()]
    result=course_lint.repeat_issues([row for part in parts for row in part.get("prompts",[])])
    if not include_methods:
        return result
    at={uid:source for part in parts for uid,_,_,_,source in part["units"]}
    result.extend(course_lint.method_issues(combine_methods(parts),at))
    # A、B 两卷均已写出时提前核对上下篇，单章和写稿早期仍允许范围未齐。
    if sum(part["papers"] for part in parts)>=2:
        scope={k:any(part["scope"].get(k) for part in parts) for k in parts[0]["scope"]}
        result.extend(course_lint.scope_issues(scope))
        required={k for part in parts for k in part.get("required_focus",[])}
        covered={k for part in parts for k in part.get("covered_focus",[])}
        missing=sorted(required-covered)
        if missing:
            result.append(course_lint.issue("FS202","error","chunks/intake.json",
                                            f"重点原题未覆盖或出处不符 {missing[:6]}"))
    return result


def check(work,index,pages,validate):
    folder=work/"rows"
    paths=sorted(folder.glob("*.txt"))
    require(paths and not folder.is_symlink(),"需要 rows 下的章节稿")
    dest=work/"checkpoints.json"
    prev=previous(dest)
    src=Path(__file__).resolve().parent
    rules={f.name:digest(f) for f in [*src.glob("*.py"),vp.SCHEMA_FILE]}
    # 此前已核实本次原件、分片和图像快照。资料或规则变化时整批失效。
    from intake import load
    common=fingerprint([rules,read(work/"extraction.json"),load(work/"chunks",index)])
    bank=originals(work,index,pages)
    bank_hash=fingerprint(bank)
    files=vp.list_assets(work/"assets" if (work/"assets").exists() else None)
    hashes={name:digest(path) for name,path in files.items()}
    owners=defaultdict(list)
    refs=defaultdict(set)
    images=defaultdict(set)
    context={}
    papers=set()
    paper_links={}
    invalid={}
    nodes=set()
    errors=defaultdict(list)
    inputs={}
    for path in paths:
        name=path.name
        require(path.is_file() and not path.is_symlink(),"章节稿不能是目录或链接")
        inputs[name]=digest(path)
        header=Draft(index,pages)
        try:
            for at,cells in lines(path):
                tag=cells[0]
                if tag=="P":
                    papers.add(name)
                if tag=="N" and len(cells)>1:
                    nodes.add(cells[1])
                if tag in ("N","U") and len(cells)>1:
                    owners[cells[1]].append(name)
                    header.at=at
                    try:
                        header.line(tag,cells[1:])
                    except (ValueError,IndexError,KeyError,TypeError,AttributeError):
                        # 完整行错误统一由章节编译器返回。
                        if tag=="U":
                            invalid[cells[1]]=at
                if tag=="I" and len(cells)>2:
                    images[name].add(cells[2])
                if tag=="U" and len(cells)>5 and cells[5]!="-":
                    refs[name].update(cells[5].split(","))
                if tag=="E" and len(cells)>1:
                    refs[name].add(cells[1])
                    paper_links[at]=cells[1]
                pos={"Q":1,"R":2,"J":3,"E":4}.get(tag)
                if pos and len(cells)>pos and "@" in cells[pos]:
                    target=cells[pos].partition("@")[2]
                    if target!="记":
                        refs[name].add(target)
        except UnicodeError:
            errors[name].append("章节须使用 UTF-8")
        context.update(header.cards)
    for uid,names in owners.items():
        if len(names)>1:
            for name in set(names):
                errors[name].append(f"编号 {uid} 重复于 {','.join(names)}")
    plan=work/"chunks/exam-plan.json"
    plan_key=digest(plan) if papers and plan.is_file() and not plan.is_symlink() else None
    local={}
    for name in inputs:
        media={key:hashes.get(key) for key in images[name]}
        local[name]=fingerprint([inputs[name],media])
    current={}
    new=[]
    cached=[]
    for name in inputs:
        deps={}
        for uid in sorted(refs[name]):
            if uid not in context:
                errors[name].append(f"单元 {uid} 缺失或格式有误")
            for other in owners.get(uid,[]):
                deps[other]=local[other]
        exam=[plan_key,sorted(nodes)] if name in papers else None
        key=fingerprint([common,local[name],deps,errors[name],bank_hash,exam])
        record=prev.get(name)
        if (isinstance(record,dict) and record.get("key")==key and
                isinstance(record.get("issues"),list) and isinstance(record.get("counts"),dict)
                and isinstance(record.get("lint"),list)
                and isinstance(record.get("facts"),dict)
                and record.get("checksum")==fingerprint([key,record["issues"],record["counts"],record["lint"],record["facts"]])):
            cached.append(name)
            current[name]=record
            continue
        new.append(name)
        counts={}
        facts={}
        lint=[]
        buf=StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                counts=validate(work,index,pages,name,context=context,assets=hashes,bank=bank,nodes=nodes,lint=lint,facts=facts)
        except (ValueError,TypeError,OSError,IndexError,KeyError) as err:
            errors[name].append((buf.getvalue()+str(err)).strip())
        issues=errors[name]
        if issues and not any(r["severity"]=="error" for r in lint):
            lint.append(course_lint.issue("FS001","error",name," / ".join(issues)))
        current[name]=dict(key=key,issues=issues,counts=counts,lint=lint,facts=facts,
                           checksum=fingerprint([key,issues,counts,lint,facts]))
    failed=[n for n,r in current.items() if r["issues"]]
    diagnostics=[r for item in current.values() for r in item["lint"]]
    # 失效来源已有具体行号时，卷题的引用错误只留在该章原始记录，避免重复返工。
    roots={r["at"] for r in diagnostics if r["severity"]=="error"}
    deferred={at for at,uid in paper_links.items() if uid not in context and invalid.get(uid) in roots}
    diagnostics=[r for r in diagnostics if r["rule"]!="FS001" or r["at"] not in deferred]
    # 重题可以用已解析的题面确定。练习覆盖依赖所有章节，缺数据时不武断报缺项。
    global_checks=cross_chapter(current,include_methods=not failed)
    seen={(r["rule"],r["item"]) for r in global_checks}
    diagnostics=[r for r in diagnostics if (r["rule"],r["item"]) not in seen]
    diagnostics.extend(global_checks)
    cross=[r for r in global_checks if r["severity"]=="error"]
    failed=sorted(set(failed)|{r["at"].rsplit(":",1)[0] for r in cross})
    course_lint.publish(work,diagnostics,"checkpoint")
    report={"schema_version":1,"checked":new,"reused":cached,"failed":failed,"chapters":current,"cross_errors":cross}
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf8",dir=work,delete=False) as temp:
        json.dump(report,temp,ensure_ascii=False,indent=2)
    Path(temp.name).replace(dest)
    print(f"章节断点：检查 {len(new)}，沿用 {len(cached)}，待修 {len(failed)}。明细见 checkpoints.json。")
    for r in cross[:8]:
        print(r["at"],r["rule"],r["message"])
    for name in failed:
        if name in new and current[name]["issues"] and any(r["at"] not in deferred for r in current[name]["lint"]):
            print(name," / ".join(current[name]["issues"])[:360])
    require(not failed,"合并同类问题后一起修正："+", ".join(failed))
    print("断点预检通过。仍须全量试编及独立审查。")
    return report
