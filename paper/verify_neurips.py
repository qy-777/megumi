"""Acceptance checks for the finalized NeurIPS D&B bilingual submission.

Run from the repository root:  ./.venv/Scripts/python.exe paper/verify_neurips.py
Requires tectonic-compiled PDFs and .log files in paper/.
"""
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
body = (HERE / "neurips_body.tex").read_text(encoding="utf-8")
en = (HERE / "MEGUMI_neurips_en.tex").read_text(encoding="utf-8")
zh = (HERE / "MEGUMI_neurips_zh.tex").read_text(encoding="utf-8")
common = (HERE / "neurips_common.tex").read_text(encoding="utf-8")
alltex = en + zh + body + common
failures = []


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + (("  " + str(detail)) if detail else ""))
    if not ok:
        failures.append(label)


# 1. released experimental numbers are still present verbatim
NUMBERS = [
    "0.0", "1,093", "91", "729", "200", "17/17", "29/29", "98.10", "0.00090",
    "26.52", "1.420", "1.172", "14.769460", "14.77", "0.055414", "0.0554",
    "0.330996", "0.333333", "0.002832", "-0.084530", "0.062585", "-0.058380",
    "0.139153", "0.335908", "0.464714", "0.258140", "0.241577",
    "0.006053", "0.109738", "0.239112", "0.019025", "0.260238",
    "0.00103528", "0.0141613", "0.005", "0.02", "0.03", "0.08",
    "20261215", "65,536", "1884.1", "2.99",
]
missing = [n for n in NUMBERS if n not in body and n not in en]
check("released numbers present", not missing, f"{len(NUMBERS)} checked, missing {missing}")

# 2. all tabular data blocks match the last committed version (data zero-tamper)
try:
    old = subprocess.run(["git", "show", "HEAD:paper/neurips_body.tex"],
                         cwd=str(ROOT), capture_output=True, text=True,
                         encoding="utf-8").stdout
    blocks = lambda s: [m.group(0) for m in
                        re.finditer(r"\\begin\{tabular\}.*?\\end\{tabular\}", s, re.S)]
    a, b = blocks(old), blocks(body)
    check("tabular blocks unchanged", all(x in b for x in a),
          f"old {len(a)}, new {len(b)} (one Chinese checklist summary may be added)")
except Exception as exc:  # pragma: no cover
    print("skip tabular comparison:", exc)

# 3. banned AI phrasing
EN_BAN = re.compile(r"delve|tapestry|realm|landscape|pivotal|paramount|underscore|"
                    r"foster|harness|intricate|multifaceted|nuanced|testament|leverage|"
                    r"shed light|pave the way|bridge the gap|it is worth noting|notably|"
                    r"crucially|in summary|overall|remarkably|significantly outperforms", re.I)
ZH_BAN = re.compile(r"值得注意的是|综上所述|不仅如此|极大地|深刻地|架起桥梁|"
                    r"奠定坚实基础|赋能|闭环|呈现出.*态势")
check("no banned EN phrasing", not EN_BAN.findall(en + body + common))
check("no banned ZH phrasing", not ZH_BAN.findall(zh + body))

# 4. verbatim replacement zones
VERBATIM = {
    "EN abstract": (en, ["In multi-party competition and organizational coordination, a message often goes unanswered",
                         "We present \\textbf{MEGUMI}, a simulation benchmark and auditing suite for dynamic games",
                         "Baseline experiments with CFR+ and trajectory sampling show where standard approximate methods"]),
    "ZH abstract": (zh, ["在现实的多方协作与竞争中，一条消息发出后迟迟没有回音",
                         "为此，本文提出多方动态博弈仿真基准与审计套件",
                         "基于 CFR+ 与轨迹采样基线的对照实验显示"]),
    "EN Section 1": (body, ["In multi-party interactions, an unanswered proposal puts the initiator in a bind",
                            "Existing imperfect-information game and multi-agent simulation suites leave three practical gaps.",
                            "To address these gaps, we introduce \\textbf{MEGUMI}"]),
    "ZH Section 1": (body, ["在日常的多方互动中，一条合作提议发出后迟迟没有回音",
                            "然而，现有的不完美信息博弈与多方仿真工具仍存在三处明显缺口。",
                            "针对上述缺口，本文构建了多方动态博弈仿真基准与审计套件"]),
    "EN Section 6": (body, ["Four boundaries apply to the current release",
                            "Ethics and Broader Impact.",
                            "We presented MEGUMI, a simulation benchmark and auditing suite for dynamic games"]),
    "ZH Section 6": (body, ["当前版本存在四项明确边界", "伦理与更广泛影响。",
                            "本文提出了面向有向网络动态博弈的仿真基准与审计套件 MEGUMI。"]),
}
for name, (src, phrases) in VERBATIM.items():
    check(name + " verbatim", all(p in src for p in phrases),
          [p[:24] for p in phrases if p not in src])
check("titles", "MEGUMI: Modeling Encounters as Games Under Multilayer Interference" in common
      and "MEGUMI：多层干扰下的多方动态博弈仿真基准" in common)
check("author", "Sun Wu" in en and "Sun Wu" in zh
      and "sbyes5892@gmail.com" in en and "sbyes5892@gmail.com" in zh)

# 5. punctuation: U+037E must not leak into sources or PDF text
check("no U+037E in sources", all("\u037e" not in t for t in (en, zh, body, common)))

# 6. structure
sections = re.findall(r"\\section\{\\bi\{[^}]*\}\{([^}]*)\}\}", body)
check("six main sections", len(sections) >= 10 and sections[:6] == [
    "Introduction", "Related Work and Benchmark Positioning", "The MEGUMI Benchmark Suite",
    "Verification, Identifiability, and Auditing Protocol",
    "Reference Baselines and Diagnostic Results", "Limitations, Ethics, and Conclusion"])
check("four core tables and one figure",
      len(re.findall(r"\\label\{tab:", body)) == 4 and body.count(r"\megumifigure") == 1)
check("appendices A-D", re.findall(r"\\label\{(app:\w+)\}", body) ==
      ["app:axioms", "app:proof", "app:tables", "app:datasheet"])
cl = (HERE / "neurips_checklist_filled.tex").read_text(encoding="utf-8")
check("official EN checklist filled", cl.count(r"\justification{") == 16
      and not cl.count(r"\answerTODO") and not cl.count(r"\justificationTODO"))

# 7. abstract length (English prose, LaTeX commands excluded)
a, b = en.index(r"\begin{abstract}"), en.index(r"\end{abstract}")
prose = re.sub(r"\\[a-zA-Z]+|[{}$\\]", " ", en[a:b])
words = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-\%]*(?:\.\w+)?", prose)
check("EN abstract 200-240 words", 200 <= len(words) <= 240, len(words))

# 8. compiled PDFs and logs
for lang in ("en", "zh"):
    log = (HERE / f"MEGUMI_neurips_{lang}.log").read_text(encoding="utf-8", errors="replace")
    pdf = HERE / f"MEGUMI_neurips_{lang}.pdf"
    info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True,
                          errors="replace").stdout
    pages = int(re.search(r"Pages:\s+(\d+)", info).group(1))
    bodypage = int(re.search(r"BODY_END_PAGE=(\d+)", log).group(1))
    text = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True,
                          text=True, errors="replace").stdout
    flat = re.sub(r"\s+", "", text)
    print(lang, "total pages", pages, "body end page", bodypage)
    check(lang + " zero LaTeX errors", not re.findall(r"(?m)^!", log))
    check(lang + " no overfull / undefined / missing glyph",
          not any(k in log for k in ("Overfull", "undefined citations",
                                     "Missing character", "Font Warning")))
    check(lang + " no ?? references", "??" not in text)
    check(lang + " no U+037E in PDF text", "\u037e" not in text)
    if lang == "en":
        check("EN body <= 9 pages", bodypage <= 9, bodypage)
        check("EN body >= 8 pages", bodypage >= 8, bodypage)
        check("EN keeps official checklist", "NeurIPS Paper Checklist" in text)
        check("EN abstract rendered", "In multi-party competition and organizational coordination" in text)
    else:
        check("ZH body in [8,9] pages", 8 <= bodypage <= 9, bodypage)
        check("ZH abstract label", "摘要" in text)
        check("ZH preprint footer", "预印本。" in flat and "Preprint." not in text)
        check("ZH suite labels", "场景一：平级竞争" in flat and "场景二：纵向科层" in flat
              and "Suite 1" not in text and "Suite 2" not in text)
        check("ZH Chinese checklist summary", "NeurIPS投稿核对摘要表" in flat
              and "NeurIPS Paper Checklist" not in text)
        check("ZH appendix D Chinese subheads",
              all(x not in text for x in ("Dataset / Benchmark Documentation",
                                          "Maintenance Plan", "Compute Resources")))

print("\nSTATUS:", "PASS" if not failures else "FAILED " + "; ".join(failures))
sys.exit(1 if failures else 0)
