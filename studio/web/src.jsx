import React,{useState,useEffect,lazy,Suspense} from 'react'
import {createRoot} from 'react-dom/client'
import {Orbit,Gamepad2,SlidersHorizontal} from 'lucide-react'
import Play from './play'
import Mods from './mods'
import {get} from './api'
import {docsOf} from './util'
import './style.css'
const Tune=lazy(()=>import('./tune'))

function App(){
  const [items,list]=useState([]),[docs,setDocs]=useState(null)
  const [mode,setMode]=useState('play'),[values,adjust]=useState({})
  const [active,setActive]=useState(false),[error,warn]=useState('')
  const [version,bump]=useState(0),[baseline,pin]=useState(null)
  useEffect(()=>{
    get('templates').then(data=>{list(data);setDocs(docsOf(data[0]))}).catch(e=>warn(e.message))
  },[])
  useEffect(()=>{
    if(!active)return
    const guard=e=>{e.preventDefault();e.returnValue=''}
    window.addEventListener('beforeunload',guard)
    return ()=>window.removeEventListener('beforeunload',guard)
  },[active])
  function enter(next){
    if(next===mode)return
    if(active&&!window.confirm('离开将结束当前对局。继续吗？'))return
    setActive(false);setMode(next);window.scrollTo({top:0})
  }
  function select(name,data=items){
    const world=data.find(x=>x.name===name)||data[0]
    if(!world)return
    list(data);setDocs(docsOf(world));adjust({});setActive(false);pin(null);bump(x=>x+1)
  }
  if(!docs)return <main>{error||'加载世界…'}</main>
  return <main className={'studio mode-'+mode}>
    <header><strong><Orbit/> MEGUMI Studio</strong>
      <nav>{[['play','体验 (Play)',Gamepad2],['tune','调参 (Tune)',SlidersHorizontal]].map(([id,label,Icon])=>
        <button key={id} className={mode===id?'on':''} onClick={()=>enter(id)}><Icon/>{label}</button>)}</nav>
      <Mods {...{items,docs,values,active}} name={docs.name} onSelect={select}/>
    </header>
    <Suspense fallback="加载中…">
      {mode==='play'?<Play adjust={adjust} key={version} docs={docs} params={{overrides:values}} onTune={()=>enter('tune')} onActive={setActive}/>:
       <Tune key={version} {...{docs,values,adjust,baseline,pin}} onPlay={()=>enter('play')}/>}
    </Suspense>
  </main>
}
createRoot(document.getElementById('root')).render(<App/>)
