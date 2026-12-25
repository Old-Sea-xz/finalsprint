"""整理可直接上传的 FinalSprint 静态站点。"""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


root = Path(__file__).resolve().parents[1]
dist = root / "dist"
apk = root / "release" / "FinalSprint-1.6.0.apk"
for needed in (dist / "index.html", dist / "start/index.html", dist / "sw.js", apk):
    if not needed.is_file():
        raise SystemExit(f"缺少 {needed}，请先构建网页及签名 APK。")

archive = root / "release" / "FinalSprint-PWA-1.6.0.zip"
with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=6) as result:
    result.write(apk,'releases/'+apk.name)
    for file in sorted(dist.rglob("*")):
        if file.is_file() and file.suffix!='.apk':
            result.write(file, file.relative_to(dist).as_posix())
print(archive)
