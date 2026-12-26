"""识别作业中带编号的基础题。只切分题面，不推断答案。"""
import argparse
from pathlib import Path
import re
import json
import unicodedata

from compile_batch import checked_pages
from review_brief import read
from intake import title_kind

CHAPTER = re.compile(r"^(?:[一二三四五六七八九十]+[、．.]|[（(][一二三四五六七八九十]+[）)])\s*(.*)")
NUMBER = re.compile(r"^(\d+)(?:[.．](?!\d)|、)\s*(.*)")
LETTERS = re.compile(r"(?:^|\s+)(?:o\s+)?([A-Z])[.．、]\s*")
STYLES = {"选择题":"单多","单项选择题":"单","单选题":"单","多选题":"多","多项选择题":"多","填空题":"填","简答题":"简算码画"}
TYPES = {label:{"填":"f","简算码画":"a","多":"m"}.get(allowed,"s") for label,allowed in STYLES.items()}
# 只报错，不擅自截掉选项。页内短答在拼接行和归一化空白前检查。
SOLUTION = re.compile(r"(?:答案|解析|解答|解题过程|答题要点|参考解法|(?:^|[。；\s])(?:答|解))\s*[：:＝=】\]]"
                      r"|评分(?:标准|细则)|采分点|得分点|(?:选择?|回?答|填写?)\s*[A-Z、,，和及 ]{1,14}\s*(?:得|计|给)\s*\d+(?:\.\d+)?\s*分"
                      r"|(?:标准|参考|正确)答案(?:为|是|如下|[\s=])|答案\s*(?:为|是|应为|选|如下|见下)(?!正确的|错误的)"
                      r"|答案\s*(?=[A-Z\d零〇一二三四五六七八九十负正√×（($+\-−])"
                      r"|(?:^|[。；\s])(?:答|解)\s*(?:[A-Z\d]|[零〇一二三四五六七八九十√×])"
                      r"|[（(【\[]\s*(?:正确|正解|答案|对|√|✓|✔)\s*[)）】\]]|[✓✔]")
SHORT_KEY = re.compile(r"(?:答|选|答案|正确选项)\s*[：:=为是]?\s*[A-Z](?:[.、 ，,和及]*[A-Z])*[。.]?")
NORMAL = {x:unicodedata.normalize("NFKC",chr(x)) for x in range(0x2f00,0x2fd6)}


def split_options(stem):
    marks=list(LETTERS.finditer(stem))
    if len(marks)<2 or any(m[1]!=chr(65+i) for i,m in enumerate(marks)):
        raise ValueError("需逐项核实选项 "+stem[:70])
    opts=[m[1]+". "+stem[m.end():marks[i+1].start() if i+1<len(marks) else None].strip() for i,m in enumerate(marks)]
    if not stem[:marks[0].start()].strip() or any(len(x)<4 for x in opts):
        raise ValueError("题面或选项残缺")
    return stem[:marks[0].start()].strip(),opts


def scan(file_no,pages):
    records={}
    active=None
    section=""
    for n,page in enumerate(pages,1):
        for line in page["text"].splitlines():
            s=line.translate(NORMAL).strip()
            if not s or re.fullmatch(r"第\s*\d+\s*页",s) or re.search(r"大学.*学期$",s):
                continue
            if title_kind(s):
                section=""
                active=None
                continue
            label=CHAPTER.match(s)
            if label:
                section=label[1].strip()
                active=None
                continue
            if section not in TYPES:
                continue
            m=NUMBER.match(s)
            if m:
                num=int(m[1])
                key=f"{file_no}{TYPES[section]}{num}"
                if key in records:
                    raise ValueError(f"{key} 原题重复编号")
                active=records[key]=dict(label=f"{section}第{num}题",source=file_no,start=n,end=n,lines=[],styles=STYLES[section])
                s=m[2]
            if active is not None:
                if SOLUTION.search(s) or SHORT_KEY.fullmatch(s) or re.fullmatch(r"[\[【]?(?:参考答案|解析|答案|解答)[\]】]?",s):
                    raise ValueError(f"{file_no} 第{n}页含答案或解析，请按 J 分开录入题面和解答")
                active["lines"].append(s)
                active["end"]=n
    for key,row in records.items():
        text=" ".join(row.pop("lines")).strip()
        text=re.sub(r"(?<=[\u4e00-\u9fff]) (?=[\u4e00-\u9fff])","",text)
        if row["styles"][0] in ("单","多"):
            try:
                text,row["options"]=split_options(text)
            except ValueError as exc:
                raise ValueError(f"{key} {exc}") from exc
        if not text:
            raise ValueError(key+" 空题面")
        row["stem"]=text
    return records


def catalogue(index,pages,ids):
    all_rows={}
    for i in ids:
        if type(i) is not int or not 1<=i<=len(index) or i not in pages or "答案" in index[i-1]["source"]:
            raise ValueError(f"请指定题目原件，不能使用答案页 {i}")
        rows=scan(i,pages[i])
        if not rows:
            raise ValueError(f"{i} 无可识别基础题，须按原件单独录入")
        if all_rows.keys() & rows.keys():
            raise ValueError("重复指定原件")
        all_rows.update(rows)
    return all_rows


def load(work,index,pages):
    path=work/"questions.json"
    if path.is_symlink():
        raise ValueError("原题索引不能使用链接")
    if not path.exists():
        if any(work.glob("questions-*.txt")):
            raise ValueError("存在原题摘录但缺少 questions.json")
        return {}
    obj=read(path)
    if not isinstance(obj,dict) or not isinstance(obj.get("sources"),list) or not obj["sources"]:
        raise ValueError("原题索引缺少来源")
    expected=catalogue(index,pages,obj["sources"])
    if obj["records"]!=expected:
        raise ValueError("题面与原始资料不一致，请按原件核实")
    return expected


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("work",type=Path)
    cli.add_argument("ids",type=int,nargs="+")
    args=cli.parse_args()
    try:
        index,pages=checked_pages(args.work)
        records=catalogue(index,pages,args.ids)
        path=args.work/"questions.json"
        with path.open("x",encoding="utf8") as f:
            json.dump({"sources":args.ids,"records":records},f,ensure_ascii=False,indent=2)
        for i in args.ids:
            out=args.work/f"questions-{i}.txt"
            rows=[k+" "+q["stem"]+" "+" ".join(q.get("options",[])) for k,q in records.items() if q["source"]==i]
            with out.open("x",encoding="utf8") as f:
                f.write("\n".join(rows))
            print(out.name,len(rows))
    except (ValueError,KeyError,OSError,TypeError) as exc:
        cli.error(str(exc))
