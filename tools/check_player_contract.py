"""检查独立 HTML、编课规范和模拟卷导出路径。仅作静态检查，不替代交互验收。"""
import argparse
import ast
import hashlib
import re
from pathlib import Path
from zipfile import ZipFile

ENTRY = "SKILL.md"
REVIEW = "references/review.md"
PAPERS = "references/papers.md"
EXPORT = "scripts/export_papers.py"
DELIVERY = "scripts/delivery.py"
PICKS = (ENTRY, REVIEW, PAPERS, EXPORT, DELIVERY)


PLAYER = "player/FinalSprint.html"
DIGEST = "player/FinalSprint.sha256"


def read_candidate(path, template=None, portable=False):
    def read(names, read_file):
        pages = [p for p in names if p.lower().endswith((".htm", ".html"))]
        if pages or DIGEST in names or portable:
            if pages != [PLAYER] or DIGEST not in names:
                raise ValueError("分享版须仅含一个公开模板和对应校验文件")
            trusted = template if template is not None else Path("web/FinalSprint.html").read_bytes()
            if read_file(PLAYER) != trusted or read_file(DIGEST).decode("ascii").strip() != hashlib.sha256(trusted).hexdigest():
                raise ValueError("分享版模板与已验收的公开播放器不一致")
        return {name: read_file(name) for name in PICKS if name in names}

    if path.is_dir():
        root = path if (path / ENTRY).is_file() else path / "finalsprint"
        files = list(root.rglob("*"))
        if any(p.is_symlink() for p in files):
            raise ValueError("技能目录含链接")
        return read([p.relative_to(root).as_posix() for p in files if p.is_file()],
                    lambda name: (root / name).read_bytes())
    with ZipFile(path) as z:
        names = z.namelist()
        prefixes = [n[:-len(ENTRY)] for n in names if n == ENTRY or n.endswith("/" + ENTRY)]
        if len(prefixes) != 1 or len(set(n.casefold() for n in names)) != len(names):
            raise ValueError("技能入口不唯一或有重复归档条目")
        prefix = prefixes[0]
        if any(not n.startswith(prefix) or '..' in n.split('/') or '\\' in n or n.startswith('/')
               or ':' in n for n in names) or any(i.external_attr >> 28 == 10 for i in z.infolist()):
            raise ValueError("压缩包包含技能目录以外的文件或链接")
        return read([n[len(prefix):] for n in names], lambda name: z.read(prefix + name))


def check(path, template=None, portable=False):
    files = read_candidate(path, template, portable)
    problems = ["缺少 " + x for x in PICKS if x not in files]
    docs = {k: files.get(k, b"").decode("utf-8-sig") for k in PICKS}
    old = re.compile(
        r"题目可分别加入考前30min和错题本|favorites开启书签|favorites开启必背和题目收藏"
        r"|分别加入错题本和考前30min|书签和闪电独立|常态只显示对应操作图标"
        r"|纸笔与电子作答的逐题及批量错题本"
    )
    for name in (ENTRY, REVIEW, PAPERS):
        for number, line in enumerate(docs[name].splitlines(), 1):
            if match := old.search(re.sub(r"\s+", "", line)):
                problems.append(f"{name} 第 {number} 行沿用旧规则 {match[0]}")
    required = {
        ENTRY: [r"独立的FinalSprint\.html", r"交付.{0,50}\.frev.{0,50}HTML", r"references/review\.md", r"错题本.{0,25}加入考前30min", r"已加入错题本"],
        REVIEW: [r"熟练度", r"未评", r"单选直接判定", r"核对答案", r"查看答案与解析", r"收起答案", r"自测", r"刷题", r"伪代码", r"电子作答", r"参考答案", r"边框|描边", r"加入错题本",
                 r"已加入错题本", r"高亮|突出|强调", r"不自动", r"备注", r"撤销|撤回",
                 r"移出考前30min", r"旧版|旧进度|旧记录", r"窗口|标签页|过期操作",
                 r"必背要点", r"解题流程", r"不.{0,5}书签.{0,8}闪电"],
        PAPERS: [r"release/FinalSprint\.html", r"电子作答", r"参考答案", r"批量", r"加入错题本",
                 r"错题本.{0,20}考前30min", r"纸笔.{0,24}PDF.{0,20}(不显示|不含|隐藏|不出现)"]
    }
    for name, patterns in required.items():
        words = re.sub(r"\s+", "", docs[name])
        for pattern in patterns:
            if not re.search(pattern, words):
                problems.append(f"{name} 未检出规则 {pattern}")
    tree = ast.parse(docs[DELIVERY])
    local = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "local_player"), None)
    body = ast.unparse(local) if local else ""
    priorities = ["player/FinalSprint.html", "release/FinalSprint.html", "web/FinalSprint.html", ".workbuddy/FinalSprint/FinalSprint.html"]
    positions = [body.find(x) for x in priorities]
    if min(positions) < 0 or positions != sorted(positions) or "assets/FinalSprint.html" in body:
        problems.append("请检查分享版模板、项目 release、web 和 WorkBuddy 播放器的查找顺序")
    code = ast.unparse(ast.parse(docs[EXPORT]))
    if "'--player'" not in code or "args.player or local_player()" not in code:
        problems.append("请检查显式 --player 参数优先级")
    print(path, "静态检查未通过" if problems else "静态检查通过")
    for problem in problems:
        print("  -", problem)
    return bool(problems)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="+", type=Path, help="技能目录或 zip")
    parser.add_argument("--release", type=Path, default=Path("web/FinalSprint.html"))
    parser.add_argument("--sha256", help="可选，绑定已有验收记录中的发布版哈希")
    args = parser.parse_args()
    release = args.release.read_bytes()
    digest = hashlib.sha256(release).hexdigest()
    print("已发布 HTML SHA-256", digest)
    if args.sha256 and digest != args.sha256.lower():
        parser.error("已发布 HTML 与本轮验收记录不符")
    html = release.decode("utf-8-sig")
    for marker in ("wrongbook-options", "按熟练度筛选", "查看答案与解析", "核对答案", "收起答案", "wrongbook-button", "已加入错题本", "批量加入错题本", "去错题本选题", "peak-drop", "practice-undo", "本题已移出错题本，列表已刷新"):
        if marker not in html:
            parser.error("已发布 HTML 缺少 " + marker)
    for legacy in ("考前30min · 题目", "点题目旁的闪电"):
        if legacy in html:
            parser.error("已发布 HTML 仍含旧入口 " + legacy)
    try:
        return any([check(target, release) for target in args.targets])
    except (ValueError, OSError, SyntaxError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
