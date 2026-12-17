// The page gets a report, never the episode, when comparing available decisions.
const label={release:'放行',cancel:'停航',query:'请巡逻艇复测'}
const signal={'0':'航道清晰','1':'大雾封航','⊥':'收到了呼叫，听不清内容'}
const orders=['release','cancel']
const pct=n=>+(n*100).toFixed(1)+'%'
const signed=n=>(n>0?'+':'')+Number(n.toFixed(2))
export function estimate(table,first,reply,fee){
  const initial=table[first]
  const row=reply==null?initial:initial.after[reply]
  const scores=reply==null?{...row.scores,query:initial.query-fee}
    :Object.fromEntries(orders.map(a=>[a,row.scores[a]-fee]))
  const best=Object.keys(scores).reduce((a,b)=>scores[a]>=scores[b]?a:b)
  return {clear:row.clear,scores,best}
}
const icon={
 release:'M3 6l18 6-18 6 4-6zM7 12h13',
 cancel:'M6 3h12l4 5v8l-4 5H6l-4-5V8zM8 12h8',
 query:'M10 12a2 2 0 1 0 4 0 2 2 0 1 0-4 0M7 7Q2 12 7 17M17 7q5 5 0 10M4 4q-8 8 0 16M20 4q8 8 0 16',
 share:'M9 7h-5v14h16V7h-5M12 2v13M7 7l5-5 5 5'
}
const glyph=k=>`<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="${icon[k]}"/></svg>`
const btn=(k,t,c='')=>`<button class="${c}" data-night="${k}">${t}</button>`
const invite=()=>btn('share',glyph('share')+' 发给朋友，看他怎么选','invite')
const sum=(rows,k)=>rows.reduce((s,r)=>s+r[k],0)

export function watchGame({root,data,modal,replay,download,pickSeat}){
  const {cases,fees,pay,strategy}=data
  let ids=[],results=[],asked=false,settled=false,hint=false,helped=false
  const index=()=>results.length-Number(settled)
  const link=()=>location.href.split('#')[0]+'#night/'+ids.join('-')
  function start(code){
    const keys=/^#night\/\d+-\d+-\d+$/.test(code)?code.slice(7).split('-').map(Number):[]
    if(keys.length===fees.length&&keys.every(i=>cases[i])&&new Set(keys).size===keys.length)ids=keys
    else{
      const pool=cases.map((_,i)=>i)
      ids=fees.map(()=>pool.splice(Math.floor(Math.random()*pool.length),1)[0])
    }
    results=[];asked=settled=hint=helped=false
    render()
  }
  function panel(row,choice){
    return `<div class="analysis"><div><strong>当时最优 · ${label[row.best]}</strong>　航道清晰的概率约 ${pct(row.clear)}</div>
      <div class="est">${Object.entries(row.scores).map(([a,v])=>`<span class="${row.best===a?'best':''}">${label[a]}${choice===a?' · 你选的':''}<b>${signed(v)}</b></span>`).join('')}</div>
      <small>以上为期望分。只用已收到的电报和公开概率，枚举所有可能回信，复测后按较优选择签发。已扣复测成本。</small></div>`
  }
  function rules(){
    modal('调度手册',`<p>每班的航道可能清晰，也可能有浓雾，两者机会各半。灯塔知道实况，但电报有 30% 的机会传反。你只负责签发这一班的命令。</p>
    <p>签对 +10 分。雾中放行 −12 分，晴天停航 −4 分。三班累计，目标是超过同题的期望分最优策略。</p>
    <p>你可以先请巡逻艇复测一次。十次里约有一次只能听见呼叫。听清内容时，有 95% 的概率收到正确消息。三班的等待成本依次为 ${fees.join('、')} 分。</p>
    <p>策略助手按上述规则计算每个选项的期望分。它和你看到相同的消息。每班独立，成绩只代表这三班。</p>
    <small>公开体验从 ${cases.length} 个引擎种子中抽三题，题库频率会偏离理论概率。此处为虚构的信号判断实验。</small>`)
  }
  function finish(a){
    const c=cases[ids[index()]],fee=fees[index()]
    const first=estimate(strategy,c.first,null,fee)
    const check=estimate(strategy,c.first,c.reply,fee)
    const score=(order,q)=>pay[order][c.truth]-(q?fee:0)
    const rivalCheck=first.best==='query'
    const rival=rivalCheck?check.best:first.best
    results.push({act:a,asked,first,check,points:score(a,asked),reference:score(rival,rivalCheck),
      rival,rivalCheck,correct:orders[c.truth]===a,helped})
    settled=true;hint=false
    render()
  }
  function question(first,reply,fee){
    const row=estimate(strategy,first,reply,fee)
    const desc={release:'雾中放行 −12 分',cancel:'误停一班 −4 分',query:'多听一份报告 · −'+fee+' 分'}
    return `<section class="decision">
      <div class="radio"><div class="call"><span class="wave">▂▅▇▃▆▂</span> 灯塔来电</div>
      <strong>“${signal[first]}。”</strong><span>电报有 30% 的概率传反</span></div>
      ${asked?`<div class="radio reply"><div class="call">巡逻艇回复</div><strong>“${signal[reply]}。”</strong><span>已花 ${fee} 分 · 听清时有 95% 准确率</span></div>`:''}
      <div class="question"><h2>${asked?'必须签字了。你的决定是？':'船长在等你的指令。'}</h2>${btn('hint',hint?'收起分析':'✧ 看最优策略','quiet')}</div>
      ${hint?panel(row):''}
      <div class="orders">${Object.keys(row.scores).map((a,i)=>btn(a,`${glyph(a)}<div><b>${label[a]}</b><small>${desc[a]}</small></div><i>↗</i>`,a)).join('')}</div>
      <div class="details"><span>判断正确 +10 分　·　签发后不可撤回</span>${btn('rules','计分规则','quiet')}</div>
    </section>`
  }
  function result(c,r,n){
    const last=n===fees.length-1
    const truth=signal[c.truth]
    const best=r.asked?r.check:r.first
    const gain=r.first.scores.query-Math.max(r.first.scores.release,r.first.scores.cancel)
    const reasoning=gain>=0
      ?'先等一份回信，扣掉等待成本后，平均还能比直接签字多拿 '+Number(gain.toFixed(2))+' 分。'
      :'复测要付 '+fees[n]+' 分。这次，消息带来的好处平均抵不过等待成本，直接签字的期望高出 '+Number((-gain).toFixed(2))+' 分。'
    const reason=(!r.correct?(c.truth?'雾里放行了。':'一班本可以开的船，留在了港里。'):
      (c.truth?'你把船留在了雾外。':'船驶出了港口。'))
    const choice=(a,q)=>q?'复测 → '+label[a]:label[a]
    const gap=best.scores[best.best]-best.scores[r.act]+(r.asked?r.first.scores[r.first.best]-r.first.scores.query:0)
    const alternative=r.act==='release'?'cancel':'release'
    const analysis=`<details><summary>最优策略怎么选？　${gap<1e-8?'你选中了期望最优路线':'期望差 '+Number(gap.toFixed(2))+' 分'}</summary>
       <p>${reasoning}</p>
       ${panel(r.first,r.asked?'query':r.act)}${r.asked?panel(r.check,r.act):''}
       <p>期望差按经过的决策点逐次累计。同一份信号下，期望分最高的方案也可能在这一局失手。</p></details>`
    const badge=`<div class="versus"><div>你的决定 · ${choice(r.act,r.asked)}<b>${signed(r.points)}</b></div>
       <div>策略对手 · ${choice(r.rival,r.rivalCheck)}<b>${signed(r.reference)}</b></div></div>`
    return `<section class="decision outcome">
       <div class="question"><h2>${reason}</h2><b class="${r.correct?'win':'loss'}">${signed(r.points)} 分</b></div>
       <div class="trace">实况 <b>${truth}</b> → 灯塔电报 <b>${signal[c.first]}</b>${r.asked?' → 复测 <b>'+signal[c.reply]+'</b>':''}</div>
       ${badge}
       <div class="post">${last?btn('again','再挑战三班 ↻','advance'):btn('next','下一班　→','advance')}${invite()}${btn('poster','保存战绩图','save')}</div>
       ${last?`<p>累计得分　你 ${sum(results,'points')} 分 / 策略对手 ${sum(results,'reference')} 分　·　判断正确 ${results.filter(x=>x.correct).length} / 3</p>`:''}
       ${analysis}
       <div class="details"><span>同一班若改为${label[alternative]}，可得 ${signed(pay[alternative][c.truth]-(r.asked?fees[n]:0))} 分</span>
       ${btn('replay','看信号网络，改写这一班 →','quiet')}</div>
    </section>`
  }

  const scoreline=()=>`我在「雾港夜航」判断对了 ${results.filter(r=>r.correct).length}/${results.length} 班，拿到 ${sum(results,'points')} 分${results.some(r=>r.helped)?'（看过提示）':''}。`
  function share(){
    const intro=(results.length?scoreline():'灯塔会传错消息，签错一次就可能输掉整晚。')+'同样三班船，换你来签？'
    modal('把这三班船交给朋友',`<p>${intro}</p>
      <button id="copyNight" class="solid wide">复制挑战文案和链接</button>
      ${navigator.share?'<button id="nativeNight" class="wide">分享到其他应用</button>':''}
      <input readonly id="link" value="${link()}" aria-label="同题挑战链接">
      <p>朋友拿到相同的三道题。链接不含你的决定或答案。</p>
      ${results.length?'<button id="imageNight">下载战绩图 PNG</button>':''}`)
    const by=id=>document.getElementById(id)
    by('copyNight').onclick=async()=>{
      try{await navigator.clipboard.writeText(intro+'\n'+link());by('copyNight').textContent='已复制，可直接发给朋友'}
      catch{by('link').select();by('copyNight').textContent='请复制选中的链接'}
    }
    if(by('nativeNight'))by('nativeNight').onclick=()=>navigator.share({title:'雾港夜航',text:intro,url:link()}).catch(()=>{})
    if(by('imageNight'))by('imageNight').onclick=poster
  }
  async function poster(){
    const cv=document.createElement('canvas')
    cv.width=1200;cv.height=890
    const ctx=cv.getContext('2d'),img=new Image()
    ctx.fillStyle='#0e2036';ctx.fillRect(0,0,1200,890)
    img.src='./harbor.svg'
    try{await img.decode();ctx.drawImage(img,0,0)}catch{/* solid background */}
    ctx.fillStyle='#08182db3';ctx.fillRect(0,0,580,480)
    function text(s,x,y,size,ink='#fff4db'){
      ctx.font='bold '+size+'px system-ui';ctx.fillStyle=ink;ctx.fillText(s,x,y,1080)
    }
    text('MEGUMI   /   LAB',58,82,28,'#82d6cc')
    text('雾港夜航',52,230,84);text('三班船，你敢放行吗？',58,322,36)
    text(scoreline(),58,550,34)
    results.forEach((r,i)=>text('第 '+(i+1)+' 班　　 我和策略对手　　 '+signed(r.points)+'   /   '+signed(r.reference)+' 分',60,614+i*54,28,'#9be1d6'))
    text(typeof window.qrcode==='function'?'扫码挑战相同的三班船':'挑战相同的三班船',58,783,29)
    text(link(),58,836,23)
    if(typeof window.qrcode==='function'){
      const qr=window.qrcode(0,'M')
      qr.addData(link());qr.make()
      const n=qr.getModuleCount(),u=Math.floor(234/(n+8))
      ctx.fillStyle='white';ctx.fillRect(923,594,u*(n+8),u*(n+8))
      ctx.fillStyle='#0a182b'
      for(let i=0;i<n;i++)for(let j=0;j<n;j++)
        if(qr.isDark(i,j))ctx.fillRect(923+(j+4)*u,594+(i+4)*u,u,u)
    }
    cv.toBlob(b=>download('fog-harbor.png',b))
  }
  function render(){
    const n=index(),c=cases[ids[n]],r=results[n],last=settled&&results.length===fees.length
    const lead=sum(results,'points')-sum(results,'reference')
    root.innerHTML=`<div class="shift">
      <div class="scene">
        <div class="eyebrow"><span></span> 雾港夜航　/　调度席</div>
        <h1>${last?(lead>0?'你赢了策略对手。':lead===0?'你和策略对手打平了。':'策略对手赢了这一夜。'):'这班船，你敢放行吗？'}</h1>
        <p>三班船，你来签字。<br>同一封电报，你能赢过算法吗？</p>
        <div class="rounds">${fees.map((fee,i)=>`<span class="${i===n?'now':''}">${['19:40','21:15','23:50'][i]}　${results[i]?signed(results[i].points)+' 分':i===n?'第 '+(n+1)+' 班':'待命'}</span>`).join('')}</div>
      </div>
      ${settled?result(c,r,n):question(c.first,asked?c.reply:null,fees[n])}
      <div class="under"><span>你　<b>${sum(results,'points')}</b>　 /　 策略对手　<b>${sum(results,'reference')}</b></span>
      ${btn('rules','怎么玩？','quiet')}${btn('seat','选席自由玩 ↗','quiet')}</div>
    </div>`
  }
  root.addEventListener('click',e=>{
    const k=e.target.closest('[data-night]')?.dataset.night
    if(!k)return
    if(k==='share')return share()
    if(k==='poster')return poster()
    if(k==='rules')return rules()
    if(k==='seat')return pickSeat()
    if(k==='again')return start('')
    if(settled){
      if(k==='replay')return replay(cases[ids[index()]],results[index()])
      if(k!=='next')return
      settled=asked=hint=helped=false
    }else if(k==='hint'){hint=!hint;helped=true}
    else if(k==='query'){asked=true;hint=false}
    else if(orders.includes(k))return finish(k)
    render()
  })
  return {start,share,render}
}
