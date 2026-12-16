"""Generate bilingual XeLaTeX from the shared model, tables and bibliography."""
import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

import pypandoc

HERE = Path(__file__).resolve().parent
REPO = "https://github.com/qy-777/megumi/blob/main/"


def read(name):
    return (HERE/name).read_text(encoding="utf-8-sig")


def latex(s):
    return pypandoc.convert_text(
        s, "latex", format="markdown-auto_identifiers-smart", extra_args=["--wrap=none"]
    ).replace("\r", "").strip()


def formal(zh):
    tex = read("main_zh.tex" if zh else "main.tex")
    intro, model = tex.split(r"\section")[1:3]
    axioms = intro.split(r"\subsection")[-1].split("\n", 1)[1]
    s = r"\section" + model
    s = s.replace(r"\begin{table}[H]", axioms + r"\par\medskip\noindent\begin{minipage}{\linewidth}")
    s = s.replace(r"\caption{", r"\captionof{table}{").replace(r"\end{table}", r"\end{minipage}\par\medskip")
    for rule in ("toprule","midrule","bottomrule"):
        s = s.replace(r"\hline", "\\"+rule, 1)
    s = s.replace("参与者","参与人").replace("第 $t$ 期",r"第~$t$~期")
    return re.sub(r"(\\subsection\{(?:随机可见性|Stochastic visibility).*?\})",r"\1\n\\channelplot",s)



def tables():
    for k in (4,5):
        text = read(f"section{k}_zh_review.md")
        for block in re.findall(r"(?m)(?:^\|.*\n)+",text):
            yield block.strip().splitlines()

def english():
    blocks = iter(tables())
    def fill(match):
        head,*labels = match[1].strip().splitlines()
        raw = next(blocks)
        out = [head,raw[1]]
        assert not labels or len(labels)==len(raw)-2
        for i,row in enumerate(raw[2:]):
            cells = row.split("|")
            if labels:
                items=labels[i].split("|")
                cells[1:1+len(items)] = items
            out.append("|".join(cells))
        return "\n".join(out)
    result = re.sub(r"\[TABLE\n(.*?)\nEND\]",fill,read("edition_en.md"),flags=re.S)
    assert not next(blocks,None) and not re.search("[一-龥]",result)
    return result


def guide(zh):
    lines = [
        ("比例与差值。表内比例从 0 到 1。除另作说明，差值取高水平减低水平。0.01 的比例差等于 1 个百分点。",
         "Proportions run from 0 to 1. Unless specified, effects are high minus low. A difference of 0.01 in a proportion is one percentage point."),
        ("下尾 CVaR-10%。每组环境内取最低一成结果的平均值，再跨环境平均。份额低尾表示不利处境，分心低尾则意味着分心较少。",
         "Lower-tail CVaR-10% averages the bottom tenth within each environment, then across environments. Low share is adverse, whereas low distraction is favorable."),
        ("一级证据（Tier-1）。效应超过实际影响门槛并通过多项统计检验。未通过并不等于没有影响。判据见附录 A。",
         "Tier 1 requires practical relevance and multiple statistical checks. Failure to qualify does not establish zero effect. See Appendix A."),
        ("大跨度对照。从完全关闭到高度开放的差异反映两种制度的距离，不能直接折算成微调一步的回报。",
         "Wide contrasts compare regimes. Moving from closed to nearly open access does not identify the return to a small change.")
    ]
    return "\\guide{\n"+latex("\n\n".join(x[0 if zh else 1] for x in lines))+"\n}"


def grid(raw, cap):
    rows = [[x.strip() for x in l.strip().strip("|").split("|")] for l in raw.strip().splitlines()]
    del rows[1]
    name = re.search(r"[456]-\d",cap)[0]
    if name=="5-2":
        rows[0][0]=r"$\lambda\backslash v$"
    n=len(rows[0])
    left=2 if name in ("4-1","4-4","5-3") else 0 if name in ("4-2","5-1","5-2") else 1
    spec="l"*left+"r"*(n-left)
    compact = name in ("4-3", "4-6")
    if compact:
        spec = "l" + "c" * (n - 1)
    if name=="6-1":
        spec="p{.18\\linewidth}p{.374\\linewidth}p{.374\\linewidth}"
        spec=spec.replace("p{",r">{\raggedright\arraybackslash}p{")
    out=[r"\par\medskip\noindent\begin{minipage}{\linewidth}\centering",
         r"{\small\bfseries "+cap+r"\par}\smallskip",
         r"\footnotesize\setlength{\tabcolsep}{5pt}\renewcommand{\arraystretch}{1.3}" if compact else
         r"\small\setlength{\tabcolsep}{4pt}\renewcommand{\arraystretch}{1.19}",
         r"\begin{adjustbox}{max width=\linewidth}\begin{tabular}{@{}"+spec+r"@{}}\toprule"]
    if name == "4-6":
        zh = cap.startswith("表")
        local, stress = ("局部档", "压力档") if zh else ("Local", "Stress")
        out.append(r" & " + local + r" & \multicolumn{4}{c}{" + stress + r"}\\")
        out.append(r"\cmidrule(lr){2-2}\cmidrule(l){3-6}")
        rows[0] = ([rows[0][0], "绝对斜率", "绝对斜率", "相关系数", "平均绝对响应", "两倍配对均值标准误"]
                   if zh else [rows[0][0], "Abs. slope", "Abs. slope", "$r$", "Mean absolute change", rows[0][-1]])
    for i,row in enumerate(rows):
        assert len(row)==n,(row,n)
        cells=[]
        for cell in row:
            if re.fullmatch(r"[+−-]?\d[\d,.]*",cell):
                cell="$"+cell.replace("−","-").replace(",","{,}")+"$"
            elif "$" not in cell:
                cell=cell.replace("%",r"\%").replace("Δ",r"$\Delta$").replace("−",r"$-$")
            cells.append(cell)
        out.append(" & ".join(cells)+r"\\")
        if i==0:
            out.append(r"\midrule")
    return "\n".join(out+[r"\bottomrule\end{tabular}\end{adjustbox}\end{minipage}\par\medskip"])


def bibliography():
    result=[r"\begin{thebibliography}{99}\small\setlength{\itemsep}{3pt}"]
    for line in read("references.md").splitlines():
        key,url,entry=line.split(" | ")
        if url.startswith("10."):
            url="https://doi.org/"+url
        entry=re.sub(r"\*([^*]+)\*",r"\\emph{\1}",entry.replace("&",r"\&"))
        result.append(r"\bibitem{"+key+r"}\href{"+url+"}{"+entry+"}")
    return "\n".join(result+[r"\end{thebibliography}"])


def render(zh):
    if zh:
        chapters=[read("intro_zh_review.md"),"[MODEL]"]
        for k in (3,4,5):
            chapters.append(re.sub(r"\[\^.*?\]","",read(f"section{k}_zh_review.md").split("\n---")[0]))
        body="\n\n".join(chapters+[read("conclusion_zh.md"),read("appendix_zh.md")])
    else:
        body=english()
    title,body=body.split("\n",1)
    body=body.replace("](../","]("+REPO)
    inserts={"MODEL":formal(zh),"GUIDE":guide(zh),"ORG":r"\orgplot","PEER":r"\peerplot"}
    def block(m):
        key="BOX"+str(len(inserts))
        inserts[key]=grid(m[2],m[1])
        return "["+key+"]\n\n"
    body=re.sub(r"(?m)^\*\*((?:表 |Table )[456]-\d[^\n]+?)\*\*\s*\n((?:^\|.*\n)+)",block,body)
    assert len(inserts)==16, list(inserts)
    body=re.sub(r"^(#{1,3}) [1-6](?:\.\d+)* ",r"\1 ",body,flags=re.M)
    body=re.sub(r"^(##) [ABC]　?",r"\1 ",body,flags=re.M) if zh else re.sub(r"^## [ABC] ","## ",body,flags=re.M)
    body=body.replace("## 摘要","").replace("## Abstract","")
    s=latex(body)
    for key,value in inserts.items():
        token="{[}"+key+"{]}"
        assert token in s,key
        s=s.replace(token,value)
    s=s.replace("−",r"\ensuremath{-}").replace("Δ",r"\ensuremath{\Delta}").replace("×",r"\ensuremath{\times}")
    s=s.replace("→",r"\ensuremath{\to}").replace("≤",r"\ensuremath{\le}").replace("≥",r"\ensuremath{\ge}")
    s=s.replace("　"," ")
    intro,rest=s.split(r"\section{",1)
    rest=r"\section{"+rest
    appendix="技术附录　怎样复核实验" if zh else "Technical appendix"
    rest=rest.replace(r"\section{"+appendix.replace("　"," ")+"}",r"\clearpage\appendix\section*{"+appendix.replace("　"," ")+r"}\addcontentsline{toc}{section}{"+appendix.replace("　"," ")+r"}\renewcommand{\thesubsection}{\Alph{subsection}}\setcounter{subsection}{0}")
    rest=re.sub(r"\\section\{",r"\\Needspace{10\\baselineskip}\\section{",rest)
    if not zh:
        conclusion = r"\section{Conclusions,"
        rest = rest.replace(conclusion, r"\clearpage" + conclusion)
    rest=r"\clearpage"+rest
    rest=rest.replace(r"\subsubsection{",r"\Needspace{7\baselineskip}\subsubsection{")
    rest=rest.replace(r"\subsection{",r"\Needspace{6\baselineskip}\subsection{")
    assert r"\appendix" in rest
    return "\n".join([r"\documentclass[11pt,a4paper]{article}",r"\newif\ifChinese",
          r"\Chinesetrue" if zh else r"\Chinesefalse",r"\newcommand{\papertitle}{"+title[2:].strip()+"}",
          r"\input{preprint.tex}",r"\begin{document}\frontmatterpage\begin{abstract}",
          intro,r"\end{abstract}\vspace{5mm}\tableofcontents",rest,
          r"\clearpage\phantomsection\addcontentsline{toc}{section}{\refname}",
          bibliography(),r"\end{document}",""])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--lang",choices=("zh","en","both"),default="both")
    parser.add_argument("--source-only",action="store_true")
    args=parser.parse_args()
    for lang in ("zh","en"):
        if args.lang not in ("both",lang):
            continue
        name="MEGUMI_"+lang
        src=render(lang=="zh")
        (HERE/(name+".tex")).write_text(src,encoding="utf8")
        if args.source_only:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ.copy()
            if os.name == "nt" and not env.get("FONTCONFIG_FILE"):
                conf = Path(tmp, "fonts.conf")
                conf.write_text(f"<fontconfig><cachedir>{Path(tmp).as_posix()}</cachedir></fontconfig>", encoding="utf8")
                env["FONTCONFIG_FILE"] = str(conf)
            subprocess.run(["tectonic","--keep-logs","--outdir",tmp,name+".tex"],cwd=HERE,env=env,check=True)
            log=Path(tmp,name+".log").read_text(encoding="utf8",errors="replace")
            issues=re.findall(r"(?m)^.*(?:Overfull|Missing character:|Warning:|Underfull).*",log)
            if issues:
                raise RuntimeError("\n".join(issues))
            (HERE/(name+".pdf")).write_bytes(Path(tmp,name+".pdf").read_bytes())


if __name__=="__main__":
    main()
