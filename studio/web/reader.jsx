import React,{useState} from 'react'

// A page turn changes only the local reading cursor. No simulation API here.
export function Reader({view,face,prompt,seen,children}){
  const {info,roles,labels,copy:u,ids,lines:history}=view
  const [index,go]=useState(0)
  const {actor,turn}=info, stage=u.stage
  const pages=[]
  function add(name,text,channel,sender=actor){
    for(const line of (text||'').split(/\n+/))if(line.trim())pages.push({name,text:line,channel,sender})
  }
  const prev=seen?[]:info.previous||[]
  const current=history.filter(e=>e.turn===turn-1)
  for(const id of prev)add(roles[actor],stage.reminders?.[id]||labels[id],labels[id])
  if(!seen&&turn>0){
    pages.push(...current)
    if(!current.length)add(roles[actor],'这一轮，我没听见其他人的消息。','身边的动静')
  }
  if(!turn)add(roles[actor],stage.opening?.[ids[actor]],'开场')
  add(roles[actor],prompt,stage.locations?.[(info.logical_round??turn)+1])
  const page=pages[index]
  const img=page&&face(page.sender,page.symbol)
  const badges=Object.entries(info.visible||{}).map(([k,value])=>{
    const texts=stage.indicators?.[k]
    return (texts?.[value]??texts?.['*'])?.replace('{value}',value)
  }).filter(Boolean)
  return <section className="stInbox">
    {page?<div className="vnPanel">
      {img&&<img className="vnFace" src={img} alt=""/>}
      <div className="vnTools">
        <span>{roles[actor]} 视角　 {index+1} / {pages.length}</span>
        <button className="skipLines" onClick={()=>go(pages.length)}>直接看选项 ›</button>
      </div>
      <div className="vnBox" aria-live="polite">
        <strong>{page.name}</strong>　<span>{page.channel}{page.missing?' · 内容不可见':''}</span>
        <p>{page.text}</p>
        <div className="vnNav">
          <button disabled={!index} onClick={()=>go(index-1)}>‹ 上一句</button>
          <button className="vnNext" autoFocus onClick={()=>go(index+1)}>{index+1===pages.length?'继续':'下一句'}　›</button>
        </div>
      </div>
    </div>:<>
      {!!pages.length&&<button className="backLines" onClick={()=>go(0)}>‹ 再读一遍</button>}
      {!!badges.length&&<div className="stRead">{badges.map(x=><span key={x}>{x}</span>)}</div>}
      {children}
    </>}
    {!page&&!!(prev.length+history.length)&&<details className="vnLog">
      <summary>我的见闻 · {roles[actor]}　{history.length} 条</summary>
      {prev.length>0&&<div className="stReceipt">上一次我选了<strong>{prev.map(x=>labels[x]).join(' + ')}</strong></div>}
      {[...history].reverse().map(e=><div key={e.id} className={e.missing?'stHidden':''}>
        <small>第 {e.turn+1} 步　{e.name} · {e.channel}{e.missing?' · 内容不可见':''}</small><p>{e.text}</p>
      </div>)}
    </details>}
  </section>
}
