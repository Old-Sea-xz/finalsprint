"""只核验可定位的有限事实。出处是否相关、解答是否充分必须另行独立审读。"""
import re
import unicodedata


def fold(s):
    normal=" ".join(unicodedata.normalize("NFKC",s).split()).casefold()
    # 排版会在汉字间插入空格；英文单词及数字边界必须保留。
    return re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])","",normal)


def cardinality(goal):
    names = "零一二三四五六七八九十"
    counts = [int(n) if n.isdigit() else names.index(n) for s in ("action", "criterion")
              for n in re.findall(r"(?<!\d)([2-9]|[1-9]\d|[二三四五六七八九十])\s*(?:种|类|项|方面|点(?!\d)|个(?:要点|模块|步骤|环节|指标|概念|对象|方面|功能|条件|操作|原则|阶段|特点|任务|要素))", goal[s])]
    return max(counts, default=0)


def obligations(value, goal, card):
    """每个显式考点须能同时在目标、讲授和自测解答中找到独立的文字证据。"""
    terms = [s.strip() for s in value.split("~")]
    keys = list(map(fold, terms))
    if not all(re.search(r"\w", k) for k in keys) or len(keys) != len(set(keys)):
        raise ValueError("自测考点不能为空、只写标点或重复")
    total = cardinality(goal)
    if total > len(terms):
        raise ValueError(f"目标明确要求{total}项，声明仅有{len(terms)}项")
    lesson = card["lesson"]
    teaching = [*card["recall"], lesson.get("principle", "")]
    for d in card.get("dimensions", []):
        teaching.extend(t["name"] for t in d["items"])
        teaching.extend(t["diff_point"] for t in d["items"])
    fields = {"目标": [goal["action"], goal["criterion"]], "讲解": teaching, "解答": [goal["answer"]]}
    # 最长不相交匹配。“非抢占”中的“抢占”不能作为两项的共同证据。
    def token(key):
        left = r"(?<![a-z0-9])" if key[0].isascii() and key[0].isalnum() else ""
        right = r"(?![a-z0-9])" if key[-1].isascii() and key[-1].isalnum() else ""
        return left + re.escape(key) + right
    pattern = re.compile("|".join(map(token, sorted(keys, key=len, reverse=True))))
    errors = []
    for name, texts in fields.items():
        found = {match.group() for line in texts for match in pattern.finditer(fold(line))}
        missing = [t for t, k in zip(terms, keys) if k not in found]
        if missing:
            errors.append(name+"缺"+"、".join(missing))
    for group in explicit_lists(goal):
        if len(group)>len(keys) and all(any(k in fold(s) for s in teaching) for k in group):
            errors.append("声明少于明确枚举的"+str(len(group))+"项")
    if errors:
        raise ValueError("自测考点未闭合，"+"，".join(errors))
    return terms


def original_scope(draft):
    """只计实际引用的有效页。注意有图片但无法提取文字的文件需先视觉核对。"""
    from intake import useful
    from author_rows import location
    evidence = {label:{} for label in draft.intake.get("scope", {})}
    if not evidence:
        return evidence
    visual = set(draft.intake.get("visual_files", []))
    for uid, refs in draft.unit_sources.items():
        for ref in refs:
            number=int(ref.partition(":")[0])
            _,_,pages=location(ref,draft.index,draft.pages)
            if not any(any(useful(t) for t in p.get("text","").splitlines()) or
                       number in visual and not p.get("text","").strip() for p in pages):
                continue
            for label, files in draft.intake["scope"].items():
                if number in files:
                    evidence[label].setdefault(uid, []).append(ref)
    return evidence


def explicit_lists(goal):
    """只对显式、同一分句列出的项目计数。表达不完整或同义转述留给独立复核。"""
    for name in ("criterion","action"):
        for part in re.split(r"[,，。；;：:]",fold(goal[name])):
            if "、" not in part or len(part)>80:
                continue
            part=re.sub(r"^(?:能|可|请|会|应|需|分别|列出|解释|说出|比较|区分|指出|列举|识别|判断|说明|描述|写出)+","",part.strip())
            part=re.sub(r"(?:等)?(?:[二三四五六七八九十]|\d{1,2})(?:项|个|类|种|点)\w*$","",part)
            terms=re.split(r"、|以及|还是|与|和",part)
            if len(terms)>=3 and all(re.fullmatch(r"[\w-]{1,10}",t) for t in terms):
                yield terms


def missing_candidates(card, goal):
    """未声明考点的旧行，只提示可复核的漏项线索，不判断同义词。"""
    target = fold(goal["criterion"])
    total = cardinality(goal)
    for group in explicit_lists(goal):
        material="\n".join(fold(s) for s in [*card["recall"],card["lesson"].get("principle","")])
        missing=[s for s in group if s not in fold(goal["answer"])]
        if missing and all(s in material for s in group) and (total==len(group) or len(group)-len(missing)>=2):
            return missing
    if total:
        for d in card.get("dimensions", []):
            names = [fold(t["name"]) for t in d["items"]]
            if len(names)==total:
                # 先取完整词，避免“索引顺序文件”同时抵扣“顺序文件”。
                pattern = "|".join(map(re.escape,sorted(names,key=len,reverse=True)))
                absent = set(names)-set(re.findall(pattern, fold(goal["answer"])))
                if len(absent)<total:
                    return sorted(absent)
    if "、" not in target:
        return []
    answer = fold(goal["answer"])
    material = [fold(x) for x in card["recall"]]
    material.extend(fold(t["name"]) for d in card.get("dimensions", []) for t in d["items"])
    labels = []
    for chunk in re.split(r"[、，。；,;]|还是|以及|并且|分别|与|和", target):
        # 只认出现在讲解条目开头的完整词段，避免按字穷举。
        for text in material:
            match = re.match(r"[\w]{2,18}", text)
            if not match:
                continue
            prefix = match.group()
            for n in range(min(len(chunk),len(prefix)),1,-1):
                if chunk.startswith(prefix[:n]) or chunk.endswith(prefix[:n]):
                    labels.append(prefix[:n])
                    break
    labels = list(dict.fromkeys(labels))
    return [s for s in labels if s not in answer and len(s)<=6] if len(labels)>=3 else []


def signature(line):
    s = re.sub(r"\W","",fold(line))
    return set(zip(s,s[1:])), re.findall(r"\d+",line), "伪代码" in line


def similar_tasks(first, second):
    """只产生待人工核对的同单元场景。不同数据、不同考法仅靠字面不能判重。"""
    x, a, code_x = first
    y, b, code_y = second
    if code_x != code_y or (max(len(a),len(b))>=3 and a!=b):
        return False
    n, m = sorted((len(x),len(y)))
    if n<14 or n*3<m:
        return False
    same=len(x & y)
    return same*100>=n*40 and same*100>=m*25


def audit(draft):
    papers = {q["quiz_id"] for p in draft.course.get("mock_papers", []) for q in p["questions"]}
    practice = {q["id"]:signature(q["stem"]) for q in draft.course["quiz_items"] if q["id"] not in papers}
    report = {"scope":original_scope(draft), "units":{}, "terms":{}, "review":[]}
    for uid, card in draft.cards.items():
        lesson = card["lesson"]
        normal = [k for k in lesson["quiz_ids"] if k in practice]
        report["units"][uid] = {"practice":normal, "self":list(card["check_ids"].values())}
        for goal in lesson["goals"]:
            key = card["check_ids"][goal["action"]]
            if key in draft.terms:
                report["terms"][key] = draft.terms[key]
            else:
                missing = missing_candidates(card, goal)
                if missing:
                    report["review"].append({"id":key, "疑似漏项":missing})
            check=signature(goal["check"])
            for qid in normal:
                if similar_tasks(check,practice[qid]):
                    report["review"].append({"id":key, "情境相近":qid})
    return report
