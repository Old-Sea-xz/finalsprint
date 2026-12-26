"""首编紧凑稿。只展开编写者给出的语义数据；不执行稿件，不生成审查结论。"""
import hashlib
import re
from pathlib import Path

import figure_review
from intake import focus_match
from source_questions import SOLUTION
from review_brief import GROUPS,code_task
from trace_math import expand

TYPES = {"单":"mcq_single","多":"mcq_multi","填":"cloze","简":"short_answer",
         "算":"calculation","码":"short_answer","画":"short_answer"}
SECTIONS={"单":"单项选择题","多":"多项选择题","填":"填空题","简":"简答题",
          "算":"计算题","码":"伪代码设计题","画":"作图题"}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def token(value):
    return hashlib.sha256(value.encode()).hexdigest()[:12]


def lines(path):
    require(not path.is_symlink(), "稿件不能是链接")
    for n,line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(),1):
        if line.strip() and not line.lstrip().startswith("#"):
            yield f"{path.name}:{n}", [x.strip().replace("↵","\n").replace("¦","|") for x in line.split("|")]


def location(pos, index, pages):
    m = re.fullmatch(r"(\d+):(\d+)(?:-(\d+))?",pos)
    require(m, f"出处需 文件号:页 或 文件号:起-止，收到 {pos}")
    i,a,b = map(int,[m[1],m[2],m[3] or m[2]])
    require(i in pages and 1<=a<=b<=len(pages[i]),"不存在的出处 "+pos)
    file = index[i-1]["source"]
    label = "段" if "section" in pages[i][a-1] else "页"
    return file, f"第{a}" + (f"–{b}" if b!=a else "") + label, pages[i][a-1:b]


def original_text(text):
    """只转义原题中有明确字面含义的美元符，不动公式或原件索引。"""
    return re.sub(r"""(?i)(['"‘“])\$(?=['"’”])|(\b(?:EQU|ORG)\s+)\$(?=\s*[-+]\s*\w)|"""
                  r"""(符号\s*)\$(?=\s*(?:表示|为))""",
                  lambda hit: hit[0][:-1]+r"\$", text)


def recall_points(text):
    return [item.replace(r"\~","~") for item in re.split(r"(?<!\\)~",text)]


def choice(text, qid, multi, explanation, preserve=False):
    items = [x.strip() for x in text.split("~")]
    answers = sum(x.startswith("*") for x in items)
    require(2<=len(items)<=26 and (2<=answers<len(items) if multi else answers==1), "选项数或星标数量错误，保留干扰项")
    plain = [x.removeprefix("*").strip() for x in items]
    require(all(plain) and len(plain)==len(set(plain)),"选项重复或空白")
    if preserve:
        require(not any(re.match(r"^[A-Z][.．、]\s*",x) for x in plain),"原题选项不用写字母")
        return original_choice([chr(i+65)+". "+item for i,item in enumerate(plain)],
                               "".join(chr(i+65) for i,s in enumerate(items) if s.startswith("*")),multi)
    require(not any(re.match(r"^[A-Z][.．、]\s*",x) or re.search(r"以上[都皆均]|上述各项|以上选项",x) for x in plain),
            "选项勿带字母或依赖排列顺序")
    require(not re.search(r"(?:选项?|答案[为是]?|正确项[为是]?)\s*[A-Z](?![a-zA-Z])|(?<![a-zA-Z0-9])[A-Z]\s*(?:项|选项|正确|错误|不正确|不对|对[。，、]|错[。，、]|[、，,和与]\s*[A-Z](?![a-zA-Z0-9]))",explanation),
            "选项会重排，请按内容解析")
    # 判断题按固定语义顺序，新拟选择题的其余选项仍正常打散。原题在上面保序。
    if set(plain)=={"正确","错误"}:
        order=[plain.index("正确"),plain.index("错误")]
    else:
        order = sorted(range(len(items)), key=lambda j:token(f"{qid}/{j}"))
    letters = [chr(i+65) for i,j in enumerate(order) if items[j].startswith("*")]
    return [chr(i+65)+". "+plain[j] for i,j in enumerate(order)], letters if multi else letters[0]


def original_choice(options,answer,multi):
    """原卷保持字母和顺序，拒绝不存在的答案、重复选项、题型不符。"""
    plain=[x[3:].strip() for x in options]
    require(2<=len(plain)<=26 and all(plain) and len(set(plain))==len(plain),"原题选项数不符、重复或空白")
    require(all(opt.startswith(chr(i+65)+". ") for i,opt in enumerate(options)),"原题选项次序异常")
    require(answer and all(ch in {item[0] for item in options} for ch in answer)
            and len(set(answer))==len(answer) and (2<=len(answer)<len(options) if multi else len(answer)==1),
            "原题答案应为选项字母，单选如 B，多选如 AC")
    return options,sorted(answer) if multi else answer


def judgement(text):
    """5 位均由作者明示。仅可把前三问全否、后两问全是简写成 N。"""
    if text.startswith("N"):
        text = "00011"+text[1:]
    bits, _, substitute = text.partition("⇒")
    reason = bits[5:].strip()
    require(re.fullmatch("[01]{3}11",bits[:5]) and figure_review.evidence(reason),
            "配图五问需显式 N 或三位01加11，及至少6字依据")
    level = "必须" if bits[0]=="1" else "建议" if "1" in bits[1:3] else "无需"
    return {"等级":level,"依据":reason,**dict(zip(figure_review.QUESTIONS,[c=="1" for c in bits[:5]])),
            **({"替代说明":substitute} if substitute else {})}


class Draft:
    def __init__(self,index,pages,originals=None,*,paper_context=None,intake=None):
        self.intake = intake or {}
        self.excluded_files = set(self.intake.get("past_files", [])) if self.intake.get("past")!="comparable" else set()
        self.available = {i for group in self.intake.get("scope", {}).values() for i in group}
        self.index, self.pages = index,pages
        self.course = {k:[] for k in GROUPS}
        self.cards, self.figures, self.media, self.where = {}, {}, {}, {}
        self.examples = {}
        self.practice = 0
        self.numbers = {}
        self.originals = originals or {}
        self.used = set()
        self.step_positions = {}
        self.unit_sources = {}
        self.terms = {}
        self.declared = {}
        self.origins = set()
        self.traces = {}
        self.trace_inputs = []
        self.paper_types = {}
        # 分章预检可从其他章只带入实际单元的标题和归属，正式编译不使用此入口。
        self.catalog_available=paper_context is not None
        self.paper_context=paper_context or {}
        self.external_paper_ids=set()

    def paper_card(self,uid):
        return self.cards[uid] if uid in self.cards else self.paper_context[uid]

    def ref(self,pos,notice=False):
        result=location(pos,self.index,self.pages)
        require(int(pos.split(":")[0]) not in self.excluded_files,"本次已排除往年试卷 "+pos)
        require(not self.intake or notice or int(pos.split(":")[0]) in self.available,"引用超出本次确认范围 "+pos)
        return result

    def add(self,group,obj):
        uid = obj["id"]
        require(uid not in self.where, "编号重复 "+uid)
        self.where[uid]=self.at
        self.course[group].append(obj)
        return obj

    def read_all(self,files,partial=False):
        errors=[]
        invalid_units=set()
        affected_papers=set()
        for path in files:
            self.node=self.card=self.quiz=self.paper=self.section=None
            previous=None
            skip_unit=False
            for self.at, cells in lines(path):
                if cells[0] in ("N","U","P"):
                    skip_unit=False
                elif skip_unit:
                    continue
                if (cells[0]=="E" and len(cells)>1 and self.paper and cells[1]
                        and cells[1] not in self.cards and cells[1] not in self.paper_context):
                    # 先修失效的来源，再核查缺失的关联卷题及其分值。
                    if cells[1] not in invalid_units:
                        errors.append(f"{self.at} 单元 {cells[1]} 缺失或格式有误，请先检查 U 行")
                    affected_papers.add(self.paper["id"])
                    previous=None
                    continue
                try:
                    require(all(x.strip() for x in cells),"字段不能为空")
                    if cells[0]=="F":
                        require(previous in ("Q","J","R"),"F 须紧跟同文件的普通题 Q、J 或 R")
                    self.line(cells[0],cells[1:])
                    previous=cells[0]
                except (ValueError,TypeError,KeyError,IndexError,AttributeError) as e:
                    previous=None
                    if cells[0]=="U":
                        # 无效单元后面的行不能串到上一个单元，也不要重复报告空对象。
                        self.card=self.quiz=None
                        skip_unit=True
                        if len(cells)>1:
                            invalid_units.add(cells[1])
                    errors.append(f"{self.at} {cells[0]} {str(e)[:130]}")
        if not self.course["mock_papers"]:
            del self.course["mock_papers"]
        else:
            for paper in self.course["mock_papers"]:
                if paper["id"] in affected_papers:
                    continue
                try:
                    self.sections(paper)
                except ValueError as exc:
                    errors.append(self.where[paper["id"]]+" "+str(exc))
        from goal_checks import obligations
        papers={q["quiz_id"] for p in self.course.get("mock_papers",[]) for q in p["questions"]}
        for uid,c in self.cards.items():
            if not all(k in c["lesson"] for k in ("question","principle","example","boundary")):
                errors.append(f"{self.where[uid]} 缺 L 行")
            if not c["lesson"]["goals"] or not set(c["lesson"]["quiz_ids"])-papers:
                errors.append(f"{self.where[uid]} 缺自测或练习，模拟题不能充当普通练习")
            for goal in c["lesson"]["goals"]:
                key=c["check_ids"][goal["action"]]
                if key in self.declared:
                    try:
                        self.terms[key]=obligations(self.declared[key],goal,c)
                    except ValueError as err:
                        errors.append(f"{self.where[key]} {err}")
            if "steps" in c and (not 3<=len(c["steps"])<=5 or not c["trigger_signals"]):
                errors.append(f"{self.where[uid]} 模板需触发信号和3至5步")
            if "dimensions" in c and not c["dimensions"]:
                errors.append(f"{self.where[uid]} 缺辨析维度")
        unused=self.originals.keys()-self.used
        if not partial and unused:
            errors.append(f"原题尚缺 {len(unused)} 项："+", ".join(sorted(unused)[:12]))
        if errors:
            if len(errors)>10:
                grouped={}
                for err in errors:
                    place,_,reason=err.partition(" ")
                    grouped.setdefault(reason,[]).append(place)
                errors=[f"{','.join(where)} {why}" for why,where in grouped.items()]
            raise ValueError("\n".join(errors))
        return self.course

    def sections(self,paper):
        """仅显式选择按题型时重排，保留同类题的作者顺序、分值与稳定 ID。"""
        entries=paper["questions"]
        require(entries and sum(q["points"] for q in entries)==paper["total"],"空卷或分值合计错误")
        groups={}
        if any(q["section"]=="按题型" for q in entries):
            require(all(q["section"]=="按题型" for q in entries),"按题型与手工分区不可混用")
            lookup={q["id"]:q for q in self.course["quiz_items"]}
            for q in entries:
                groups.setdefault(self.paper_types[q["quiz_id"]],[]).append(q)
            entries.clear()
            for no,typ in enumerate(k for k in SECTIONS if k in groups):
                part=groups[typ]
                total=sum(q["points"] for q in part)
                title=f"{'一二三四五六七'[no]}、{SECTIONS[typ]}（共 {total} 分）"
                for q in part:
                    q["section"]=title
                    entries.append(q)
                    quiz=lookup[q["quiz_id"]]
                    origin=quiz["source_ref"].split(" · ",1)[1]
                    quiz["source_ref"]=f'模拟卷 {paper["title"]} 第{len(entries)}题 · {origin}'
            return
        for q in entries:
            groups.setdefault(q["section"],[]).append(q)
        for title,part in groups.items():
            marks=re.search(r"共\s*(\d+)\s*分",title)
            each=re.search(r"每(?:小)?题\s*(\d+)\s*分",title)
            require(not marks or int(marks[1])==sum(q["points"] for q in part),title+" 小计不符")
            require(not each or all(q["points"]==int(each[1]) for q in part),title+" 单题分值不符")
            kinds={label:typ for typ,label in SECTIONS.items()}
            kinds.update({"单选题":"单","多选题":"多","伪代码题":"码","绘图题":"画","判断题":"判断"})
            labels={typ for label,typ in kinds.items() if label in title}
            if len(labels)==1 and "判断" not in labels and not re.search("综合|混合|与|和|及",title):
                require(all(self.paper_types[q["quiz_id"]] in labels for q in part),title+" 题型不符，请按题型分区")

    def line(self,tag,v):
        source=options=None
        mode=tag
        if tag in ("R","J"):
            require(self.card and not self.paper,"原题归入当前单元，不能替代原创模拟题")
            if tag=="R":
                key,style,answer,explanation,front,back=v
                require(key in self.originals and key not in self.used,"原题未识别或重复 "+key)
                item=self.originals[key]
                pos=f"{item['source']}:{item['start']}-{item['end']}"
                label,stem=item["label"],original_text(item["stem"])
                options=[original_text(s) for s in item["options"]] if "options" in item else None
                require(style.split("@")[0] in tuple(item["styles"]),"原题题型不符 "+key)
                self.used.add(key)
            else:
                pos,label,style,stem,answer,explanation,front,back=v
                require(len(label)<=60 and "@[" not in label and not SOLUTION.search(label)
                        and not re.search(r"答案|解析|正确选项|参考解法|(?:答|解)\s*[:：=]|选(?:择|项)?\s*[A-Z](?![A-Z])",label),
                        "原题标识只写卷别、题号等，不可附答案")
            file,loc,_=self.ref(pos)
            source=f"{Path(file).stem} {loc} {label}"
            tag,v="Q",[style,stem,answer,explanation,front,back]
        if tag in ("Q","E"):
            offset=3 if tag=="E" else 0
            problems=[]
            if len(v)!=6+offset:
                problems.append("题型、题干、答案、解析后需两栏：|题面图判|解析图判")
            if len(v)>offset and v[offset].endswith("@记"):
                if v[offset].split("@",1)[0] not in ("单","多","填","简"):
                    problems.append("仅识记、辨析类单多填简题可标 @记")
                if any("@[" in x for x in v):
                    problems.append("有运算指令的题目不能标 @记")
            if len(v)>=3+offset and options is None and v[offset].split("@")[0] in ("单","多"):
                typ=v[offset].split("@")[0]
                stars=sum(part.strip().startswith("*") for part in v[2+offset].split("~"))
                if typ=="单" and stars!=1 or typ=="多" and stars<2:
                    problems.append("正确选项前须星标，单选恰好1个，多选至少2个")
            require(not problems,"。".join(problems))
        # 只允许在作答侧调用，禁止自动把推演写进题干或选项。
        for i,cell in enumerate(v):
            if "@[" not in cell:
                continue
            if tag=="L" and i==2:
                require("⇒" in cell and "@[" not in cell.partition("⇒")[0],"运算须放在例题⇒后")
            elif tag in ("Q","E"):
                offset=3 if tag=="E" else 0
                require(i-offset==3 or (i-offset==2 and v[offset][0] not in ("单","多")),"仅可展开作答过程")
            else:
                require(tag=="G" and i==3,"仅可展开作答过程")
            if tag=="E":
                require(self.paper_card(v[0])["track"]=="compute" or "@" in v[3],"卷中运算须绑定模板")
            else:
                require(self.card["track"]=="compute" or (tag=="Q" and "@" in v[0]),"运算题须绑定模板")
            for expr in re.findall(r"@\[([^\[\]\n]+)\]",cell):
                prompt={"L":2, "G":2, "Q":1, "E":4}[tag]
                self.trace_inputs.append((self.at,v[prompt].partition("⇒")[0],expr))
                self.traces.setdefault(" ".join(expr.split()),set()).add(self.at)
            v[i]=expand(cell)
        if tag=="N":
            uid,title,focus=v
            self.node=self.add("outline_nodes",dict(id=uid,parent_id=None,order=len(self.course["outline_nodes"])+1,
                    title=title,focus=focus,priority="mid"))
            self.card=self.quiz=self.paper=None
        elif tag in ("H","F"):
            pos,quote=v
            file,loc,pages=self.ref(pos,notice=True)
            require(len(pages)==1 and "".join(quote.split()) in "".join(pages[0]["text"].split()),"教师原话和原页不符")
            if tag=="H":
                require(not self.intake.get("focus"),"已指定原题文件为重点，不能扩大到整个专题")
                self.node["priority"]="high"
                self.node.setdefault("teacher_quotes",[]).append(dict(quote=quote,source=file,page=int(pos.split(":")[1].split("-")[0])))
            else:
                require(not self.intake.get("focus"),"已按文件号绑定重点，不能另加 F")
                require(self.quiz and not self.paper and "teacher_focus" not in self.quiz,"仅每道普通题可有一条教师重点")
                self.quiz["teacher_focus"]=dict(quote=quote,source=file+" "+loc)
        elif tag=="U":
            uid,kind,title,pos,pre,why,prompt,recall=v
            require(kind in ("概念","机制","算法","辨析","操作","综合应用"),"无效单元类型 "+kind)
            require(self.node is not None and not self.paper,"须先写专题")
            refs = [self.ref(ref) for ref in pos.split(",")]
            self.unit_sources[uid] = pos.split(",")
            source = "、".join(Path(file).stem+" "+page for file,page,_ in refs)
            seq=dict(requires=[] if pre=="-" else pre.split(","),reason=why,source_order=len(self.cards)+1)
            lesson=dict(stage=self.node["title"],kind=kind,goals=[],quiz_ids=[])
            card=dict(id=uid,node_id=self.node["id"],source_ref=source,sequence=seq,recall=recall_points(recall),
                      prompt=prompt,check_ids={},track="memory",lesson=lesson)
            if kind=="算法":
                card.update(track="compute",title=title,steps=[],trigger_signals=[])
                group="derivation_chains"
            elif kind=="辨析":
                card.update(title=title,summary=card["recall"][0],dimensions=[])
                group="contrast_matrices"
            else:
                card.update(term=title,definition="\n".join(card["recall"]))
                group="concept_cards"
            self.card=self.cards[uid]=self.add(group,card)
            self.quiz=None
        elif tag=="L":
            question,principle,example,boundary,fig=v
            cid=self.card["id"]
            require("question" not in self.card["lesson"],"重复讲解")
            if self.card["track"]=="compute":
                problem,mark,solution=example.partition("⇒")
                require(mark and problem.strip() and solution.strip(),"算法例题需 题面⇒作答，供盲算")
                self.examples[cid]=problem.strip()
                example=problem+"\n"+solution
            self.card["lesson"].update(question=question,principle=principle,example=example,boundary=boundary)
            self.figures["讲解/"+cid]=judgement(fig)
        elif tag=="G":
            require(len(v) in (5,6),"G 需动作、判据、自测、解答、图判，可追加一栏考点，以 ~ 分隔")
            action,criterion,check,answer,fig=v[:5]
            require(not SOLUTION.search(check),"自测题面包含答案提示")
            require(action not in self.card["check_ids"],"目标动作重复")
            uid="g_"+self.card["id"]+"_"+token(action)
            self.card["check_ids"][action]=uid
            self.where[uid]=self.at
            goal=dict(action=action,criterion=criterion,check=check,answer=answer)
            if len(v)==6:
                self.declared[uid]=v[5]
            self.card["lesson"]["goals"].append(goal)
            self.figures["自测/"+uid]=judgement(fig)
        elif tag=="D":
            require(len(v)>=5 and len(v)%2==1,"同维度至少两组 名称|区别")
            self.card["dimensions"].append(dict(heading=v[0],items=[dict(name=a,diff_point=b) for a,b in zip(v[1::2],v[2::2])]))
        elif tag=="T":
            require(not self.card["trigger_signals"],"重复信号")
            self.card["trigger_signals"]=v[0].split("~")
            require(len(v) in (1,2),"触发信号|可选伪代码")
            if len(v)==2:
                self.card["pseudocode"]=v[1]
        elif tag=="S":
            label,rule,trap=v
            steps=self.card["steps"]
            self.step_positions[(self.card["id"],len(steps)+1)]=self.at
            steps.append(dict(step_no=len(steps)+1,label=label,formula_or_rule=rule,trap_note=trap))
        elif tag=="Q":
            require(not self.paper,"模拟卷用 E 行")
            self.question(self.card,*v,source=source,options=options)
            if source and self.intake:
                self.quiz["origin_file"]=int(pos.split(":")[0])
            focus=self.intake.get("focus")
            key=focus_match(self.quiz,focus,self.index,mode) if source and focus else None
            if source:
                origin=(file,key if isinstance(key,tuple) else re.sub(r"\s+","",label).casefold())
                require(origin not in self.origins,"原题卷别和题号重复 "+label)
                self.origins.add(origin)
            if key is not None:
                self.quiz["teacher_focus"]=dict(quote=focus["quote"],source=focus["source"])
        elif tag=="P":
            uid,title,minutes,total,basis=v
            self.paper=self.add("mock_papers",dict(id=uid,title=title,minutes=int(minutes),total=int(total),basis=basis,questions=[]))
            self.quiz=self.card=self.node=self.section=None
        elif tag=="B":
            self.section,=v
        elif tag=="E":
            cid,points,variation,*rest=v
            require(self.paper and self.section,"先写 P、B")
            self.question(self.paper_card(cid),*rest)
            if cid not in self.cards:
                self.external_paper_ids.add(self.quiz["id"])
            self.paper_types[self.quiz["id"]]=rest[0].split("@")[0]
            self.paper["questions"].append(dict(quiz_id=self.quiz["id"],points=int(points),variation=variation,section=self.section))
        elif tag=="I":
            kind,path,caption,source,where=v
            require(kind in ("讲解","题面","解析"),"图片归属无效")
            target=self.card if kind=="讲解" else self.quiz
            role={"讲解":"讲解图","题面":"题图","解析":"答案图"}[kind]
            target.setdefault("solution_images" if kind=="解析" else "images",[]).append(dict(path=path,caption=caption))
            self.media.setdefault(kind+"/"+target["id"],{})[path]={"用途":role,"来源":source,"定位":where}
        else:
            raise ValueError("未知行类型")

    def question(self,card,style,stem,answer,explanation,front,back,source=None,options=None):
        typ,sep,linked=style.partition("@")
        require(typ not in ("简","算") or not code_task(stem),"写、改或跟踪伪代码的主观题须使用码并绑定代码模板")
        require(not any(SOLUTION.search(x) for x in [stem,*(options or []),*([answer] if typ in ("单","多") else [])]),"题面或选项含答案提示，请拆分题面和解答")
        require(not sep or linked.strip(),"模板编号不能为空")
        if linked=="记":
            linked=""
        elif not linked and (typ in ("算","码") or card["track"]=="compute"):
            require(card["track"]=="compute","记忆单元中的计算或伪代码题须用 @模板ID")
            linked=card["id"]
        qid=("e_"+self.paper["id"] if self.paper else "q")+"_"+card["id"]+"_"+token(stem)
        quiz=dict(id=qid,node_id=card["node_id"],track="compute" if linked else "memory",q_type=TYPES[typ],
                  stem=stem,answer=answer,explanation=explanation)
        if typ in ("单","多"):
            quiz["options"],quiz["answer"]=(original_choice(options,answer,typ=="多") if options
                                           else choice(answer,qid,typ=="多",explanation,preserve=bool(source)))
        if typ=="码":
            quiz["task_kind"]="pseudocode"
        if typ=="画":
            quiz["drawing"]=True
        if linked:
            quiz["linked_template_id"]=linked
        if self.paper:
            label=f'模拟卷 {self.paper["title"]} 第{len(self.paper["questions"])+1}题'
        else:
            number=self.numbers.get(qid)
            if number is None:
                require(self.practice<999999999,"普通练习序号超过上限")
                self.practice+=1
                number=self.practice
            origin="原题" if source else "原创练习"
            label={"单":"单选","多":"多选","简":"简答","填":"填空","算":"计算","码":"伪代码","画":"作图"}[typ]+f'题　{origin} {number:03d}'
            if not source:
                label+='　'+(card.get("term") or card["title"])
        quiz["source_ref"]=label+" · "+(source or card["source_ref"])
        self.quiz=self.add("quiz_items",quiz)
        card["lesson"]["quiz_ids"].append(qid)
        self.figures["题面/"+qid]=judgement(front)
        self.figures["解析/"+qid]=judgement(back)
