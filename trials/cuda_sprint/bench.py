import os,sys,json,subprocess,threading,re,statistics,time
from pathlib import Path
import numpy as np
import cupy as cp
from concurrent.futures import ThreadPoolExecutor
D=Path(__file__).resolve().parent
os.chdir(D)
sys.path.insert(0,str(D.parents[1]))
shapes={'transpose':(4096,4096),'softmax':(8192,1024)}
gpu=threading.Lock()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2),encoding='utf8')
def read(p):return json.loads(Path(p).read_bytes())
def measure(src,grid,block,op,seed=24):
 n,m=shapes[op]
 inp=np.random.default_rng(seed).normal(0,4,(n,m)).astype('f')
 expected=inp.T
 if op=='softmax':
  z=np.exp(inp-inp.max(1,keepdims=True));expected=z/z.sum(1,keepdims=True)
 a=cp.asarray(inp);b=cp.asarray(np.full_like(inp,np.nan))
 fn=cp.RawModule(path=str(src)).get_function('run')
 def go():fn(tuple(grid),tuple(block),(a,b,np.int32(n),np.int32(m)))
 go()
 out=b.get().reshape(expected.shape)
 err=float(np.max(abs(out-expected)))
 ok=np.array_equal(out,expected) if op=='transpose' else np.allclose(out,expected,rtol=1e-4,atol=1e-6)
 if not ok:return {'failed':'incorrect','err':str(err)}
 for _ in range(10):go()
 s,t=cp.cuda.Event(),cp.cuda.Event()
 samples=[]
 for _ in range(11):
  s.record()
  for _ in range(10):go()
  t.record();t.synchronize()
  samples.append(cp.cuda.get_elapsed_time(s,t)/10)
 return dict(ms=statistics.median(samples),samples=samples,error=err)
def bench(name,op,obj):
 code=obj['code'];Path(name+'.cu').write_text(code,encoding='utf8')
 if re.search(r'#\s*(include|line)|\basm\b|__host__',code):return {'failed':'only device code, no includes or asm'}
 p=subprocess.run(['wsl.exe','-e','/usr/local/cuda/bin/nvcc','-arch=sm_89','--ptxas-options=-v','-cubin',name+'.cu','-o',name+'.bin'],capture_output=True,timeout=60)
 log=p.stderr.split(b'\n\0')[-1].decode(errors='replace')
 Path(name+'.log').write_text(log,encoding='utf8')
 if p.returncode:return dict(failed='compile',detail=log[:1300])
 def stat(pat):
  x=re.search(pat,log);return int(x[1]) if x else 0
 r=dict(reg=stat(r'Used (\d+) registers'),smem=stat(r'(\d+) bytes smem'),spill=stat(r'(\d+) bytes spill stores')+stat(r'(\d+) bytes spill loads'))
 with gpu:
  try:r.update(measure(name+'.bin',obj['grid'],obj['block'],op))
  except Exception as ex:r.update(failed=str(ex)[:200])
 return r
def initial(op):
 n,m=shapes[op]
 return dict(code=Path(op+'.cu').read_text(),grid=[(n*m if op=='transpose' else n)//256],block=[256])
if __name__=='__main__':
 for op in shapes:
  r=bench(op+'0',op,initial(op));print(op,r);save(op+'0.json',r)
