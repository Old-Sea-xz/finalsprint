# FinalSprint 期末速通

FinalSprint 是一套离线期末复习工具。用 WorkBuddy 的 finalsprint 技能把课程资料编译成 .frev，在网页、Windows 和 Android 上按专题学习、刷题、管理错题和复习闪卡。播放器无需模型 API 或云端账号。

[下载独立播放器](https://raw.githubusercontent.com/Old-Sea-xz/finalsprint/main/web/FinalSprint.html)后保存为 `FinalSprint.html`，双击即可离线打开。仓库内只附原创示例。

## 仅限非商业使用

本项目公开源码，采用 [FinalSprint 非商业使用许可 1.0](LICENSE)。允许个人学习、非商业修改和保留原许可的免费分享。未经权利人事先书面许可，禁止售卖、收费服务、付费培训、商业代制课程、广告引流和企业经营使用。第三方依赖保留各自许可。用户课件和题库的权利归属不变。

## 模拟考试

1.6 起，含模拟卷的课程提供独立的「模拟考试」入口。选择纸笔试卷打印或保存 PDF，也可电子作答、交卷后查看解析。参考答案页可单选或多选加入错题本，再到错题本选入考前30min。修改草稿自动保存在本机，已提交的逐题记录、收藏和备注沿用进度同步。旧课程没有模拟卷时不会显示空入口。

[试用内置章节示例](public/demo.frev)含 7 道练习和一套独立 4 题模拟卷。按[编卷说明](finalsprint/references/papers.md)制作新卷。导出时复用单文件播放器，脚本会自动查找项目中的 `release/FinalSprint.html` 和 `web/FinalSprint.html`。

## Windows 桌面快捷方式

按下方「构建与测试」生成 release/FinalSprint.exe 后，双击根目录的 **创建桌面快捷方式.cmd**。以后双击桌面上的 **期末速通** 就能打开 EXE，进入局域网同步或生成课程二维码。

脚本自动定位当前用户的桌面。重复运行不会创建副本。移动项目后，请先重命名旧快捷方式，再运行脚本。同名的其他快捷方式不会被覆盖。

## 快速开始

使用 Node.js 22.12+ 和 npm。在项目根目录运行以下命令。

~~~sh
npm ci
npm run dev
~~~

打开终端显示的本机地址，即可试用内置的原创操作系统示例。使用 npm run build 生成 dist 后，Windows 可双击「打开期末冲刺.cmd」启动本地静态站点（需 Python 3.10+）。首次联网加载后再测试离线使用。

1. 在「考纲学习」切换考点、放大图片和查看图注。
2. 在单文件网页中，题目下方有「加入错题本」按钮。答错后按钮高亮，由你决定是否加入。备注可单独保存。闪卡点按翻面，选择低、中、高后自动进入下一张。
3. 进入「考前30min」，必背要点和解题流程可以直接收藏。题目先加入错题本，再从错题本选择加入考前30min。本轮划掉的条目仍可在下一轮复习。
4. 在「进度同步」导出 `.frev-sync`，在另一台设备打开同一课程后导入合并。

## 电脑传课到手机

1. 电脑和手机接入同一可信 Wi-Fi 或热点。电脑打开 FinalSprint.exe，导入新版 .frev。
2. 直接点播放器顶部「生成课程二维码」。有多个网卡时选择手机所在的网络地址。单次传课不用开进度同步或配对。分享限 128 MiB，最多 10 分钟，关闭分享面板即结束。仅限自己设备使用。纯 HTML 无法独立提供局域网监听。
3. 手机打开「导入课程 → 扫码接收课程」，看清电脑地址、版本与题数，再确认导入或更新。没有相机可粘贴课程码。扫码不传本人进度。保留相同 ID 的作答、错题、备注、考前选择与闪卡等级。
4. 如需自动同步学习进度，恢复最小化的进度窗口并开启服务，电脑用 127.0.0.1 和配对码配对，手机在「进度同步」扫描电脑同步窗口的配对二维码，单独确认。无需每次扫码。离线可用 .frev-sync 互传。
5. 预览用独立数据库，不与正式播放器互通。二维码依赖包括 NuGet QRCoder 1.6.0、npm qrcode 1.5.4（MIT），npm jsqr 1.4.0（Apache-2.0）。

## 用 WorkBuddy 生成课程

每门课交付一个可导入的 `.frev` 和一个已经装入该课程的轻量 HTML，两份文件可独立使用。有模拟卷时每卷另附试卷和答案 PDF。首编产物位于 `work/delivery/`，标明试用待复核。完整复审后，打包脚本会为最终课程生成配套网页。进度仅保存在本机，带课网页与通用播放器的记录相互独立。

将 [finalsprint](finalsprint/SKILL.md) 所在的整个目录复制到 WorkBuddy 的 skills 目录。Windows 通常为 %USERPROFILE%\.workbuddy\skills\finalsprint。独立安装 Skill 时，把 [通用播放器](web/FinalSprint.html) 单独保存到 `%USERPROFILE%\.workbuddy\FinalSprint\FinalSprint.html`。安装 Python 依赖后，可让 WorkBuddy 按资料生成课程并校验。已有首编交接稿只缺课程包或网页时，执行 `python finalsprint/scripts/delivery.py work` 即可补齐，无需重新编课。

~~~sh
python -m pip install -r finalsprint/requirements.txt
python finalsprint/scripts/inspect_inputs.py materials -o work/chunks
~~~

将示例路径 materials 换成你的资料目录。这一步仅进行分片。生成、审题、证据核对和封包流程见 Skill。复杂 PPTX 自动尝试 LibreOffice 整页渲染，缺少工具时按页提取文字及素材，无法还原的图形会标记缺口。仅在本地使用有权处理的资料。

## 构建与测试

~~~powershell
node --test tools/*.test.mjs
python -m unittest discover -s tools -p "test_*.py"
npm run build
node tools/desktop.mjs
~~~

单文件网页输出到 release/FinalSprint.html。Windows 上可运行以下脚本构建 EXE、签名 APK 和含 APK 的静态站点压缩包。准备 PowerShell 7、.NET Framework 4、JDK 21 和 Android SDK，设置 JAVA_HOME 和 ANDROID_HOME。首次构建需联网下载依赖。

~~~powershell
pwsh -File tools/build_desktop.ps1
pwsh -File tools/build_android.ps1 -WebReady
python tools/package_site.py
~~~

仅使用通用播放器构建命令。旧版 -Vehicle 参数依赖非公开资料，不适用于本仓库。Android 首次构建会在本机生成签名材料，后续覆盖安装需保持同一签名。请加密备份，勿提交密钥或个人进度。仓库仅含原创示例，不含个人课程、答题记录和安装包。可选的 Worker 与局域网传输无关，局域网使用无需域名。

## 第三方组件

前端依赖及版本见 package-lock.json，Python 依赖见 finalsprint/requirements.txt。Windows 端使用 [QRCoder 1.6.0](https://github.com/codebude/QRCoder)（[MIT 许可](tools/vendor/QRCoder-LICENSE.txt)）。各依赖沿用其原有许可。

PDF 解析使用 [pypdfium2](https://pypi.org/project/pypdfium2/)（Apache-2.0 / BSD-3-Clause）和 PDFium（BSD 风格许可）。仓库和技能压缩包不附带 PDFium 二进制文件。如另行打包分发这些二进制文件，须随附其许可和依赖声明。
