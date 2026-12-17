import React,{useEffect,useState} from 'react'
import {call,download} from './api'
import './stage.css'
import {portraitURL} from './scene.js'
import {Reader} from './reader'
import {ActionPlan,PrivateTurn} from './decision'

const pad=x=>String(x).padStart(2,'0')
function verdict(v,state){
  return v.verdicts.find(x=>Object.entries(x.at_least||{}).every(([k,n])=>state[k]>=n)
    &&Object.entries(x.below||{}).every(([k,n])=>state[k]<n))||{title:'本局落幕',line:''}
}

function poster(title,end,rows,actor){
  const c=document.createElement('canvas')
  c.width=1080;c.height=1440
  const ctx=c.getContext('2d')
  ctx.fillStyle='#211e32';ctx.fillRect(0,0,1080,1440)
  ctx.fillStyle='#fcf3dd';ctx.fillRect(54,54,972,1332)
  function line(s,y,size,color='#272234'){
    ctx.fillStyle=color;ctx.font='bold '+size+'px "Microsoft YaHei", sans-serif'
    ctx.fillText(s,112,y,844)
  }
  line('MEGUMI    /    '+title,158,32)
  line(actor+'  ·  复盘手记',286,40,'#a3372f')
  line(end.title,410,76)
  let y=515,part=''
  ctx.font='bold 38px "Microsoft YaHei", sans-serif'
  for(const char of end.line){
    if(ctx.measureText(part+char).width>844){line(part,y,38);part='';y+=62}
    part+=char
  }
  line(part,y,38)
  rows.slice(0,6).forEach((r,i)=>line(r,835+i*72,38,i===0?'#a3372f':'#272234'))
  line('MEGUMI STUDIO    /    换你来，能救回这一局吗？',1325,29)
  c.toBlob(b=>download(b,'studio-review.png','image/png'))
}

function Review({report,view,catalog,actor,compare,rewind,branch}){
  const {copy:u,roles,capabilities}=view,stage=u.stage
  const [index,choose]=useState(Math.max(0,report.bundle.actions.findIndex(a=>a[1]===actor)))
  const [t,p,old]=report.bundle.actions[index]
  const decision=report.decisions.find(d=>d.turn===t&&d.actor===p)
  const choices=decision?.alternatives??(catalog.gated?[]:
    catalog.spaces[p]||Object.keys(u.actions))
  const read=v=>v==='⊥'?'知道有人说话，内容不明':v==='∅'||v==null?'未察觉':u.values[v]
  const state=report.state_values,end=verdict(stage,state)
  const own=report.bundle.actions.filter(([,i])=>i===actor).map(([t,i,actions])=>
    report.decisions.find(d=>d.turn===t&&d.actor===i)||{turn:t,actor:i,actions})
  const resources=Object.keys(stage.resources)
  const ledger=resources.map(k=>[stage.resources[k],own.flatMap(d=>d.actions).reduce((total,x)=>total+(catalog.actions.find(a=>a.id===x)?.cost?.[k]||0),0)])
  const rows=Object.entries(stage.readings).map(([k,l])=>l+'　'+state[k])
  const chain=report.telemetry.chains.filter(c=>c.t===t&&c.actor===p&&catalog.actions.find(a=>a.id===c.action)?.signal!=null)
  const received=report.telemetry.chains.filter(c=>c.t===t&&c.receiver===actor&&catalog.actions.find(a=>a.id===c.action)?.signal!=null)
  const other=branch?.diff.state_values
  const targets=report.bundle.analysis?.filter(([,i])=>i===actor)||[]
  const moment=report.decisions.find(d=>d.rationale&&!d.fallback&&report.telemetry.chains.some(c=>c.t===d.turn&&c.actor===d.actor&&['distorted','content_missing'].includes(c.classification)))
  const record=moment&&report.telemetry.chains.find(c=>c.t===moment.turn&&c.actor===moment.actor&&['distorted','content_missing'].includes(c.classification))
  return <div className="stReview">
    <div className="stCover">
      <span>终场 · {roles[actor]} 的复盘</span><h1>{end.title}</h1><p>{end.line}</p>
      <div className="stRead">{rows.map(x=><span key={x}>{x}</span>)}</div>
      <button className="stPrimary" onClick={()=>poster(u.title,end,rows,roles[actor])}>保存复盘卡 PNG</button>
      <button onClick={()=>download(JSON.stringify(report.bundle),'replay.json','application/json')}>下载重放</button>
    </div>
    <div className="stPaper"><h2>{roles[actor]} 的账单</h2>
      <div className="stRead">{ledger.map(([k,v])=><span key={k}>{k} · 消耗 {v}</span>)}</div>
      <details><summary>逐轮行动与资源去向</summary>{own.map(d=><p key={d.turn}>第 {d.turn+1} 轮　{d.actions.map(x=>u.actions[x]).join(' + ')}　{d.trembled?'执行偏离':''} {d.rationale}</p>)}</details>
    </div>
    {moment&&<div className="stPaper"><h2>当时的判断与收到的消息</h2>
      <p>{roles[moment.actor]}「{moment.rationale}」</p><p>{roles[record.receiver]} 收到的是「{read(record.observed)}」</p>
      <button onClick={()=>poster(u.title,{title:'我的判断，与你听到的',line:moment.rationale.slice(0,60)},[roles[record.receiver]+' 收到的是 '+read(record.observed)],roles[moment.actor])}>导出这段反差（含上述理由）</button></div>}
    {!!targets.length&&<details><summary>当时猜得准吗？</summary>{targets.flatMap(([round,i,answers])=>Object.entries(answers).filter(([,a])=>a[1]!=null).map(([key,[metric,x,loss]])=>
      <p key={round+key}>第 {round+1} 轮 · {stage.questions[key]||key}　预测 {String(x)} · {metric} 误差 {loss?.toFixed(3)??'未计'}</p>))}</details>}
    <div className="stPaper">
      <h2>把这一刻倒回去</h2>
      <select aria-label="重看当时" value={index} onChange={e=>choose(+e.target.value)}>{report.bundle.actions.map(([r,i,a],j)=>
        <option key={j} value={j}>第 {r+1} 轮 · {roles[i]} · {a.map(x=>u.actions[x]).join(' + ')}</option>)}</select>
      <details><summary>第 {t+1} 轮 · 你看见的和实际发生的</summary>
        {received.map((c,j)=><p key={j} className={c.observed!==c.truth||c.truth==null?'stTwist':''}>
          <strong>{roles[c.actor]} · {u.actions[c.action]}</strong><br/>
          {c.observed==='∅'?'当时你没有察觉。':c.observed==='⊥'?'你只知道有人在交流，看不到内容。':
            '收到的信号 · '+read(c.observed)}
        </p>)}
        {!received.length&&<p>这一轮没有经过你所在信道的发言。</p>}
      </details>
      {received.filter(c=>c.observed!==c.truth&&c.truth!=null).map((c,i)=>{
        const from=roles[c.actor],what=u.actions[c.action],heard=read(c.observed)
        return <article className="stCompare" key={i}>
          <strong>{from} · 实际行动</strong><p>{what}</p>
          <strong>{roles[actor]} · 当时收到</strong><p>{heard}</p>
          <button onClick={()=>poster(u.title,{title:'同一刻，两种版本',line:from+' · '+what},
            ['第 '+(t+1)+' 轮',roles[actor]+' · '+heard],roles[actor])}>导出反差卡 PNG</button>
        </article>
      })}
      <p>原意 → 说出口 → 传过去 → 对方听见</p>
      {chain.map((c,j)=><div key={j} className={c.observed!==c.truth?'stTwist':''}>{roles[c.receiver]}　{c.observed==='∅'?'没有察觉这次行动':[c.truth,c.out,c.base,c.observed].map(read).join(' → ')}</div>)}
      {!chain.length&&<p>没有送达的信号。</p>}
      {rewind&&capabilities.allow_takeover&&!capabilities.dialogue&&<button className="stPrimary" onClick={()=>rewind(t)}>回到第 {t+1} 轮亲自接手 · 全员重新决定 →</button>}
      <h3>如果当时换个做法？</h3><p>只替换这一步，其他行动和已完成的谈判结果固定。如果改选会让后续行动失去前提或超出预算，请从这里接手。</p>
      {!choices.length&&<small>这段存档没有记录当时可选的动作。</small>}
      <div className="stActions">{choices.map(x=>typeof x==='string'?x:x.id).filter(x=>!old.includes(x)).map(a=>
        <button key={a} onClick={()=>compare(a,index)}>{u.actions[a]}</button>)}</div>
      {other&&branch.t===t&&branch.actor===p&&<div className="stCompare">
        <h3>{u.actions[branch.action]} → {verdict(stage,other).title}</h3>
        {Object.entries(stage.readings).map(([k,l])=><p key={k}>{l}　{state[k]} → {other[k]}</p>)}
        <button onClick={()=>poster(u.title,verdict(stage,other),[u.actions[branch.action],...Object.entries(stage.readings).map(([k,l])=>l+'　'+state[k]+' → '+other[k])],roles[p])}>保存平行对照卡</button>
      </div>}
    </div>
  </div>
}

export default function Stage(props){
  const {surface,switchView,returned,readThrough,proceed,text,say,frame,name,view,catalog,commitDecision,seats,setSeats,busy,run,report,optionsUI,turn,linkCode,invite,accept,checkpoint,slot,setSlot,takeover,setTakeover,saves,settled,links,enter,leave,parent,sid,branch,compare,rewind,message,restart}=props
  const {copy:u,ids,roles,labels,info,capabilities,width,rounds,waiting:pending}=view
  const stage=u.stage
  const actor=info?.actor??Math.max(0,seats.indexOf('human'))
  const [stop,pauseAfter]=useState(false)
  const [folderMessage,setFolder]=useState('')
  const [media,load]=useState({files:[]}),[shared,share]=useState(null)
  const refresh=()=>call('stage/'+name).then(data=>load({...data,version:Date.now()})).catch(()=>load({files:[]}))
  useEffect(()=>{refresh();if(parent?.artSource)call("stage/"+parent.artSource).then(share).catch(()=>share(null))},[name])
  const url=file=>{
    if(!file)return null
    const variants=[file,...['jpg','webp','png'].map(ext=>file.split('.')[0]+'.'+ext)]
    const found=variants.find(f=>media.files.includes(f))
    const alt=variants.find(f=>shared?.files.includes(f))
    if(found)return '/api/stage/'+name+'/'+found+'?v='+media.version
    if(alt)return '/api/stage/'+parent.artSource+'/'+alt+'?v='+media.version
  }
  const face=(i,symbol)=>portraitURL(view,i,symbol,url)
  function imageFailed(e){
    const failed=e.currentTarget.getAttribute('src').split('?')[0].split('/').pop()
    const without=item=>item?{...item,files:item.files.filter(f=>f!==failed)}:item
    load(without)
    share(without)
  }
  function portrait(i,symbol){
    const img=face(i,symbol)
    return <span className="stPortrait" style={{'--hue':(i*43+6)%360}}>{img?<img src={img} alt={roles[i]} onError={imageFailed}/>:roles[i].slice(-1)}</span>
  }
  const [world,token]=window.location.hash.slice(1).split('/')
  const [revealed,reveal]=useState(false)
  useEffect(()=>{if(!report)reveal(false)},[report])
  const lobby=!sid&&!report&&!parent?.cast&&!frame
  const step=info?.turn??turn
  const round=Math.min(rounds,Math.floor(Math.max(0,step-(pending?0:1))/width)+1)
  const background=(info&&url(stage.backgrounds?.[round]))||url(stage.cover)
  const end=!!report||!!(parent?.cast&&frame&&step>=rounds*width)
  const transition=stage.transitions?.[ids[actor]]
  const at=t=>links.filter(l=>(l.return??l.back)!=null&&(l.at_step==null||l.at_step===t))
  const canMeet=t=>at(t).length>0
  const prompt=end?stage.exit_line:pending?[returned&&readThrough===step&&stage.welcome_back,u.narrative?.rounds?.[round]].filter(Boolean).join('\n'):''
  const slotUI=saves&&(!sid||settled)&&!report&&<div className="stRow">
    <select aria-label="进度位" value={slot} onChange={e=>setSlot(+e.target.value)}>{Array.from({length:capabilities.save_slots||1},(_,i)=><option key={i} value={i+1}>存档 {i+1}</option>)}</select>
    {lobby&&capabilities.allow_takeover&&<label><input type="checkbox" checked={takeover} onChange={e=>setTakeover(e.target.checked)}/>换席接管</label>}
    <button disabled={busy} onClick={checkpoint}>{sid?'保存到这里':'读档'}</button>
  </div>
  const paused=<div className="stPaper stBreak">
    {settled&&canMeet(turn)&&at(turn).map(l=><button className="stPrimary" disabled={busy} key={l.id} onClick={()=>enter(l)}>{transition||stage.invitation||l.target}</button>)}
    <button className="stPrimary" disabled={busy} onClick={proceed}>{canMeet(turn)&&stage.stay||'继续'} →</button>
    {slotUI}
    {settled&&saves&&capabilities.allow_takeover&&<button onClick={invite}>生成接力链接</button>}
    {linkCode&&<label>同一服务上可用一次，有效期 30 分钟<input readOnly value={linkCode} onFocus={e=>e.target.select()}/></label>}
  </div>
  return <div className="st" data-surface={surface} style={background?{'--back':'url("'+background+'")'}:{}}>
    {!revealed&&<div className="viewToggle" role="group" aria-label="阅读方式">
      {Object.entries({classic:'简洁',novel:'逐句阅读',desk:'决策桌面'}).map(([id,title])=>
        <button key={id} data-view={id} aria-pressed={surface===id} onClick={()=>switchView(id)}>{title}</button>)}
    </div>}
    {lobby&&<>
      <div className="stCover"><span>MEGUMI　/　{roles.length} 人 · {rounds} 轮</span><h1>{u.title}</h1><div className="stPrologue">{u.intro.split(/\n+/).map((p,i)=><p key={i}>{p}</p>)}</div>
        {token&&name===world?<button className="stPrimary" disabled={busy} onClick={()=>accept(token)}>接手这个残局 →</button>:
        <button className="stPrimary" disabled={busy} onClick={()=>run(seats.includes('human')?'step':'auto')}>{seats.includes('human')?'以'+roles[actor]+'的视角开始':'围观这一局'} →</button>}</div>
      <div className="stRow"><h2>从谁的视角开始？</h2><small>选一个人，其他人自动行动</small></div>
      <div className="stCast">{roles.map((label,i)=><button key={ids[i]} aria-pressed={seats[i]==='human'} onClick={()=>setSeats(roles.map((_,j)=>i===j?'human':'script'))}>
        {portrait(i)}<div><strong>{label}</strong><p>{stage.bios[ids[i]]}</p></div></button>)}</div>
      {slotUI}
      <details><summary>放入自己的立绘与背景</summary><p>{media.folder||'素材包的 assets 文件夹'}　·　{stage.cover} 为背景</p>
        {ids.map((k,i)=><p key={k}>{roles[i]}　{stage.faces[k]}　{Object.values(stage.reactions?.[k]||{}).join(' / ')}</p>)}
        {media.folder&&<button onClick={async()=>{try{
          const r=await call('stage/'+name+'/open',{})
          setFolder(r.opened?'文件夹已打开。放入图片后点刷新。':'请在文件管理器中打开上方路径。')
        }catch(e){setFolder(e.message)}}}>打开立绘目录</button>}
        <small>{folderMessage}</small>
        <button onClick={refresh}>刷新图片 · 已找到 {media.files.length} 张</button></details>
    </>}
    <details hidden={!lobby&&(!seats.includes('llm')||!!parent?.cast)}><summary>座位、自定义提示词与开局码</summary>{optionsUI}</details>
    {(sid||frame)&&!revealed&&<div className="stRow">
      <strong>{u.title}　/　{pad(round)} · {pad(rounds)}　{stage.locations?.[round]}　{info?.phase}</strong>
      {seats.filter(x=>x==='human').length===1&&info?.resource_names?.map((x,i)=>
        <span key={x}>{stage.resources[x]||x}　{info.budget[i]}</span>)}
    </div>}
    {info&&!revealed&&<PrivateTurn key={actor+'-'+step+'-'+!!pending} seats={seats} role={roles[actor]}>
      <Reader view={view} surface={surface} round={round} face={face} imageFailed={imageFailed} seen={!!pending&&readThrough===step} prompt={prompt}>
        {draft=>pending?<div className="stPaper stChoose">
          <h2>{roles[actor]}，你打算怎么做？</h2>
          {seats.filter(x=>x==='human').length>1&&<p>{info.resource_names.map((x,i)=>(stage.resources[x]||x)+' '+info.budget[i]).join('　')}</p>}
          {info.private_goal&&<p>{info.private_goal}</p>}
          <small className="stGuide">{info.phase?'本阶段的行动将在提交后结算。':'大家同时做决定。你刚收到的话，并非对这次选择的答复。'}</small>
          {capabilities.dialogue&&<input aria-label="台词" maxLength={500} placeholder="可选台词" value={text} onChange={e=>say(e.target.value)}/>}
          <ActionPlan view={view} draft={draft} busy={busy} submit={a=>{
            pauseAfter(false)
            commitDecision(a,stop)
          }} detail={x=>{
            const {channel,note,line,cost:amounts}=view.actions[x]
            const cost=Object.entries(amounts).filter(([k,v])=>v&&(surface==='desk'||!capabilities.renewable?.includes(k)))
              .map(([k,v])=>(stage.resources[k]||k)+' −'+v).join('　')
            return <><strong>{labels[x]||x}</strong>
              {line&&<span className="stQuote">「{line}」</span>}
              {note&&<span className="stEffect">{note}</span>}
              <small>{channel&&<b>{channel}　</b>}{cost}</small></>
          }}/>
          {saves&&round<rounds&&<label className="stPause"><input type="checkbox" checked={stop} onChange={e=>pauseAfter(e.target.checked)}/>本轮结束后暂停，存档或发接力链接</label>}
        </div>:end?<button className="stPrimary sceneExit" disabled={busy}
          onClick={()=>parent?.cast?leave(false):reveal(true)}>{stage.exit_label||'查看复盘'} →</button>:paused}
      </Reader>
    </PrivateTurn>}
    {!info&&sid&&!busy&&!report&&paused}
    {report&&(!info||revealed)&&<Review {...{report,view,catalog,actor,compare,rewind,branch}}/>}
    <div role="status">{busy?'正在推进…':message}</div>
    <div className="stRow">
      {parent&&report&&parent.back&&<button className="stPrimary" onClick={()=>leave(false)}>返回原局 →</button>}
      {parent?<button disabled={busy} onClick={()=>leave(true)}>放弃这段，返回原局</button>:
        sid?<button onClick={()=>run('abort')}>退出本局</button>:report&&(!info||revealed)&&<button className="stPrimary" onClick={()=>{reveal(false);restart()}}>换个视角再来 →</button>}
    </div>
  </div>
}
