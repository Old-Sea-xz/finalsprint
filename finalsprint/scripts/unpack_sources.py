"""把课程原件及嵌套 ZIP 展平为受控资料目录，保留来源别名和校验和。"""
from collections import deque
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import argparse
import json
import re
import stat
import tempfile
import unicodedata
import zipfile

from inspect_inputs import SUPPORTED, hashes
from review_brief import read

MAX_BYTES=1024*1024*1024
MAX_FILE=256*1024*1024
MAX_ITEMS=5000
MAX_DEPTH=4


class Text(HTMLParser):
    """静态提取正文，不请求资源，不执行脚本。"""
    def __init__(self):
        super().__init__()
        self.blocks=[]
        self.hidden=0

    def handle_starttag(self,tag,attrs):
        if tag in ("head","style","script","template"):
            self.hidden+=1
        if tag in ("pre","p","br","tr","td","div","li","h1","h2","h3","h4"):
            self.blocks.append("\n")

    def handle_endtag(self,tag):
        if tag in ("head","style","script","template"):
            self.hidden=max(0,self.hidden-1)
        if tag in ("pre","p","tr","td","div","li","h1","h2","h3","h4"):
            self.blocks.append("\n")

    def handle_data(self,data):
        if not self.hidden:
            self.blocks.append(data)


def clean(name):
    path=unicodedata.normalize("NFC",name.replace("\\","/")).removesuffix("/")
    for item in path.split("/"):
        if (not item or item.endswith((" ",".")) or re.search(r'[\x00-\x1f:*?"<>|]',item)
                or re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?",item)):
            raise ValueError("不安全的文件名 "+name[:120])
    return path


def member(info):
    name=info.orig_filename
    if not info.flag_bits & 0x800 and not name.isascii():
        raw=name.encode("cp437")
        try:
            name=raw.decode("utf8")
        except UnicodeDecodeError:
            name=raw.decode("gb18030")
    if stat.S_ISLNK(info.external_attr>>16) or info.flag_bits&1:
        raise ValueError("不接受链接或加密成员")
    return clean(name)


def plain(data,ext):
    if ext not in (".asm",".html",".htm"):
        return data
    try:
        text=data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text=data.decode("gb18030")
    if "\0" in text:
        raise ValueError("不支持二进制文本")
    if ext!=".asm":
        parser=Text()
        parser.feed(text)
        parser.close()
        text=re.sub(r"\n{3,}","\n\n","".join(parser.blocks)).strip()
    if not text.strip():
        raise ValueError("文本为空，需回查原件")
    return text.encode("utf8")


def collect(src,tmp):
    raw={}
    for path in sorted(src.rglob("*")):
        if path.is_symlink() or not path.resolve().is_relative_to(src):
            raise ValueError("原件不接受符号链接")
        if path.is_file():
            raw[clean(path.relative_to(src).as_posix())]=path
    if not raw or len(raw)>MAX_ITEMS or sum(x.stat().st_size for x in raw.values())>MAX_BYTES:
        raise ValueError("请核对原件数量与体积")
    report={"inputs":hashes(raw),"archives":[],"documents":{},"aliases":{},"ignored":[]}
    total=count=0
    by_hash={}
    nested=deque()
    documents=report["documents"]

    def take(origin,name,size,reader,level):
        nonlocal total,count
        count+=1
        total+=size
        if count>MAX_ITEMS or total>MAX_BYTES or size>MAX_FILE:
            raise ValueError("展开的文件数或体积超过限制")
        if "__MACOSX" in name.split("/") or Path(name).name.startswith(("._","~$")) or Path(name).name==".DS_Store":
            report["ignored"].append(origin)
            return
        ext=Path(name).suffix.lower()
        if ext not in SUPPORTED|{".zip",".asm",".html",".htm"} or Path(name).name.startswith("."):
            raise ValueError("未支持的原件，请核实后处理 "+origin)
        data=reader()
        if len(data)!=size:
            raise ValueError("文件长度变化 "+origin)
        digest=sha256(data).hexdigest()
        if ext==".zip":
            if level>=MAX_DEPTH:
                raise ValueError("嵌套层数过多")
            report["archives"].append({"origin":origin,"sha256":digest})
            nested.append((origin,data,level+1))
            return
        key=(digest,ext)
        if key in by_hash:
            report["aliases"][origin]=by_hash[key]
            return
        data=plain(data,ext)
        label=Path(name).name+(".txt" if ext in (".asm",".html",".htm") else "")
        target=f"{len(documents)+1:03d}-{label}"
        with (tmp/target).open("xb") as f:
            f.write(data)
        documents[target]={"origin":origin,"sha256":digest,"staged":sha256(data).hexdigest()}
        by_hash[key]=target

    for name,path in raw.items():
        take(name,name,path.stat().st_size,path.read_bytes,0)
    while nested:
        parent,data,depth=nested.popleft()
        with zipfile.ZipFile(BytesIO(data)) as z:
            if len(z.infolist())+count>MAX_ITEMS:
                raise ValueError("压缩包成员数量超限")
            seen=set()
            for entry in z.infolist():
                name=member(entry)
                if entry.is_dir():
                    count+=1
                    if entry.file_size:
                        raise ValueError("目录成员不能有数据")
                    continue
                if name.casefold() in seen:
                    raise ValueError("压缩包内同名成员 "+name)
                seen.add(name.casefold())
                take(parent+"!/"+name,name,entry.file_size,lambda:z.read(entry),depth)
    if not documents:
        raise ValueError("没有可读资料")
    return report


def unpack(src,work,check=False):
    src,work=src.resolve(),work.resolve()
    if not src.is_dir() or work.is_relative_to(src):
        raise ValueError("原件和工作区必须分开")
    out=work/"sources"
    receipt=work/"archive-map.json"
    work.mkdir(parents=True,exist_ok=True)
    if not check and any(p.exists() or p.is_symlink() for p in (out,receipt)):
        raise ValueError("拒绝覆盖现有资料")
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        folder=Path(tmp)/"sources"
        folder.mkdir()
        report=collect(src,folder)
        if check:
            actual={p.relative_to(out).as_posix():p for p in out.rglob("*") if p.is_file()}
            if (out.is_symlink() or receipt.is_symlink() or any(p.is_symlink() for p in actual.values())
                    or report!=read(receipt) or hashes(actual)!={k:v["staged"] for k,v in report["documents"].items()}):
                raise ValueError("原件、映射或展开文件不一致")
        else:
            meta=Path(tmp)/"archive-map.json"
            meta.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
            folder.rename(out)
            meta.rename(receipt)
    return report


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input",type=Path)
    cli.add_argument("work",type=Path)
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args()
    try:
        print({k:len(v) for k,v in unpack(args.input,args.work,args.check).items()})
    except (ValueError,OSError,zipfile.BadZipFile) as err:
        cli.error(str(err))
