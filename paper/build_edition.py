"""Run with Python, pypandoc_binary 1.17 and typst 0.15.2. Fonts: Times New Roman, SimSun, Microsoft YaHei."""
import re
from pathlib import Path
import pypandoc
import typst

HERE = Path(__file__).resolve().parent
REPO = "https://github.com/qy-777/megumi/blob/main/"
def read(name):
    return (HERE/name).read_text(encoding="utf-8-sig")

def convert(s, fmt='markdown'):
    return pypandoc.convert_text(s, "typst", format=fmt, extra_args=["--wrap=none"]).replace("\r","").replace("------","—")

def formal(zh):
    tex = read("main_zh.tex" if zh else "main.tex")
    intro, model = tex.split(r"\section")[1:3]
    axioms = intro.split(r"\subsection")[-1].split("\n",1)[1]
    parts = re.split(r"\\begin\{axiom\}\[(.*?)\]\s*(.*?)\\end\{axiom\}",axioms,flags=re.S)
    lines = []
    for i in range(1,len(parts),3):
        name,body,note = parts[i:i+3]
        lines.append("**"+("公理" if zh else "Axiom ")+str((i+2)//3)+" · "+name+"**　"+body.strip()+"\n\n"+re.sub(r"\\paragraph\{(.*?)\}",r"**\1**　",note.strip()))
    s = convert(r"\section"+model,"latex")
    s = s.replace("= ","= 2 ",1)
    n = iter(range(1,10))
    s = re.sub(r"^== ",lambda _:"== 2."+str(next(n))+" ",s,flags=re.M)
    return s.replace("#figure(",convert("\n\n".join(lines))+"\n\n#figure(",1)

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

def build(zh):
    lang = "zh" if zh else "en"
    if zh:
        body = read("intro_zh_review.md")+"\n\n[MODEL]\n\n"
        for k in (3,4,5):
            s = read(f"section{k}_zh_review.md").split("\n---")[0]
            body += re.sub(r"\[\^.*?\]","",s)+"\n\n"
        body+=read("conclusion_zh.md")
    else:
        body=english()
    body += "\n\n## " + ("参考文献" if zh else "References") + "\n\n" + read("references.md")
    title,body=body.split("\n",1)
    body=body.replace("](../","]("+REPO)
    first,last=body.split("[MODEL]")
    source=convert(first)+"\n\n"+formal(zh)+"\n\n"+convert(last)
    source=re.sub(r"^<[^>\n]+>\n","",source,flags=re.M)
    if zh:
        source=re.sub(r"^= (6) ",r"#pagebreak(weak: true)\n= \1 ",source,flags=re.M)
    source=re.sub(r"^#strong\[((?:表 |Table )\d-\d.*?)\]$",r"#block(sticky: true, above: 10pt, below: 4pt)[#text(size: 9.3pt, weight: 700, fill: ink)[\1]]",source,flags=re.M)
    header=read("edition.typ").replace("LANG",lang).replace("TITLE",title[2:].strip().replace("——", " #linebreak()")).replace("SUBJECT","多方动态博弈" if zh else "Dynamic games on directed networks")
    pdf=HERE/f"MEGUMI_{lang}.pdf"
    try:
        data,warnings=typst.compile_with_warnings((header+"\n"+source).encode(),root=str(HERE))
    except typst.TypstError as exc:
        print(exc.diagnostic[:1200])
        raise
    pdf.write_bytes(data)
    print(pdf.name,len(data),set(map(str,warnings)))

if __name__=="__main__":
    build(True)
    build(False)
