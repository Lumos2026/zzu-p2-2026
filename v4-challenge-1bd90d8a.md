---
name: bind-scientific-chart
description: 从实际数据表生成或重绘有数值反查记录的可编辑科研图表，按出版规范调整标注与导出。
---

# 科研数据图表生成与编辑

[下载本题完整源码 ZIP](v4-challenge-1bd90d8a.zip) · [example.json](v4-challenge-1bd90d8a.json) · [rain.csv](v4-rain.csv) · [case.py](v4-case.py) · [ink.py](v4-ink.py) · [chart.py](v4-chart.py) · [anchors.py](v4-anchors.py) · [readback.py](v4-readback.py)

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

## 从保存后的图元反推数据

用 chart.py 生成 SVG 后，运行 `python "$S/readback.py" "$W/spec.json" "$O/figure.svg" "$W/readback.json"`。readback.py 从真实轴刻度拟合屏幕坐标到数值的线性映射，逐组检查顺序、零点、颜色、图例、数据值、误差端点及数值标签。逐项解决 issues，再导出。报告最大绝对误差、行列标识及单位。该检查适配内置图表的未变换坐标。外部图稿、双轴或对数轴需按实际坐标系重建映射后独立比对。示例命令为 `python readback.py example.json demo.svg audit.json`。

## 本题的关键决策

读真实表头、脚注、单位、缺失编码、样本量和重复层级。先检查主键、重复、空白、异常范围和小数点。不要用论文示意曲线补缺，也不要从摘要猜精度。若表与图注冲突，分列报告值并说明选择依据。公式单元格只有缓存值时核查公式来源。
按要求决定原始点、汇总、配对、对数或归一化。仅按明示规则聚合，另存转换脚本、原始行号和派生列，不把缺测解释为零。区分 SD、SE、CI 与测量误差。显著性仅用来源明确的比较、检验、校正与 n。点线图保留真实 x 间距，离散分组才等距。对数尺度先处理非正值并披露排除。
从输出 SVG 回读每个图元的坐标、颜色与轴刻度，按比例尺逆变换，对原表逐项比较并报最大偏差和允许精度。最小、最大、负值、零和缺失各复核一遍。编辑样式前锁定原 series 键、行号、值和误差。改一个源值做工作区回归，确认只改变目标图元或全局刻度，再由原数据重建最终稿。


优先用 chart.py 处理带表头的宽表。导出 UTF-8 CSV，显式写出类别列 x 和 series 列表，每列有 column、label、color 和可选对称误差列 error。mode 为 bar 或 dot，y 写单位，note 解释误差，values 控制原值。运行 `python "$S/chart.py" "$W/spec.json" "$O/figure.svg"`，保留 .map.json 中每个数据标记的原始行、列、值、几何和输入哈希。缺测、重复分组和非数值会报错，先解释原因。连续轴、热图、非对称误差或多面板改用 Matplotlib 3.x，设置 svg.fonttype 为 none，pdf.fonttype 为 42，给每个 artist 设可回查 gid。代码、表、参数与输出成套交付。以下场景接口用于额外示意和局部改图。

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

两站某日读数及仪器不确定度见 rain.csv。 在含 example.json 的演示目录运行下面命令。可用 pip install pymupdf==1.26.5 准备备用渲染器。

```sh
python chart.py example.json demo.svg
python ink.py export demo.svg 180
```

示意输出为 demo.svg、demo.map.json、demo.pdf、demo.png。检查可编辑文字、记录和导出尺寸。
