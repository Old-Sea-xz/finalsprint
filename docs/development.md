[← 返回首页](../README.md)

# 开发与构建

## 从源码运行

使用 Node.js 22.12+ 和 npm。在项目根目录运行以下命令。

~~~sh
npm ci
npm run dev
~~~

打开终端显示的本机地址，即可试用内置的原创操作系统示例。使用 npm run build 生成 dist 后，Windows 可双击「打开期末冲刺.cmd」启动本地静态站点（需 Python 3.10+）。首次联网加载后再测试离线使用。

## 用 WorkBuddy 生成课程

每门课交付一个可导入的 `.frev` 和一个已经装入该课程的轻量 HTML，两份文件可独立使用。有模拟卷时每卷另附试卷和答案 PDF。首编产物位于 `work/delivery/`，标明试用待复核。完整复审后，打包脚本会为最终课程生成配套网页。进度仅保存在本机，带课网页与通用播放器的记录相互独立。

[普通用户安装说明](guide.md)。仓库内的 [Skill 源码](../finalsprint/SKILL.md) 和 [公开模板](../web/FinalSprint.html) 分开维护，用 `python tools/package_skill.py` 可生成可转发的 `release/finalsprint.zip`。只复制源码目录时需要另外配置可信模板。已有首编交接稿只缺课程包或网页时，执行 `python finalsprint/scripts/delivery.py work` 即可补齐，无需重新编课。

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

前端依赖及版本见 package-lock.json，Python 依赖见 finalsprint/requirements.txt。Windows 端使用 [QRCoder 1.6.0](https://github.com/codebude/QRCoder)（[MIT 许可](../tools/vendor/QRCoder-LICENSE.txt)）。各依赖沿用其原有许可。

PDF 解析使用 [pypdfium2](https://pypi.org/project/pypdfium2/)（Apache-2.0 / BSD-3-Clause）和 PDFium（BSD 风格许可）。仓库和技能压缩包不附带 PDFium 二进制文件。如另行打包分发这些二进制文件，须随附其许可和依赖声明。
