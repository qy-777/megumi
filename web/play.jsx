import React,{useEffect,useMemo,useState} from 'react'
import {UserRound} from 'lucide-react'
import {call} from './api'
import {parseDocs,describe,labels} from './util'
import Report from './report'

export default function Play({docs,params,onTune,onActive}){
  const {u}=useMemo(()=>parseDocs(docs),[docs])
  const [role,target]=useState(''),[endings,setEndings]=useState(null),[presets,setPresets]=useState([])
  const [enabled,toggle]=useState(false),[preset,pick]=useState('')
  const [view,set]=useState(null),[sid,session]=useState(null),[result,reveal]=useState(null)
  const [busy,wait]=useState(false),[err,warn]=useState('')
  const actor=Object.hasOwn(u.roles,role)?role:Object.keys(u.roles)[0]
  useEffect(()=>{
    set(null);session(null);reveal(null);target('')
    call('endings?template='+encodeURIComponent(docs.name)).then(setEndings).catch(()=>{})
    call('ai-presets').then(setPresets).catch(()=>{})
  },[docs.name,docs.scenario,docs.ui])
  function payload(){
    const chosen=presets.find(p=>p.id===preset)
    const ai=enabled&&chosen?{base_url:chosen.base_url,model:chosen.model,
      ...(String(chosen.base_url).includes('localhost')||String(chosen.base_url).includes('127.0.0.1')
        ?{api_key:'local'}:{})}:{}
    return {template:docs.name,scenario:docs.scenario,ui:docs.ui,human_role:actor,
      ...(params?.overrides&&Object.keys(params.overrides).length?{overrides:params.overrides}:{}),
      ...(enabled?{...ai,ai_roles:Object.keys(u.roles).filter(k=>k!==actor)}:{})}
  }
  async function submit(action){
    if(busy)return
    wait(true);warn('')
    try{
      if(!view){
        const data=await call('play/start',payload())
        session(data.session_id);set(data);onActive(true)
      }else{
        const data=view.done?view:await call('play/step',{session_id:sid,action_id:action,round:view.round})
        set(data)
        if(data.done){
          reveal(await call('play/reveal',{session_id:sid}))
          onActive(false)
          call('endings?template='+encodeURIComponent(docs.name)).then(setEndings).catch(()=>{})
        }
      }
      window.scrollTo({top:0})
    }catch(e){warn(e.message)}
    finally{wait(false)}
  }
  function resume(branchView){
    session(branchView.session_id);set(branchView);reveal(null);onActive(true)
    window.scrollTo({top:0})
  }
  const notice=err&&<pre role="alert">{err}</pre>
  if(result)return <Report {...{u,docs,result,actor,call}} onRestart={()=>{set(null);session(null);reveal(null)}}
    overrides={params?.overrides} onTune={onTune} onBranch={resume}/>
  if(view)return <div className="match">
    <div className="turn"><strong>第 {view.round} / {view.rounds} 轮</strong>
      <progress value={view.round} max={view.rounds}/>
      <div className="meters">{[['时间','time'],['精力','attention']].map(([label,k])=>
        <label key={k}>{label}　{view.resources[k]} / {view.resources['max_'+k]}
          <progress value={view.resources[k]} max={view.resources['max_'+k]}/></label>)}</div>
    </div>
    <section className="inbox"><h2>你的私有收件箱</h2>
      {view.feedback?<small>第 {view.feedback.round} 轮，你选择了「{labels(u,actor)[view.feedback.action_id]}」。</small>
        :<p>还没有来信。想先做什么？</p>}
      {Object.entries(view.inbox).map(([k,v])=><p key={k}><strong>{u.roles[k]}</strong>　{describe(u,v)}</p>)}
    </section>
    {notice}
    {view.done?<button disabled={busy} onClick={()=>submit()}>查看全能复盘</button>:<div className="moves">
      {view.actions.map(a=><button key={a.id} data-action={a.id} disabled={!a.legal||busy} onClick={()=>submit(a.id)}>
        <strong>{a.label}</strong><span>时间 {a.cost[0]} · 精力 {a.cost[1]}</span>
        <small>{a.reason||(a.signal==null?'保持沉默':(a.verify?'核实 · ':'')+u.values[a.signal])}</small></button>)}
    </div>}
    {busy&&<p role="status">等待其他人决定…</p>}
  </div>
  return <div className="lobby"><h1>{u.title}</h1><p>{u.intro}</p>
    <div className="row"><small>已解锁结局图鉴　{endings?.unlocked??0} / {endings?.total??0}</small>
      {params?.overrides&&Object.keys(params.overrides).length>0&&<small>本局使用调参设置</small>}</div>
    <div className="roster">{Object.entries(u.roles).map(([k,v])=>
      <button key={k} aria-pressed={actor===k} disabled={busy} onClick={()=>target(k)}>
        <UserRound/><strong>{v}</strong><small>{labels(u,k)?Object.keys(labels(u,k)).length+' 个专属动作':'—'}</small>
      </button>)}</div>
    <button className="on launch" disabled={busy} onClick={()=>submit()}>开始这一局 →</button>
    <details className="opt"><summary>AI 演员设置</summary>
      <label><input type="checkbox" checked={enabled} onChange={e=>toggle(e.target.checked)}/> 接入 AI 驱动 NPC</label>
      {enabled&&<><small>只向所选服务发送各 NPC 自己的人设、私有历史与可选动作；调用失败自动回退本地规则。</small>
        <label>本地 AI 预设<select aria-label="AI 预设" value={preset} onChange={e=>pick(e.target.value)}>
          <option value="">选择预设</option>{presets.map(p=><option key={p.id} value={p.id}>{p.label} · {p.base_url}</option>)}
        </select></label></>}
    </details>
    {notice}
  </div>
}
