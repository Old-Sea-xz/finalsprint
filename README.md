# FinalSprint 期末速通

FinalSprint 是一套离线期末复习工具。用 WorkBuddy 的 finalsprint 技能把课程资料编译成 .frev，在网页、Windows 和 Android 上按专题学习、刷题、管理错题和复习闪卡。播放器无需模型 API 或云端账号。

## 下载与导入

| 需要做什么 | 1.6.8 下载 | 使用方法 |
| --- | --- | --- |
| 用资料生成课程 | [WorkBuddy 技能包](https://github.com/Old-Sea-xz/finalsprint/releases/download/v1.6.8/finalsprint.zip) | 解压安装，内含生成带课网页所需的模板 |
| 在 Windows 上复习 | [FinalSprint.exe](https://github.com/Old-Sea-xz/finalsprint/releases/download/v1.6.8/FinalSprint.exe) | 双击打开，使用本机 Edge |
| 在 Android 上复习 | [FinalSprint-1.6.8.apk](https://github.com/Old-Sea-xz/finalsprint/releases/download/v1.6.8/FinalSprint-1.6.8.apk) | 安装后从手机文件选择器导入 |
| 免安装复习 | [FinalSprint.html](https://github.com/Old-Sea-xz/finalsprint/releases/download/v1.6.8/FinalSprint.html) | 保存到本地，用浏览器打开 |

[文件校验值](https://github.com/Old-Sea-xz/finalsprint/releases/download/v1.6.8/SHA256SUMS.txt) · [版本记录](https://github.com/Old-Sea-xz/finalsprint/releases/tag/v1.6.8)

**生成课程**　解压技能包，把含 `SKILL.md`、`scripts`、`references` 和 `player` 的 `finalsprint` 文件夹整体放进 `%USERPROFILE%\.workbuddy\skills\`。用 Python 3.10 或更新版本，在 PowerShell 中运行以下命令。

~~~powershell
python -m pip install -r "$HOME\.workbuddy\skills\finalsprint\requirements.txt"
~~~

导出试卷 PDF 使用本机 Edge 或 Chrome。两者都没有时先执行 `python -m playwright install chromium`。在 WorkBuddy 新会话附上讲义和作业，发送「用 finalsprint 把这些资料做成复习课程，给我可导入的 .frev、带课轻量 HTML，以及两套模拟卷和各自的答案 PDF」。只需安装技能和依赖，无需安装 EXE 或 APK。请使用有权处理的资料。

**开始复习**　只收到课程包时，在播放器打开「课程与同步」，电脑点「选择或拖入课程包」，手机点「选择课程包」，选中 `.frev` 即可。收到带课 HTML 时，保存并用浏览器打开即可复习。分享给同学时无需附上工作目录或个人进度。公开播放器只附原创示例。

**错题重练**　单选点一下立即判定，多选选够后自动判定，也可提前核对。简答和计算题主动查看参考，整卷模拟交卷后核对。答错会突出「加入错题本」，由你决定是否加入。错题本默认隐藏答案，可以重新选答或逐题展开，按轨道和未评、低、中、高组合筛选。再次点击相同熟练度可清除评级。题目和闪卡分别记录熟练度。

## 从导入到考前复习

| ① 选择课程包 | ② 点选后直接看解析 | ③ 按熟练度重练 |
| --- | --- | --- |
| ![课程与同步](docs/screenshots/import.png) | ![错题重答](docs/screenshots/after.png) | ![熟练度筛选](docs/screenshots/filter.png) |

截图使用公开的「操作系统 · 进程调度」示例。新版带课网页在同一浏览器资料中尝试合并同课的旧记录。正式课程须保持课程和条目 ID。试用转正式还要有相同课名、同一专题和可核对的相同题目。换浏览器、清理数据或覆盖旧文件前，先导出进度备份。

| 遇到的问题 | 处理方法 |
| --- | --- |
| WorkBuddy 找不到技能 | 检查技能目录下是否直接有 `SKILL.md`，去掉多套的一层同名文件夹，再开新会话。 |
| 只有 PDF 或交接清单 | 在原会话要求“保留已有工作目录，用 delivery.py 补齐 .frev 与带课 HTML，并核对内容一致”。 |
| 旧网页没有熟练度筛选 | 下载新版播放器，导入课程包，再导入旧网页导出的进度。 |
| 想把错题带到考前 | 在错题本逐题点「加入考前30min」。必背要点和解题流程可直接收藏。 |

## 仅限非商业使用

本项目公开源码，采用 [FinalSprint 非商业使用许可 1.0](LICENSE)。允许个人学习、非商业修改和保留原许可的免费分享。未经权利人事先书面许可，禁止售卖、收费服务、付费培训、商业代制课程、广告引流和企业经营使用。第三方依赖保留各自许可。用户课件和题库的权利归属不变。

## 模拟考试

1.6 起，含模拟卷的课程提供独立的「模拟考试」入口。选择纸笔试卷打印或保存 PDF，也可电子作答、交卷后查看解析。参考答案页可单选或多选加入错题本，再到错题本选入考前30min。修改草稿自动保存在本机，已提交的逐题记录、收藏和备注沿用进度同步。旧课程没有模拟卷时不会显示空入口。

[试用内置章节示例](public/demo.frev)含 7 道练习和一套独立 4 题模拟卷。按[编卷说明](finalsprint/references/papers.md)制作新卷。导出时复用单文件播放器，脚本会自动查找项目中的 `release/FinalSprint.html` 和 `web/FinalSprint.html`。

## Windows 桌面快捷方式

下载 EXE 后可直接为它创建快捷方式。使用源码时，将 EXE 放在 `release/FinalSprint.exe`，双击仓库根目录的 **创建桌面快捷方式.cmd**。以后双击桌面上的 **期末速通** 就能打开 EXE，进入局域网同步或生成课程二维码。

脚本自动定位当前用户的桌面。重复运行不会创建副本。移动项目后，请先重命名旧快捷方式，再运行脚本。同名的其他快捷方式不会被覆盖。

## 从源码运行

使用 Node.js 22.12+ 和 npm。在项目根目录运行以下命令。

~~~sh
npm ci
npm run dev
~~~

打开终端显示的本机地址，即可试用内置的原创操作系统示例。使用 npm run build 生成 dist 后，Windows 可双击「打开期末冲刺.cmd」启动本地静态站点（需 Python 3.10+）。首次联网加载后再测试离线使用。

1. 在「考纲学习」切换考点、放大图片和查看图注。
2. 题目下方有「加入错题本」按钮。答错后按钮高亮，由你决定是否加入。备注可单独保存。闪卡点按翻面，选择低、中、高后自动进入下一张。
3. 进入「考前30min」，必背要点和解题流程可以直接收藏。题目先加入错题本，再从错题本选择加入考前30min。本轮划掉的条目仍可在下一轮复习。
4. 在「课程与同步」导出 `.frev-sync`，在另一台设备打开同一课程后导入合并。

## 电脑传课到手机

1. 电脑和手机接入同一可信 Wi-Fi 或热点，在 Windows 用 `FinalSprint.exe` 打开要传的课。
2. 电脑点「课程与同步 → 生成课程二维码」，手机在「课程与同步」点「扫码接收课程」。只扫自己的电脑，二维码有效期 10 分钟。
3. 新版直连传送当前课程并合并本课进度。两端都打开时可继续同步。换课配对会替换上次直连。只想分享课程时，可单独发送 `.frev`。
4. 无法直连时，在两端分别导入同一份课程包，用「导出进度文件」和「导入合并」交换 `.frev-sync`。这份文件只含进度。增加题目时需要传新版课程包，保持课程和题目 ID 可保留已有记录。

## 用 WorkBuddy 生成课程

每门课交付一个可导入的 `.frev` 和一个已经装入该课程的轻量 HTML，两份文件可独立使用。有模拟卷时每卷另附试卷和答案 PDF。首编产物位于 `work/delivery/`，标明试用待复核。完整复审后，打包脚本会为最终课程生成配套网页。进度仅保存在本机，带课网页与通用播放器的记录相互独立。

普通用户使用上方的完整技能包。仓库内的 [Skill 源码](finalsprint/SKILL.md) 和 [公开模板](web/FinalSprint.html) 分开维护，用 `python tools/package_skill.py` 可生成可转发的 `release/finalsprint.zip`。只复制源码目录时需要另外配置可信模板。已有首编交接稿只缺课程包或网页时，执行 `python finalsprint/scripts/delivery.py work` 即可补齐，无需重新编课。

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

仅使用通用播放器构建命令。旧版 -Vehicle 参数依赖非公开资料，不适用于本仓库。Android 首次构建会在本机生成签名材料，后续覆盖安装需保持同一签名。请加密备份，勿提交密钥或个人进度。源码仓库只含原创示例，安装包在 Releases 提供。可选的 Worker 与局域网传输无关，局域网使用无需域名。

## 第三方组件

前端依赖及版本见 package-lock.json，Python 依赖见 finalsprint/requirements.txt。Windows 端使用 [QRCoder 1.6.0](https://github.com/codebude/QRCoder)（[MIT 许可](tools/vendor/QRCoder-LICENSE.txt)）。各依赖沿用其原有许可。

PDF 解析使用 [pypdfium2](https://pypi.org/project/pypdfium2/)（Apache-2.0 / BSD-3-Clause）和 PDFium（BSD 风格许可）。仓库和技能压缩包不附带 PDFium 二进制文件。如另行打包分发这些二进制文件，须随附其许可和依赖声明。
