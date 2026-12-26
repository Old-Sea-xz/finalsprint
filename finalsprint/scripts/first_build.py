"""小稿逐章试编，最终合成课程和未签审的专项材料。"""
import argparse
import course_lint
from collections import defaultdict
import csv
import json
import re
from pathlib import Path
import tempfile
import sys

from author_rows import Draft, lines, require
from compile_batch import checked_pages, measure, minimum_gaps
from order_lessons import plan
from review_brief import read, risks, repeated_evidence, clipped_evidence, select
from source_questions import SOLUTION, load as originals


def dump(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf8")


def reading(work,index,pages):
    # 按原分片输出。视觉细节仍保留在 chunks，行内只标明需要回查的位置。
    folder = work/"reading"
    folder.mkdir(exist_ok=False)
    for i,row in enumerate(index,1):
        print(i,row["source"],len(pages.get(i,[])),len(row["parts"]),row.get("not_used",row.get("replaced_by","")))
        for name in row["parts"]:
            rows = [row["source"]]
            for item in read(work/"chunks"/name)["parts"]:
                n = item.get("page",item.get("section"))
                visual = item.get("visual","")
                flag = " "+visual if visual and visual!="text" else ""
                rows.append(f'[{i}:{n}{flag}] '+item["text"].strip())
            (folder/Path(name).with_suffix(".txt")).write_text("\n".join(rows),encoding="utf8")


def format_plan(work,draft):
    recipes = {}
    if (work/"methods.txt").exists():
        for at,cells in lines(work/"methods.txt"):
            require(len(cells)==3 and all(cells),at+" 需 模板ID|文件号:起-止|格式依据")
            key,pos,pattern = cells
            require(key not in recipes,at+" 重复格式编号")
            source,loc,_=draft.ref(pos)
            recipes[key]=dict(kind="local",source=source,location=loc,pattern=pattern,local_gap="")
    return recipes


def prepare_answers(course,hashes,draft,methods,author):
    import check_answers
    rows = check_answers.init(course,hashes)
    qs = {q["id"]:q for q in course["quiz_items"]}
    prompts=select(course,[r["id"].split("/",1)[1] for r in rows if r["id"].startswith("题目/")],True)
    checks = {c["check_ids"][g["action"]]:(c["id"],g) for c in course["derivation_chains"] for g in c["lesson"]["goals"]}
    tasks,blind = {},{}
    missing=defaultdict(list)
    for row in rows:
        key = row["id"]
        kind,uid = key.split("/",1)
        if kind=="题目":
            template = qs[uid]["linked_template_id"]
            prompt = prompts[uid]
            target = prompt["stem"]
        elif kind=="自测":
            template,g=checks[uid]
            prompt={"stem":g["check"]}
            target=g["action"]+"，"+g["criterion"]
        else:
            template=uid
            prompt={"stem":draft.examples[uid]}
            target=prompt["stem"]
        recipe=methods.get(key,methods.get(template))
        if not recipe:
            missing[template].append(uid)
            continue
        require(not any(SOLUTION.search(s) for s in [prompt["stem"],*prompt.get("options",[])]),key+" 盲算条件混有答案")
        tasks[key]=dict(recipe,pattern=recipe["pattern"]+"；本项要求："+target)
        row.update(author=author,format_source=tasks[key])
        blind[key]=prompt
    if missing:
        raise ValueError("缺少预先学习的作答格式，按模板检查 methods.txt："+", ".join(
                         f"{k}({len(ids)}项)" for k,ids in missing.items()))
    return rows,tasks,blind


def verify_images(course,draft,hashes,temp):
    import figure_review
    figures=figure_review.inventory(course,hashes)
    require(figures.keys()==draft.figures.keys(),"逐条配图依据缺失")
    for k,data in figures.items():
        data.update(draft.figures[k])
        data["图片"].update(draft.media.get(k,{}))
    dump(temp/"figures.json",figures)
    figure_review.verify(course,hashes,temp/"figures.json")
    return figures


def save(work,temp,files):
    targets=[work/f if f!="figures.json" else work/"chunks"/f for f in files]
    for path in targets:
        require(not path.exists() and not path.is_symlink(),"首编拒绝覆盖 "+path.name)
    for source,target in zip(files,targets):
        (temp/source).rename(target)


def brief(flags,work,draft,coverage,proof):
    # 验收前也保留所有命中及文件位置。只输出前几个供定位，避免反复回显整表。
    with tempfile.NamedTemporaryFile("w",dir=work,prefix="risk-",suffix=".tmp",delete=False,encoding="utf8") as f:
        json.dump({"risks":flags,"locations":draft.where,"method_coverage":coverage,"coverage":proof},f,ensure_ascii=False,indent=2)
    Path(f.name).replace(work/"preflight.json")
    if flags:
        print("完整问题和行号见 preflight.json")
    for name,items in flags.items():
        print(name,len(items),locations(items,draft))


def locations(items,draft):
    """把条目编号合并成 文件名:行号，保留完整位置索引。"""
    byfile=defaultdict(set)
    extra=[]
    def visit(item):
        if isinstance(item,list):
            for v in item:
                visit(v)
            return
        key=str(item).split("/")[-1]
        f,sep,line=draft.where.get(key,key).rpartition(":")
        if sep and line.isdecimal():
            byfile[f].add(int(line))
        else:
            extra.append(str(item))
    visit(items)
    return (" ".join([f+":"+",".join(map(str,sorted(lines))) for f,lines in byfile.items()]+extra))[:480]


def method_index(course,where=None):
    """只缓存专项关联所需的事实，不含原文、解答或任何审查结论。"""
    exams={r["quiz_id"] for p in course.get("mock_papers",[]) for r in p["questions"]}
    tasks=[]
    for q in course["quiz_items"]:
        if q["track"]=="compute" and q.get("linked_template_id"):
            kind="伪代码" if q.get("task_kind")=="pseudocode" else "作图" if q.get("drawing") else "计算"
            tasks.append([q["linked_template_id"],kind,q["id"] if q["id"] not in exams else None])
    units=[]
    for t in course["derivation_chains"]:
        # 单纯作图可以独立成题，不能替代数值例题的手算练习。
        problem=t["lesson"]["example"].split("\n",1)[0]
        drawing=bool(re.search(r"绘|画|作图|构图|图示",problem) and not re.search(r"计算|求出|求值|多少|几次",problem))
        numeric=bool(re.search(r"计算|求出|求值|多少|几次|平均值|总价|总额|共几|应付|列式",problem)
                     and not re.search(r"伪代码|编程|写出程序|实现函数|写一个程序",problem))
        units.append([t["id"],bool(t.get("pseudocode","").strip()),drawing,numeric,(where or {}).get(t["id"])])
    return dict(tasks=tasks,units=units)


def combine_methods(parts):
    """先合并所有章节的引用，再核对相同模板下各类普通练习。"""
    tasks=defaultdict(lambda:defaultdict(list))
    for part in parts:
        for uid,kind,question in part["tasks"]:
            group=tasks[uid][kind]
            if question:
                group.append(question)
    rows=[]
    for part in parts:
        for uid,code,drawing,numeric,_ in part["units"]:
            kinds=tasks[uid]
            if code:
                kinds.setdefault("伪代码",[])
            if not kinds or (set(kinds)=={"作图"} and not drawing) or (numeric and "计算" not in kinds):
                kinds["计算"]=[]
            for kind,practice in kinds.items():
                gaps=[] if practice else ["缺同考法普通练习"]
                rows.append(dict(id=uid,kind=kind,practice=practice,gaps=gaps))
    return rows


def method_coverage(course):
    """只核对关联。漏录考法、题意及作答格式仍须独立审查。"""
    return combine_methods([method_index(course)])


def draft_risks(course,draft,figures):
    flags=risks(course)
    for name,items in (("配图依据重复",repeated_evidence(figures)),
                       ("图判截取题解套话",clipped_evidence(course,figures)),
                       ("运算输入重复",[sorted(v) for v in draft.traces.values() if len(v)>1])):
        if items:
            flags[name]=items
    return flags


def chapter(work,index,pages,name,*,context=None,assets=None,bank=None,nodes=None,lint=None,facts=None):
    """并行写稿时仅检查单个专题文件，不读取其他写入中的稿件或签审。"""
    import validate_and_pack as vp
    require(name and Path(name).name==name and name.endswith(".txt")
            and ":" not in name and "\\" not in name and "/" not in name,
            "只传 rows 下一个章节文件名，如 01.txt")
    require(not (work/"rows").is_symlink(),"rows 不接受链接")
    from intake import load
    d=Draft(index,pages,originals(work,index,pages) if bank is None else bank,paper_context=context,
            intake=load(work/"chunks",index,inspect=bank is None))
    try:
        c=course_lint.parse(d,[work/"rows"/name],partial=True,complete=False,records=lint)
    finally:
        # 单章另有错误时，已读到的有效题面仍参与跨章比对。
        if facts is not None:
            facts["prompts"]=course_lint.prompt_index(d)
    if c.get("mock_papers") and nodes is not None:
        from exam_plan import check_plan
        check_plan({**c,"outline_nodes":[{"id":uid} for uid in nodes]},work/"chunks",partial=True)
    try:
        if d.cards or not c.get("mock_papers"):
            vp.check_teaching(c,partial=True,external_paper_ids=d.external_paper_ids)
            vp.check_recall_pairs(c)
        if assets is not None:
            with tempfile.TemporaryDirectory(dir=work) as tmp:
                verify_images(c,d,assets,Path(tmp))
    except vp.CourseError as err:
        p=err.location
        if len(p)>1 and p[0] in c and isinstance(p[1],int):
            print(d.where.get(c[p[0]][p[1]]["id"]))
        raise
    print(name,json.dumps(measure(c)))
    flags=draft_risks(c,d,d.figures)
    # 跨章引用可能贡献本章练习。此处早提醒，试编集中核对整课。
    for row in method_coverage(c):
        if row["gaps"]:
            flags.setdefault(row["kind"]+"缺练习，试编核对跨章引用",[]).append(row["id"])
    for k,items in flags.items():
        print(k,locations(items,d))
    require(not flags.keys() & {"配图依据重复","图判截取题解套话","重复题干",
            "解析疑似改判","自测疑似改判","上下文依赖","自测依赖上下文","须绑定计算模板"},"只修本章命中行再检查")
    print("行格式预检完成，仍须跨章试编及独立复审")
    if facts is not None:
        facts.update(method_index(c,d.where))
        facts["scope"]={k:bool(v) for k,v in d.coverage["scope"].items()}
        facts["papers"]=len(c.get("mock_papers",[]))
        focus=d.intake.get("focus")
        if focus:
            from intake import focus_match
            facts["required_focus"]=sorted(map(str,[*focus["files"],*focus.expected]))
            facts["covered_focus"]=[str(focus_match(q,focus,index)) for q in c["quiz_items"]
                                    if q.get("teacher_focus") and q.get("origin_file")]
    return measure(c)


def handoff_inputs(work,staging=None):
    """恢复打印只接受同一份首编输入和同一套未签审交接材料。"""
    from full_review import digest
    import validate_and_pack as vp
    require(not (work/"rows").is_symlink() and not (work/"assets").is_symlink(),"稿件或配图目录不能是链接")
    paths={p.relative_to(work).as_posix():p for p in (work/"rows").glob("*.txt")}
    for name in ("extraction.json","methods.txt","questions.json","player.json","archive-map.json","chunks/exam-plan.json","chunks/intake.json","practice-numbers.json"):
        if (work/name).exists() or (work/name).is_symlink():
            paths[name]=work/name
    lint_file=(staging or work)/"lint-inputs.json"
    if lint_file.exists() or lint_file.is_symlink():
        paths["lint-inputs.json"]=lint_file
    paths.update(vp.list_assets(work/"assets" if (work/"assets").is_dir() else None))
    for name in ("course.json","blind.json","draft.json","answers.json","index-rows.json","risks.json",
                 "review.tsv","format-plan.json","chunks/figures.json"):
        paths[name]=staging/Path(name).name if staging else work/name
    require(all(p.is_file() and not p.is_symlink() for p in paths.values()),"首编交接材料缺失或含链接")
    return {name:digest(path) for name,path in paths.items()}


def verify_handoff_inputs(work):
    f=work/"handoff-inputs.json"
    require(f.is_file() and not f.is_symlink() and read(f)==handoff_inputs(work),
            "交接材料不完整或已变化，不能沿用原稿恢复打印")


def practice_numbers(work):
    path=work/"practice-numbers.json"
    if not path.is_symlink() and not path.exists():
        return {}
    require(not path.is_symlink() and path.is_file(),"普通练习编号文件必须是本地普通文件")
    def unique(pairs):
        result=dict(pairs)
        require(len(result)==len(pairs),"普通练习编号存在重复题目")
        return result
    by_id=json.loads(path.read_text("utf-8-sig"),object_pairs_hook=unique)
    require(isinstance(by_id,dict) and all(re.fullmatch(r"q_[A-Za-z0-9_.:-]+",k)
            and type(n) is int and 1<=n<=999999999 for k,n in by_id.items())
            and len(set(by_id.values()))==len(by_id),"无效或重复的普通练习编号")
    return by_id


def keep_numbering(work,previous):
    """保留来源中的展示序号。不给签审材料改号或转签。"""
    require(not previous.is_symlink() and previous.is_dir() and previous.resolve()!=work.resolve(),
            "增补须指定上一次独立工作目录")
    require(not any((work/name).exists() or (work/name).is_symlink() for name in
                    ("course.json","handoff-inputs.json","handoff.json","answers.json","review.tsv")),
            "已交接目录不能补写编号，请使用新的修订目录")
    previous=previous.resolve()
    lock_inputs(previous)
    verify_handoff_inputs(previous)
    def content_lock(folder):
        return {k:v for k,v in read(folder/"extraction.json").items() if k!="intake-v1"}
    require(content_lock(previous)==content_lock(work),"原始分片不一致，请按新课首编")
    by_id=practice_numbers(previous)
    used={n:k for k,n in by_id.items()}
    for q in read(previous/"course.json")["quiz_items"]:
        key=q["id"]
        if key.startswith("e_"):
            continue
        label=re.match(r"^.+?题　(?:原题|原创练习) ([0-9]+)(?:　| · )",q["source_ref"])
        require(label and re.fullmatch(r"q_[A-Za-z0-9_.:-]+",key),"上版普通练习缺少稳定编号")
        n=int(label.group(1))
        require(1<=n<=999999999 and used.get(n,key)==key and by_id.get(key,n)==n,"上版普通练习编号冲突")
        by_id[key]=n
        used[n]=key
    path=work/"practice-numbers.json"
    if path.exists() or path.is_symlink():
        require(practice_numbers(work)==by_id,"当前版本已有其他编号表，请使用独立修订目录")
    else:
        with path.open("x",encoding="utf8") as f:
            json.dump(by_id,f,sort_keys=True)
    return by_id


def compile_rows(work,index,pages,author,minimum,trial,expected_papers=2,previous=None):
    import validate_and_pack as vp
    from full_review import digest
    import check_links,check_answers
    from intake import load
    draft=Draft(index,pages,originals(work,index,pages),intake=load(work/"chunks",index))
    if previous is not None:
        draft.numbers=keep_numbering(work,previous)
        draft.practice=max(draft.numbers.values(),default=0)
    else:
        numbers=work/"practice-numbers.json"
        require(not numbers.exists() and not numbers.is_symlink(),"有编号表时必须用 --keep-numbering 核验上一版交接")
    paths=sorted((work/"rows").glob("*.txt"))
    require(paths and not (work/"rows").is_symlink(),"请先在 rows/ 编写 *.txt")
    course=vp.normalized(course_lint.parse(draft,paths,partial=trial,complete=True,work=work,mode="trial" if trial else "author"))
    stats=measure(course)
    print(json.dumps(stats))
    plan(course,assign=True)
    assets=vp.list_assets(work/"assets" if (work/"assets").is_dir() else None)
    for key,path in assets.items():
        with path.open("rb") as f:
            vp.image_signature(key,f.read(12))
    hashes={name:digest(path) for name,path in assets.items()}
    with tempfile.TemporaryDirectory(dir=work) as name:
        temp=Path(name)
        try:
            vp.check_course(course,assets,True)
            vp.check_recall_pairs(course)
            vp.check_resolved_answers(course)
        except vp.CourseError as err:
            if len(err.location)>1 and isinstance(err.location[1],int):
                group,i=err.location[:2]
                if group in course and 0<=i<len(course[group]):
                    print(draft.where.get(course[group][i]["id"]))
            raise
        figures=verify_images(course,draft,hashes,temp)
        flags=draft_risks(course,draft,figures)
        if trial and draft.originals.keys()-draft.used:
            flags["原题待录入"]=sorted(draft.originals.keys()-draft.used)
        coverage=method_coverage(course)
        for row in coverage:
            for gap in row["gaps"]:
                flags.setdefault(row["kind"]+gap,[]).append(row["id"])
        proof=draft.coverage
        if proof["review"]:
            flags["自测漏项或情境相近，逐项核对"]=[row["id"] for row in proof["review"]]
        brief(flags,work,draft,coverage,proof)
        require(not any(row["gaps"] for row in coverage),"专项学习未覆盖，请按 preflight.json 的 method_coverage 集中补齐")
        methods=format_plan(work,draft)
        rows,tasks,blind=prepare_answers(course,hashes,draft,methods,author)
        if not trial:
            unknown=set(methods)-tasks.keys()-{t["id"] for t in course["derivation_chains"]}
            require(not unknown,"格式依据引用不存在的任务或模板 "+str(sorted(unknown)[:8]))
        vp.require_papers(course,expected_papers)
        from exam_plan import check_plan
        excluded = check_plan(course,work/"chunks")
        missing = flags.get("按题目专题编号未覆盖",{})
        if missing and not any(set(ids)-excluded for ids in missing.values()):
            flags.pop("按题目专题编号未覆盖")
        gaps=minimum_gaps(stats,minimum)
        require(not gaps,"尚缺 "+json.dumps(gaps))
        if trial:
            print("试编结束，未输出签审文件")
            return
        require(author and author.strip(),"须提供编写者标识")
        require(not flags.keys() & {"配图依据重复","图判截取题解套话"},"配图五问需逐项核实，禁止复制和截取原句套话")
        require(not flags.keys() & {"须绑定计算模板","卷目独立需核对考点映射"},"核对计算轨和试卷覆盖后再首编")
        require(not any(k in flags for k in ("重复题干","按题目专题编号未覆盖","专题无普通练习","无独立练习关联","解析疑似改判","自测疑似改判","上下文依赖","自测依赖上下文")),"请先修复以上命中项")
        player=read(work/"player.json")
        vp.schema_check(vp.Draft7Validator({"$ref":"#/definitions/manifest/properties/player","definitions":vp.SCHEMA["definitions"]}),player,"player.json")
        vp.check_player({"player":player},course)
        dump(temp/"course.json",course)
        dump(temp/"format-plan.json",tasks)
        dump(temp/"blind.json",blind)
        dump(temp/"draft.json",rows)
        check_answers.verify(course,hashes,rows,seal=True)
        dump(temp/"answers.json",rows)
        dump(temp/"index-rows.json",draft.where)
        dump(temp/"risks.json",flags)
        with (temp/"review.tsv").open("w",encoding="utf-8-sig",newline="") as f:
            csv.writer(f,delimiter="\t").writerows([check_links.HEADER]+[r+["",""] for r in check_links.rows(course)])
        dump(temp/"lint-inputs.json",course_lint.contracts(draft))
        dump(temp/"handoff-inputs.json",handoff_inputs(work,temp))
        save(work,temp,sorted(x.name for x in temp.iterdir()))
        print(f"{len(rows)} 项待独立盲算，{len(figures)} 项配图判断待复核，审查栏均未签署")


def lock_inputs(work,create=False):
    from inspect_inputs import hashes,product_paths
    lock=work/"extraction.json"
    current=hashes(product_paths(work/"chunks"))
    if (create and (work/"chunks/intake.json").is_file()) or (
            not create and lock.is_file() and not lock.is_symlink() and "intake-v1" in read(lock)):
        current["intake-v1"]=1
    if create:
        with lock.open("x",encoding="utf8") as f:
            json.dump(current,f,ensure_ascii=False)
    else:
        require(lock.is_file() and not lock.is_symlink() and read(lock)==current,"提取快照缺失或分片、图像被改动")


def handoff(work,sources,minimum,expected_papers=2,html_template=None):
    """首编后串联原有校验和 PDF 导出，仅生成客观统计，不代签审查。"""
    import compile_batch, figure_review, check_answers, validate_and_pack as vp
    from full_review import digest
    verify_handoff_inputs(work)
    compile_batch.run(argparse.Namespace(work=work,merge=None,sources=sources,minimum=minimum,expected_papers=expected_papers))
    c=read(work/"course.json")
    course_lint.recheck(work,c)
    assets=vp.list_assets(work/"assets" if (work/"assets").is_dir() else None)
    hashes={k:digest(v) for k,v in assets.items()}
    path=work/"chunks"/"figures.json"
    figure_review.verify(c,hashes,path)
    evidence=read(path)
    require(not (work/"handoff.json").exists() and not (work/"handoff.json").is_symlink(),"拒绝覆盖交接文件")
    require(not repeated_evidence(evidence) and not clipped_evidence(c,evidence),"图判需要重新核实")
    data=measure(c)
    coverage=method_coverage(c)
    require(not any(row["gaps"] for row in coverage),"计算或伪代码专题缺少动手练习")
    data["methods"]={kind:sum(r["kind"]==kind for r in coverage) for kind in ("计算","伪代码","作图")}
    data.update(figures=len(evidence),assets=len(assets),blind=len(list(check_answers.tasks(c,hashes))))
    data["pending"]=["逐卡承接","图文检查","全课独立复审"]
    if data["blind"]:
        data["pending"].append("独立盲算与格式核实")
    import delivery
    template = html_template or delivery.local_player()
    data["delivery"]=delivery.preview(work,expected_papers,template)
    if data["papers"]:
        import export_papers,pypdfium2
        dest=work/"chunks"/"papers"
        require(not dest.is_symlink() and not dest.exists(),"已有试卷目录，不覆盖")
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            out=Path(tmp)/"papers"
            export_papers.render(c,assets,template,out)
            data["pdf_pages"]={}
            for f in sorted(out.glob("*.pdf")):
                with pypdfium2.PdfDocument(str(f)) as pdf:
                    require(len(pdf)>0 and all(590<width<602 and 835<height<850
                          for width,height in (pdf.get_page_size(i) for i in range(len(pdf)))),f.name+" 不是 A4 竖版")
                    data["pdf_pages"][f.name]=len(pdf)
            require(len(data["pdf_pages"])==2*data["papers"],"试卷和答案数量不符")
            out.rename(dest)
        data["delivery"]["pdf"]=["chunks/papers/"+name for name in data["pdf_pages"]]
        data["pending"].append("纸卷与独立答案逐页核对")
    with (work/"handoff.json").open("x",encoding="utf8") as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
    print("试用包和轻量网页已生成。handoff.json 仅供交接，待独立审查。"+json.dumps(data,ensure_ascii=False))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("work",type=Path)
    cli.add_argument("--sources",type=Path,required=True)
    stage=cli.add_mutually_exclusive_group(required=True)
    stage.add_argument("--prepare",action="store_true")
    stage.add_argument("--trial",action="store_true")
    stage.add_argument("--lint",action="store_true",help="汇总所有已写的章节和跨章规则，不生成交接或签审材料")
    stage.add_argument("--chapter",nargs="+",metavar="01.txt")
    stage.add_argument("--checkpoint",action="store_true",help="批量汇总章节问题，续跑仅处理发生变化的章和依赖项")
    stage.add_argument("--author")
    stage.add_argument("--resume-handoff",action="store_true",help="只恢复中断的导出，不重建课程及签审")
    cli.add_argument("--handoff",action="store_true",help="与 --author 一起使用，生成试用 .frev、带课 HTML、试卷及答案")
    cli.add_argument("--html-template",type=Path,help="本机可信通用播放器 FinalSprint.html")
    cli.add_argument("--expected-papers",type=int,default=2,help="完整课程默认两套，仅按用户明确指定的套数调整，明确免卷填 0")
    cli.add_argument("--keep-numbering",type=Path,metavar="旧工作目录",help="同课增补时只继承展示序号，首编不传")
    cli.add_argument("--minimum",nargs="+",default=[])
    args=cli.parse_args()
    require(not args.handoff or args.author,"--handoff 仅限 --author 首编")
    require(not args.keep_numbering or args.trial or args.author,"保留编号仅适用于同课试编或合稿")
    work=args.work.resolve()
    if args.resume_handoff:
        lock_inputs(work)
        import check_answers,validate_and_pack as vp
        from full_review import digest
        assets=vp.list_assets(work/"assets" if (work/"assets").is_dir() else None)
        content=read(work/"course.json")
        proof=read(work/"answers.json")
        checked=[dict(r) for r in proof]
        for r in checked:
            r.pop("fingerprint",None)
        check_answers.verify(content,{k:digest(v) for k,v in assets.items()},checked,seal=True)
        require(checked==proof,"验算清单已变更，不可恢复导出")
        return handoff(work,args.sources,args.minimum,args.expected_papers,args.html_template)
    if args.prepare:
        from inspect_inputs import inspect
        require(not (work/"chunks").exists(),"首编须使用新目录")
        inspect(args.sources.resolve(),work/"chunks",refresh=True)
        from intake import begin
        begin(work/"chunks")
    lock_inputs(work,args.prepare)
    index,pages=checked_pages(work,args.sources)
    if args.prepare:
        (work/"rows").mkdir(exist_ok=True)
        (work/"assets").mkdir(exist_ok=True)
        reading(work,index,pages)
    elif args.lint:
        from intake import load
        draft=Draft(index,pages,originals(work,index,pages),intake=load(work/"chunks",index))
        files=sorted((work/"rows").glob("*.txt"))
        require(files and not (work/"rows").is_symlink(),"需先提供章节稿")
        course_lint.parse(draft,files,partial=True,complete=True,work=work,mode="lint")
    elif args.checkpoint:
        from draft_checkpoints import check
        check(work,index,pages,chapter)
    elif args.chapter is not None:
        problems=[]
        findings=[]
        for name in dict.fromkeys(args.chapter):
            try:
                batch=[]
                chapter(work,index,pages,name,lint=batch)
            except (ValueError,OSError,KeyError,TypeError,IndexError) as err:
                problems.append(name+" "+str(err))
                if not any(r["severity"]=="error" for r in batch):
                    batch.append(course_lint.issue("FS001","error",name,str(err)))
            findings.extend(batch)
        course_lint.publish(work,findings,"chapter")
        if problems:
            raise ValueError("\n".join(problems))
    else:
        compile_rows(work,index,pages,args.author,args.minimum,args.trial,args.expected_papers,args.keep_numbering)
        if args.author:
            handoff(work,args.sources,args.minimum,args.expected_papers,args.html_template)


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,TypeError,IndexError,KeyError) as exc:
        sys.exit(str(exc))
