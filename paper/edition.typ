#let ink=rgb("#143958")
#let teal=rgb("#116866")
#let cn="LANG"=="zh"
#set document(title:"TITLE",author:"Sun Wu")
#set page(paper:"a4",margin:(x:23mm,top:23mm,bottom:22mm),
header:context [#set text(font:"Arial",size:8pt,fill:teal)
#strong[MEGUMI] #h(1fr) #text(font:("Arial","Microsoft YaHei"))[SUBJECT]
#v(-3pt)
#line(length:100%,stroke:0.6pt+teal)],
footer:context [#set text(font:"Arial",size:8pt,fill:ink)
Sun Wu #h(1fr) 2026.12 #h(1fr) #counter(page).display("1 / 1",both:true)])
#set text(font:("Times New Roman","SimSun"),lang:"LANG",size:if cn {10.3pt} else {11pt},fill:rgb("#192733"))
#set par(justify:true,leading:if cn {0.85em} else {0.61em},spacing:0.95em)
#show heading: set text(font:("Arial","Microsoft YaHei"),fill:ink)
#show heading.where(level:1):set text(size:16pt)
#show heading.where(level:2):set text(size:12.3pt,fill:teal)
#show heading.where(level:3):set text(size:10.7pt)
#show link:set text(fill:teal)
#show figure.where(kind:table):set text(size:8.45pt)
#show table:set par(leading:0.45em,justify:false)
#set table(stroke:none,inset:(x:4pt,y:5pt),fill:(_,y)=>if y==0 {ink} else if calc.odd(y) {rgb("#edf3f6")})
#show table.cell.where(y:0):set text(fill:white,weight:"bold")
#show figure.caption:set text(size:8.8pt)
#set figure(gap:5pt)
#v(8pt)
#block(width:100%)[#set par(justify:false,leading:0.5em)
#text(font:("Arial","Microsoft YaHei"),weight:"bold",fill:ink,size:if cn {20pt} else {21pt})[TITLE]]
#v(4pt)
#text(size:11pt,fill:teal)[*Sun Wu*  ·  #if cn [独立研究者] else [Independent researcher]  ·  by5892q\@sjtu.edu.cn]
#v(7pt)
