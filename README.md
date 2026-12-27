<h1 align="center">FinalSprint · 期末速通</h1>

<p align="center">把课件和作业做成离线复习课，在电脑上学考点，在手机上重练错题。</p>

<p align="center">
  <strong><a href="https://github.com/Old-Sea-xz/finalsprint/releases/download/v1.6.8/FinalSprint.html">网页版</a></strong> ·
  <a href="https://github.com/Old-Sea-xz/finalsprint/releases/download/v1.6.8/FinalSprint.exe">Windows</a> ·
  <a href="https://github.com/Old-Sea-xz/finalsprint/releases/download/v1.6.8/FinalSprint-1.6.8.apk">Android</a> ·
  <a href="#一句话安装制课技能">Agent 安装</a>
</p>

![电脑端按考纲学习进程调度，手机端重答同一章节的单选题并查看解析](docs/screenshots/overview.png)

**第一次用？** 下载网页版（免安装），双击打开，点「开始刷题」。内置《操作系统 · 进程调度》，有 7 道练习和一套 4 题模拟卷。复习时无需联网或登录。

## 一句话安装制课技能

复制下面这句话发给 **WorkBuddy**。只想刷题可以跳过。

```text
请从
https://github.com/Old-Sea-xz/finalsprint/releases/download/v1.6.8/finalsprint.zip
下载并安装到我的 WorkBuddy 技能目录，装好依赖并验证内置播放器能离线打开。
```

装好后新开会话，附上课件，发送「用 finalsprint 把这些资料做成复习课」。[手动安装与制课示例](docs/guide.md#生成自己的课程)

## 按手头的资料开始

| 已有资料 | 下一步 |
| --- | --- |
| 带课 HTML | 保存到本地，用浏览器打开，课程已装好。 |
| `.frev` 课程包 | 打开任一播放器，在「课程与同步」里选择课程包。[看导入步骤](docs/guide.md#导入与复习) |
| 课件或作业 | [让 Agent 安装制课技能](#一句话安装制课技能)，可生成课程包、带课网页和两套模拟卷及答案 PDF。 |

## 从第一道题到考前半小时

<p align="center">
  <a href="docs/screenshots/import.png"><img src="docs/screenshots/import.png" width="31%" alt="在课程与同步里导入课程包"></a>
  <a href="docs/screenshots/exam.png"><img src="docs/screenshots/exam.png" width="31%" alt="电子作答中的模拟卷，已完成第 1 题"></a>
  <a href="docs/screenshots/filter.png"><img src="docs/screenshots/filter.png" width="31%" alt="错题本按熟练度筛选，重练时先隐藏答案"></a>
</p>

1. **选课学考点**　打开「考纲学习」，选一个专题。读完讲解，点「本专题练习」检验掌握程度。
2. **练习或做整卷**　日常单选点一下就能看解析。模拟考试等交卷后再核对，也可以打印试卷。
3. **只看还没掌握的题**　点「加入错题本」，给难题标「低」。考前筛出这批题，点「加入考前30min」集中重练。

> **换设备前先导出进度。** 课程和进度分开存放。分享课程发 `.frev`，自己接着学还要[导入进度文件或扫码同步](docs/guide.md#电脑传课到手机)。

## 下载与支持

Windows 版使用本机 Edge，EXE 未签名。Android 版需要 Android 6 或更新版本。只有用自己的资料制课才需要 WorkBuddy 和 Python。

[使用指南](docs/guide.md) · [更新与备份](docs/guide.md#更新与备份) · [开发与构建](docs/development.md) · [1.6.8 发布说明](https://github.com/Old-Sea-xz/finalsprint/releases/tag/v1.6.8) · [文件校验值](https://github.com/Old-Sea-xz/finalsprint/releases/download/v1.6.8/SHA256SUMS.txt)

仅限非商业使用。允许个人学习、非商业修改和保留许可的免费分享。详见 [FinalSprint 非商业使用许可 1.0](LICENSE) 和[第三方组件说明](docs/development.md#第三方组件)。
