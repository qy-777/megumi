import {theater} from './life/theater.js'
import {watchGame} from './night.js'
import {planMenu} from './menu.js'

const $=q=>document.querySelector(q)
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;').replaceAll('>','&gt;')
const fmt=n=>typeof n==='number'?String(Number(n.toFixed(4))):esc(n)
const txt=(obj,k)=>Object.hasOwn(obj,k)?obj[k]:k
const labels={energy:'心力',slot:'行动机会',time:'时间',attention:'精力',travel_slot:'移动机会'}
const axis=k=>esc(txt(labels,k))
const tags={accurate:'准确',distorted:'失真',content_missing:'仅见联络',unobserved:'未察觉',relayed:'转述'}
const tones={accurate:'#097d68',distorted:'#cc5335',content_missing:'#aa7014',unobserved:'#708292',relayed:'#5d63b4'}
const fields={reach:'发现倍率',visibility:'内容可见度',noise_out:'表达保真度',noise_base:'传播保真度',noise_in:'解码保真度'}
const sheet=$('#sheet'),body=$('#body')
let catalog,world,run,base,request,step=0,lens='all',layer='information',focus=0,edge=0,playing,worker,toast,timeout,busy=false
let prior,player,failed
const name=i=>esc(run.roles[i]??i)
const action=x=>esc(txt(run.labels,x))
const symbol=n=>n==null?'—':n==='∅'?'未察觉':n==='⊥'?'只知联络':esc(run.values[n]??n)
const record=()=>run.frames[step]
const events=f=>f.last.observed.filter(e=>run.signals[e.action]!=null)
const pad=i=>String(i).padStart(2,'0')
const listPlan=a=>a?.map(action).join(' ＋ ')||'本步不行动'
const button=(id,label,cls='')=>`<button class="${cls}" data-do="${id}">${label}</button>`
const opts=(pairs,current)=>pairs.map(([v,t])=>`<option value="${esc(v)}" ${String(v)===String(current)?'selected':''}>${esc(t)}</option>`).join('')
function notify(t){if(sheet.open){$("#error").textContent=t;return}clearTimeout(toast);$('#notice').textContent=t;$('#notice').hidden=false;toast=setTimeout(()=>$('#notice').hidden=true,6800)}
function modal(title,html){pause();body.innerHTML=`<p id="error" role="alert"></p><h2>${title}</h2>`+html;if(!sheet.open)sheet.showModal();sheet.scrollTop=0}
function smallButton(i){return `<span class="initial">${esc(Array.from(run.roles[i])[0])}</span>`}
function boot(){
  worker=new Worker('./worker.js')
  $('#status').textContent='示例可浏览 · 正在加载本地计算引擎'
  worker.onmessage=({data})=>{
    if(data.ready)$('#status').textContent='● 本机计算就绪 · 文件留在浏览器'
    if(data.error)fail(data.error)
  }
  worker.onerror=e=>fail(e.message||'计算引擎未能载入')
}
function pause(){clearInterval(playing);playing=null;if($('[data-do="play"]'))$('[data-do="play"]').textContent='▶ 播放'}
function lock(value){
  busy=value
  for(const node of [$('header'),$('#root'),sheet])node.inert=value
  if(sheet.open)$("#error").textContent=value?"正在计算并核对重放…":""
  if(value){$('#notice').textContent='正在用同一引擎推演并核对重放…';$('#notice').hidden=false;clearTimeout(toast)}
  else $('#notice').hidden=true
}
function fail(msg){
  clearTimeout(timeout);lock(false);$('#status').textContent='重新计算时将重试'
  worker?.terminate();worker=null
  const callback=failed;failed=null;callback?.(Error("本机推演失败，请重试"))
  notify(String(msg).split('\n').filter(x=>x.trim()).slice(-4).join(' ').slice(0,290))
}
function compute(item,config,accept,onError){
  if(busy)return onError?.(Error("本机正在推演"))
  failed=onError
  pause()
  if(!worker)boot()
  lock(true)
  timeout=setTimeout(()=>fail('载入超时或世界太大，请缩减规模后重试'),65000)
  worker.onmessage=({data})=>{
    if(data.ready)return
    if(data.error)return fail(data.error)
    clearTimeout(timeout);lock(false);failed=null
    $('#status').textContent=config.until!=null?'● 已取得当前席位的收件箱':'● 本机计算就绪 · 重放一致'
    try{accept(data.result)}catch(e){notify(e.message)}
  }
  worker.postMessage({...config,raw:item.raw,name:item.id})
}
const initial=w=>({seed:w.seed,controls:{},random_roles:[],changes:[]})
function openWorld(w){
  pause();player=null;document.body.classList.remove('in-seat');world=w;request=initial(w);run=base=w.initial;prior=null
  step=0;lens='all';layer='information'
  $('#world').innerHTML=opts(catalog.map((x,i)=>[i,x.initial.title]),catalog.indexOf(w))
  resetFocus();render()
}
function resetFocus(){const e=events(record())[0];focus=e?.actor??0;edge=0}
function select(t){
  step=Math.min(Math.max(0,t),run.frames.length-1)
  resetFocus();render()
}
function render(){
  if(player)return decision()
  const f=record(),l=f.last
  const choices=run.roles.map((r,i)=>[i,r])
  const timeline=run.frames.map((row,i)=>{
    const a=Object.entries(row.last.actions).find(([id,arr])=>arr.length&&arr[0]!=='idle')
    return `<button class="tick ${i===step?'current':''}" data-step="${i}" aria-pressed="${i===step}"><b>${pad(i+1)}</b><span>${lens==='all'&&a?name(+a[0])+' · '+action(a[1][0]):'第 '+(i+1)+' 步'}</span></button>`
  }).join('')
  $('#root').innerHTML=`<div class="intro"><div><h1>${esc(world.title)}</h1><p>${esc(run.intro)}</p></div>
    <span class="sub">种子 ${request.seed}　/　${run.roles.length} 席</span></div>
    <div class="time"><button data-do="play" class="solid">${playing?'Ⅱ 暂停':'▶ 播放'}</button>
    <div class="track">${timeline}</div><button data-do="next">${step===run.frames.length-1?'回到开头':'下一步 →'}</button></div>
    <div class="tools"><button data-do="join" class="join">亲自下场 →</button><div class="tabs">${button('all','全局观察',lens==='all'?'selected':'')}${button('pair','并排对照',lens==='pair'?'selected':'')}
    <select aria-label="单席视角" id="perspective" class="${typeof lens==='number'?'selected':''}">${opts([['','单席视角'],...choices],lens)}</select></div>
    <div class="grow"></div>${prior?button('back','撤销分叉'):''}${button('fork','改这一步 ↗','fork')}</div>
    ${lens==='all'?`<div class="panels">
      <section class="board"><div class="row"><h2>信号网络</h2><select aria-label="网络层" id="layer">${opts(Object.keys(f.networks).map(k=>[k,k==='information'?'信息传递':world.networks?.[k]||k]),layer)}</select></div>
      ${graph(f)}
      <div class="legend">${Object.keys(tones).filter(x=>x!=='relayed'||events(f).some(e=>e.classification===x)).map(k=>`<span style="color:${tones[k]}">● ${tags[k]}</span>`).join('')}<span>浅线为潜在连接</span></div></section>
      <section class="inbox">${inbox(f)}</section></div>
      <section class="actions"><div class="row"><h2>第 ${step+1} 步 · 实际行动</h2><small>选择席位查看它发出的信号</small></div>
      <div class="grid">${choices.map(([i,r])=>`<button class="actor ${i===focus?'picked':''}" data-node="${i}">${smallButton(i)}<b>${name(i)}</b><strong>${listPlan(l.actions[i])}</strong>
      <small>${balance(i,f)}</small></button>`).join('')}</div>
      ${Object.keys(f.state).length?`<div class="facts">${facts(f.state,l.changed)}</div>`:''}
      ${l.due.length||l.fired?`<p>本步兑现 ${l.fired} 项 · 后续到期步 ${l.due.map(t=>t+1).join('、')||'无'}</p>`:''}</section>`:privateView(f)}
    ${prior&&lens==='all'?comparison():''}
    <div class="fine">${lens==='all'?'同一步同时决策。收到的内容最早影响下一步。':'仅展示席位获准看到的记录。此页面可切回全局，不用于盲测。'}<span></span>${button('rules','世界规则')}${button('reset','还原实验')}</div>`
  const current=$('.current')
  current.parentNode.scrollLeft=current.offsetLeft-current.parentNode.offsetLeft-current.parentNode.clientWidth/2+current.clientWidth/2
}
function balance(i,f){return run.resources.map((k,j)=>axis(k)+' 余 '+fmt(f.last.budgets[i][j])).join(' · ')}
function facts(state,changed={}){
  return Object.entries(state||{}).map(([k,v])=>`<span>${esc(txt(world.fields||{},k))} <b>${Object.hasOwn(changed,k)?fmt(changed[k][0])+' → ':''}${fmt(v)}</b></span>`).join('')
}

function graph(f){
  const info=layer==='information'
  const arcs=f.networks[layer],records=events(f)
  const nodes=[...new Set([...run.actors,...arcs.flatMap(e=>[e.source,e.target])])]
  const n=nodes.length, width=Math.max(520,n*60),h=320+Math.max(0,n-6)*32
  const xy=nodes.map((_,i)=>n===4?[[88,160],[376,53],[432,160],[376,267]][i]:
    [width/2-(width/2-79)*Math.cos(2*i*Math.PI/n),h/2-(h/2-50)*Math.sin(2*i*Math.PI/n)])
  const defs=Object.entries({...tones,quiet:'#b7cec9'}).map(([k,c])=>`<marker id="end${k}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5.5" markerHeight="5.5" orient="auto"><path fill="${c}" d="M0 0L8 4L0 8Z"/></marker>`).join('')
  const paths=[],texts=[]
  for(const a of arcs){
    const i=nodes.indexOf(a.source),j=nodes.indexOf(a.target)
    const [x,y]=xy[i],[u,v]=xy[j],len=Math.hypot(u-x,v-y)
    if(!len)continue
    const r=35/len
    const messages=info?records.filter(e=>e.actor===i&&e.receiver===j):[]
    const selected=records.filter(e=>e.actor===focus)[edge]
    const e=messages.includes(selected)?selected:messages[0]
    const kind=info?(e?.classification||'quiet'):a.active?'accurate':'quiet'
    const color=tones[kind]||'#b7cec9'
    const pair=arcs.some(p=>p.source===a.target&&p.target===a.source)
    const bend=pair?18:0
    const mx=(x+u)/2+(v-y)*bend/len,my=(y+v)/2+(x-u)*bend/len
    const path=`M${x+(u-x)*r} ${y+(v-y)*r}Q${mx} ${my} ${u+(x-u)*r} ${v+(y-v)*r}`
    paths.push(`<path d="${path}" fill="none" marker-end="url(#end${kind})" stroke="${color}" stroke-width="${kind==='quiet'?1.3:2.7}" stroke-dasharray="${kind==='unobserved'?'3 6':kind==='content_missing'?'8 4':''}"><title>${name(i)} → ${name(j)} · ${fmt(a.value)}</title></path>`)
    if((e&&i===focus)||(!info&&a.active&&i===focus)){
      const label=info?tags[kind]+(messages.length>1?' ×'+messages.length:''):fmt(a.value)
      texts.push(`<g transform="translate(${(mx+(x+u)/2)/2},${(my+(y+v)/2)/2})"><rect x="-39" y="-13" width="78" height="26" rx="13" fill="white" stroke="${color}"/><text y="5" fill="${color}" font-size="13">${label}</text></g>`)
    }
  }
  return `<div class="canvas"><svg viewBox="0 0 ${width} ${h}" role="img" aria-label="本步的有向关系，箭头指向接收方"><defs>${defs}</defs>
  ${paths.join('')}${texts.join('')}
  ${nodes.map((k,i)=>{
    const [x,y]=xy[i],a=run.roles[i]||k,selected=i===focus
    return `<g class="node" data-node="${i}" transform="translate(${x},${y})">
      ${selected?'<circle r="42" fill="#097d6813" stroke="#299580" stroke-dasharray="2 4"/>':''}
      <circle r="30" stroke="${selected?'#095851':'#a8c6be'}" stroke-width="2" fill="${selected?'#095851':'white'}"/>
      <text font-weight="700" y="7" fill="${selected?'white':'#194944'}" font-size="19">${esc(Array.from(a)[0])}</text>
      <text class="nodename" y="50">${esc(a.slice(0,10))}</text>
      </g>`}).join('')}</svg></div>`
}
function explain(e){
  if(e.observed==='∅')return '对方没有察觉，信息没有进入传递链。'
  if(e.observed==='⊥')return '对方只知道发生了联络，没有收到具体内容。'
  const stages=[e.truth,e.out,e.base,e.observed]
  const changed=['表达','传播','理解'].filter((_,i)=>stages[i]!==stages[i+1])
  if(!changed.length)return '每一步都保留了原意。'
  return changed.join('、')+'发生了变化。'+(e.truth===e.observed?'几次变化互相抵消，最后与原意一致。':'看看接收方接下来怎么做。')
}
function inbox(f){
  const rows=events(f).filter(e=>e.actor===focus),selected=rows[edge]
  return `<div class="row"><h2>${name(focus)} · 本步发出</h2><small>全局视角</small></div>
  <h3>${listPlan(f.last.actions[focus])}</h3>
  ${rows.map((e,i)=>`<button class="message ${edge===i?'chosen':''}" style="--tone:${tones[e.classification]}" data-edge="${i}">
    <span>${name(e.receiver)}</span><b>${symbol(e.observed)}</b><em>${tags[e.classification]}</em></button>`).join('')||'<p>本步没有对外传递的内容。可在下方选择另一席，或改写当前行动。</p>'}
  ${selected?`<div class="chain"><small>${action(selected.action)} → ${name(selected.receiver)}</small>
    <div>${['原意','表达','传播','收到'].map((k,j)=>{
      const v=[selected.truth,selected.out,selected.base,selected.observed]
      return `<div><small>${k}</small><strong class="${j&&v[j]!==v[j-1]?'change':''}">${symbol(v[j])}</strong></div>`
    }).join('')}</div></div>
    <p class="hint">${explain(selected)}</p>`:''}`
}
function privateView(f){
  const users=lens==='pair'?run.roles.map((_,i)=>i):[lens]
  return `<div class="lenses">${users.map(i=>{
    const p=f.private[i]
    return `<section><h2>${name(i)} · 私有记录</h2><p>本步行动　${listPlan(p.previous??f.last.actions[i])}</p>
      ${p.events?.length?p.events.map(e=>`<div class="entry"><small>第 ${e.turn+1} 步 · ${name(e.sender)}</small><b>${symbol(e.symbol)}</b></div>`).join(''):'<p>记忆窗口内没有消息。</p>'}
      <div class="facts">${facts(p.visible)}${facts(p.estimates)}${p.budget.map((v,j)=>`<span>${axis(p.resource_names[j])} 余 ${fmt(v)}</span>`).join('')}</div></section>`
  }).join('')}</div>`
}
function differences(a,b){
  const lines=[]
  for(let t=0;t<Math.max(a.frames.length,b.frames.length);t++){
    const x=a.frames[t],y=b.frames[t]
    if(!x||!y){lines.push([t,'进度',x?'继续':'结束',y?'继续':'结束']);continue}
    run.roles.forEach((r,i)=>{
      const one=x.last.actions[i],two=y.last.actions[i]
      if(JSON.stringify(one)!==JSON.stringify(two))lines.push([t,name(i),listPlan(one),listPlan(two)])
    })
    // Compare the ordered deliveries on each directed edge. Different
    // actions can emit different event IDs to the same receiver.
    const msgs=f=>{
      const index=new Map()
      return Object.fromEntries(events(f).map(e=>{
        const pair=e.actor+'/'+e.receiver
        const ordinal=index.get(pair)??0
        index.set(pair,ordinal+1)
        return [pair+'/'+ordinal,e]
      }))
    }
    const left=msgs(x),right=msgs(y)
    for(const key of new Set([...Object.keys(left),...Object.keys(right)])){
      const l=left[key],r=right[key],e=l||r
      if(l?.observed!==r?.observed)lines.push([t,name(e.actor)+' → '+name(e.receiver),l?symbol(l.observed):'无此事件',r?symbol(r.observed):'无此事件'])
    }
    for(const k of Object.keys(x.state))if(x.state[k]!==y.state[k])
      lines.push([t,esc(txt(world.fields||{},k)),fmt(x.state[k]),fmt(y.state[k])])
  }
  return lines
}
function comparison(){
  const rows=differences(base,run)
  return `<section class="compare"><div class="row"><h2>同种子对照</h2><small>原局 → 当前分支</small></div>
    <p>从第 ${request.changes[0][0]+1} 步起锁定 ${request.changes.length} 项决定，未锁定的席位按本地策略行动。下表列出行动、收信与世界状态的变化。</p>
    <div class="diff"><b>步骤 / 项目</b><b>原局</b><b>改写后</b></div>
    ${rows.map(([i,k,x,y])=>`<button class="diff" data-step="${Math.min(i,run.frames.length-1)}"><span>${pad(i+1)} · ${k}</span><span>${x}</span><b>${y}</b></button>`).join('')||'<p>三项对照没有差异。</p>'}
  </section>`
}

function fork(i=focus,picks=[],family='',to=''){
  const f=record(),menus=f.menus
  if(!menus[i]?.active)i=menus.findIndex(m=>m.active)
  if(i<0)return notify('这一步没有可接管的席位')
  const {info,legal,space,plans}=menus[i]
  const {next,exact}=planMenu(plans||[],picks,space)
  const families=Object.entries(run.families).filter(([,v])=>v.some(x=>legal.includes(x)))
  const ids=family?legal.filter(k=>run.families[family]?.includes(k)):legal
  const route=k=>run.targets?.[k]
  const targets=[...new Set(ids.map(route).filter(Boolean))]
  const spend=ids=>run.resources.map((k,j)=>ids.reduce((v,x)=>v+run.costs[x][j],0))
  const shown=ids.filter(k=>!to||route(k)===to)
  modal('改写第 '+(step+1)+' 步',`<p>只替换这一步。从这里往后的旧干预会清除，其余席位继续按各自策略行动。</p>
  <label>接管<select id="who">${opts(run.roles.map((r,k)=>[k,r]).filter(([k])=>menus[k].active),i)}</select></label>
  <p>原计划　${listPlan(f.last.actions[i])}</p>
  <div class="facts">${spend(picks).map((v,j)=>`<span>${axis(run.resources[j])}　${fmt(info.budget[j])} − ${fmt(v)} = <b>${fmt(Math.max(0,info.budget[j]-v))}</b></span>`).join('')}</div>
  <div class="row">${families.length?`<select aria-label="动作能力" id="family">${opts([['','全部能力'],...families.map(([k])=>[k,world.families?.[k]||k])],family)}</select>`:''}
  ${targets.length?`<select id="to" aria-label="行动对象">${opts([['','全部对象'],...targets.map(k=>[k,run.roles[run.actors.indexOf(k)]])],to)}</select>`:''}</div>
  <div class="pick">${shown.map((x,j)=>`<button data-add="${j}" ${next.has(x)?'':'disabled'}>${action(x)}
    <small>${run.resources.map((k,n)=>run.costs[x][n]?axis(k)+' −'+fmt(run.costs[x][n]):'').filter(Boolean).join(' · ')||'免费'}${next.has(x)?'':' · 预算或组合限制'}</small></button>`).join('')}</div>
  <div class="chips">${picks.map((x,j)=>`<button data-drop="${j}">${action(x)} ×</button>`).join('')||'选择一项或多项行动。'}</div>
  <button class="solid wide" id="apply" ${!exact?'disabled':''}>用这个计划重新推演 →</button>`)
  $('#who').onchange=e=>fork(+e.target.value)
  if($('#family'))$('#family').onchange=e=>fork(i,picks,e.target.value)
  if($('#to'))$('#to').onchange=e=>fork(i,picks,family,e.target.value)
  body.querySelectorAll('[data-add]').forEach(b=>b.onclick=()=>fork(i,[...picks,shown[b.dataset.add]],family,to))
  body.querySelectorAll('[data-drop]').forEach(b=>b.onclick=()=>fork(i,picks.filter((_,j)=>j!==+b.dataset.drop),family,to))
  $('#apply').onclick=()=>{
    const config={...request,changes:[...request.changes.filter(c=>c[0]<step||c[0]===step&&c[1]!==i),[step,i,exact]]}
    const prev={run,request,step,prior}
    compute(world,config,result=>{
      if(run.frames.slice(0,step).some((f,t)=>result.frames[t]?.fingerprint!==f.fingerprint))throw Error('分叉前缀不一致，已保留原局')
      run=result;request=config;prior=prev;sheet.close();lens='all';focus=i;edge=0;render()
      $('.compare').scrollIntoView({behavior:'smooth',block:'center'})
    })
  }
}
function settings(){
  modal('实验设置',`<p>从第一步重新计算。保持种子不变，可比较不同规则下的演化。</p>
    <label>随机种子<input type="number" min="0" max="4294967295" value="${request.seed}" id="seed"></label>
    <h3>信号传递</h3>${Object.entries(fields).map(([k,t])=>`<label class="range">${t}<input id="${k}" type="range" min="0" max="1" step=".01" value="${run.controls[k]}"><output>${Math.round(run.controls[k]*100)}%</output></label>`).join('')}
    <small>发现倍率和内容可见度作用于对应的边。单独指定的矩阵优先于全局保真度。</small>
    <h3>决策方式</h3>${run.roles.map((r,i)=>`<label>${name(i)}<select id="mode${i}">${opts([['script','世界规则'],['random','随机合法计划']],request.random_roles.includes(run.actors[i])?'random':'script')}</select></label>`).join('')}
    <button class="solid wide" id="again">按新设置运行 →</button>
    <h3>自己的世界</h3><p>选择纯数据 YAML，最多 128 KB、12 个席位、12 步。仅在当前浏览器执行，不会上传。含私密数据的世界请勿公开分享。</p>
    <input type="file" id="upload" accept=".yaml,.yml"> ${button('yaml','下载当前世界 YAML')}`)
  for(const el of body.querySelectorAll('input[type=range]'))el.oninput=()=>el.nextElementSibling.textContent=Math.round(el.value*100)+'%'
  $('#again').onclick=()=>{
    if(!$('#seed').value||!$('#seed').checkValidity())return notify('请填写有效整数种子')
    const controls={...request.controls}
    for(const k in fields)if(+$('#'+k).value!==Math.round(run.controls[k]*100)/100)controls[k]=+$('#'+k).value
    const config={seed:+$('#seed').value,controls,random_roles:run.actors.filter((a,i)=>$('#mode'+i).value==='random'),changes:[]}
    compute(world,config,result=>{
      sheet.close();prior=null;request=config;base=run=result;lens='all';layer='information';select(0)
    })
  }
  $('#upload').onchange=async e=>{
    const file=e.target.files[0]
    if(!file)return
    if(file.size>128000)return notify('文件超过 128 KB')
    const id=file.name.replace(/\.ya?ml$/i,'')
    if(!/^[a-zA-Z][a-zA-Z0-9_]{0,31}$/.test(id))return notify('请用字母开头的英文文件名，最多 32 位')
    const item={raw:await file.text(),id,local:true,seed:request.seed}
    compute(item,initial(item),result=>{
      item.initial=result;item.title=result.title
      catalog=catalog.filter(x=>!x.local).concat(item)
      sheet.close();openWorld(item)
    })
  }
}
function download(name,content){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(content instanceof Blob?content:new Blob([content]))
  a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
function share(){
  const code={v:1,id:world.id,request,step,hash:run.bundle.fingerprint}
  const link=location.href.split('#')[0]+'#'+encodeURIComponent(JSON.stringify(code))
  modal('分享这次实验',`<p>第 ${step+1} 步 · 种子 ${request.seed} · 已核对重放指纹</p>
  <code>${esc(code.hash)}</code>
  ${world.local||link.length>8000?'<p>自定义或超长实验请下载战报，链接不携带本地文件。</p>':`<button id="copy" class="solid wide">复制可复现链接</button><input id="link" aria-label="实验链接" readonly value="${esc(link)}">`}
  <p>链接打开全局视角，包含种子、策略、参数和替换的行动。战报包含全局记录，不能交给盲测参与人。</p>
  <div class="row">${button('png','下载对照图 PNG')}${button('json','下载战报 JSON')}${button('plan','下载评测计划')}</div>
  <p>评测计划从初始世界重新开始，比较规则与随机策略，不继承人工干预或单席策略。请同时下载世界 YAML，和计划放在同一目录。</p>
  ${button('yaml','下载世界 YAML')}`)
  if($('#copy'))$('#copy').onclick=async()=>{
    try{await navigator.clipboard.writeText(link);$('#copy').textContent='已复制'}catch{$('#link').select()}
  }
}
function poster(){
  const canvas=document.createElement('canvas');canvas.width=1200;canvas.height=920
  const ctx=canvas.getContext('2d')
  function line(t,x,y,size,color='#123c39',width=1040){
    ctx.fillStyle=color;ctx.font='600 '+size+'px system-ui'
    const box=document.createElement('textarea')
    box.innerHTML=String(t)
    ctx.fillText(box.value,x,y,width)
  }
  ctx.fillStyle='#f3f4ec';ctx.fillRect(0,0,1200,920)
  ctx.fillStyle='#0a4845';ctx.fillRect(0,0,1200,235)
  line('MEGUMI   /   LAB      ·      '+esc(run.title),74,83,30,'#a6e5ca')
  line(esc(world.title),74,170,52,'white')
  const rows=prior?differences(base,run).map(([i,k,x,y])=>[pad(i+1)+' '+k,x,y])
    :events(record()).map(e=>[name(e.actor)+' → '+name(e.receiver),symbol(e.truth),symbol(e.observed)])
  const cells=[prior?['步骤 / 对象','原局','改写后']:['第 '+(step+1)+' 步','原意','收到'],...rows.slice(0,6)]
  cells.forEach((row,j)=>row.forEach((v,k)=>line(v,[74,530,858][k],318+67*j,j?32:26,j&&k===2?'#bc512e':'#225852',k?277:416)))
  if(!rows.length)line(prior?'行动、收信和状态均相同':'这一步没有发送信号',74,410,32)
  line('种子 '+request.seed+'    /    '+(rows.length>6?'仅列前六条    /    ':'')+run.bundle.fingerprint,74,812,23)
  line(location.host+location.pathname,74,863,25)
  canvas.toBlob(b=>download('megumi-lab.png',b))
}

$('#world').onchange=e=>openWorld(catalog[+e.target.value])
$('#configure').onclick=settings
$('#share').onclick=()=>living()?life.share():isNight()?night.share():share()
document.addEventListener('change',e=>{
  if(e.target.id==='layer'){layer=e.target.value;render()}
  if(e.target.id==='perspective'){lens=e.target.value===''?'all':+e.target.value;render()}
})
function rules(){
  modal('世界规则',`<p>${esc(run.intro)}</p>
  <p>箭头表示信息可能送达的方向。每一步，各席位按当时的私有记录做决定。消息可能没被发现、只留下联络痕迹，或在传递时变了意思。</p>
  <h3>当前条件</h3><div class="facts">${Object.entries(fields).map(([k,t])=>`<span>${t} ${fmt(run.controls[k])}</span>`).join('')}</div>
  <p>随机行动席位　${request.random_roles.map(a=>name(run.actors.indexOf(a))).join('、')||'无'}</p>
  <p>每次改写只接管指定步骤的一席。其他决定按规则重算。对照记录属于这颗种子，不能推断普遍效果。</p>
  <details><summary>查看原始世界定义</summary><pre>${esc(world.raw)}</pre></details>${button('yaml','下载世界 YAML')}`)
}
const commands={join,
  all(){lens='all';render()},
  pair(){lens='pair';render()},
  next(){select((step+1)%run.frames.length)},
  play(){
    if(playing)return pause()
    if(step===run.frames.length-1)select(0)
    playing=setInterval(()=>{
      if(step<run.frames.length-1)select(step+1)
      if(step===run.frames.length-1)pause()
    },2200)
    render()
  },
  fork(){fork()},
  back(){
    ;({run,request,step,prior}=prior)
    resetFocus();render()
  },
  reset(){openWorld(world)},rules,png:poster,
  yaml(){download(world.id+'.yaml',world.raw)},
  json(){download('replay.json',JSON.stringify(run.bundle,null,2))},
  plan(){
    const data={worlds:['./'+world.id+'.yaml'],seeds:[request.seed],noise:[request.controls],
      models:['scripted','random_legal'],reference:'scripted'}
    download('plan.json',JSON.stringify(data,null,2))
  }
}
document.addEventListener('click',e=>{
  const el=e.target.closest('[data-do],[data-node],[data-edge],[data-step]')
  if(!el||busy)return
  const d=el.dataset
  if(d.do!=='play')pause()
  if(d.do)commands[d.do]()
  else if(d.node!==undefined&&+d.node<run.actors.length){focus=+d.node;edge=0;render()}
  else if(d.edge!==undefined){edge=+d.edge;render()}
  else if(d.step!==undefined){select(+d.step);if(el.matches('.diff'))$('.tools').scrollIntoView()}
})
function restore(){
  const hash=location.hash.slice(1)
  if(!hash)return
  try{
    if(hash.length>8000)throw Error()
    const code=JSON.parse(decodeURIComponent(hash))
    const w=catalog.find(x=>x.id===code.id&&!x.local)
    const {seed,controls,random_roles,changes}=code.request
    if(!w||code.v!==1||!Number.isInteger(code.step)||!Number.isInteger(seed)||
       !Array.isArray(changes)||changes.length>12||!Array.isArray(random_roles))throw Error()
    const config={seed,controls,random_roles,changes:[]}
    openWorld(w)
    const finish=result=>{
      if(result.bundle.fingerprint!==code.hash){base=run;return notify('分享版本与当前重放指纹不同，保留原局')}
      if(changes.length)prior={run:base,request:config,step:code.step,prior:null}
      request={...config,changes};run=result;select(code.step);if(prior)prior.step=step
    }
    compute(w,config,result=>{
      if(!changes.length){finish(result);base=run;return}
      base=result;compute(w,{...config,changes},finish)
    })
  }catch{notify('分享链接无法识别，已保留当前实验')}
}
let night,life
const living=()=>document.body.classList.contains('living')
const isNight=()=>document.body.classList.contains('night')
function showLife(){
  pause()
  document.body.classList.remove('night')
  document.body.classList.add('living')
  $('#home').setAttribute('aria-pressed','true')
  $('#explore').setAttribute('aria-pressed','false')
  life.render()
}
function mode(flag){
  life.cancel()
  document.body.classList.remove('living')
  $('#home').setAttribute('aria-pressed','false')
  pause()
  document.body.classList.toggle('night',flag)
  $('#share').textContent=flag?'分享挑战 ↗':'分享实验 ↗'
  $('#home').setAttribute('aria-pressed',String(flag))
  $('#explore').setAttribute('aria-pressed',String(!flag))
  if(flag)night.render()
  else if(run)render()
  else openWorld(catalog[0])
  window.scrollTo(0,0)
}
function inspectStory(w,config,hash){
  const untouched={...config,changes:[]}
  compute(w,untouched,original=>compute(w,config,result=>{
    if(result.bundle.fingerprint!==hash)throw Error('复盘版本不一致，请刷新页面')
    mode(false)
    openWorld(w)
    base=original
    prior={run:base,request:untouched,step:0,prior:null}
    request=config;run=result
    select(0)
  }))
}
function inspectShift(c,r){
  if(!c)return mode(false)
  const w=catalog.find(x=>x.id==='watch')
  const config={...initial(w),seed:c.seed}
  const changes=r.asked?[[1,1,['query']],[3,1,[r.act]]]:[[1,1,[r.act]]]
  compute(w,config,original=>{
    compute(w,{...config,changes},result=>{
      if(result.bundle.fingerprint!==c.hashes[(r.asked?'query-':'')+r.act])
        throw Error('引擎重放与题库不一致，请刷新页面。')
      mode(false)
      openWorld(w)
      base=original
      prior={run:base,request:config,step:0,prior:null}
      run=result;request={...config,changes}
      select(0)
    })
  })
}
async function init(){
  const [data,items,stories]=await Promise.all(['watch','examples','stories'].map(k=>fetch('./'+k+'.json').then(r=>r.json())))
  catalog=items
  night=watchGame({root:$('#root'),data,modal,replay:inspectShift,download,pickSeat})
  life=theater({root:$('#root'),stories,catalog,modal,esc,download,notify,showLife,
    watch:()=>mode(true),inspect:inspectStory,playback:compute})
  $('#home').onclick=()=>{life.home();showLife()}
  $('#craft').onclick=()=>life.edit()
  night.start(location.hash)

  $('#explore').onclick=()=>mode(false)
  $('#status').textContent='本机推演 · 题目已核对重放'
  if(!location.hash||location.hash.startsWith('#life/')){
    showLife()
    if(location.hash)life.restore(location.hash)
  }else if(location.hash.startsWith('#night/'))mode(true)
  else{mode(false);restore()}
}
init().catch(e=>notify('页面加载失败，请刷新。'+e.message))

function pickSeat(){
  modal('直接扮演一席',`<p>选择一个世界。不预览原局，打完再揭晓其他人的决定。</p>
    <select id="seatWorld" aria-label="选择世界">${opts(catalog.map((w,i)=>[i,w.initial.title]),0)}</select>
    <div id="seatOptions" class="pick"></div>`)
  const choose=()=>{
    const item=catalog[+$('#seatWorld').value]
    $('#seatOptions').innerHTML=item.initial.roles.map((r,i)=>`<button data-seat="${i}">${esc(r)}</button>`).join('')
    for(const b of body.querySelectorAll('[data-seat]')){
      b.onclick=()=>advanceSeat(+b.dataset.seat,[],item)
    }
  }
  $('#seatWorld').onchange=choose
  choose()
}
function join(){
  modal('你来扮演谁？',`<p>从开局开始，你只看这一席收到的消息。其他人按当前设置行动。你之前在观察台改写的决定不会带入。</p>
    <div class="pick">${run.roles.map((_,i)=>`<button data-join="${i}">${smallButton(i)} ${name(i)}</button>`).join('')}</div>
    <p>这是公开体验。若你已经读过全局记录，可以先在实验设置里换个种子。</p>`)
  for(const b of body.querySelectorAll('[data-join]'))b.onclick=()=>advanceSeat(+b.dataset.join,[])
}
function advanceSeat(seat,changes,item=null){
  const config={...(item?initial(item):request),changes}
  compute(item||world,{...config,seat},result=>{
    if(result.decision){
      if(item){
        document.body.classList.remove('night')
        openWorld(item)
        mode(false)
      }
      player={seat,changes,...result}
      document.body.classList.add('in-seat')
      sheet.close()
      decision()
      return
    }
    if(!changes.length)return notify('这席本局没有可自主选择的行动，请换一席。')
    prior={run,request,step,prior}
    player=null;document.body.classList.remove('in-seat')
    run=result;request=config;lens='all'
    select(changes.at(-1)[0])
    notify('本局结束，已揭晓全局。下方可对照原策略。')
  })
}
function decision(picks=[]){
  const {seat,changes,decision:m,rounds}=player
  const {info,legal,plans,space}=m
  const {next,exact}=planMenu(plans||[],picks,space)
  $('#root').innerHTML=`<div class="intro"><div><h1>${esc(run.title)}</h1>
      <p>${name(seat)}　·　第 ${m.step+1} / ${rounds} 步　·　私有视角</p></div>
      <button id="leave">退出对局</button></div>
    <div class="panels">
      <section><h2>你收到的消息</h2>
      ${info.events?.length?info.events.slice().reverse().map(e=>`<div class="entry"><small>第 ${e.turn+1} 步 · ${name(e.sender)}</small><b>${symbol(e.symbol)}</b></div>`).join(''):'<p>目前没有收到消息。</p>'}
      <div class="facts">${facts(info.visible)}${facts(info.estimates)}</div>
      <h3>你的决定</h3>
      ${changes.map(([t,i,p])=>`<p>第 ${t+1} 步　${listPlan(p)}</p>`).join('')||'<p>还没有提交行动。</p>'}</section>
      <section><h2>这一步怎么做？</h2>
      <div class="facts">${info.budget.map((v,j)=>`<span>${axis(run.resources[j])}　${fmt(v)} → <b>${fmt(Math.max(0,v-picks.reduce((sum,x)=>sum+run.costs[x][j],0)))}</b></span>`).join('')}</div>
      <div class="pick">${legal.map((x,i)=>`<button data-pick="${i}" ${next.has(x)?'':'disabled'}>${action(x)}<small>${run.resources.map((k,j)=>run.costs[x][j]?axis(k)+' −'+fmt(run.costs[x][j]):'').filter(Boolean).join(' · ')||'免费'}</small></button>`).join('')}</div>
      <div class="chips">${picks.map((x,i)=>`<button data-remove="${i}">${action(x)} ×</button>`).join('')||'选择你的行动。允许组合时可继续添加。'}</div>
      <button class="solid wide" id="submit" ${exact?'':'disabled'}>提交本步 →</button></section>
    </div>`
  for(const b of document.querySelectorAll('[data-pick]'))b.onclick=()=>decision([...picks,legal[b.dataset.pick]])
  for(const b of document.querySelectorAll('[data-remove]'))b.onclick=()=>decision(picks.filter((_,i)=>i!==+b.dataset.remove))
  $('#submit').onclick=()=>advanceSeat(seat,[...changes,[m.step,seat,exact]])
  $('#leave').onclick=()=>{player=null;document.body.classList.remove('in-seat');render()}
}
