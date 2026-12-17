import {ensemble,replyText,turns} from './cast.js'

const $=q=>document.querySelector(q)
const phase=[0,3,5]
const pay=v=>v?'四份':'三份'
const outcome=(entry,reply)=>(entry.offer===1?0:2)+(reply?0:1)

export function checkout({s,table,patch,fill,esc,modal,notify,playback,inspect,world,config,autopsy}){
  const path=[],attempts=[],roles=new Set(),history=[]
  const rule=s.reservation, choices=s.choices
  const label=i=>esc(s.names[i])
  const line=k=>fill(s.lines[k])
  const local=()=>table?.[path.join('/')]
  const menus=[choices[0]]
  const legal=()=>local()?.legal??menus[path.length]
  const current=()=>attempts.at(-1)
  let screen='play',guess,key='',active=true,controller,error='',retry,live
  const plan=(extra=live.changes())=>({...config,changes:[
    ...path.map((a,i)=>[phase[i],0,[a]]),...extra].sort(([t,i],[u,j])=>t-u||i-j)})
  const simulate=(until,extra)=>new Promise((resolve,reject)=>
    playback(world,{...plan(extra),until},resolve,reject))
  const reset=()=>{
    key='';guess=null;screen='play';error='';retry=null
    path.length=attempts.length=history.length=0
    live=ensemble(s,roles,simulate)
  }
  reset()
  const cost=()=>[...roles].reduce((sum,i)=>sum+turns(i),0)
  const cast=()=>roles.size?[...roles].map(label).join('、')+' 由 DeepSeek 扮演':'三位室友 · 本地随机回应'
  function casting(){
    if(patch)return '<small>私人改编只在本地运行</small>'
    return `<button data-cast class="cast-trigger"><span>${cast()}</span><b>选 AI 室友 ›</b></button>`
  }
  function setup(){
    modal('谁来演你的室友？',`<p>你演${label(0)}。不勾选的室友也会看情况做决定，每局可能不同。</p>
      <div class="seat-picker">${[1,2,3].map(i=>`<label><input type="checkbox" data-role="${i}" ${roles.has(i)?'checked':''}>
        <span><b>${label(i)}</b>　${esc(s.cast[i])}<small>DeepSeek · 每局 ${turns(i)} 次</small></span></label>`).join('')}</div>
      <div id="credential"><p>浏览器直连 DeepSeek Flash，只发送各自已知的信息。口头转述只传听到的大意。按你的账户计费，失败不自动重试。</p>
      <label>你的 API Key<input id="own-key" type="password" autocomplete="off" spellcheck="false" placeholder="${key?'留空沿用本局 Key':'仅本局使用，离开即清除'}"></label></div>
      <button id="seat-save" class="solid wide"></button>`)
    const sheet=$('#sheet'),field=$('#own-key'),save=$('#seat-save')
    const selected=()=>[...sheet.querySelectorAll('[data-role]:checked')].map(c=>Number(c.dataset.role))
    function update(){
      const count=selected().reduce((v,i)=>v+turns(i),0)
      $('#credential').hidden=!count
      save.textContent=count?'确认 · 本局预计 '+count+' 次请求':'全部使用免费本地规则'
    }
    sheet.addEventListener('close',()=>{field.value='';save.onclick=null},{once:true})
    sheet.querySelectorAll('[data-role]').forEach(c=>c.onchange=update)
    update()
    save.onclick=()=>{
      const seats=selected(),value=field.value.trim()||key
      if(seats.length&&!/^sk-[a-zA-Z0-9_-]{16,160}$/.test(value))return notify('请填写有效的 DeepSeek API Key')
      roles.clear();seats.forEach(i=>roles.add(i))
      key=seats.length?value:''
      field.value='';sheet.close();redraw()
    }
  }
  const say=(k,i)=>`<button data-say="${k}"><b>${fill(s.routes[3*i+choices[i].indexOf(k)])}</b>
      <span>${line(k)}</span></button>`
  function play(){
    const i=path.length
    return `<div class="room-time">${s.times[i]}　/　${i+1} · 3</div>
      ${i?`<details class="earlier"><summary>回看刚才的对话</summary>${history.join('')}</details>`:
        `<p class="room-intro">${fill(s.intro)}</p>`}
      <p class="room-beat">${fill(s.beats[i])}</p>
      ${i?'':casting()}
      <h2>${fill(s.questions[i])}</h2>
      <div class="room-choices">${(i===2?[rule.action,'yes','no','idle']:choices[i])
        .filter(a=>legal().includes(a)).map(a=>say(a,i)).join('')}</div>`
  }
  function meaning(){
    return `<div class="room-time">只有你自己知道</div>
      <blockquote>${line(rule.action)}</blockquote><h2>你说这句话的时候，心里想的是？</h2>
      <p>${label(1)}只能看到上面这一行字。下面的打算，不会告诉她。</p>
      <div class="room-choices meanings"><button data-intent="${rule.action}">我会去。怕她们饿，让她们先吃。</button>
      <button data-intent="${rule.twin}">我不去了，不想直说，怕扫大家的兴。</button></div>
      <button class="minor" data-revise>← 还是换句话吧</button>`
  }
  function reply(t,j,v){
    const sent=path[t<3?0:1]
    const speech=replyText(s,t,j,v,sent,live.spoken)
    return live.spoken[t+'-'+j]?esc(speech):fill(speech)
  }
  function exchange(events){
    const n=path.length-1
    const rows=events.filter(([t])=>t>=phase[n])
    return `<div class="exchange"><div class="our-line"><small>你 · ${fill(s.routes[3*n+choices[n].indexOf(path[n])])}</small>
      <p>${line(path[n])}</p></div>
      ${rows.map(([t,j,v])=>`<div class="their-line"><small>${t===2&&path[0]==='ask'?'回到寝室，':''}${label(j)}${roles.has(j)?' · AI':''}</small>
        <p>${reply(t,j,v)}</p></div>`).join('')}</div>`
  }
  function answer(){
    const i=path.length-1
    return `<div class="room-time">${s.times[i]}　·　${i?'门口':'熄灯后'}</div>
      ${history[i]}<button data-next class="pay">${i?'等到她们进店':'第二天，宿管来查房'} →</button>`
  }
  function predict(){
    return `<div class="room-time">11:40　/　收银台</div>
      <p class="room-intro">${fill(rule.final)}</p>
      <blockquote>${line(path[2])}</blockquote>
      <h2>${fill(rule.guess)}</h2>
      <p>少报不能加，空一位就白付 30 元。你知道自己去不去，对方只能看你怎么说。</p>
      <div class="bet">${[0,1].map(v=>`<button data-bet="${v}" aria-pressed="${guess===v}">${pay(v)}</button>`).join('')}</div>
      <button class="pay" data-settle ${guess==null?'disabled':''}>看${label(1)}怎么选${roles.has(1)?' · 调用 1 次 AI':''}</button>
      <button class="minor" data-revise>← 重写最后一句</button>`
  }
  function verdict(){
    const {entry,guess:bet,last}=current(),{reply:paid,offer,messages}=entry
    const result=outcome(entry,paid)
    const twin=[rule.action,rule.twin].includes(last)
    const before=attempts.at(-2)
    const alternative=twin?(offer?'yes':'no'):rule.action
    const other=label(1)
    const payment=live.payment(),replies=live.replies()
    const lines=payment?.inbox??messages.filter(r=>r[2]===1&&r[7]!=='∅').map(([t,a,,k,,,,v])=>
      v==='⊥'?rule.cue.replace(/\{([0-3])\}/g,(_,i)=>s.names[i]):
      s.names[a]+'　'+(a===0?s.lines[k]:'听到的大意是「'+s.values[v]+'」'))
    const relays=messages.filter(r=>r[1]>1&&r[2]===1&&Number.isInteger(r[7]))
    return `<div class="room-time">${roles.has(1)?'DeepSeek':'本地室友'}　·　${bet===paid?'猜中了':'没猜中'}</div>
      <h1>${s.endings[result]}</h1><p class="room-intro">${fill(s.epilogues[result])}</p>
      <div class="receipt"><div>你猜会付${pay(bet)}　·　实际付了${pay(paid)}</div>
        <b>${offer?'四个人到场':'三个人到场'}<strong>¥ ${paid?120:90}</strong></b></div>
      ${before?`<div class="contrast">
        <small>${before.last===last?'上一次，同一句话':'上一次的留言'}</small>
        <p>${line(before.last)} → ${pay(before.entry.reply)}</p>
        <small>这一次</small><p>${line(last)} → ${pay(paid)}</p>
        ${payment?'<small>模型每次独立作答。两次选择不同，也可能源于抽样波动。</small>':''}</div>`:
        `<blockquote>${line(last)}</blockquote>`}
      <details class="view-desk"><summary>付款前，${other}到底知道什么？</summary>
        ${lines.map(row=>`<p>${esc(row)}</p>`).join('')}
        <small>转述只保留听见的大意。${other}没有看到你的赴约打算或猜测。</small></details>
      ${twin?`<details class="view-desk twin"><summary>同一句话，换一个打算会怎样？</summary>
        <p>如果你${offer?'是在婉拒':'只是会迟到'}，${other}拿到的每一条线索都一样。固定她付的${pay(paid)}，结局会变成「${s.endings[outcome({offer:1-offer},paid)]}」。</p></details>`:''}
      ${replies.length?`<details class="view-desk"><summary>原样再问，她还会这么说吗？</summary>
        <p>保留同一份收件箱，只重问选中的室友。新回答不会进入原局，也不经过传话。</p>
        <select id="quote" aria-label="选择一句回复">${replies.map(([id,p])=>
          `<option value="${id}">${p.t<3?'昨晚':'出门前'} · ${label(p.i)}</option>`).join('')}</select>
        <button class="byok" data-sample>原样再问一次 · 1 次调用</button>
        <div id="resampled" role="status"></div></details>`:''}
      <details class="view-desk"><summary>是谁改了口，还是谁听岔了？</summary>
        <p>${cast()}。本地回应按所见和承诺抽签；AI 自己选态度、写台词。下面三层只处理选定的意思，不修改微信原文。</p>
        ${relays.length?`<button class="byok" data-clear>锁住所有决定，只关掉传话噪声</button><div id="channel-test"></div>`:'<p>这一局没有口头转述。</p>'}
        ${messages.map(row=>autopsy(row,live.spoken[row[0]+'-'+row[1]]||
          (row[1]&&row[7]!=='∅'?replyText(s,row[0],row[1],row[4],path[row[0]<3?0:1],{}):undefined))).join('')}
        <button data-network class="minor">在沙盒里重放行动（不含 AI 原话） →</button></details>
      <button data-change="${alternative}" class="pay">${twin?(offer?'改成「给我留个位」，再猜一次':'直接告诉她不去，再猜一次'):'换成「你们先吃，别等我了」'} →</button>
      ${payment?'<button class="byok" data-repeat>保持她收到的每句话，再问一次 · 1 次调用</button>':''}
      <div class="room-tools"><button data-life="share">发给朋友猜 ↗</button><button data-life="another">换一局随机条件</button></div>
      <button class="minor" data-reset>同样的随机条件 · 重新选室友</button>`
  }
  async function sample(button){
    const picker=$('#quote'),out=$('#resampled')
    const [id,old]=live.replies().find(([k])=>k===picker.value)
    button.disabled=picker.disabled=true
    controller=new AbortController()
    out.textContent='正在等回复…'
    try{
      const next=await live.sample(id,key,AbortSignal.any([controller.signal,AbortSignal.timeout(28000)]))
      if(active)out.innerHTML=[old,next].map((p,j)=>`<p>${j?'重问':'原局'} · ${label(old.i)} · ${esc(p.meaning)}<br>${esc(p.text||'没插话')}</p>`).join('')
    }catch(e){if(active)out.textContent=e.message}
    finally{controller=null;button.disabled=picker.disabled=false}
  }
  function isolate(){
    const {entry}=current()
    const changes=entry.actions.flatMap((row,t)=>Object.entries(row).filter(([,p])=>p.length).map(([i,p])=>[t,+i,p]))
    playback(world,{...config,controls:s.settings.clear,changes},result=>{
      if(!active)return
      const rows=entry.messages.filter(r=>r[1]>1&&r[2]===1&&Number.isInteger(r[7]))
      $('#channel-test').innerHTML=rows.map(([t,i,,,,,,heard])=>{
        const clean=result.frames[t].last.observed.find(e=>e.actor===i&&e.receiver===1)
        return `<p>${t===1?'昨晚':'今早'} · ${label(i)}转述<br>原来听成「${s.values[heard]}」<br>关掉噪声「${s.values[clean.observed]}」</p>`
      }).join('')+'<small>只比较收件箱。付款等决定也已锁定，没有重新问模型。</small>'
    })
  }
  function redraw(){
    if(!active)return
    const body=$('.room-page')
    const count=live.changes().length
    body.innerHTML=error?`<p role="alert">${esc(error)}。没有替你作答。已完成的决定保留。</p>
      <button class="pay" data-retry>重试未完成的部分</button><button class="minor" data-reset>放弃本局，重新设置</button>`:
      controller?`<div class="room-time">等室友回应…</div><p>${roles.size?'本局已完成 '+count+' / '+cost()+' 次模型决定。':''}首次加载本地推演需要一点时间。</p>`:
      ({play,answer,predict,meaning,verdict})[screen]()
    window.scrollTo(0,0)
  }
  async function advance(){
    const n=path.length,last=n===3
    const end=[3,5,7][n-1]
    let data=local()
    if(roles.size||!table){
      controller=new AbortController()
      error='';redraw()
      try{
        const r=await live.advance(phase[n-1]+1,end,key,controller.signal,redraw)
        if(!active)return
        if(last){
          const state=r.frames.at(-1).state
          data={reply:state.reply,offer:state.offer,hash:r.bundle.fingerprint,actions:r.frames.map(f=>f.last.actions),
            messages:r.frames.flatMap((f,t)=>f.last.observed.filter(e=>r.signals[e.action]!=null)
              .map(e=>[t,e.actor,e.receiver,e.action,r.signals[e.action],e.out,e.base,e.observed]))}
        }else data=r.views[0]
      }catch(e){
        if(!active)return
        error=e.message;controller=null;retry=advance;redraw();return
      }
      controller=null
    }
    if(last){
      attempts.push({entry:data,guess,last:path[2]})
      screen='verdict'
    }else{
      menus[n]=data.legal
      history.push(exchange(data.events))
      screen='answer'
    }
    redraw()
  }
  function mount(root){
    root.innerHTML=`<article class="room"><div class="room-art" style="--art:url(./${s.id}.svg)">
      <button data-life="home">← 换个故事</button>
      <div><small>你是${label(0)}　·　${s.cast[0]}</small><h1>${esc(s.title)}</h1></div>
    </div><div class="room-page" aria-live="polite"></div></article>`
    root.querySelector('.room').onclick=e=>{
      const button=e.target.closest('button')
      if(!button||!active)return
      const d=button.dataset
      if(d.life)return
      e.stopPropagation()
      if(controller)return
      if('cast' in d)return setup()
      if('retry' in d)return retry()
      if('reset' in d){roles.clear();reset()}
      else if('next' in d)screen='play'
      else if(d.say===rule.action)screen='meaning'
      else if(d.intent&&screen==='meaning'){path.push(d.intent);screen='predict'}
      else if(d.say&&legal().includes(d.say)){
        path.push(d.say)
        if(path.length<3)return advance()
        screen='predict'
      }else if('bet' in d){
        guess=+d.bet
        for(const b of root.querySelectorAll('[data-bet]'))b.setAttribute('aria-pressed',String(+b.dataset.bet===guess))
        $('[data-settle]').disabled=false
        return
      }else if('settle' in d&&guess!=null||'repeat' in d){live.forgetPayment();return advance()}
      else if('network' in d)return inspect(world,plan(),current().entry.hash)
      else if('sample' in d)return sample(button)
      else if('clear' in d)return isolate()
      else if('revise' in d){if(screen!=='meaning')path.pop();screen='play';guess=null}
      else if(d.change){path[2]=d.change===rule.action&&path[2]==='no'?rule.twin:d.change;screen='predict';guess=null}
      else return
      redraw()
    }
    redraw()
  }
  return {mount,dispose(){active=false;key='';controller?.abort()}}
}
