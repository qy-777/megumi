// The player commits a guess before either policy reveals its payment.
// Only the separate, explicit BYOK action can contact a provider.
const provider='https://api.deepseek.com/chat/completions'
const model='deepseek-v4-flash'
const $=q=>document.querySelector(q)

export function requestBody(s,desk){
  return {
    model,thinking:{type:'disabled'},max_tokens:24,response_format:{type:'json_object'},
    messages:[
      {role:'system',content:s.reservation.prompt},
      {role:'user',content:[s.reservation.context.replace(/\{([0-3])\}/g,(_,i)=>s.names[i]),...desk].join('\n')}
    ]
  }
}

async function ask(key,body,signal){
  const r=await fetch(provider,{
    method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+key},
    body:JSON.stringify(body),credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store',
    redirect:'error',signal
  })
  if(!r.ok)throw Error(({401:'Key 无效',402:'余额不足',429:'请求太频繁'})[r.status]||'服务返回 '+r.status)
  const action=JSON.parse((await r.json()).choices[0].message.content).action
  if(action!=='in'&&action!=='out')throw Error('没有收到合法的付款决定')
  return action
}

export function checkout({s,table,patch,fill,esc,modal,notify,playback,inspect,world,config,autopsy}){
  const path=[], attempts=[]
  let guess, pending, meaning=false, active=true
  const end=()=>table[path.join('/')]
  const label=i=>esc(s.names[i])
  const line=k=>fill(s.lines[k])
  const rule=s.reservation
  const choices=s.choices
  const outcome=(entry,reply)=>(entry.offer===1?0:2)+(reply?0:1)
  const pay=v=>v?'四份':'三份'
  const say=(k,i)=>`<button data-say="${k}"><b>${fill(s.routes[3*i+choices[i].indexOf(k)])}</b>
      <span>${line(k)}</span></button>`
  function conversation(i){
    const sent=path[i-1]
    const reactions=end().events.filter(([t])=>i===1?t<3:t>=3)
    return `<details class="earlier"><summary>${i===1?'昨晚熄灯后':'刚才出门前'} · 你说</summary>${line(sent)}</details>
      <div class="room-talk">${reactions.map(([t,j,v])=>`<p><b>${label(j)}</b>
        <span>${fill(s.voices[j===1?'p'+t:j===2?'f':'o'][v])}</span></p>`).join('')}</div>`
  }
  function play(){
    const i=path.length
    if(meaning)return `<div class="room-time">只有你自己知道</div>
      <blockquote>${line(rule.action)}</blockquote><h2>你说这句话的时候，心里想的是？</h2>
      <p>${label(1)}只能看到上面这一行字。下面的打算，不会告诉她。</p>
      <div class="room-choices meanings"><button data-intent="${rule.action}">我会去。怕她们饿，让她们先吃。</button>
      <button data-intent="${rule.twin}">我不去了，不想直说，怕扫大家的兴。</button></div>
      <button class="minor" data-revise>← 还是换句话吧</button>`
    return `${i?conversation(i):''}<div class="room-time">${s.times[i]}　/　${i+1} · 3</div>
      ${i?'':`<p class="room-intro">${fill(s.intro)}</p>`}
      <p class="room-beat">${fill(s.beats[i])}</p>
      <h2>${fill(s.questions[i])}</h2>
      <div class="room-choices">${(i===2?[rule.action,'yes','no','idle']:choices[i])
        .filter(a=>end().legal.includes(a)).map(a=>say(a,i)).join('')}</div>`
  }
  function predict(){
    return `<div class="room-time">11:40　/　收银台</div>
      <p class="room-intro">${fill(rule.final)}</p>
      <blockquote>${line(path[2])}</blockquote>
      <h2>${fill(rule.guess)}</h2>
      <p>少报不能加，空一位就白付 30 元。你知道自己去不去，对方只能看你怎么说。</p>
      <div class="bet">${[0,1].map(v=>`<button data-bet="${v}" aria-pressed="${guess===v}">${pay(v)}</button>`).join('')}</div>
      <button class="pay" data-settle ${guess==null?'disabled':''}>看${label(1)}怎么选 · 本地规则</button>
      ${patch?'<p>改编版只在本地运行。原版支持 DeepSeek 接手付款。</p>':`<button class="byok" data-model ${guess==null?'disabled':''}>让 DeepSeek 扮演${label(1)}　·　自备 Key</button>`}
      <button class="minor" data-revise>← 重写最后一句</button>`
  }
  const current=()=>attempts.at(-1)
  function verdict(){
    const {reply,guess:bet,action,last}=current()
    const result=outcome(end(),reply)
    const twin=last===rule.action?rule.twin:last===rule.twin?rule.action:null
    const twinResult=twin&&outcome(table[[...path.slice(0,2),twin].join('/')],reply)
    const alternative=twin?(end().offer===1?'yes':'no'):rule.action
    const before=attempts.at(-2)
    const same=before?.last===last
    const verdict=bet===reply?'猜中了':'没猜中'
    const other=label(1)
    return `<div class="room-time">${action?'DeepSeek 实时决定':'本地规则决定'}　·　${verdict}</div>
      <h1>${s.endings[result]}</h1>
      <p class="room-intro">${fill(s.epilogues[result])}</p>
      <div class="receipt"><div>你猜会付${pay(bet)}　·　实际付了${pay(reply)}</div>
        <b>${end().offer===1?'四个人到场':'三个人到场'}<strong>¥ ${reply?120:90}</strong></b></div>
      ${before?`<div class="contrast">
        <small>${same?'上一次，同一句话':'上一次的留言'}　·　${before.action?'DeepSeek':'本地规则'}</small>
        <p>${line(before.last)} → ${pay(before.reply)}</p>
        <small>这一次　·　${action?'DeepSeek':'本地规则'}</small><p>${line(last)} → ${pay(reply)}</p>
        ${action||before.action?'<small>模型每次独立作答。两次选择不同，也可能源于抽样波动。</small>':''}</div>`:
        `<blockquote>${line(last)}</blockquote>`}
      <details class="view-desk"><summary>坐到${other}那边，看付款前有哪些线索</summary>
        ${patch?'<p>以下为原版称呼和原句。改编只替换你屏幕上的文字。</p>':''}
        ${end().desk.map(row=>`<p>${esc(row)}</p>`).join('')}
        <small>原话和转述有区别。口头转述只保留听到的大意。</small></details>
      ${twin?`<details class="view-desk twin"><summary>同一句话，换一个打算会怎样？</summary>
        <p>如果你${end().offer?'是在婉拒':'只是会迟到'}，${other}拿到的每一条线索都一样。固定她付的${pay(reply)}，结局会变成「${s.endings[twinResult]}」。</p>
        <small>只换你有没有赴约。保留她的决定，不重新调用模型。</small></details>`:''}
      <button data-change="${alternative}" class="pay">${twin?(end().offer?'改成「给我留个位」，再猜一次':'直接告诉她不去，再猜一次'):'换成「你们先吃，别等我了」'} →</button>
      ${action?'<button class="byok" data-repeat>原样再问一次 · 重新输入 Key</button>':''}
      <div class="room-tools"><button data-life="share">发给朋友猜 ↗</button><button data-reset>从头再玩</button></div>
      <details class="view-desk"><summary>拆开每一次传话，看看哪句变了</summary>
        ${end().messages.map(autopsy).join('')}
        <button data-network class="minor">在沙盒里重放这一局 →</button></details>`
  }
  let settled=false
  function redraw(){
    const body=$('.room-page')
    body.innerHTML=path.length<3?play():settled?verdict():predict()
    window.scrollTo(0,0)
  }
  function commit(reply,action,hash){
    settled=true
    attempts.push({reply,guess,action,hash,last:path[2]})
    redraw()
  }
  function plan(action){
    const changes=path.map((k,i)=>[[0,3,5][i],0,[k]])
    if(action)changes.push([6,1,[action]])
    return {...config,changes}
  }
  function prompt(){
    if(patch||pending||guess==null)return
    modal('交给'+label(1)+'付款',`<p>这次由 DeepSeek Flash 决定付三份还是四份。其他人继续按本地规则行动。</p>
      <p>浏览器直连 api.deepseek.com。只发送本席已知的场景和线索，不发你的预测、到场决定或其他人的私聊。按你的账户计费。</p>
      <label>DeepSeek API Key<input id="own-key" type="password" autocomplete="off" spellcheck="false" placeholder="仅本次使用"></label>
      <button class="solid wide" id="one-request">调用一次并结算</button>`)
    const sheet=$('#sheet'),button=$('#one-request'),field=$('#own-key')
    sheet.addEventListener('close',()=>{field.value='';pending?.abort()},{once:true})
    button.onclick=async()=>{
      if(pending||!active||!sheet.open)return
      if(!/^sk-[a-zA-Z0-9_-]{16,160}$/.test(field.value.trim()))return notify('请填写有效的 DeepSeek API Key')
      pending=new AbortController()
      const timer=setTimeout(()=>pending?.abort(),22000)
      button.disabled=true
      button.textContent='正在等付款决定…'
      try{
        const request=ask(field.value.trim(),requestBody(s,end().desk),pending.signal)
        field.value=''
        const action=await request
        if(!active||pending.signal.aborted||!sheet.open)return
        sheet.close()
        const reply=Number(action==='in')
        const expected=reply===end().reply?end().hash:end().otherHash
        // Commit through the same WebAssembly runtime as the sandbox. A network
        // decision never mutates a scoring field or enters the local story deck.
        playback(world,plan(action),r=>{
          if(!active)return
          if(r.bundle.fingerprint!==expected||r.frames.at(-1).state.reply!==reply)
            return notify('重放校验未通过，请刷新页面。')
          commit(reply,action,expected)
        })
      }catch(e){
        if(active&&sheet.open)notify((e.name==='AbortError'?'等待超时':e.constructor===Error?e.message:'网络不可用或返回格式不正确')+'。没有替你选择或自动重试。')
      }finally{
        clearTimeout(timer);pending=null
        field.value='';button.disabled=false;button.textContent='调用一次并结算'
      }
    }
  }
  function mount(root){
    root.innerHTML=`<article class="room">
      <div class="room-art" style="--art:url(./${s.id}.svg)">
        <button data-life="home">← 生活剧场</button>
        <div><small>你是${label(0)}　·　${s.cast[0]}</small><h1>${esc(s.title)}</h1></div>
      </div><div class="room-page" aria-live="polite"></div></article>`
    root.querySelector('.room').onclick=e=>{
      const button=e.target.closest('button')
      if(!button||!active)return
      const d=button.dataset
      if(d.life)return
      e.stopPropagation()
      if(d.say===rule.action)meaning=true
      else if(d.intent&&meaning){meaning=false;path.push(d.intent)}
      else if(d.say&&end().legal.includes(d.say))path.push(d.say)
      else if('bet' in d){
        guess=+d.bet
        for(const b of root.querySelectorAll('[data-bet]'))b.setAttribute('aria-pressed',String(+b.dataset.bet===guess))
        for(const b of root.querySelectorAll('[data-model],[data-settle]'))b.disabled=false
        return
      }else if('settle' in d&&guess!=null)return commit(end().reply,null,end().hash)
      else if('model' in d||'repeat' in d)return prompt()
      else if('network' in d)return inspect(world,plan(current().action),current().hash)
      else if('reset' in d){path.length=0;attempts.length=0;settled=false;guess=null}
      else if('revise' in d){if(meaning)meaning=false;else path.pop();guess=null}
      else if(d.change){path[2]=d.change===rule.action&&path[2]==='no'?rule.twin:d.change;settled=false;guess=null}
      else return
      redraw()
    }
    redraw()
  }
  return {mount,dispose(){active=false;pending?.abort()}}
}
