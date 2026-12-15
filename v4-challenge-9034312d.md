---
name: draw-apparatus-route
description: 从部件清单、原图与步骤记录还原实验装置连接或研究技术路线，核对流向、端口和分支。
---

# 实验装置与技术路线图

[下载本题完整源码 ZIP](v4-challenge-9034312d.zip) · [example.json](v4-challenge-9034312d.json) · [case.py](v4-case.py) · [ink.py](v4-ink.py) · [anchors.py](v4-anchors.py) · [topology.py](v4-topology.py)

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

## 从端口表核查装置与技术路线

参考 example.json 先声明 bom 中的编号及 must_reach 中的起终点。节点 ports 把接口名绑定到 [方向,通道]，方向为 in 或 out；边 ports 先源后目标，kind 与两个端口的通道都要一致。未说明的接口不设 ports，列入待核实。types 为每种流线定义独立线型、箭头和图例。shape 选 instrument 或 decision，菱形分支从正侧面或上下离开并标条件。拓扑检查仅覆盖声明的方向、BOM 与必要可达性，不证明空间安装可行。对原装置形状、角度和接口精确位置有要求时用实际轮廓替换，最后用 topology.py diff 审计局部修改。

## 本题的关键决策

先判定要求是物理连接、技术路线还是两者。物理连接按真实空间和接口布置，逻辑步骤按依赖布置，共存时用分图编号以及相同部件 ID 串联。不得把操作先后误画成管线。对同名多件逐件编号，画前核对 BOM 数量，区分设备、材料、记录、产物和判断点。
建端口表，逐段登记起点端口、介质/信号、终点端口、是否单向、标签数值和单位、出处。物料、信号和控制采用不同线型与文字，分流要画连接点，跨越无连接须留桥或断口。回流与反馈置于外侧，未知接口只标待确认。路线图在菱形两出口写明原文条件，对照并行，失败回边明确，未指定先后不串联。
从每个输入沿线走到输出并反向复核。列出孤立件、接口不匹配、悬空边、未标方向、步骤缺依赖及修改前后差异。原图要求保留物理外形时按结构用矢量轮廓替换通用矩形。只表达已有资料。

## 图稿制作

新建时参考 example.json 编写 "$W/scene.json"，运行 `python "$S/ink.py" draw "$W/scene.json" "$O/figure.svg"`。size 是视区宽高，mm 是成品宽，font 选 fc-list 中覆盖全部字符的字体。每个元素有唯一 id 和可复查 ref。nodes 的 box 是中心 x、中心 y、宽、高，可用换行、fs、fill、stroke。regions 的 rect 是左上 x、y、宽、高。edges 用 from、to、end（arrow、bar 或 line），支持 via 折点数组、dash、color、label 和 at 坐标。labels 记录标题、图例与注释。comparisons 可为非负数据添加共零点横条，见代码。坐标先排留白与层级，必要时在组内增补真实结构轮廓、端口和专业符号。连接线的最后一段须留出箭头长度。

有原 SVG 时优先保留既有对象。用 `python "$S/ink.py" patch "$W/edit.json" "$O/revised.svg"`。示例 JSON 为 `{"base":"/input/source.svg","edits":[{"id":"caption","set":{"#text":"Updated title"},"ref":"request 1"}]}`。#text 指叶节点，其他键为属性，保留未命中对象。没有 ID 或混合样式时用 lxml 精确定位，保留 defs、命名空间和 CSS。外链图先核对本地材料。非 SVG 原稿尽量在原生格式修改，另导 SVG。对照源图检查未修改区和对象数量。生成的 .map.json 记录来源或字段变更，补齐未动项和科学依据。

用 `python "$S/ink.py" export "$O/figure.svg" 300` 从最终 SVG 生成同名 PDF、PNG，按工单替换文件名与 dpi。依次尝试 Inkscape 1.x、CairoSVG 2.7+、PyMuPDF 1.26.5。若均无，可用系统 Chromium 打开本地自包含 SVG 按实际尺寸截图和打印，或用可用的矢量引擎重建。复杂 CSS 和字体回退可能导致预览差异。检查 PNG 宽度约等于 mm×dpi/25.4，核对 PDF 页面、嵌字、可选文本、线宽和色彩空间，禁止仅改后缀或虚报 CMYK。SVG、脚本或参数、图元来源表与真实导出件同步保存。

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

Gauge G1 的信号接至 Logger L1。 在含 example.json 的演示目录运行下面命令。可用 pip install pymupdf==1.26.5 准备备用渲染器。

```sh
python topology.py draw example.json demo.svg
python ink.py export demo.svg 180
```

示意输出为 demo.svg、demo.map.json、demo.pdf、demo.png。检查可编辑文字、记录和导出尺寸。
