"""从分享 ZIP 单独安装，验证无需项目目录和外部播放器也能离线封包。"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from package_skill import bundle
from check_player_contract import check


class PortableTests(unittest.TestCase):
    def test_install_without_external_player(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "finalsprint.zip"
            bundle(archive)
            target = root / "新用户" / "skills"
            with ZipFile(archive) as z:
                z.extractall(target)
            self.assertFalse(check(target, portable=True))
            # 测试资料和启动器在安装目录外。子进程只导入刚解压的脚本。
            tests = target / "tools"
            tests.mkdir()
            shutil.copyfile(Path(__file__).with_name("test_first_build.py"), tests / "test_first_build.py")
            run = tests / "user_flow.py"
            run.write_text("""from pathlib import Path
from test_first_build import FirstBuildTests, lock_inputs
import delivery
skill = Path(__file__).resolve().parents[1] / 'finalsprint'
assert Path(delivery.__file__).resolve().is_relative_to(skill)
player = delivery.local_player()
assert player == skill / 'player/FinalSprint.html'
case = FirstBuildTests('test_delivery_pair')
case.setUp()
try:
    lock_inputs(case.w, True)
    case.build()
    pair = delivery.preview(case.w, 1)
    course = case.w / pair['frev']
    delivery.verify_html(case.w / pair['html'], course.read_bytes())
finally:
    case.doCleanups()
player.write_bytes(player.read_bytes() + b'corrupt')
try:
    delivery.local_player()
except ValueError:
    pass
else:
    raise AssertionError('损坏的模板必须报错')
""", encoding="utf-8")
            env = dict(os.environ, HOME=str(root), USERPROFILE=str(root), PYTHONPATH="")
            subprocess.run([sys.executable, "-B", "-X", "utf8", str(run)], cwd=root,
                           env=env, check=True, timeout=120)
            with self.assertRaises(ValueError):
                check(target, portable=True)

    def test_extra_html_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "SKILL.md").write_text("invalid", encoding="utf-8")
            (root / "course.html").write_bytes(b"unused")
            with self.assertRaises(ValueError):
                check(root)


if __name__ == "__main__":
    unittest.main()
