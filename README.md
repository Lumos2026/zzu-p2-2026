# 科研绘图与学术汇报 · 九个可独立运行的 Skill

本版为郑大分站赛第二期的九个作品。按题目下载对应 ZIP，解压到独立目录。每份压缩包包含 SKILL.md、Python 脚本和合成示例，无需另外下载仓库中的旧版目录。

| 作品 | 使用说明与源码 | 独立下载 |
|---|---|---|
| 科研示意图生成与编辑 | [查看说明与脚本](challenge-98e5a474.md) | [下载 ZIP](challenge-98e5a474.zip) |
| 科研数据图表生成与编辑 | [查看说明与脚本](challenge-1bd90d8a.md) | [下载 ZIP](challenge-1bd90d8a.zip) |
| 生物机制图与通路图 | [查看说明与脚本](challenge-83d4f050.md) | [下载 ZIP](challenge-83d4f050.zip) |
| 实验装置与技术路线图 | [查看说明与脚本](challenge-9034312d.md) | [下载 ZIP](challenge-9034312d.zip) |
| Graphical Abstract（图形摘要） | [查看说明与脚本](graphical-abstract-7030fff2.md) | [下载 ZIP](graphical-abstract-7030fff2.zip) |
| 论文转学术 PPT | [查看说明与脚本](ppt-c7b80f0d.md) | [下载 ZIP](ppt-c7b80f0d.zip) |
| 学术 PPT 生成与编辑 | [查看说明与脚本](ppt-6ad93034.md) | [下载 ZIP](ppt-6ad93034.zip) |
| 学术汇报内容组织 | [查看说明与脚本](challenge-20870c35.md) | [下载 ZIP](challenge-20870c35.zip) |
| 学术 PPT 模板与格式适配 | [查看说明与脚本](ppt-710fbc72.md) | [下载 ZIP](ppt-710fbc72.zip) |

## 运行与核验

使用 Python 3.10 或更新版本。每题说明末尾都有演示命令，请在解压后的目录中运行。示例只演示输入和输出格式。实际研究任务应使用自己的原始材料与模板。

- [case.py](case.py) 负责材料清点、来源哈希和交付检查。
- [ink.py](ink.py) 负责分层 SVG、局部修改和导出，[chart.py](chart.py) 将观测值绑定到图形。
- [slides.py](slides.py) 负责版式清点、内容写入、差异记录和演示渲染。

本分支根目录的压缩包是本版文件。旧版代码在继承自 main 的 skills 和 _core 目录内。
