// Only data enters Python. The worker owns no persistent sessions.
importScripts('./py/pyodide.js')
const ready = (async()=>{
  const py = await loadPyodide({indexURL:new URL('./py/',self.location).href})
  await py.loadPackage(['numpy','pydantic','pyyaml'])
  const zip = await fetch('./runtime.zip')
  if(!zip.ok) throw Error('找不到运行时')
  py.unpackArchive(await zip.arrayBuffer(),'zip')
  py.runPython("import os, json; os.environ['MEGUMI_SANDBOX_MODE']='1'; from experiment import run")
  return py
})()
ready.then(()=>postMessage({ready:true})).catch(e=>postMessage({error:String(e)}))
onmessage=async({data})=>{
  try{
    const py=await ready
    py.globals.set('request_json',JSON.stringify(data))
    const result=await py.runPythonAsync('json.dumps(await run(**json.loads(request_json)),ensure_ascii=False,allow_nan=False)')
    postMessage({result:JSON.parse(result)})
  }catch(e){postMessage({error:String(e)})}
}
