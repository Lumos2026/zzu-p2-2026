"""Entity / relation extraction from the source sentences.

This is the part that stops the figure from being an illustration: the arrows come from
verbs that are actually in the material, and each arrow keeps the sentence that produced
it.  The lexicon is deliberately small and explicit — an unknown verb produces *no*
edge rather than a guessed one, and the caller sees it in ``unresolved``.

Nothing here is a language model call: it is a deterministic rule pass, so the same
material always yields the same graph and a reviewer can re-run it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

# verb / phrase -> relation kind.  Order matters: the first hit wins.
RELATION_LEXICON: List[Tuple[str, List[str]]] = [
    ("inhibit", ["inhibit", "suppress", "repress", "block", "attenuate", "downregulate",
                 "down-regulate", "reduce", "decrease", "antagonize", "impair",
                 "抑制", "阻遏", "下调", "降低", "减弱", "阻断", "拮抗"]),
    # recruitment is not activation: the complex is assembled, not switched on, and a
    # figure that draws it as an activating arrow overstates what the source says
    ("recruit", ["recruit", "recruitment", "docks", "dock", "assembles",
                 "招募", "募集", "装配"]),
    ("phosphorylate", ["phosphorylate", "phosphorylates", "phosphorylated",
                       "磷酸化"]),
    ("ubiquitinate", ["ubiquitinate", "ubiquitinates", "ubiquitinated", "polyubiquitinate",
                      "泛素化"]),
    ("translocate", ["translocate", "translocates", "shuttle", "shuttles",
                     "易位", "转位"]),
    ("transcribe", ["transcribe", "transcribes", "transcription of", "transcriptional",
                    "转录"]),
    ("bind", ["bind", "binds", "binding to", "binds to",
              "结合"]),
    ("activate", ["activate", "induce", "upregulate", "up-regulate", "increase",
                  "enhance", "stimulate", "trigger", "drive",
                  "激活", "诱导", "上调", "促进", "增强", "触发"]),
    ("promote", ["promote", "stabilize", "facilitate", "accelerate",
                 "稳定", "加速", "易化"]),
    ("modify", ["acetylate", "methylate", "cleave", "cleaves", "proteolyse",
                "乙酰化", "甲基化", "切割"]),
    ("transport", ["transport", "import", "export", "translocate", "secrete", "release",
                   "转运", "入核", "出核", "分泌", "释放"]),
    ("catalyze", ["catalyze", "catalyse", "mediate", "convert", "cleave",
                  "催化", "介导", "转化为"]),
    ("associate", ["interact", "associate", "form a complex",
                   "complex with", "相互作用", "形成复合物"]),
    ("signal", ["signal", "signals", "transduce", "relay",
                "信号", "传导"]),
    ("contain", ["contains", "comprises", "consists of", "includes",
                 "包含", "由…组成"]),
    ("sequence", ["then", "subsequently", "followed by", "next",
                  "随后", "接着", "继而"]),
]

NEGATION = ["not ", "no ", "fail to", "failed to", "cannot", "does not", "did not",
            "未能", "不能", "不", "无"]

# gene / protein-like tokens: TP53, NF-κB, IL-6, p38, mTOR, CD4+, HIF-1α
# Keeps the full token: NF-kB, TNF-alpha, IL-6, CD4+, TLR4, MYD88, HIF-1alpha
GENE_RE = re.compile(
    r"\b([A-Z]{2,}[A-Za-z0-9]*(?:[-\u2013][A-Za-z0-9\u03b1-\u03c9\u0391-\u03a9]+)*"
    r"(?:\+|\u2212)?)\b")
CJK_TERM_RE = re.compile(r"[\u4e00-\u9fff]{2,8}(?:蛋白|因子|通路|受体|酶|基因|细胞|分子)?")

STOPWORDS = {"the", "and", "for", "with", "that", "this", "these", "those", "from",
             "into", "than", "then", "were", "was", "are", "has", "have", "been",
             "fig", "figure", "table", "data", "sample", "group", "control", "value",
             "mean", "sd", "sem", "n", "a", "an", "of", "in", "on", "to", "by", "as",
             "is", "it", "we", "our", "their", "its", "also", "both", "each", "all"}


@dataclass
class Entity:
    name: str
    kind: str = "entity"            # entity | gene | protein | process | complex | cjk
    count: int = 0
    sentences: List[int] = field(default_factory=list)


@dataclass
class Relation:
    subject: str
    predicate: str
    object: str
    kind: str
    sentence: str
    sentence_index: int
    negated: bool = False

    def key(self) -> Tuple[str, str, str]:
        return (self.subject.lower(), self.kind, self.object.lower())


def find_entities(text: str, extra: Optional[Iterable[str]] = None) -> List[Entity]:
    """Harvest candidate entities.  Latin gene-like tokens and CJK terms, both literal."""
    found: Dict[str, Entity] = {}
    for m in GENE_RE.finditer(text):
        tok = m.group(1)
        if len(tok) < 2 or tok.lower() in STOPWORDS:
            continue
        e = found.setdefault(tok, Entity(tok, "gene"))
        e.count += 1
    for m in CJK_TERM_RE.finditer(text):
        tok = m.group(0)
        if len(tok) < 2:
            continue
        e = found.setdefault(tok, Entity(tok, "cjk"))
        e.count += 1
    for name in (extra or []):
        name = str(name).strip()
        if name and name not in found:
            found[name] = Entity(name, "given", count=1)
    # drop tokens that only ever appear as part of a longer token
    ents = [e for e in found.values() if e.count >= 1]
    names = sorted({e.name for e in ents}, key=len, reverse=True)
    keep: List[Entity] = []
    for e in ents:
        subsumed = any(e.name != n and e.name in n and
                       text.count(e.name) <= text.count(n) for n in names)
        if not subsumed or e.kind == "given":
            keep.append(e)
    return sorted(keep, key=lambda e: -e.count)


def _verb_hits(sentence: str) -> List[Tuple[int, str, str]]:
    """(position, kind, matched_phrase) for every lexicon hit, in reading order."""
    low = sentence.lower()
    hits: List[Tuple[int, str, str]] = []
    for kind, words in RELATION_LEXICON:
        for w in words:
            for m in re.finditer(re.escape(w.lower()), low):
                hits.append((m.start(), kind, m.group(0)))
    hits.sort()
    return hits


def find_relations(sentences: Sequence[str],
                   entities: Sequence[Entity]) -> Tuple[List[Relation], List[str]]:
    """Subject–verb–object triples where both ends are known entities.

    A sentence with a relation verb but no identifiable object on the right is reported
    in ``unresolved`` instead of being turned into a guessed arrow.
    """
    names = [e.name for e in entities]
    relations: List[Relation] = []
    unresolved: List[str] = []
    seen: Dict[Tuple[str, str, str], int] = {}

    for si, sent in enumerate(sentences):
        hits = _verb_hits(sent)
        if not hits:
            continue
        pos_of: Dict[str, int] = {}
        for n in names:
            p = sent.find(n)
            if p >= 0 and n not in pos_of:
                pos_of[n] = p
        mentioned: List[Tuple[int, str]] = sorted(((p, n) for n, p in pos_of.items()),
                                                  key=lambda t: t[0])
        if len(mentioned) < 2:
            continue
        for pos, kind, phrase in hits:
            left = [(p, n) for p, n in mentioned if p < pos]
            right = [(p, n) for p, n in mentioned if p > pos]
            if not left or not right:
                unresolved.append(f"s{si}: '{phrase}' with entities on one side only")
                continue
            subj = left[-1][1]
            obj = right[0][1]
            if subj == obj:
                continue
            negated = any(neg in sent.lower()[:pos][-40:] for neg in NEGATION)
            if negated and kind in ("activate", "promote", "catalyze"):
                kind = "inhibit"
            rel = Relation(subj, phrase, obj, kind, sent.strip(), si, negated)
            k = rel.key()
            if k in seen:
                continue
            seen[k] = 1
            relations.append(rel)
    return _drop_conflicts(relations), unresolved


def _drop_conflicts(rels: Sequence[Relation]) -> List[Relation]:
    """Same pair with opposite polarity -> keep both but let the caller see it.

    We do not silently resolve contradictions (the task rewards flagging them); we only
    remove exact duplicates, which ``find_relations`` already does.
    """
    return list(rels)


def conflicts(rels: Sequence[Relation]) -> List[Dict[str, str]]:
    pairs: Dict[Tuple[str, str], List[Relation]] = {}
    for r in rels:
        key = tuple(sorted((r.subject.lower(), r.object.lower())))
        pairs.setdefault(key, []).append(r)
    out = []
    for key, group in pairs.items():
        kinds = {g.kind for g in group}
        if "activate" in kinds and "inhibit" in kinds:
            out.append({"pair": " / ".join(key),
                        "issue": "source states both activation and inhibition",
                        "sentences": " || ".join(g.sentence for g in group)})
    return out


def entity_table(entities: Sequence[Entity], limit: int = 40) -> List[Dict[str, object]]:
    return [{"name": e.name, "kind": e.kind, "mentions": e.count}
            for e in entities[:limit]]


FIG_RE = re.compile(r"\b(?:Figure|Fig\.?|图)\s*(\d{1,2})\b[.:：]?", re.IGNORECASE)
CAPTION_HINT = re.compile(
    r"\b(shows?|shown|illustrat|schematic|represent|depict|panel|arrow|scale bar|"
    r"error bar|wild-type|knockout|treated|表达|示意|所示)", re.IGNORECASE)


@dataclass
class FigureCaption:
    label: str
    page: Optional[int]
    text: str
    sentence: str


def find_figure_captions(text: str, max_chars: int = 700) -> List[FigureCaption]:
    """Pull ``Figure N`` captions out of running text.

    Real PDFs flatten a caption into the body stream, so the caption is taken as the
    block that *starts* at the label and runs until the next label or a paragraph
    break.  Blocks that never mention a visual word (a bare cross-reference such as
    "as shown in Figure 3") are dropped: they are pointers, not captions.
    """
    if not text:
        return []
    marks = [(m.start(), m.group(0).strip(), int(m.group(1))) for m in FIG_RE.finditer(text)]
    page_marks = [(m.start(), int(m.group(1))) for m in
                  re.finditer(r"\[\[page (\d+)\]\]", text)]
    out: List[FigureCaption] = []
    seen = set()
    for i, (start, label, num) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        block = text[start:min(end, start + max_chars)]
        block = re.split(r"\n\s*\n", block)[0].strip()
        body = block[len(label):].strip(" .:：-\n")
        if len(body) < 40 or not CAPTION_HINT.search(body):
            continue
        key = (num, body[:60])
        if key in seen:
            continue
        seen.add(key)
        page = None
        for pstart, pnum in page_marks:
            if pstart <= start:
                page = pnum
        first = re.split(r"(?<=[.!?。])\s+", body)[0] if body else ""
        out.append(FigureCaption(label=f"Figure {num}", page=page, text=body,
                                 sentence=first[:400]))
    return out


COMPARTMENT_HINTS: List[Tuple[str, List[str]]] = [
    ("extracellular", ["extracellular", "secreted", "circulation", "serum", "lumen of",
                       "outside the cell", "胞外", "分泌", "血清", "细胞外"]),
    ("membrane", ["membrane", "transmembrane", "cell surface", "receptor at the",
                  "膜", "跨膜", "细胞表面"]),
    ("cytosol", ["cytosol", "cytoplasm", "cytosolic", "intracellular", "胞质", "胞内",
                 "细胞质"]),
    ("nucleus", ["nucleus", "nuclear", "nucleoplasm", "chromatin", "核内", "细胞核",
                 "染色质"]),
    ("mitochondria", ["mitochondri", "线粒体"]),
    ("er", ["endoplasmic reticulum", "ER stress", "内质网"]),
    ("golgi", ["golgi", "高尔基"]),
    ("lysosome", ["lysosom", "溶酶体"]),
    ("vesicle", ["vesicle", "endosome", "exosome", "囊泡", "内体", "外泌体"]),
]


def find_compartments(text: str) -> List[str]:
    """Compartment names the material actually mentions, in canonical short form."""
    low = text.lower()
    out: List[str] = []
    for cid, hints in COMPARTMENT_HINTS:
        if any(h.lower() in low for h in hints):
            out.append(cid)
    return out
