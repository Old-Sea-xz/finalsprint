"""编写前核对资料范围和用户答复。只读目录及短记录，不重新解析原件。"""
import json
import re
import unicodedata
from pathlib import Path


def require(ok, reason):
    if not ok:
        raise ValueError("资料确认：" + reason)


def unique(entries):
    result = dict(entries)
    require(len(result) == len(entries), "记录内字段重复")
    return result


def text(value):
    return isinstance(value, str) and bool(value.strip())


def answered(row):
    if not (isinstance(row, dict) and set(row) == {"ask", "reply"} and text(row["ask"]) and text(row["reply"])):
        return False
    reply = re.sub(r"\s+", "", row["reply"]).strip("。，、；/,.！!…-")
    if not reply or reply == row["ask"].strip() or re.search(
        r"超时|待(?:回复|答复|确认|定中|用户)|等(?:待)?用户|默认放行|暂?[无未]响应|"
        r"(?:没有?|尚?未|无)(?:收到|获得|得到|有)?(?:用户的?)?(?:回复|答复|回答|回应|回话|回信|应答|作答|发言|回|答)(?!案)", reply
    ):
        return False
    if re.search(r"[？?吗]$|(?:有说|有讲|公布了|是多少|有多少|哪里|怎么|什么)呢$", reply):
        return False
    return bool(re.search(r"\w", reply))


# 只排除整行都是通知、题型/分值或纯答案键的情况。语义仍须逐份复核。
NOTICE = re.compile(
    r"(?:本次|本期|本学期|期末|课程|老师|公布|通知|考试|考核|考试范围|考查|内容|"
    r"题型|时间|时长|分布|权重|分值|总分|配分|组成|包括|分别|综合系统设计|存储器设计|"
    r"选择|单选|多选|判断|填空|名词解释|简答|计算|分析|问答|论述|大题|题量|"
    r"没有?|尚未|暂无|未|不明|多少|待定|重点|作业|下发|范围|综合|课程改革|及|或|不|另行|具体|安排|要求|方式|分数|占比|告知|"
    r"[／共每各占有为和与仅是含类种分题道个一二三四五六七八九十百小时钟\d\s:：,，。；;、.．%（）()＋+/-])+"
)
KEY = re.compile(r"(?:第?\d+题?[.、:：)）．]?\s*[A-Z√×对错]+[\s.,，。；;、]*)+|[A-Z√×\s,、，]+")
EXPRESSION = re.compile(r"\d+\s*[-+*/＋×÷−]\s*\d+")


def useful(line):
    line = line.strip()
    if not line:
        return False
    if re.match(r"^(?:关于|本次|期末|本学期)?(?:考试|考核)?(?:题型|题量|通知|分值|总分|配分|时长|试卷结构|考试安排|考试时间|考试范围)", line):
        return False
    key = re.sub(r"^(?:参考|正确)?答案\s*[:：]?\s*", "", line)
    if not key or KEY.fullmatch(key):
        return False
    if EXPRESSION.search(line) and not re.search(r"分值|题量|考试|总分|题型|每题|时长", line):
        return True
    return not NOTICE.fullmatch(line) and bool(re.search(r"\w", line))



def compact(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def title(s):
    key = compact(s).removesuffix(":")
    if (key.startswith("【") and key.endswith("】")) or (key.startswith("[") and key.endswith("]")):
        return key[1:-1].removesuffix(":")
    return key


# 只识别独占一行的类别标题。正文提及、否定、讲评及参考答案不能作标题证据。
NUM = r"[0-9一二三四五六七八九十百零〇两]+"
HEADING = re.compile(rf"(?:第{NUM}次)?(?:课后|课堂|随堂|课前|本次|平时|单元|课内|课外|阶段|专项|期末|补充|拓展|综合)?"
                     rf"(作业|测验|测试|小测验|小测|自测|练习|思考|习题|例题|真题|考题|实验|实训|思考与练习|模拟|(?:授课|教学)?讲义)题?"
                     rf"(?:第?{NUM}(?:题|次)?|\({NUM}\))?")
STOP = re.compile(r"(?:参考|标准|正确)?(?:答[案复]|解析|解答|讲解|答案解析|讲评|答|解)(?:[:=]|$)")
NUMBERED = re.compile(r"^(?:第(\d+)题|(\d+)[、.)．](?!\d))")


SECTION = re.compile(rf"^(?:{NUM}[、.]|\({NUM}\))?(选择题|单项选择题|单选题|多选题|多项选择题|填空题|简答题|计算题|判断题|设计题|编程题)$")


def title_kind(line):
    if len(line.strip())>48 or not re.search(r"[作测练习实真考例模讲]",line):
        return ""
    key = title(line)
    hit = HEADING.fullmatch(key)
    return hit[1] if hit else ""


def parts(root, row):
    n = 0
    for name in row["parts"]:
        require(text(name) and Path(name).name == name and not re.search(r"[\\/:]",name), "资料分片路径无效")
        p = root/name
        require(p.is_file() and not p.is_symlink(), "资料分片缺失或路径无效")
        data = json.loads(p.read_text("utf-8-sig"), object_pairs_hook=unique)
        require(isinstance(data,dict) and isinstance(data.get("parts"),list)
                and data.get("source",row["source"])==row["source"], "资料分片来源或格式无效")
        for part in data["parts"]:
            require(isinstance(part,dict) and isinstance(part.get("text",""),str), "资料分片正文无效")
            n += 1
            pos = part.get("page",part.get("section",None if "units" in row else n))
            require(type(pos) is int and pos==n and not ("page" in part and "section" in part), "资料分片页段错序")
            yield part
    require(n==row.get("units",n), "资料分片数量不符")


def material(root, row):
    return any(useful(line) for part in parts(root,row) for line in part.get("text","").splitlines())


def headings(pages):
    """各题型可分别从 1 起编。文本段继承上文，独立页不跨页猜测。"""
    found = []
    active = None
    for n,part in enumerate(pages,1):
        if "section" not in part:
            active = None
        for raw in part.get("text","").splitlines():
            line = unicodedata.normalize("NFKC",raw).strip()
            if not line or re.fullmatch(r"第\s*\d+\s*页",line) or re.search(r"大学.*学期$",line):
                continue
            if title_kind(raw):
                section,number,answer = "",None,False
                active = dict(page=n,title=title(raw),unit="段" if "section" in part else "页",groups={})
                found.append(active)
            elif active:
                short = compact(line)
                if STOP.match(short):
                    # 逐题附答后仍可接下一题；总答案区不再收录题号。
                    if re.match(r"(?:参考|标准|正确)?答案[:=]?$",short):
                        active = None
                    answer = True
                    continue
                label = SECTION.fullmatch(short)
                if label:
                    section,number,answer = label[1],None,False
                    continue
                hit = NUMBERED.match(line)
                if answer and not hit:
                    continue
                if hit:
                    answer = False
                    number = int(hit[1] or hit[2])
                    line = line[hit.end():]
                    if (section,number) in active["groups"]:
                        active["duplicate"] = True
                active["groups"].setdefault((section,number),[]).append((n,line))
    return found


def prompts(head):
    groups = head["groups"]
    for (section,num),lines in groups.items():
        if num is None and len(groups)>1:
            continue
        body = " ".join(x for _,x in lines).strip()
        if body and useful(body):
            yield section,num,lines[0][0],lines[-1][0],body


class VerifiedFocus(dict):
    """只在内存保留复核过的原题索引，不写回 intake.json，不接受预填证明。"""
    def __init__(self, focus):
        super().__init__(focus)
        self.bound = {}
        self.expected = set()


def literal(s):
    return re.sub(r"([A-Z])、",r"\1.",compact(s).replace(r"\$","$"))


def item_key(item):
    return (item["file"],item["page"],title(item["heading"]),item.get("number"))


CHOICES = {"单选题":("mcq_single",), "单项选择题":("mcq_single",),
           "多选题":("mcq_multi",), "多项选择题":("mcq_multi",),
           "选择题":("mcq_single","mcq_multi")}


def bind(focus, i, pages):
    items = [r for r in focus.get("items",[]) if r["file"]==i]
    label = compact(focus["label"])
    heads = headings(pages)
    other = any(label not in h["title"] and h["groups"] for h in heads)
    if i in focus["files"]:
        require(not other, f"重点混合材料 {i} 含其他类别，不能整份列入，请以 focus.items 限定原题")
        return
    if not items and not other:
        return
    source = {}
    for h in heads:
        if label not in h["title"]:
            continue
        require(not h.get("duplicate"), f"重点 {i}:{h['page']} 的同一题型下出现重复题号")
        for typ,num,start,end,body in prompts(h):
            key = (i,start,h["title"],num)
            opts = []
            if typ in CHOICES:
                from source_questions import split_options
                try:
                    body,opts = split_options(body)
                except ValueError as exc:
                    raise ValueError(f"重点 {i}:{start} {exc}") from exc
            source.setdefault(key,[]).append((typ,h["unit"],end,compact(body),tuple(map(literal,opts))))
    missing = {(key,typ) for key,group in source.items() for typ,*_ in group}
    require(len(missing)==sum(map(len,source.values())), f"重点 {i} 页内标题和题号重复")
    for item in items:
        key = item_key(item)
        _,n,heading,num = key
        phrase = compact(item["excerpt"])
        err = f"重点 {i}:{n} 请核对独立标题、题型、题号及该题独有的连续原文"
        matches = [rec for rec in source.get(key,()) if rec[3].count(phrase)==1]
        require(len(matches)==1,err)
        typ,unit,end,body,options = matches[0]
        require(item.get("end",end)==end and (key,typ) in missing,err)
        missing.remove((key,typ))
        identity = (*key,typ)
        focus.expected.add(identity)
        loc = f"第{n}"+(f"–{end}" if end!=n else "")+unit
        # J 保留分类标题，R 使用扫描器核定的题型与题号。
        suffix = f"第{num}题" if num is not None else ""
        for name,mode in [(heading+suffix,"J"),(heading+typ+suffix,"J"),(typ+suffix,"R")]:
            if mode=="R" and not (typ and suffix):
                continue
            tag = (i,loc,name,literal(body),options)
            require(tag not in focus.bound or focus.bound[tag]==(identity,mode),err)
            focus.bound[tag] = (identity,mode)
    if missing:
        (file_id,n,key,num),typ = sorted(missing,key=str)[0]
        suffix = f"第{num}题" if num else ""
        require(False, f"重点混合材料 {file_id}:{n} 的「{key}」{typ}{suffix}须用 focus.items 逐题限定")


def validate_items(root, focus, available, index, prior):
    items = focus.get("items", [])
    require(isinstance(items,list) and (items or focus["files"]), "重点至少给出一份文件或一条原题")
    for item in items:
        require(isinstance(item,dict) and set(item)-{"number","end"} == {"file","page","heading","excerpt"}
                and text(item["heading"]) and text(item["excerpt"]) and text(focus.get("label"))
                and type(item["file"]) is int and item["file"] in available - prior
                and item["file"] not in focus["files"] and type(item["page"]) is int and item["page"] > 0
                and ("end" not in item or type(item["end"]) is int and item["end"]>=item["page"])
                and ("number" not in item or type(item["number"]) is int and item["number"] > 0),
                "重点原题须指定本次范围内的文件、页段、独立标题和题干原文，不能与整份文件重叠")
        phrase = compact(item["excerpt"])
        require(title_kind(item["heading"]) and compact(focus["label"]) in title(item["heading"])
                and len(re.findall(r"\w",phrase))>=8 and useful(phrase),"重点原题标题或摘录不符")
    result = VerifiedFocus(focus)
    for i in sorted({item["file"] for item in items}):
        bind(result,i,parts(root,index[i-1]))
    return result


def focus_match(q, focus, index, mode=None):
    i = q.get("origin_file")
    if i is None:
        return None
    if i in focus["files"]:
        return i
    if not focus.get("items"):
        return None
    require(isinstance(focus,VerifiedFocus),"重点原题须从原始分片重新核验")
    source = q.get("source_ref","").partition(" · ")[2]
    prefix = Path(index[i-1]["source"]).stem+" "
    if not source.startswith(prefix):
        return None
    loc,_,name = source[len(prefix):].partition(" ")
    tag = (i,loc,title(name),literal(q.get("stem","")),tuple(map(literal,q.get("options",[]))))
    found = focus.bound.get(tag)
    if not found or (mode is not None and mode!=found[1]):
        return None
    identity = found[0]
    typ = identity[-1]
    expected = CHOICES.get(typ) or {"填空题":("cloze",), "简答题":("short_answer","calculation"),
                                    "计算题":("calculation",)}.get(typ)
    if expected and q.get("q_type") not in expected and ("q_type" in q or typ in CHOICES):
        return None
    return identity


def mixed_headings(d, pages):
    """检查遗漏整份混合材料的情况。已核验的局部重点不重复读取。"""
    focus = d.get("focus")
    if not focus or not focus.get("label"):
        return
    selected = {r["file"] for r in focus.get("items",[])} if isinstance(focus,VerifiedFocus) else set()
    for i in sorted({i for ids in d["scope"].values() for i in ids} - set(d["past_files"]) - selected):
        bind(VerifiedFocus(focus),i,pages.get(i,()))


def begin(root):
    marker = root/".intake-v1"
    require(not marker.exists() and not marker.is_symlink(), "确认记录丢失，请恢复原记录")
    record = dict(status="inventory", course="", scope={}, past="unknown", past_files=[],
                  focus=None, types=[], distribution="unknown", questions=[])
    with (root/"intake.json").open("x", encoding="utf8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    marker.touch(exist_ok=False)
    print("编写前按 references/intake.md 核对本次要求和材料，填写 chunks/intake.json。"
          "信息不足先集中询问，收到用户答复后按现有证据继续。")


def load(root, index=None, *, inspect=True):
    """旧版没有接收记录的工作目录仍可增量编译。"""
    path = Path(root)/"intake.json"
    if not path.is_symlink() and not path.exists():
        require(not (path.parent/".intake-v1").exists(), "确认记录丢失，请恢复")
        marker = path.parent.parent/"extraction.json"
        if marker.is_file() and not marker.is_symlink():
            require("intake-v1" not in json.loads(marker.read_text("utf-8-sig")), "确认记录丢失，请恢复")
        return {}
    require(path.is_file() and not path.is_symlink(), "只接受本地普通文件")
    d = json.loads(path.read_text("utf-8-sig"), object_pairs_hook=unique)
    keys = {"status", "course", "scope", "past", "past_files", "focus",
            "types", "distribution", "questions"}
    require(isinstance(d, dict) and set(d) - {"visual_files"} == keys, "按 intake.md 补全记录")
    require(d["status"] in ("sufficient", "answered"), "尚未核清资料或正在等用户答复，先不要编写")
    questions = d["questions"]
    require(isinstance(questions, list) and len(questions) <= 2, "缺口须合并为一轮、至多两个问题")
    require(bool(questions) == (d["status"] == "answered"), "有追问须保留用户答复，无缺口直接继续")
    for row in questions:
        require(answered(row), "缺少用户实际答复，不能以反问、超时或占位文字代替")
    require(text(d["course"]) and isinstance(d["scope"], dict) and d["scope"], "缺课程或本次范围")
    require(d["past"] in ("unknown", "exclude", "comparable"), "往年卷可比性未记录")
    if index is None:
        index = json.loads((path.parent/"index.json").read_text("utf-8-sig"))

    def checked(files):
        require(isinstance(files, list) and all(
                type(i) is int and 0 < i <= len(index) and index[i-1].get("parts") for i in files)
                and len(set(files)) == len(files), "文件号须来自可读分片，不能重复")
        return set(files)

    prior = checked(d["past_files"])
    available = set()
    for label, files in d["scope"].items():
        require(text(label), "范围名不能为空")
        require(files or questions, "缺少“"+label+"”的资料，先向用户确认")
        available.update(checked(files))
    require(available, "只有通知或无实质内容，不能凭空编课")
    require(d["past"] == "comparable" or not prior.intersection(available), "不可比旧卷不能用作本次依据")
    visual = checked(d.get("visual_files", []))
    require(visual <= available and all(Path(index[i-1]["source"]).suffix.lower() in
            (".pdf", ".pptx", ".docx", ".jpg", ".png", ".jpeg", ".webp", ".bmp") for i in visual),
            "视觉核验记录须对应可读的扫描件、图片或图文课件")
    if inspect:
        for label, files in d["scope"].items():
            require(not files or any(i in visual or material(path.parent,index[i-1]) for i in files),
                    "“"+label+"”只有通知或空白。扫描内容先核对原图，有效时记入 visual_files")
    focus = d["focus"]
    if focus is not None:
        require(isinstance(focus, dict) and set(focus)-{"items"} in ({"files", "quote", "source"}, {"files", "quote", "source", "label"}) and
                text(focus["quote"]) and text(focus["source"]) and
                checked(focus["files"]) <= available - prior, "重点限定到有依据的文件和原话")
        if "label" in focus:
            require(text(focus["label"]) and all(focus["label"] in Path(index[i-1]["source"].replace("\\", "/")).name for i in focus["files"]),
                    "文件名与指定重点类别不符，不得混入其他材料")
        d["focus"] = validate_items(path.parent,focus,available,index,prior)
        if inspect and "label" in focus:
            mixed_headings(d,{i:parts(path.parent,index[i-1]) for i in available})
    types = d["types"]
    require(isinstance(types, list) and all(text(t) for t in types) and
            len(set(types)) == len(types), "只记录明确公布且互不重复的题型")
    require(d["distribution"] in ("published", "partial", "practice"), "核对分值与题量，未公布时按练习编排")
    if d["distribution"] == "published":
        require(not any(re.search(r"分数|总分|分值|配分|分布|题量|时长|几道|多少题", row["ask"]) and
                        re.search(r"没(?:有)?公布|未公布|不清楚|不知道|没说|不明", row["reply"])
                        for row in questions), "用户尚未确认完整配分，应按已有信息确定练习方案")
    return d


def check(d, plan, course, index, *, partial=False):
    if not d:
        return
    require(all(d["scope"].values()), "有未覆盖部分，先按回复明确缩小交付范围或补齐资料，不能交作全课")
    if plan and d["types"]:
        sections = [re.sub(r"（共\s*\d+\s*分）$", "", re.sub(
            r"^\s*(?:第?[一二三四五六七八九十\d]+[、.．])\s*", "", r["name"])).strip()
            for r in plan["sections"]]
        require(sections == d["types"], "模拟卷分区与确认题型不符")
    if plan and d["distribution"] == "published":
        require(plan["teacher"].strip() not in ("未提供", "无", "未知") and "total" in plan and "minutes" in plan
                and all("count" in r and ("points" in r or "each" in r) for r in plan["sections"]),
                "完整公布的配分须有依据、时长、总分和逐区题量分值")
    elif plan:
        require("练习" in plan["inferred"], "推定的题量、分值或时长须明确写为练习方案")
    focus = d["focus"]
    if focus:
        require(not any(n.get("teacher_quotes") or n.get("priority")=="high" for n in course.get("outline_nodes", [])),
                "按文件确定的原题重点不能扩至专题")
    papers = {r["quiz_id"] for p in course.get("mock_papers", []) for r in p["questions"]}
    covered = set()
    marked = set()
    scope = {i for ids in d["scope"].values() for i in ids}
    for q in course.get("quiz_items", []):
        if d["past"] != "comparable":
            require(not q.get("exam_refs"), "往届题不具可比性，不得用于高频标记")
        i = q.get("origin_file")
        if i is not None:
            require(q["id"] not in papers, "模拟卷不能冒充原题或教师重点 "+q["id"])
            require(type(i) is int and i in scope and q.get("source_ref", "").partition(" · ")[2].startswith(
                Path(index[i-1]["source"]).stem+" 第"), "原题来源与确认范围不符 "+q["id"])
            covered.add(i)
        if focus:
            key = focus_match(q,focus,index)
            if isinstance(key,tuple):
                prefix = q["source_ref"].partition(" · ")[0]
                require(re.fullmatch(r"(?:单选|多选|简答|填空|计算|伪代码|作图)题\s+原题\s+\d+",prefix),
                        "重点原题出处不符 "+q["id"])
                require(key not in marked, "重点原题重复 "+q["id"])
                marked.add(key)
            if key is not None or "teacher_focus" in q:
                require(key is not None and q.get("teacher_focus") == {
                    "quote": focus["quote"], "source": focus["source"]}, "重点不符合确认的原题范围 "+q["id"])
    if focus and not partial:
        pending = sorted(getattr(focus,"expected",set()) - marked,key=str)
        require(not pending, "重点局部原题尚未覆盖或题干、题号不符 "+str(pending[:6]))
        missing = set(focus["files"]) - covered
        require(not missing, "重点原题资料尚未覆盖 "+str(sorted(missing)))


if __name__ == "__main__":
    import sys
    try:
        if len(sys.argv) != 2:
            raise ValueError("用法：python scripts/intake.py work")
        root = Path(sys.argv[1])/"chunks"
        if not (root/"intake.json").exists() and not (root/"intake.json").is_symlink():
            begin(root)
        else:
            index = json.loads((root/"index.json").read_text("utf-8-sig"))
            record = load(root,index)
            print("可编写", record["course"], "、".join(k for k,v in record["scope"].items() if v))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
