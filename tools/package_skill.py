"""生成可直接转发的 WorkBuddy Skill。只从 web/ 读取公开播放器。"""
import argparse
import hashlib
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

from check_player_contract import check

ROOT=Path(__file__).resolve().parents[1]


def public_template():
    player=(ROOT/"web/FinalSprint.html").read_bytes()
    start=b'window.finalSprintDemo="data:application/zip;base64,'
    if player.count(start)!=1 or b"window.finalSprintPreview=true;" in player:
        raise ValueError("分享版只能使用公开通用播放器")
    if not player.partition(start)[2].startswith(b'";'):
        raise ValueError("禁止在通用播放器中附带课程")
    return player


def bundle(output):
    root=ROOT/"finalsprint"
    paths=[root/name for name in ("SKILL.md","LICENSE","requirements.txt")]
    for pattern in ("scripts/*.py","references/*.md","references/*.json"):
        paths.extend(root.glob(pattern))
    if any(p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root.resolve()) for p in paths):
        raise ValueError("技能文件缺失或指向目录外")
    # 源文件按 LF 打包，避免 Windows 的 Git 换行转换改变分享包。播放器保留原字节。
    files={p.relative_to(root).as_posix():p.read_bytes().replace(b"\r\n",b"\n") for p in paths}
    template=public_template()
    files["player/FinalSprint.html"]=template
    files["player/FinalSprint.sha256"]=hashlib.sha256(template).hexdigest().encode()+b"\n"
    output=Path(output)
    if output.suffix.lower()!=".zip" or output.is_symlink():
        raise ValueError("请给出分享版的独立 ZIP 路径")
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        draft=Path(tmp)/output.name
        with ZipFile(draft,"w") as z:
            for name,content in sorted(files.items()):
                item=ZipInfo("finalsprint/"+name)
                item.external_attr=0o100644<<16
                z.writestr(item,content,compress_type=ZIP_DEFLATED,compresslevel=9)
        with ZipFile(draft) as z:
            if z.testzip() or any(z.read("finalsprint/"+n)!=b for n,b in files.items()):
                raise ValueError("分享包内容校验未通过")
        if check(draft,template,portable=True):
            raise ValueError("分享包播放器或交互规则不符")
        draft.replace(output)
    print(output,hashlib.sha256(output.read_bytes()).hexdigest())


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output",nargs="?",type=Path,default=ROOT/"release/finalsprint.zip")
    bundle(cli.parse_args().output)
