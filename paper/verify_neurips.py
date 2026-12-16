"""Acceptance checks for the NeurIPS D&B bilingual submission."""
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE
body = (HERE / "neurips_body.tex").read_text(encoding="utf-8")
en = (HERE / "MEGUMI_neurips_en.tex").read_text(encoding="utf-8")

# 1. numbers identical to the released reports
NUMBERS = [
    "0.0", "1,093", "91", "729", "200", "17/17", "29/29", "98.10", "0.00090",
    "26.52", "1.420", "1.172", "14.769460", "14.77", "0.055414", "0.0554",
    "0.330996", "0.333333", "0.002832", "-0.084530", "0.062585", "-0.058380",
    "0.139153", "0.335908", "0.464714", "0.258140", "0.241577",
    "0.006053", "0.109738", "0.239112", "0.019025", "0.260238",
    "0.00103528", "0.0141613", "0.005", "0.02", "0.03", "0.08",
    "20261215", "65,536", "1884.1", "2.99", "0.0",
]
missing = [n for n in NUMBERS if n not in body and n not in en]
print("numbers checked", len(NUMBERS), "missing", missing)

# 2. banned phrasing
EN_BAN = re.compile(r"delve|tapestry|realm|landscape|pivotal|paramount|underscore|"
                    r"foster|harness|intricate|multifaceted|nuanced|testament|leverage|"
                    r"shed light|pave the way|bridge the gap|it is worth noting|notably|"
                    r"crucially|in summary|overall|remarkably|significantly outperforms",
                    re.I)
ZH_BAN = re.compile(r"值得注意的是|综上所述|不仅如此|极大地|深刻地|架起桥梁|"
                    r"奠定坚实基础|赋能|闭环|呈现出.*态势")
print("banned EN", EN_BAN.findall(body + en), "banned ZH", ZH_BAN.findall(body + en))

# 3. abstract length
a = en.index(r"\begin{abstract}")
b = en.index(r"\end{abstract}")
abstract = en[a:b].split("}%{")[-1].rsplit("}", 1)[0]
words = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-\%\.\+/]*", abstract)
print("abstract words", len(words), "in [200,230]", 200 <= len(words) <= 230)

# 4. structure
sections = re.findall(r"\\section\{\\bi\{[^}]*\}\{([^}]*)\}\}", body)
print("sections", sections)
print("core tables", len(re.findall(r"\\label\{tab:", body)), "figure", body.count(r"\megumifigure"))
print("appendix labels", re.findall(r"\\label\{(app:\w+)\}", body))
cl = (HERE / "neurips_checklist_filled.tex").read_text(encoding="utf-8")
print("checklist answers", len(re.findall(r"\\answer(?:Yes|No|NA)\{\}", cl)),
      "TODO left", cl.count(r"\answerTODO"), "justifications", cl.count(r"\justification{"))

# 5. LaTeX logs and PDFs
for lang in ("en", "zh"):
    log = (OUT / f"MEGUMI_neurips_{lang}.log").read_text(encoding="utf-8", errors="replace")
    pdf = HERE / f"MEGUMI_neurips_{lang}.pdf"
    info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True,
                          errors="replace").stdout
    pages = int(re.search(r"Pages:\s+(\d+)", info).group(1))
    bodypage = int(re.search(r"BODY_END_PAGE=(\d+)", log).group(1))
    text = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True).stdout
    print(lang, "total pages", pages, "body end page", bodypage,
          "?? count", text.count("??"),
          "errors", len(re.findall(r"(?m)^!", log)),
          "overfull", log.count("Overfull"),
          "undefined citations", log.count("undefined citations"),
          "missing char", log.count("Missing character"),
          "font warning", log.count("Font Warning"))
    # key strings rendered
    print("  rendered", [s for s in ("References", "NeurIPS Paper Checklist", "Datasheet")
                         if s in text])
