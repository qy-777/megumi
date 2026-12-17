import React,{useState,useRef,useEffect} from 'react'
import {call,download} from './api'

const modes={script:'规则',random:'随机',human:'人类',solver:'最佳回应',cfr:'局部 CFR+',llm:'语言模型'}
export default function SeatBox({name,roles,labels}){
  const [seats,setSeats]=useState(roles.map(()=>'script'))
  const [providers,list]=useState({}),[options,configure]=useState({provider:'ollama'})
  const [sid,start]=useState(''),[pending,ask]=useState(null),[busy,wait]=useState(false)
  const [log,show]=useState([]),[report,finish]=useState(null),[message,note]=useState('')
  const [choice,pick]=useState(0)
  const key=useRef(null)
  const row=report?.bundle.actions[choice]
  async function compare(action){
    try{
      const [t,actor]=row
      const diff=await call('replay/counterfactual',{bundle:report.bundle,at_step:t,actions:[{actor,t,action}]})
      note('固定其他动作 · 得分变化 '+Object.values(diff.delta_s).map(x=>x.toFixed(3)).join(' / ')+
        ' · 观测分叉 '+diff.observation_differences.length+' 处')
    }catch{note('无法重放，请检查替换动作与后续资源约束。')}
  }
  useEffect(()=>{call('llm/presets').then(list).catch(e=>note(e.message))},[])
  const config=()=>({...options,api_key:key.current?.value||''})
  async function run(command,actions={}){
    const interrupt=['pause','abort'].includes(command)
    if(!interrupt)wait(true)
    note('')
    try{
      if(command==='probe')return note((await call('llm/probe',config())).message)
      if(interrupt){
        const r=await call('seats/advance',{session_id:sid,command})
        if(r.state==='ABORTED'){start('');ask(null)}
        return note(r.state)
      }
      const setup={template:name,seats:{...seats}}
      const credentials=Object.fromEntries(Object.entries(seats).filter(([,s])=>s==='llm').map(([i])=>[i,config()]))
      if(!sid){finish(null);pick(0);show([])}
      if(command==='batch'){
        const r=await call('seats/batch',{...setup,credentials,seeds:[20261215,20261216,20261217]})
        return note(r.episodes+' 局 · 内耗 '+(100*r.internal_fraction).toFixed(1)+'% · 重试 '+(100*r.retry_rate).toFixed(1)+'% · 相对求解基线 '+r.solver_delta.map(x=>x.toFixed(3)).join(' / '))
      }
      const session_id=sid||(await call('seats/start',setup)).session_id
      start(session_id)
      const res=await fetch('/api/seats/advance',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({session_id,credentials,command,actions})})
      if(!res.ok)throw Error('推进失败 · HTTP '+res.status)
      const reader=res.body.getReader(),decoder=new TextDecoder()
      let buf=''
      for(;;){
        const {value,done}=await reader.read()
        if(done)break
        buf+=decoder.decode(value,{stream:true})
        const rows=buf.split('\n\n')
        buf=rows.pop()
        for(const line of rows){
          const r=JSON.parse(line.slice(6))
          if(r.event==='error')throw Error(r.message)
          ask(r.event==='waiting'?r:null)
          if(r.event==='seat_thinking')note(roles[r.actor]+' 正在选择…')
          if(r.event==='seat_decided')show(old=>[...old,roles[r.actor]+' · '+r.actions.map(a=>labels[a]||a).join(' + ')+' '+r.rationale+(r.fallback?'（已降级）':'')])
          if(r.event==='step_settled')note('第 '+r.turn+' 轮已结算')
          if(r.event==='report'){finish(r);start('')}
        }
      }
    }catch(e){note(e.message)}finally{if(!interrupt)wait(false)}
  }
  return <details className="seatbox"><summary>混编测试盒 · 逐轮观察与批量对照</summary>
    <fieldset disabled={busy||!!sid} className="row">{roles.map((role,i)=><label key={i}>{role}
      <select value={seats[i]} onChange={e=>setSeats(seats.map((s,j)=>i===j?e.target.value:s))}>
        {Object.entries(modes).map(([id,l])=><option key={id} value={id}>{l}</option>)}</select></label>)}</fieldset>
    {seats.includes('llm')&&<div className="row">
      <select aria-label="服务商" value={options.provider} onChange={e=>{
        const provider=e.target.value,[base_url,model]=providers[provider]
        key.current.value='';configure({provider,base_url,model})
      }}>{Object.keys(providers).map(p=><option key={p}>{p}</option>)}</select>
      {['base_url','model'].map((f,i)=><input key={f} aria-label={f} placeholder={f}
        value={options[f]??providers[options.provider]?.[i]??''} onChange={e=>configure({...options,[f]:e.target.value})}/>)}
      <input ref={key} type="password" autoComplete="off" placeholder="密钥（本地可留空）"/>
      <button disabled={busy} onClick={()=>run('probe')}>检测连接</button></div>}
    <div className="row">
      {pending?<div>{roles[pending.info.actor]} · 私有观测 {JSON.stringify(pending.info.observations)}
        {pending.legal.map((a,i)=><button key={i} disabled={busy} onClick={()=>run('step',{[pending.info.actor]:a})}>{a.map(x=>labels[x]||x).join(' + ')||'等待'}</button>)}</div>:
        <><button disabled={busy} onClick={()=>run('step')}>推进一轮</button><button disabled={busy} onClick={()=>run('auto')}>自动围观</button></>}
      {sid?<><button onClick={()=>run('pause')}>暂停</button><button onClick={()=>run('abort')}>中止</button></>:
        <button disabled={busy||seats.includes('human')} onClick={()=>run('batch')}>批量对照 · 3 局</button>}
    </div>
    <p role="status">{message}</p>
    {report&&<div>得分 {report.scores.map(x=>x.toFixed(3)).join(' / ')} <button onClick={()=>download(JSON.stringify(report.bundle),'replay.json','application/json')}>下载战报</button></div>}
    {row&&<details><summary>反事实 · 只改一手</summary>
      <select aria-label="原始出招" value={choice} onChange={e=>pick(+e.target.value)}>
        {report.bundle.actions.map(([t,i,a],j)=><option key={j} value={j}>第 {t+1} 轮 · {roles[i]} · {a.map(x=>labels[x]||x).join(' + ')}</option>)}
      </select>
      {Object.entries(labels).map(([a,l])=><button key={a} onClick={()=>compare(a)}>改为 {l}</button>)}
    </details>}
    <ol style={{maxHeight:220,overflow:'auto'}}>{log.map((l,i)=><li key={i}>{l}</li>)}</ol>
  </details>
}
