"""首编稿静态检查。error 阻断交接，warning 仅供定位，不能据此替代独立复核。"""
from hashlib import sha256
from pathlib import Path
import json
import re
import tempfile
from decimal import Decimal

from goal_checks import audit, fold, signature, similar_tasks

# 通用的先后次序只在相同的边界条件下比较。只检查公共提示，不改写各道题指定的规则。
def boundary(s):
    s = re.sub(r"\s+", "", s)
    if not re.search(r"片末|片尾|片边界|同时|同刻", s) or re.search(r"按(?:本题|题目|题干)约定",s):
        return None
    new = r"(?:新到(?:达)?(?:进程|者)?|(?:到达|到达的)者)"
    old = r"(?:旧(?:项|进程)|未完(?:成)?(?:进程|者)|回队者)"
    a = bool(re.search(new+r"(?:优先|先入|先排|排在"+old+r"之?前)",s))
    b = bool(re.search(old+r"(?:优先|先回|先入|先排)|"+new+r"排在"+old+r"之?后|先将"+old+r"回队",s))
    return a if a!=b else None


def issue(rule, severity, at, message, key=""):
    return dict(rule=rule,severity=severity,at=at,message=message,item=key)


def diagnostic(text):
    at,sep,reason=text.partition(" ")
    if not sep or not re.fullmatch(r".+:\d+(?:,.+:\d+)*",at):
        at,reason="rows/",text
    rules=[("FS101","考点未闭合|目标明确要求|自测考点"),("FS104","缺自测或练习"),
           ("FS201","出处|范围|往年"),("FS202","重点|教师"),("FS301","模板|伪代码|触发"),
           ("FS401","卷|题型|分区"),("FS105","答案提示|题面或选项")]
    code=next((k for k,p in rules if re.search(p,reason)),"FS001")
    return issue(code,"error",at,reason)


def expand_equal_points(text):
    """只接受有明确分隔符的并列标分，避免猜测“每项”的基数。"""
    def convert(m):
        labels=m[1].split("、")
        if len(labels)!=len(set(labels)) or any(re.search(r"和|与|或|及|每|等|各",s) for s in labels):
            return m[0]
        return ",".join(label+"("+m[2]+"分)" for label in labels)
    return re.sub(r"(?:^|(?<=[,。;:↵]))\s*([\w-]{1,14}(?:、[\w-]{1,14}){1,18})各(?:得|计)?\s*(\d{1,4}(?:\.\d{1,2})?)\s*分(?=\s*[,。;↵]|$)",convert,text)


def excess_tier(text,total):
    """多选互斥给分只能逐档比较，不参与加法。"""
    scores=re.findall(r"(?:全对|全选正确|全部正确|全部选对|漏选|部分正确|少选|错选)(?:且无错选)?\s*(?:得|给|计|为|[（(：:])?\s*(\d{1,4}(?:\.\d{1,2})?)\s*分",text)
    return next((s for s in scores if Decimal(s)>total),None)


def endpoint_rule(text):
    # 同时出现正反两种约定的对比讲解不推定默认值。
    ends=r"(?:首末|首尾|起止|两端)(?:[一-龥]{0,4}点|端点)?"
    signs=set()
    for clause in affirmative(text):
        if re.search(r"(?:不含|不计入|不包括)"+ends+"|"+ends+r"(?:都|均|皆)?(?:不含|不计入|不计算|不包括|排除|舍去)",clause):
            signs.add(False)
        elif re.search(r"(?:含|包括|计入)"+ends+"|"+ends+r"(?:都|均|皆)?(?:计入|包含|要计|计数|计作)",clause):
            signs.add(True)
    return next(iter(signs)) if len(signs)==1 else None


def parameter_gap(criterion,answer):
    # 判据说明了参数整体变化时，静态分类未必能代替变化规律。
    if re.search(r"(?:参数影响|参数变化)",criterion):
        return not re.search(r"(增大|减小|提高|降低|变大|变小|过强|过小|过大).{0,10}(振荡|变弱|变强|增大|稳定|加剧|降低|减小|变快|变慢|削弱|增强|漂移|响应)",answer)
    if re.search(r"(?:从|由).{0,12}(?:增大|减小|降低|提高|变为|升高|增加|减少|降至|升至|变大|变小).{0,16}(?:影响|结果|如何|变化)",criterion):
        return not re.search(r"(?:若|当|由|从|则|变成|变为|不变|变大|变小|越|增大|减小|提高|降低|转为|不再|增加|减少|导致|变换为|随)",answer)
    return False


def marked_points(answer):
    """只核算同一栏内可直接相加的标分。互斥得分档、任选或系数不能相加。"""
    text=expand_equal_points(fold(answer))
    # “门限至多为 5 毫秒”描述题目条件，只有限制得分或作答项数时才跳过求和。
    capped = r"(?:至多|最多)\s*(?:可|为|是)?\s*(?:得|给|计|选|取|答|列|写|[零一二两三四五六七八九十百\d.]+\s*(?:分(?!钟|之)|项|点|条|个|例))"
    if re.search(capped,text) or re.search(r"任选|酌情|互斥|分档|各档|档次|择一|漏选|少选|错选|答错|多选错|全对|全选正确|\(\s*0\s*分\s*\)|[)]\s*或|(?:各|每[个项点步]?|扣)\s*\d+(?:\.\d+)?\s*分",text):
        return None
    value=r"(?<![\d.])(\d{1,4}(?:\.\d{1,2})?)\s*分"
    rubric=re.search(r"(?:评分(?:标准|细则|要点|办法)|给分标准|分值分配|采分点)(?:如下)?\s*[:。]?",text)
    marked=re.search(r"\(\s*(?:[\u4e00-\u9fff]{1,12}\s*)?"+value+r"\s*\)",text)
    if not marked and not rubric:
        return None
    if rubric and not marked:
        text=text[rubric.end():]
    values=[]
    for m in re.finditer(value,text):
        before=text[max(0,m.start()-28):m.start()].rstrip()
        after=text[m.end():].lstrip()
        if after and after[0] not in "),。;、!↵":
            continue  # 分钟、分之一等不是分值。
        if re.search(r"(?:满分|小计|总分|合计|累计|总计|总共|共计|(?:本|此|该|整)题共|一共)(?:为|是|有|[:=])?\s*$",before):
            continue
        if before.endswith("共"):
            # 有上下文的括号说明“（按顺序，共4分）”是单项，其余“以上两项共…”属于汇总。
            group=before.rpartition("(")
            part=re.split(r"[,。;:()↵]",before)[-1].strip()
            if re.search(r"以上|上述|合计|小计|前述|前[一二两三四五六七八九十\d]+[项点步]|全卷|全题|本题|该题|整题",part):
                continue
            # “列举两个例子共2分”有自己的评分对象。“，共2分”只是前文小计。
            if part=="共" and not (group[1] and ")" not in group[2] and after.startswith(")")
                                  and group[2].strip()!="共" and not re.search(r"以上|上述",group[2])):
                continue
        if re.search(r"(?:通过线|及格线|分数线|成绩|得分率|原分数|门槛|阈值|门限|达到|低于|高于|超过|至少|考了)(?:为|是|设为|[:=])?\s*$",before):
            continue
        values.append(Decimal(m[1]))
    return sum(values) if len(values)>1 else None


def check_trace(at,prompt,expr):
    # 从题面和运算指令各取一次条件。只有题面给出明确数字或顺序才比较。
    parts=expr.split()
    if not parts or parts[0] not in ("RR","RRold","FCFS","SJF","HRRN","SRT"):
        return []
    kind,args=parts[0],parts[1:]
    if not args:
        return []
    problems=[]
    if kind in ("RR","RRold"):
        order=boundary(prompt)
        if order is not None and order!=(kind=="RR"):
            problems.append("片末入队顺序与推演不符，按题干选 RR（新到先入）或 RRold（旧项先回）")
        size=re.search(r"(?:时间片(?:长度|大小)?|片长)\s*(?:为|是|=)?\s*(\d{1,12})(?![\d./])",prompt)
        if size and args[0].isdecimal() and int(size[1])!=int(args[0]):
            problems.append("片长与推演参数不符，核对 "+size[1]+" 与 "+args[0])
        args=args[1:]
    pairs=re.findall(r"(?<![\d./])(\d+)\s*[/／]\s*(\d+)(?![\d./])",prompt)
    if len(pairs)>=2 and re.search("到达|服务",prompt):
        values=[a+"/"+b for a,b in pairs]
        if values!=args:
            problems.append("题面到达/服务时间表与推演输入不一致，逐进程核对数量、数值和次序")
    return [issue("FS305","error",at,p) for p in problems]


# 只用实际选中的选项作肯定断言。反向设问、警示文字和对照例子不能据此判错。
def assertions(q):
    kind=q["q_type"]
    if not kind.startswith("mcq_"):
        return []
    if re.search(r"不正确|错误|不成立|不属于|不符合|有误|不恰当|不可|不能|不应|不适用|不合适|例外|不合理|不对|是错的|有错|不准确|不妥|不可能",q["stem"]):
        return []
    return [s[3:] for s in q["options"] if s[0] in q["answer"]]


def affirmative(s):
    for phrase in re.split(r"[。；;！？\n]",fold(s)):
        if not re.search(r"错误|不要|不能|不应|切勿|不可|避免|切忌|误认为|误以为|若只|反例|而非|并非",phrase):
            yield phrase


def magnitude(s):
    """抽取明确的逐项取模、合计后取模或带符号求和。混合表述留给人工核对。"""
    modes=set()
    for p in affirmative(s):
        if re.search(r"(?:逐|每|各|分别|单个).{0,18}绝对(?:值|误差|偏差|差).{0,12}(?:相加|加总|累加|之和|求和|合计)",p):
            modes.add("逐项取绝对值再求和")
        if re.search(r"(?:相加|汇总|合计|求和|总和|之和|加总|累加).{0,12}(?:取|求|的)绝对值",p):
            modes.add("先求和再取绝对值")
        elif re.search(r"(?:带符号|有符号|带正负号).{0,12}(?:之和|相加|求和|合计|累加)",p):
            modes.add("带符号求和")
    return next(iter(modes)) if len(modes)==1 else None


EQUALITY=re.compile(
    r"(?:恰好(?:等于|为|是)?|刚好(?:等于|为|是)?|正好(?:等于|为|是)?|(?<![大小高低不非])等于|"
    r"不[低高小大]于|不超过|不少于|不多于|达到|≤|<=|≥|>=)"
    r"\s*(\d+(?:\.\d+)?)\s*([a-z%]+|(?:毫|微|纳|千|厘)?[秒米克瓦安伏度]|分钟|小时|[件个次份人元分项天箱台笔张组])?")
ACTIONS=[
    ("扣费",r"免扣|不扣|免收|免费|不计费|免计|不收费|(?:扣款|收费|计费|费用|应付).{0,6}(?:为零|为?0(?![\d.]))",
     r"扣款|扣费|要扣|收取|收费|计费|需付|要付|应付"),
    ("达标",r"不达标|不通过|不合格|未通过|未达标|不及格",r"达标|通过|合格|及格"),
    ("触发",r"不触发|不启动|不报警|不告警",r"触发|启动|报警|告警"),
    ("保留",r"不保留|丢弃|舍弃|抛弃|剔除|滤除|排除|拒绝|不接收|不纳入|不计入",r"保留|接收|纳入|计入|接受")]


def thresholds(s):
    """仅比较同一数值及同一单位下的包含端点和等号结论。"""
    result={}
    for phrase in affirmative(s):
        for m in EQUALITY.finditer(phrase):
            outcome=phrase[m.end():m.end()+80].replace(" ","")
            outcome=re.sub(r"^(?:时|的情况(?:下)?|则|就|也)?[,、]","",outcome).split(",")[0]
            for label,no,yes in ACTIONS:
                value=False if re.search(no,outcome) else True if re.search(yes,outcome) else None
                if value is not None:
                    key=(m[1]+(m[2] or ""),label)
                    result.setdefault(key,set()).add(value)
    return {k:next(iter(values)) for k,values in result.items() if len(values)==1}


def check_statements(c,by_id,add,steps):
    lesson=c["lesson"]
    basis="。".join([*c["recall"],lesson["principle"]])
    absolute=magnitude(basis)
    limits=thresholds(basis)
    endpoints=endpoint_rule("。".join([basis,*c.get("trigger_signals",[])]))
    items=[]
    for step in c.get("steps",[]):
        at=steps.get((c["id"],step["step_no"]))
        actual=endpoint_rule(step["formula_or_rule"])
        if actual is not None and endpoints is not None and actual!=endpoints:
            add("FS301",c["id"],"步骤与讲解对首末端点是否计入的约定相反，请核对计数公式及例题",at=at)
        items.append((c["id"],at,step["formula_or_rule"],step["trap_note"]))
    step_limits=thresholds("。".join(s["formula_or_rule"] for s in c.get("steps",[])))
    for key in lesson["quiz_ids"]:
        q=by_id[key]
        for opt in assertions(q):
            items.append((key,None,opt,q["explanation"]))
    for key,at,statement,context in items:
        expected=absolute or magnitude(context)
        actual=magnitude(statement)
        if expected and actual and expected!=actual:
            add("FS302",key,f"发现“{actual}”，与必背、原理或解析中的“{expected}”不一致。核对正负抵消及求和顺序",at=at)
        got=thresholds(statement)
        if got:
            details=thresholds(context)
            hints=details.copy()
            if key!=c["id"]:
                stem=by_id[key]["stem"]
                local=thresholds(stem)
                if not re.search(r"特别约定|临时规定|改用|改为|改成|单独采用|特殊模式|严格[大小]于",stem):
                    hints={**step_limits,**hints,**limits}
                hints.update(local)  # 题面有明确边界就按题意，不套用讲解的通用约定。
            else:
                hints.update(limits)
            for (number,action),value in got.items():
                if (number,action) in hints and hints[(number,action)]!=value:
                    add("FS301",key,f"等于 {number} 时是否{action}与题干或讲解不一致，请核对端点是否包含",at=at)
                elif (number,action) in details and details[(number,action)]!=value:
                    add("FS301",key,f"等于 {number} 时是否{action}与解析或提醒不一致，请复核所用条件",at=at)


def numeric_shape(prompt):
    """保留运算、对象和限定词，只有数字变化的长题面交给审读。"""
    skeleton,n=re.subn(r"\d+(?:\.\d+)?","#",prompt)
    return skeleton if n and len(re.sub(r"\W","",skeleton))>=(6 if n>=2 else 12) else None


def prompt_index(draft):
    exams={r["quiz_id"] for p in draft.course.get("mock_papers",[]) for r in p["questions"]}
    rows=[]
    def record(key,role,value):
        prompt=fold(value)
        skeleton=numeric_shape(prompt) if role!="G" else None
        rows.append([key,draft.where[key],role,sha256(prompt.encode()).hexdigest(),
                     sha256(skeleton.encode()).hexdigest() if skeleton else None])
    for q in draft.course["quiz_items"]:
        record(q["id"],"E" if q["id"] in exams else "Q",q["stem"])
    for card in draft.cards.values():
        for goal in card["lesson"]["goals"]:
            record(card["check_ids"][goal["action"]],"G",goal["check"])
    return rows


def repeat_issues(rows):
    prompts={}
    numbers={}
    result=[]
    # 先处理普通题与模拟卷，再与全部自测比对。跨章合并时保持相同顺序。
    for key,at,role,exact,shape in sorted(rows,key=lambda r:r[2]=="G"):
        old=prompts.get(exact)
        if old and role=="G":
            result.append(issue("FS103","error",at,"自测直接复用 "+old[0]+" 题面，须独立出题",key))
        elif old and "E" in (role,old[1]):
            result.append(issue("FS403","error",at,"题干与 "+old[0]+" 相同，模拟卷须独立命题",key))
        elif old:
            result.append(issue("FS103","error",at,"普通练习与 "+old[0]+" 题干相同，核对是否重复录入",key))
        elif shape and shape in numbers:
            result.append(issue("FS403","warning",at,"与 "+numbers[shape][0]+" 的题干只有数值不同，核对是否改变考法和推理任务",key))
        if not old or role=="E":
            prompts[exact]=(at,role)
        if shape and (shape not in numbers or role=="E"):
            numbers[shape]=(at,role)
    return result


def method_issues(coverage,where):
    return [issue("FS304","error",where[entry["id"]],entry["kind"]+gap+"，补充同一考法的独立普通练习",entry["id"])
            for entry in coverage for gap in entry["gaps"]]


def scope_issues(scope):
    return [issue("FS201","error","chunks/intake.json","缺教学出处的范围 "+label+"，请用 U 引用含课程内容的实际页段",label)
            for label,refs in scope.items() if not refs]


def inspect(draft, *, complete, coverage):
    result=[]
    def add(rule,key,message,severity="warning",at=None):
        result.append(issue(rule,severity,at or draft.where.get(key,"rows/"),message,key))

    for at,prompt,expr in draft.trace_inputs:
        result.extend(check_trace(at,prompt,expr))
    if draft.intake:
        import intake
        try:
            intake.mixed_headings(draft.intake,draft.pages)
            intake.check(draft.intake,None,draft.course,draft.index,partial=not complete)
        except ValueError as exc:
            add("FS202" if "重点" in str(exc) else "FS201","",str(exc),"error","chunks/intake.json")
    if complete:
        from first_build import method_coverage
        result.extend(method_issues(method_coverage(draft.course),draft.where))
        result.extend(scope_issues(coverage["scope"]))
    for row in coverage["review"]:
        if "疑似漏项" in row:
            add("FS102",row["id"],"对照判据检查自测解答是否漏项："+"、".join(row["疑似漏项"]))
        else:
            add("FS103",row["id"],"核对与 "+draft.where[row["情境相近"]]+" 的任务差别，避免只改措辞")

    ordinary={}
    duplicates=repeat_issues(prompt_index(draft))
    result.extend(duplicates)
    repeats={r["item"] for r in duplicates}
    papers={r["quiz_id"]:r for p in draft.course.get("mock_papers", []) for r in p["questions"]}
    by_id={q["id"]:q for q in draft.course["quiz_items"]}
    from review_brief import needs_template
    for key,q in by_id.items():
        prompt=fold(q["stem"])
        if q["q_type"]=="cloze":
            answer=fold(str(q["answer"])).strip(" 。.")
            if len(answer)>=2 and answer in prompt and re.search(r"_{2,}|[(]\s*[)]|填空",prompt):
                add("FS105",key,"填空答案已出现在题面，检查是否泄题或预设了词库")
        if q.get("task_kind")=="pseudocode" and re.search(r"(写|给出|补|设计|实现|编|完成).{0,18}伪代码",q["stem"]):
            if not re.search(r"(?i)[;{}←:=]|while|for |if |P\(|V\(|wait\(|signal\(|若.{0,18}则",str(q["answer"])):
                add("FS306",key,"题目要求写伪代码，答案疑似仅有文字。核对初始化、分支、循环和退出")
        if key not in papers:
            ordinary[key]=signature(q["stem"])
        if key in papers:
            answer=str(q["answer"])
            rubric = papers[key]
            if (key not in repeats and re.search(r"只[改换]|仅[改换]|只替换|仅替换|更换数值|换数字|新数据",rubric["variation"])
                    and not re.search(r"反[求推]|新增约束|改为[两多]次|分批|交换已知|逆向",rubric["variation"])):
                add("FS403",key,"命题说明强调换数，核对是否改变了实际约束、求解目标或推理步骤")
            scored = False
            for label,content in (("答案",answer),("解析",q["explanation"])):
                if q["q_type"]=="mcq_multi":
                    high=excess_tier(content,Decimal(str(papers[key]["points"])))
                    if high:
                        add("FS401",key,f"{label}有单档 {high} 分，超过卷面 {papers[key]['points']} 分，核对分档条件")
                points=marked_points(content)
                scored |= points is not None
                if points is not None and points!=Decimal(str(papers[key]["points"])):
                    add("FS401",key,f"{label}逐点标分共 {points} 分，卷面 {papers[key]['points']} 分，请对齐答案与题分","error")
            if not scored and q["q_type"] in ("calculation","short_answer") and rubric["points"]>1:
                add("FS404",key,"主观题未识别到分步标分。补齐各步分值，单点题或分档规则需独立复核")
            if re.search("权衡|取舍", q["stem"]) and re.search("权衡|取舍",answer) and not re.search(
                    "延长|缩短|增大|减小|过长|过短|越|相反|反之|虽|但|若|一方面|另一方面|前者|后者",answer.split("↵")[-1].split("\n")[-1]):
                add("FS402",key,"要求权衡时请写出两种选择的代价、受限条件及取舍依据")
        if q["track"]=="memory" and needs_template(q["stem"],"\n".join([str(q["answer"]),q["explanation"],*q.get("options",[])])):
            add("FS304",key,"存在明确手算、推导或编程任务，须绑定计算模板，核实题型与 @ 后的单元编号","error")
        template=q.get("linked_template_id")
        if template and (complete or draft.catalog_available):
            target=draft.cards.get(template) or draft.paper_context.get(template)
            if not target or target.get("track")!="compute":
                add("FS304",key,"缺少对应的计算或伪代码模板 "+template+"，核对 @ 后的单元编号","error")
        if template in draft.cards:
            trigger="。".join(draft.cards[template].get("trigger_signals",[]))
            rule,actual=boundary(trigger),boundary(q["stem"])
            if rule is not None and actual is not None and actual!=rule:
                add("FS301",key,"片末入队约定与 "+draft.where[template]+" 的通用提示冲突，请将先后顺序留给各题指定","error")

    for uid,c in draft.cards.items():
        lesson=c["lesson"]
        check_statements(c,by_id,add,draft.step_positions)
        related=lesson["quiz_ids"]
        example=lesson.get("example","").partition("\n")[0]
        check_example=signature(example)
        for g in lesson["goals"]:
            key=c["check_ids"][g["action"]]
            question=g["check"]
            if similar_tasks(signature(question),check_example):
                add("FS103",key,"自测与本卡例子情境相近，请更换条件并核对推理任务")
            if re.search(r"(写出|给出|推导).{0,12}(公式|函数|表达式)",g["action"]):
                if any(formula in fold(g["answer"]) for formula in re.findall(
                        r"[a-z]\w{0,6}=[a-z0-9]+[+*/\-][a-z0-9]+",fold(question).replace(" ",""))):
                    add("FS105",key,"疑似在题干给出了待推导的式子，请把结论放到答案")
            if parameter_gap(g["criterion"],g["answer"]):
                add("FS106",key,"判据有参数影响，请写明改变哪个量、如何变化及其后果")
        for line in c["recall"]:
            if re.search(r"粗糙|起伏|波动|幅值",line) and re.search(r"(?:残差|误差)(?:的)?均值",line) and not re.search(r"非负|绝对|均方|平方|距离",line):
                add("FS302",uid,"幅度类指标须说明残差如何取值，检查正负抵消")
        for key in related:
            reason=draft.figures.get("解析/"+key,{}).get("依据","")
            def layers(s):
                return set(re.findall(r"([二三四五六七八九十])个?(?:决策规划|规划|决策|功能|系统|抽象)?层",s))
            described=layers(reason)
            if described:
                actual=layers(" ".join([*c["recall"],lesson["principle"],by_id[key]["explanation"],str(by_id[key]["answer"])]))
                if actual and not described.intersection(actual):
                    add("FS303",key,"解析图判与正文的层次数量不同，请区分层次与评分点")
            if key not in papers or key in repeats:
                continue
            task=signature(by_id[key]["stem"])
            for old in related:
                if old in ordinary and similar_tasks(task,ordinary[old]):
                    add("FS403",key,"与 "+draft.where[old]+" 的练习相近，核对是否改变条件和考法")
                    break
    hard={(r["rule"],r["item"]) for r in result if r["severity"]=="error"}
    return [r for r in result if r["severity"]=="error" or (r["rule"],r["item"]) not in hard]


def publish(work, rows, mode):
    errors=sum(r["severity"]=="error" for r in rows)
    report=dict(schema_version=1,mode=mode,errors=errors,warnings=len(rows)-errors,items=rows)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf8",dir=work,delete=False) as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
    filename="lint-chapter.json" if mode=="chapter" else "lint.json"
    Path(f.name).replace(work/filename)
    if mode=="lint" or rows:
        print(f"lint：{errors} 项错误，{len(rows)-errors} 项需审读。明细见 {filename}")
    return report


def parse(draft, files, *, partial, complete, work=None, records=None, mode="build"):
    rows=[] if records is None else records
    try:
        course=draft.read_all(files,partial=partial)
    except ValueError as e:
        rows.extend(diagnostic(x) for x in str(e).splitlines() if x)
        if not all(r["rule"] in {"FS101","FS104"} for r in rows):
            if work is not None:
                publish(work,rows,mode)
            raise
        course=draft.course
    draft.coverage=audit(draft)
    rows.extend(inspect(draft,complete=complete,coverage=draft.coverage))
    if work is not None:
        publish(work,rows,mode)
    # 首编对专项缺口还会输出完整 preflight.json 和对应的考法表，保留该诊断。
    errors=[r["at"]+" "+r["rule"]+" "+r["message"] for r in rows if r["severity"]=="error"
            and not (mode in ("author","trial") and r["rule"]=="FS304" and "缺同考法普通练习" in r["message"])]
    if errors:
        raise ValueError("\n".join(errors))
    return course


def contracts(draft):
    return {"version":1,"unit_sources":draft.unit_sources,"terms":draft.declared}


def recheck(work, course):
    """复审与封包重新查源稿。不以 lint.json、断点结果或模型判断替代检查。"""
    work=Path(work).resolve()
    marker=work/"handoff-inputs.json"
    proof=work/"lint-inputs.json"
    if not marker.exists() and not proof.exists() and not (work/"extraction.json").exists():
        return  # 直接按旧规范编写的 JSON 没有首编稿。
    from first_build import lock_inputs, checked_pages, practice_numbers
    from source_questions import load as originals
    from intake import load
    from author_rows import Draft
    from order_lessons import plan
    from validate_and_pack import normalized
    folder=work/"rows"
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError("FS001 缺首编原稿，不能仅凭旧 lint 结论交接")
    if marker.exists():
        from full_review import digest
        from review_brief import read
        if marker.is_symlink():
            raise ValueError("FS001 交接清单不能是链接")
        hashes=read(marker)
        if "lint-inputs.json" in hashes and (proof.is_symlink() or not proof.is_file() or digest(proof)!=hashes["lint-inputs.json"]):
            raise ValueError("FS001 首编考点或来源清单缺失或有变化")
        stored={k:v for k,v in hashes.items() if k.startswith("rows/")}
        actual={f.relative_to(work).as_posix():digest(f) for f in folder.glob("*.txt") if f.is_file() and not f.is_symlink()}
        if not stored or stored!=actual:
            raise ValueError("FS001 首编声明或源稿已变化，须重新运行编译和复核")
    lock_inputs(work)
    index,pages=checked_pages(work)
    draft=Draft(index,pages,originals(work,index,pages),intake=load(work/"chunks",index))
    draft.numbers=practice_numbers(work)
    draft.practice=max(draft.numbers.values(),default=0)
    expected=normalized(parse(draft,sorted(folder.glob("*.txt")),partial=False,complete=True))
    plan(expected,assign=True)
    if expected!=course:
        raise ValueError("FS001 首编稿与交接内容不符，请在 rows 修订后重新交接")
    if proof.exists() and (proof.is_symlink() or not marker.is_file() or read(proof)!=contracts(draft)):
        raise ValueError("FS001 考点或引用清单与首编稿不一致")
    return contracts(draft) if proof.is_file() else None
