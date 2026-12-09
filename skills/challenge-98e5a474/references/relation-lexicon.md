# Relation lexicon

The extractor maps a verb phrase to one relation kind. Unknown verbs produce **no**
edge — an unresolved sentence is reported, never guessed.

| Kind | Drawn as | Verbs (EN / 中文) |
|---|---|---|
| `activate` | filled arrow, solid | activate, induce, upregulate, increase, enhance, stimulate, trigger, drive, recruit / 激活, 诱导, 上调, 促进, 增强, 触发 |
| `inhibit` | blunt T-bar, solid | inhibit, suppress, repress, block, attenuate, downregulate, reduce, decrease / 抑制, 阻遏, 下调, 降低, 阻断 |
| `promote` | filled arrow, dashed | promote, stabilise, facilitate, accelerate / 稳定, 加速, 易化 |
| `modify` | filled arrow, fine dash | phosphorylate, acetylate, methylate, ubiquitinate, cleave / 磷酸化, 乙酰化, 甲基化, 泛素化, 切割 |
| `transport` | open arrow, solid | transport, import, export, translocate, secrete, release / 转运, 入核, 出核, 分泌, 释放 |
| `catalyze` | open arrow, solid | catalyze, mediate, convert / 催化, 介导, 转化为 |
| `associate` | no head, dotted | bind, interact, associate, form a complex / 结合, 相互作用, 形成复合物 |
| `signal` | filled arrow, orange | signal, transduce, relay / 信号, 传导 |
| `sequence` | filled arrow + order | then, subsequently, followed by / 随后, 接着, 继而 |

Adding a verb: append it to `RELATION_LEXICON` in `p2core/extract.py`. Keep the
order (inhibition first) — the first match wins, and "does not activate" must hit
the negation rule before it hits `activate`.
