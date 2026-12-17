import {checkout} from './checkout.js'

// The live view uses only the player's prefix. The terminal record unlocks the debrief.
export function theater({root,stories,catalog,modal,esc,download,notify,showLife,watch,inspect,playback}){
  const {items,choices,times,modes}=stories
  const $=q=>document.querySelector(q)
  const modesText={normal:'照常传话',clear:'尽量说清楚',haze:'话传着传着就变了味'}
  const byId=id=>items.find(s=>s.id===id)
  const endings=e=>(e.offer===1?0:2)+(e.reply===1?0:1)
  const cache=new Map()
  let room
  let s,table,seed,path=[],mode='normal',patch,previous,order=0
  const fill=t=>esc(t.replace(/\{([0-3])\}/g,(_,i)=>s.names[i]))
  const route=(a,i)=>fill(s.routes[3*i+choices[i].indexOf(a)])
  const line=a=>fill(s.lines[a])
  const node=p=>table[p.join('/')]
  const seeds=(story,m)=>m==='normal'?story.seeds:story.seeds.slice(0,2)
  const url=()=>location.origin+location.pathname
  function home(){
    room?.dispose();room=null
    order++
    s=null;patch=null;previous=null;path=[]
    history.replaceState(null,'',url())
    window.scrollTo(0,0)
  }
  function sanitize(data){
    if(!data)return null
    const fields=[data.title,...data.names,data.intro,...data.first]
    if(!Array.isArray(data.names)||!Array.isArray(data.first)||data.names.length!==4||data.first.length!==3||
      fields.some((v,i)=>typeof v!=='string'||!v.trim()||v.length>[28,10,10,10,10,160,80,80,80][i]))
      throw Error('检查标题、四个人名、开场和三句开场白，每一项都要填。')
    return {title:data.title,names:data.names,intro:data.intro,first:data.first}
  }
  async function start(id,m='normal',n,custom){
    const story=byId(id)
    if(!story||!Object.hasOwn(modes,m)||(n!=null&&!(story.reservation?Number.isInteger(n)&&n>=0&&n<=4294967295:seeds(story,m).includes(n))))throw Error('这张邀请已失效，换一局试试。')
    const changes=sanitize(custom),ticket=++order
    if(!cache.has(id)){
      const response=await fetch('./'+id+'.json')
      if(!response.ok)throw Error('这局还没载入，请刷新。')
      cache.set(id,await response.json())
    }
    if(ticket!==order)return
    cursor=items.indexOf(story)
    const pool=seeds(story,m)
    mode=m;seed=n??(story.reservation&&!custom?pool[Math.floor(Math.random()*pool.length)]:pool[0]);patch=changes
    table=cache.get(id)[m+'-'+seed]
    s={...story,...patch,lines:{...story.lines}}
    if(patch)choices[0].forEach((k,i)=>s.lines[k]=patch.first[i])
    path=[];previous=null
    room?.dispose()
    room=s.reservation?checkout({s,table,patch,fill,esc,modal,notify,playback,inspect,autopsy,
      world:catalog.find(w=>w.id===s.id),config:{seed,controls:s.settings[m],random_roles:[]}}):null
    showLife()
    window.scrollTo(0,0)
  }
  async function restore(hash){
    try{
      const [,id,m,n,data]=hash.split('/')
      await start(id,m,Number(n),data?JSON.parse(decodeURIComponent(data)):null)
    }catch(e){notify('邀请链接无效。可以从下方另开一局。')}
  }
  // One shelf regardless of how many stories are installed.
  const shelf=[...items,{id:'watch',title:'雾港夜航',tag:'救援',hook:'最后一班船要走了。你收到的雾情，和码头听到的一样吗？'}]
  let cursor=0
  function gallery(){
    const story=shelf[cursor]
    const night=story.id==='watch'
    return `<section class="life-index">
      <div class="shelf"><label>换个故事<select id="stories" aria-label="选择故事">
        ${shelf.map((x,j)=>`<option value="${x.id}" ${cursor===j?'selected':''}>${esc(x.title)} · ${x.tag}</option>`).join('')}
      </select></label><div><button data-slide="-1" aria-label="上一个故事">←</button>
      <button data-slide="1" aria-label="下一个故事">→</button></div></div>
      <div class="feature" style="--art:url(./${night?'../harbor':story.id}.svg)">
        <span class="chapter">${story.tag}　/　${night?'你值守灯塔':'你是'+esc(story.names[0])}</span>
        <h1>${esc(story.title)}</h1>
        <p>${esc(story.hook)}</p>
        <button ${night?'data-life="watch"':'data-story="'+story.id+'"'}>进入故事　→</button>
        <small>${story.reservation?'三位室友各有主意，可选 AI 参演':night?'听无线电，决定要不要放行':'换一句话，再看另一种结局'}</small>
      </div></section>`
  }
  root.addEventListener('change',e=>{
    if(e.target.id==='stories'){
      cursor=e.target.selectedIndex
      render()
    }
  })
  function banner(title,body,tag){
    return `<section class="life-head" style="--art:url(./${s.id}.svg)">
      <div class="chapter">${s.tag}　/　${tag}　·　${modesText[mode]}</div><h1>${title}</h1><p>${body}</p></section>`
  }
  function choicePage(){
    const i=path.length,current=node(path)
    const conversation=current.events.filter(([t])=>t>=times[i-1])
    return banner(esc(s.title),fill(s.intro),`第 ${i+1} / 3 次选择`)+`
      <div class="life-grid"><section class="life-box scene-chat">
        <div class="chapter">${s.times[i]}　·　你是${esc(s.names[0])}</div>
        <p class="beat">${fill(s.beats[i])}</p>
        ${i===0?`<div class="cast-list">${s.names.slice(1).map((name,k)=>`<div><b>${esc(name)}</b>${s.cast[k+1]}</div>`).join('')}</div>`:
        `<div class="speech mine"><small>刚才你选了 · ${route(path[i-1],i-1)}</small>${line(path[i-1])}</div>
        ${conversation.map(([t,j,value])=>`<div class="speech"><small>${esc(s.names[j])} · ${s.cast[j]}</small>${value==='⊥'?'只注意到对方跟人有往来，没听见谈话。':fill(s.voices[j===1?'p'+t:j===2?'f':'o'][value])}</div>`).join('')||'<p>暂时没收到回音。</p>'}`}
      </section><section class="life-box respond"><div class="power">心力 <span>${'●'.repeat(current.energy)}${'○'.repeat(4-current.energy)}</span>　${current.energy} / 4</div>
      <h2>${fill(s.questions[i])}</h2>
      ${current.legal.map(a=>{
        const cost=i===2?Number(a==='yes'):current.energy-node([...path,a]).energy
        return `<button class="reply" data-say="${a}"><small>${route(a,i)} · ${cost?'心力 −'+cost:'不耗心力'}</small>${line(a)}
        ${i===1&&cost===current.energy?'<small class="caution">用完心力，最后只能婉拒或沉默。</small>':''}</button>`
      }).join('')}
      ${i===0?'<p>心力要留着用。其他三个人各自回应，只知道自己听见的那部分。</p>':''}
      ${i===1&&s.deadline&&!current.legal.includes('frank')?'<p>上一句没听出挽留的意思，你没能把心里话说出口。</p>':''}
      ${i===2&&!current.energy?'<p>心力耗尽，已经没劲再主动争取了。</p>':''}
      </section></div>`
  }
  function autopsy(row,spoken){
    const [,a,b,key,input,out,base,received]=row
    const symbols=[input,out,base,received]
    const change=i=>i>0&&symbols[i]!==symbols[i-1]
    const voice=s.lines[key]??s.voices[a===1?key.split('_')[0]:a===2?'f':'o'][input]
    const lost=received==='∅'||received==='⊥'
    const stages=['心里的意思','说出口','传到对面','对方听成']
    const edits=['','表达','传播','理解'].filter((_,i)=>change(i))
    const tag=received==='∅'?'毫无察觉':received==='⊥'?'只见联络':!edits.length?'原意送达':
        edits.join('、')+(received===input?'有变化，最后抵消了':'变了')
    return `<details class="trail"><summary><span>${esc(s.names[a])} → ${esc(s.names[b])}</span>
      <b class="${lost?'lost':edits.length?'flip':''}">${tag}</b></summary>
      <p>原话　${typeof spoken==="string"?esc(spoken):fill(voice)}</p>${lost?`<p>${received==='∅'?'对方没有察觉这次联络。':'对方只知道有联络，没有拿到这句话。'}</p>`:
      `<div class="stages">${symbols.map((v,i)=>`<div class="${change(i)?'flip':''}"><small>${stages[i]}</small>${s.values[v]}</div>`).join('')}</div>`}</details>`
  }
  function endPage(){
    const end=node(path),result=endings(end)
    const alternatives=path.flatMap((k,i)=>node(path.slice(0,i)).legal.filter(a=>a!==k).map(a=>{
      const changed=path.slice();changed[i]=a
      const record=node(changed)
      return record&&{changed,i,a,result:endings(record)}
    })).filter(Boolean).sort((a,b)=>Number(a.result===result)-Number(b.result===result))
    const role=esc(s.names[1])
    return banner(s.endings[result],fill(s.epilogues[result]),esc(s.title))+`<section class="outcome">
      <div>你　<b>${line(path[2])}</b></div><div>${role}　<b>${line(end.reply?'in':'out')}</b></div>
      ${end.proof?'<div>你发到群里的原件在发言前完成了归档。</div>':''}
      </section><div class="life-buttons"><button class="gold" data-life="share">换你怎么回？发给朋友 ↗</button>
      <button data-life="another">换一局运气</button><button data-life="edit">改成我的故事</button>
      <button data-life="home">换个故事</button></div>
      <div class="life-grid"><section class="life-box"><h2>那句话，最后听成了什么？</h2>
        <p>点一条消息，看它在哪一步变了味。朋友的转述是他们自己的选择。</p>
        ${end.messages.map(autopsy).join('')}
        <button class="replay-life" data-life="inspect">去沙盒看完整关系网${patch?'（原版称呼）':''} →</button>
      </section><section class="life-box"><h2>如果只改一句呢？</h2>
        <p>保留同一组随机条件和你的其他选择，其他人会重新回应。</p>
        ${previous?`<p class="life-versus">刚才　${s.endings[previous.result]}<br>现在　${s.endings[result]} <button data-life="undo">换回来</button></p>`:''}
        ${alternatives.map(({changed,i,a,result:r})=>`<button class="reply" data-alt="${changed.join('/')}"><small>第 ${i+1} 句改成 · ${route(a,i)}</small>${line(a)}<small class="${r===result?'':'different'}">→ ${r===result?'结局不变，看看过程':s.endings[r]}</small></button>`).join('')}
        <button data-life="again">从头再选一次</button>
      </section></div>`
  }
  function render(){
    $('#share').textContent=s?'分享同题 ↗':'分享故事 ↗'
    document.body.classList.toggle('reading',Boolean(room))
    if(room)return room.mount(root)
    root.innerHTML=!s?gallery():`<article class="episode">${path.length===3?endPage():choicePage()}</article>`
    if(s&&path.length===3){
      const first=root.querySelector('summary .flip')||root.querySelector('summary .lost')||root.querySelector('summary b')
      if(first)first.closest('details').open=true
    }
  }
  function share(){
    const card=s??shelf[cursor]
    const base=url()+(s?`#life/${s.id}/${mode}/${seed}`:card.id==='watch'?'#night/':'#life/'+card.id+'/normal/'+card.seeds[0])
    modal(s?'同一句话，朋友会怎么回？':'把剧场发给朋友',`<p>${s?'朋友从开场开始，本地随机条件相同。不会带上选择、结局、AI 设置或 Key。':'把当前选中的故事发给朋友。'}</p>
      ${patch?'<label><input type="checkbox" id="words"> 包含我改的名字和台词（拿到链接的人都能读到）</label>':''}
      <input readonly id="life-url" aria-label="分享链接"><button class="solid" id="copy-life">复制链接</button>
      ${navigator.share?'<button id="send-life" class="wide">分享到其他应用</button>':''}
      ${s&&typeof window.qrcode==='function'?'<button id="invite-life" class="wide">下载原版同题邀请图 · PNG（不含改写）</button>':''}`)
    const field=$('#life-url')
    const update=()=>field.value=base+($('#words')?.checked?'/'+encodeURIComponent(JSON.stringify(patch)):'')
    update()
    if(patch)$('#words').onchange=update
    if($('#invite-life'))$('#invite-life').onclick=()=>invitation(byId(s.id),base,download).catch(()=>notify('生成邀请图失败，请复制链接。'))
    if($('#send-life'))$('#send-life').onclick=()=>navigator.share({title:'这句怎么回？',url:field.value}).catch(()=>{})
    $('#copy-life').onclick=async()=>{
      try{await navigator.clipboard.writeText(field.value);$('#copy-life').textContent='已复制 ✓'}
      catch{field.select();notify('已选中链接，请手动复制。')}
    }
  }
  function edit(current=s??items[cursor]??items[0],m=mode){
    modal('给朋友出一题',`<form id="remix">
      <p>第一次试？选室友局，把阿禾换成朋友的昵称，选「尽量说清楚」，再点试玩。其他内容可以不动。</p>
      <label>① 选一个故事<select id="base-story">${items.map(item=>`<option value="${item.id}" ${item.id===current.id?'selected':''}>${item.title}</option>`).join('')}</select></label>
      <div>② 换成你们的称呼和开场</div>
      <div class="names">${current.names.map((name,i)=>`<label>${i===0?'你':current.cast[i]}<input required maxlength="10" value="${esc(name)}" name="name"></label>`).join('')}</div>
      <label>标题<input required name="title" maxlength="28" value="${esc(current.title)}"></label>
      <label>开场<textarea required maxlength="160" name="intro">${esc(current.intro)}</textarea></label>
      <small>{0} 是你，{1}、{2}、{3} 按上面顺序自动换名字。</small>
      <details><summary>我还想改第一句的三个选项</summary>
        <p>改措辞时请保留旁边的意思。系统按选项的意思推演，不会自动读懂新台词。</p>
        ${choices[0].map((a,i)=>`<label>${current.values[[1,2,0][i]]}<input required maxlength="80" name="first" value="${esc(current.lines[a])}"></label>`).join('')}
      </details>
      <label>③ 选传话方式<select name="mode">${Object.entries(modesText).map(([k,v])=>`<option value="${k}" ${m===k?'selected':''}>${v}</option>`).join('')}</select></label>
      <p>设定传话时有多容易听岔。室友局只改变口头转述，微信原文不会变。</p>
      <button class="solid">试玩我的版本 →</button>
      <small>试玩后点「分享同题」，勾选包含改写文字。请用昵称，不要填写隐私。</small>
    </form>`)
    $('#base-story').onchange=e=>edit(byId(e.target.value),'normal')
    $('#remix').onsubmit=async e=>{
      e.preventDefault()
      const f=new FormData(e.target),style=f.get('mode')
      try{
        await start(current.id,style,current.id===s?.id&&seeds(current,style).includes(seed)?seed:undefined,
          {title:f.get('title'),intro:f.get('intro'),names:f.getAll('name'),first:f.getAll('first')})
        $('#sheet').close()
      }catch(err){notify(err.message)}
    }
  }
  root.addEventListener('click',async event=>{
    const btn=event.target.closest('button')
    if(!btn||!document.body.classList.contains('living'))return
    const {story,say,alt,life}=btn.dataset
    try{
      if(btn.dataset.slide){
        cursor=(cursor+shelf.length+Number(btn.dataset.slide))%shelf.length
        return render()
      }
      if(story)return await start(story)
      if(say)path.push(say)
      else if(alt){previous={path,result:endings(node(path))};path=alt.split('/')}
      else if(life==='undo'){path=previous.path;previous=null}
      else if(life==='again'){path=[];previous=null}
      else if(life==='another'){
        if(s.reservation)return await start(s.id,mode,crypto.getRandomValues(new Uint32Array(1))[0],patch)
        const list=seeds(s,mode)
        return await start(s.id,mode,list[(list.indexOf(seed)+1)%list.length],patch)
      }else if(life==='inspect'){
        notify('正在本机重放这一局，首次加载需要一点时间。')
        return inspect(catalog.find(w=>w.id===s.id),{seed,controls:modes[mode],random_roles:[],
          changes:path.map((a,i)=>[times[i],0,[a]])},node(path).hash)
      }else if(life==='share')return share()
      else if(life==='edit')return edit()
      else if(life==='watch')return watch()
      else if(life==='home')home()
      else return
      render()
      window.scrollTo(0,0)
    }catch(e){notify(e.message)}
  })
  return {home,render,edit,restore,share,cancel:()=>{order++;room?.dispose();room=null;document.body.classList.remove('reading')}}
}

async function invitation(story,link,download){
  const canvas=document.createElement('canvas')
  canvas.width=1000;canvas.height=1000
  const ctx=canvas.getContext('2d'),img=new Image()
  img.src='./life/'+story.id+'.svg'
  await img.decode()
  ctx.fillStyle='#131c2f';ctx.fillRect(0,0,1000,1000)
  ctx.drawImage(img,0,0,1000,500)
  const wash=ctx.createLinearGradient(0,0,0,500)
  wash.addColorStop(0,'#10172911');wash.addColorStop(.65,'#10172922');wash.addColorStop(1,'#131c2f')
  ctx.fillStyle=wash;ctx.fillRect(0,0,1000,500)
  function print(text,y,size,color='#fff7e7',width=885){
    ctx.font='bold '+size+'px system-ui'
    ctx.fillStyle=color;ctx.fillText(text,54,y,width)
  }
  print('MEGUMI Lab    /    生活剧场   ·   '+story.tag,504,29,'#87dfcc')
  print(story.title,600,67)
  print(story.hook,680,42)
  print('如果是你，这句怎么回？',814,40,'#ffd194',590)
  print('三次选择。试试我们会不会走到同一个结局。',880,27,'#dbe0ee',580)
  const qr=window.qrcode(0,'M')
  qr.addData(link);qr.make()
  const n=qr.getModuleCount(),u=Math.floor(280/(n+8)),x=950-u*(n+8),y=950-u*(n+8)
  ctx.fillStyle='white';ctx.fillRect(x,y,u*(n+8),u*(n+8))
  ctx.fillStyle='#131c2f'
  for(let i=0;i<n;i++)for(let j=0;j<n;j++)
    if(qr.isDark(i,j))ctx.fillRect(x+(j+4)*u,y+(i+4)*u,u,u)
  canvas.toBlob(blob=>download('megumi-'+story.id+'.png',blob))
}
