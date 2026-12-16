// End-to-end check of the production build against a live local API.
// Verifies Play (reveal / attribution / rewind / equilibrium), Tune and Mods.
import {unzipSync,strFromU8,zipSync,strToU8} from 'fflate'
import {createCanvas,loadImage} from '@napi-rs/canvas'
import {JSDOM} from 'jsdom'
import {parse} from 'yaml'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
import {setTimeout as pause} from 'node:timers/promises'
const base=process.argv[2]||'http://127.0.0.1:8000'
const html=readFileSync('dist/index.html','utf8')
const {window}=new JSDOM(html,{url:base})
for(const k of ['window','document','HTMLElement','SVGElement','Event','MutationObserver','getComputedStyle'])
  globalThis[k]=window[k]
globalThis.ResizeObserver=class {observe(){} unobserve(){} disconnect(){}}
let download
window.HTMLCanvasElement.prototype.getContext=function(){
 this.image=createCanvas(this.width,this.height)
 return this.image.getContext('2d')
}
window.HTMLCanvasElement.prototype.toBlob=function(cb){
 cb(new Blob([this.image.toBuffer('image/png')],{type:'image/png'}))
}
window.HTMLAnchorElement.prototype.click=async function(){
 const res=await request(this.href)
 download=new Uint8Array(await res.arrayBuffer())
}
window.scrollTo=()=>{}
window.alert=()=>{}
window.confirm=()=>true
const request=globalThis.fetch
globalThis.fetch=(path,opt)=>request(new URL(path,base),opt)
const templates=await (await fetch('/api/templates')).json()
const ui=parse(templates[0].ui)
const scenario=parse(templates[0].scenario)
await import('./dist'+document.querySelector('script').getAttribute('src'))
async function until(fn){
 for(let n=0;n<140;n++){if(fn())return;await pause(50)}
 throw Error(document.body.textContent.slice(0,400))
}
const click=text=>{
 const b=Array.from(document.querySelectorAll('button')).find(x=>x.textContent.includes(text))
 assert.ok(b,'button not found: '+text)
 b.click()
}
const $=s=>document.querySelector(s)
const $$=s=>[...document.querySelectorAll(s)]
const edit=(label,v)=>{
 const el=$$('[aria-label]').find(x=>x.getAttribute('aria-label')===label)
 assert.ok(el,'input not found: '+label)
 const proto=Object.getPrototypeOf(el)
 Object.getOwnPropertyDescriptor(proto,'value').set.call(el,String(v))
 el.dispatchEvent(new Event(el.tagName==='SELECT'?'change':'input',{bubbles:true}))
}

await until(()=>$('.lobby'))
assert.equal($$('nav button').length,2)
assert.ok($('nav').textContent.includes('体验'))
assert.ok($('nav').textContent.includes('调参'))
assert.doesNotMatch($('header').textContent,/Pro|硬核|专业模式/);assert.ok($('.modbox button'))
assert.match($('.lobby').textContent,/已解锁结局图鉴/)
const b=await (await fetch('/api/simulate',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({template:templates[0].name,paths:100})})).json()
assert.equal($$('.roster button').length,Object.keys(ui.roles).length)
click('开始这一局')
for(let i=1;i<=b.topology.rounds;i++){
 await until(()=>$('.turn strong')?.textContent.includes('第 '+i+' /')&&$('.moves button:not(:disabled)'))
 assert.equal($('.cards,.analysis,.heat-row,.replay'),null)
 $('.moves button:not(:disabled)').click()
}
await until(()=>$('.report'))
assert.equal($$('.rounds button').length,b.topology.rounds)
assert.equal($$('.cards article').length,Object.keys(ui.roles).length+1)
assert.ok($('.regret')&&$('.theory'))
assert.ok($('.regret').textContent.includes('最后悔的一步'))
assert.ok($('.regret').textContent.includes('翻车元凶归因条'))
click('导出 PNG')
await until(()=>download)
const img=await loadImage(Buffer.from(download))
assert.equal(img.width,1200);assert.equal(img.height,780)
download=null
click('一键对比均衡解')
await until(()=>$$('.theory tbody tr').length>=3)
assert.ok($('.theory').textContent.includes('全局均衡解'))
const rewind=$$('button').find(x=>x.textContent.includes('轮读档改命'))
assert.ok(rewind)
const roundsRewound=Number(rewind.textContent.match(/回到第 (\d+) 轮/)[1])
rewind.click()
await until(()=>$('.match')&&$('.moves button'))
assert.ok($('.turn strong').textContent.includes('第 '+(roundsRewound+1)+' /'))
for(let i=roundsRewound+1;i<=b.topology.rounds;i++){
 await until(()=>$('.turn strong')?.textContent.includes('第 '+i+' /')&&$('.moves button:not(:disabled)'))
 $('.moves button:not(:disabled)').click()
}
await until(()=>$('.report'))
console.log('Play: reveal, attribution, PNG, equilibrium compare and branch rewind PASS')

click('调参')
await until(()=>$('.tune'))
const keys=ui.tune?.sliders?.length?ui.tune.sliders:Object.keys(ui.sliders)
assert.ok(keys.length>=3&&keys.length<=4)
assert.equal($$('.tune input[type=range]').length,keys.length)
await until(()=>$('.comparison'))
assert.equal($('.tune textarea'),null)
click('锁定基线')
await until(()=>$('.base'))
const slider=$('.tune input[type=range]')
const v=Number(slider.value)>.5?.22:.82
edit(ui.sliders[keys[0]],v)
await until(()=>!$('.comparison'))
await until(()=>$('.comparison em')&&$$('.comparison em').some(n=>Number(n.textContent)!==0))
$('.tools summary').click()
click('世界体检')
await until(()=>$('.tools .lint'))
click('算个人最优解')
await until(()=>$('.solution'))
edit('CFR+ 迭代轮数',50)
await pause(60)
click('算全局均衡解')
await until(()=>$('.equilibrium')?.textContent.includes('50 轮'))
click('带着这组参数去体验')
await until(()=>$('.lobby')?.textContent.includes('本局使用调参设置'))
console.log('Tune controls, A/B, lint, best response, equilibrium and Play handoff PASS')
click('Mod 库')
await until(()=>$('.mods code')?.textContent&&!$('.mods select').disabled)
click('导出当前配置为 .megumi')
await until(()=>download)
const archive=unzipSync(download)
assert.deepEqual(Object.keys(archive).sort(),['manifest.json','scenario.yaml','ui.yaml'])
const manifest=JSON.parse(strFromU8(archive['manifest.json']))
assert.equal(manifest.format,'megumi-mod')
assert.equal(parse(strFromU8(archive['scenario.yaml'])).controls[keys[0]],v)
manifest.name='studio_mod'+Date.now()
const pkg=zipSync({'manifest.json':strToU8(JSON.stringify(manifest)),
  'scenario.yaml':archive['scenario.yaml'],'ui.yaml':archive['ui.yaml']})
download=null
const input=$('[aria-label="导入 .megumi"]')
const file=new window.File([pkg],'studio_mod.megumi',{type:'application/octet-stream'})
Object.defineProperty(input,'files',{value:[file],configurable:true})
input.dispatchEvent(new Event('change',{bubbles:true}))
await until(()=>$('.mods select').value===manifest.name)
assert.ok($('.mods').textContent.includes('已热加载'))
console.log('Mods: .megumi export, hot import and manifest validation PASS')
$('.mods summary').click()
const key='copy_'+Date.now()
edit('新 ID',key);edit('新标题','Local draft')
await until(()=>!$$('.mods details button')[0].disabled)
click('确认克隆')
await until(()=>$('.mods select').value===key)
click('热重载 Mod 列表')
await until(()=>$('.mods [role=status]')?.textContent.includes('已刷新'))
assert.equal($('.mods select').value,key)
console.log('Mod clone and reload PASS')
window.close()
