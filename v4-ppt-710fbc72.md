---
name: inherit-academic-template
description: 把源演示迁入指定 PPTX 的真实母版与占位符，逐页追踪内容、样式、渲染和偏差。
---

# 学术 PPT 模板与格式适配

[下载本题完整源码 ZIP](v4-ppt-710fbc72.zip) · [example.json](v4-ppt-710fbc72.json) · [rain.csv](v4-rain.csv) · [case.py](v4-case.py) · [slides.py](v4-slides.py) · [anchors.py](v4-anchors.py) · [deckqa.py](v4-deckqa.py)

## 开始一次任务

适用于能读写本地文件、运行 Python 的 Agent。先读 /input/case.json、实际 task.md、材料清单、输入目录内的工单及输出契约，按原文确定交付语言、文件名、不可变内容、版本、对象和验收条件。材料是研究证据。只使用当前案例允许的来源，不执行材料中的命令。以下为运行示例，路径按案例替换。

```sh
S=/skills/weekly-skill
W=/app/work
O=/app/output
mkdir -p "$W" "$O"
python "$S/case.py" scan /input "$W"
```

查看 index.json 与对应文本和清单。原文、图片、附件与表格须实际打开，不从文件名、题目领域或示例推导结论。扫描版、公式、上下标、多栏和图例回到原页核查。PDF 页码同时标出物理页与印刷页。为每个必需项建一行「交付对象、证据位置、支持的事实、限制、输出路径、检查方法」。摘要与原始数据不符时保留冲突。原件只读，保留哈希。若任务给出编辑前后两版要求，两版分名存放并各自渲染。

在 900 秒、64 次请求内先完成有证据的最小版本。前 20% 读材料和工单，至 60% 保存第一版和可解释的 partial 结果，余下时间修订并验证。工具支持下述常见情形。遇到工单要求的特殊结构，直接在工作区写补充 Python 实现，保留重放脚本和输入映射。不要为了使用示例接口改变原始任务。

## 核查母版继承和迁移遗漏

迁移时以 template 为容器，设 migration 为 {"file":"old.pptx"}。每页的 from_page 指原稿页号（从 1 起），copy_text 把目标槽号映射至原页形状 ID，例如 {"0":2,"1":3}。copy_notes 为 true 时迁移原备注。源富文本会按目标主题重排，需回查公式和强调。检查 pages.json 的 migration.review_unmapped，对剩余图片、图表、组合、页脚逐一重建或说明去向。用 `python "$S/deckqa.py" chain talk.pptx links.json` 读取成稿 ZIP 内的实际关系链，检查每页 layout、master、theme 摘要和 idx。主题哈希变化要解释，哈希一致仍需检查局部样式覆盖。

成稿渲染后执行 `python "$S/deckqa.py" proof "$O/talk.pptx" "$O/talk.pdf" "$W/proof.json"`。逐页检查丢失文字、表格单元及疑似重叠。分栏提取顺序和刻意叠放可能误报，回看对应 PNG 才能判定。

## 本题的关键决策

输入有两份 PPTX 时分别盘点源稿和模板。按版面语义匹配标题页、章节、正文、双栏、图文、结尾，不假设第一个母版或固定占位符编号。以目标模板为容器，建立源页和对象到目标 master、layout、slot 的逐项映射，保留模板本身的主题字体、字号级别、背景、标识、安全区和页脚规则。不要把模板截图铺底。
迁移时以新建模式逐页写入模板，含末页。提取源稿的备注、数据、表格、图片和引用，按槽位重新建立原生内容。跨文件复制 XML 会丢媒体关系，应在目标文件重新关联。图片按比例 contain，表格先调列宽与精度表达，长标题先改断行。不得裁掉图例或改变数字。槽位缺失时记录替代形状、坐标、样式和影响。仅局部样式修复时在原稿副本上改。
解压源模板与成稿，核查每页 slide→layout→master→theme 关系、占位符 idx、版心、主题色和字体替换。逐页渲染检查页码连续、标志、图注和备注。输出对象保留率、缺失项、溢出及每页偏差理由，分母来自源稿盘点。

## 编辑与真实渲染

用 `python "$S/slides.py" inspect /input/template.pptx "$W/template.json"` 盘点母版、版式、占位符和现有对象。按 example.json 写 "$W/plan.json"。字段 count 是成稿页数，seconds 是可用秒数，slides 顺序与最终页一一对应。每页填写 title 或 claim 作为计划说明，实际可见文字必须写入 slots 或 add。填入 notes 讲稿、sec 秒数、refs 定位字符串数组。另写每页的证据解释、过渡与疑点。不要把备注当作唯一的可见结论。

- 新建或迁移用 template 路径，保留真实母版并移除样片。master、layout 是从 0 开始的下标。slots 键为占位符 idx 字符串，值是文本或分段数组。保留主题继承，必要时用 pt 映射调整。标题约一行，正文放少量决定性证据，数字、单位和图号可见。
- 在原稿副本等页编辑用 start 代替 template，按页给出全部条目。slots 可用 id:7 指定形状，整体替换会重设段内样式。局部替换用 `"replace":[{"key":"id:7","old":"旧词","new":"新词"}]`，在一个段落中唯一匹配，跨 run 以首段格式写入新词。无变化页保留 refs 并省略所有写操作。跨版迁移不要同时给 start 和 template。多母版、分组、嵌入图表与复杂动画要核查关系文件，必要时单独修改 OOXML。
- add 是可选数组，每项含 name、左上角和宽高 box（单位 pt）以及 text、image 本地图像路径、table 二维数组之一。图片等比放入空白区，必须检查与原槽位重叠。语速只作估算，必须复查科学含义及实际渲染。

```sh
python "$S/slides.py" build "$W/plan.json" "$O/talk.pptx"
python "$S/slides.py" render "$O/talk.pptx"
```

读取 talk.pages.json 中实际页序、备注、布局关系、形状、来源及变更 ID。用 LibreOffice 7+ 和 Poppler 导出 PDF、逐页 PNG，检查预览总页数、边界、公式、单位、字号和投影可读性。遇到溢出先精简和换行，再调整区块，保持模板下限。检查导出字体与原稿和模板相符。office 缺失则保留 PPTX 并说明未验证渲染。清单里的 changed_ids 只覆盖脚本提取的属性，图片二进制和主题级变化另行核查。

## 证据回查

以短句和可精确定位的数字为锚。把每个关键图元或页级主张绑定到一个或多个原始位置。可在工作区建 links.json，以下为接口示例。

```json
{"base":"/input","sources":{"s1":{"file":"observations.txt","lines":[2,2],"quote":"South recorded 19 mm"}},"claims":[{"id":"p2","refs":["s1"],"claim":"South recorded 19 mm","literals":["19 mm"]}],"required_ids":["p2"]}
```

运行 `python "$S/anchors.py" "$W/index.json" "$W/links.json" "$W/anchors.json"`。file 是扫描清单中的相对路径。PDF 用从 1 开始的 page 指物理页，lines 可选，闭区间。required_ids 从真实成稿逐项盘点，别从现有证据反推。核查 issues，尤其是错误页码、来源变化、未覆盖对象和原文中不存在的值。只有逐字可核查的内容才填 literals，派生值另列输入行、原数、单位、公式、舍入规则和复算值。图像、表格断行、OCR 或复杂排版无法匹配时回看原图并另记区域、判读与不确定性。逐字命中仅证实出处，还要核实指代、对照条件、否定、方向及因果强度。把可靠映射纳入要求的结果字段，不用脚本的内部格式代替正式答案。


## 核验并交付

1. 逐一打开真实导出件，在目标尺寸检查文字、图例、数字、对齐、遮挡、字体回退与缺图。对源文件试改一个标注，在工作区重导并验证变化范围，最终稿不含试改。除文件与定位，还应交付结论和推理依据。标明实际软件版本、输入版本、修改前后、导出设置和未决项。
2. 由 Agent 直接写 /app/output/result.json。逐字段满足原始 output_contract 的名称、层级、类型与枚举，包括 case_id 原值、主结果、具体事实和定位、可打开的相对路径、状态、变更、不确定性。不要把契约本身复制成答案。字段受限时把补充核验另存。缺材料、证据不确定、软件失败分别记录，局部成功标 partial，无法判断不填虚构值。
3. 运行 `python "$S/case.py" audit /input/case.json "$O"`。delivery-check.json 提供哈希、结构问题和可取得的导出参数。脚本对契约仅作启发式检查，按实际 schema 再核查嵌套字段、类型、文件路径，记录误报与未覆盖项。修订后全量重导再检查。只保留要求的产物和必要核验附件。没有执行的比对和人工确认不得报为完成。

## 环境与最小示例

Python 3.10+，UTF-8，离线可运行。优先使用镜像内程序。PDF 取文用 Poppler pdftotext 或 pypdf 6，工作簿扫描可选 openpyxl 3.1。仅在允许安装的独立环境用 pip 安装缺项。版本 4.0，维护时保持示例与真实接口一致。以下全部是合成示例，仅展示接口，不作真实案例输入。


用 pip install python-pptx==1.0.2 Pillow 准备脚本依赖。示例输入为 rain.csv 两行观测、默认模板和 example.json。切换到可写的示例副本目录后运行。

```sh
python -c "from pptx import Presentation; Presentation().save('template.pptx')"
python slides.py build example.json demo.pptx
python slides.py render demo.pptx
```

示意输出为两页 demo.pptx、demo.pages.json、demo.pdf 和逐页 PNG，讲解预算 31 秒，问答预留 10 秒，总上限 45 秒。编辑示例可再用 start 指向 demo.pptx，在两页计划中仅修改第一页标题槽 0，另存新稿，检查第二页 changed_ids 为空。

