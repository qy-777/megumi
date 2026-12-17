import {planMenu} from './menu.js'
import React,{useState} from 'react'

// Remount by (session, turn, actor). Do not leave the preceding seat's DOM behind.
export function PrivateTurn({seats,role,children}){
  const [open,show]=useState(false)
  if(!open&&seats.filter(x=>x==='human').length>1)
    return <button className="stPrimary" onClick={()=>show(true)}>请把屏幕交给 {role} · 查看自己的消息</button>
  return children
}

export function ActionPlan({view,busy,submit,detail,draft}){
  const local=useState([])
  const [picks,choose]=draft||local
  const {legal,info,actions,labels,copy:u}=view
  const multiple=legal.some(row=>row.length>1)
  const {next,exact}=planMenu(legal,picks)
  const ids=[...new Set(legal.flat())].sort((a,b)=>Number(a==='idle')-Number(b==='idle'))
  const amount=(id,k)=>actions[id]?.cost[k]||0
  const resources=(info.resource_names||[]).map((k,i)=>{
    const used=picks.reduce((sum,id)=>sum+amount(id,k),0)
    return used?(u.stage?.resources[k]||k)+' '+Number(used.toFixed(6))+' / '+info.budget[i]:null
  }).filter(Boolean)
  const title=x=>labels[x]||x
  return <>
    {multiple&&<div className="draft">
      <strong>本轮安排</strong>　{picks.length?'点已选项可撤回':'可组合多项，选好后一起提交'}
      <div>{picks.map((x,i)=><button disabled={busy} key={i} onClick={()=>choose(picks.filter((_,j)=>i!==j))}>{title(x)} ×</button>)}</div>
      <small aria-live="polite">{resources.join('　')}</small>
      <button className="confirmPlan" disabled={busy||!exact} onClick={()=>submit(exact)}>提交本轮安排{picks.length?' · '+picks.length+' 项':''}</button>
    </div>}
    {detail?<div className="stActions">{ids.map(x=>button(x))}</div>:ids.map(x=>button(x))}
  </>
  function button(x){
    return <button key={x} data-action={x} disabled={busy||!next.has(x)} title={!next.has(x)?'与当前安排不能同时提交，请先撤回已选项':undefined}
      onClick={()=>multiple?choose([...picks,x]):submit(legal.find(row=>row[0]===x))}>
      {detail?detail(x):title(x)}
    </button>
  }
}
