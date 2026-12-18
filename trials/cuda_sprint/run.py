from bench import *
import httpx
from lab.local_secret import read_key
key=os.getenv('DEEPSEEK_API_KEY') or read_key()
coder="""Optimize the specified CUDA kernel latency on RTX 4070 Ti SUPER sm89, CUDA 12.8. Keep ABI and numerical correctness for every input of this exact shape. Return JSON {"code":"complete device CUDA C++","grid":[x,y,z],"block":[x,y,z],"idea":"one short phrase"}. Only extern "C" __global__ void run(const float* x,float* y,int n,int m), optional device helpers, no headers, host code, asm or dynamic shared memory. Actual integer launch values. Use the feedback to improve the given version. Avoid repeating failed approaches."""
prof="CUDA profiler. Summarize these measured results in concise English for the next optimizer. Explain likely bottleneck and recommend the next experiment. Preserve key numbers and errors."
mutex=threading.Lock()
def ask(name,prompt,data):
 p=Path(name+'.api.json')
 body=dict(model='deepseek-flash',temperature=0,thinking=dict(type='disabled'),max_tokens=1600 if prompt==coder else 280,messages=[dict(role='system',content=prompt),dict(role='user',content=json.dumps(data))])
 if prompt==coder:body.update(response_format=dict(type='json_object'))
 if p.exists():
  r=read(p); assert body==r['request'];return r['reply']
 with mutex:
  reserve=len(json.dumps(body).encode())+body['max_tokens']+200
  ledger=Path('budget.txt')
  used=sum(map(int,ledger.read_text().split())) if ledger.exists() else 0
  assert used+reserve<=190000
  with ledger.open('a') as f:print(reserve,file=f)
 resp=httpx.post('https://api.deepseek.com/chat/completions',headers={'Authorization':'Bearer '+key},json=body,timeout=100)
 resp.raise_for_status();obj=resp.json()
 answer=obj['choices'][0]['message']['content']
 assert key not in answer
 save(p,dict(request=body,reply=answer,usage=obj['usage'],model=obj['model']))
 return answer
def short(r):return {k:v for k,v in r.items() if k not in ('samples','detail')}
def step(op,arm,i,now,feedback,history):
 name=f'{op}_{arm}{i}'
 text=ask(name,coder,dict(operation='row-major out of place transpose' if op=='transpose' else 'row-wise numerically stable softmax',shape=shapes[op],current=now,feedback=feedback,previous=history,round=i))
 if Path(name+'.json').exists():return read(name+'.json')
 try:
  obj=json.loads(text)
  r=bench(name,op,obj)
 except (KeyError,TypeError,ValueError) as ex:obj={};r=dict(failed=str(ex))
 print(name,short(r),obj.get('idea'),flush=True)
 save(name+'.json',[obj,r]);return obj,r
def play(op,arm,first):
 now=initial(op);best=now;br=last=read(op+'0.json');hist=[];stall=0
 for i in range(1,6):
  obj,r=first if i==1 else step(op,arm,i,now,feedback,hist)
  hist.append([obj.get('idea'),r.get('ms','failed')])
  ms=r.get('ms',1e9)
  stall=0 if ms<.98*br['ms'] else stall+1
  if ms<br['ms']:best,br=obj,r
  now=obj if obj else now
  if i==5:break
  if arm=='fixed':
   feedback=ask(f'{op}_prof{i}',prof,dict(operation=op,prior=short(last),measured=r,idea=obj.get('idea')))
  else:
   feedback=dict(now=short(r),previous=short(last))
   if stall>=2 or r.get('spill') or 'failed' in r:
    now=best;stall=0
    feedback.update(directive='Revert to best and try a different direction',best=short(br))
    log=Path((op+'_shared1' if i==1 else f'{op}_{arm}{i}')+'.log')
    if log.exists():feedback['detail']=log.read_text(encoding='utf8')[:1300]
  last=r
if __name__=='__main__':
 with ThreadPoolExecutor(4) as ex:
  jobs=[]
  for op in shapes:
   jobs.append(ex.submit(step,op,'shared',1,initial(op),short(read(op+'0.json')),[]))
  rest=[ex.submit(play,op,arm,j.result()) for op,j in zip(shapes,jobs) for arm in ['fixed','dynamic']]
  for j in rest:j.result()
