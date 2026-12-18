extern "C" __global__ void run(const float* x,float* y,int n,int m){
 int r=blockIdx.x;
 if(r>=n)return;
 const float* xr=x+(long long)r*m;
 float* yr=y+(long long)r*m;
 int t=threadIdx.x;
 float mx=-1e30f;
 for(int j=t*4;j<m;j+=128){
  float4 v=*reinterpret_cast<const float4*>(xr+j);
  mx=fmaxf(mx,fmaxf(fmaxf(v.x,v.y),fmaxf(v.z,v.w)));
 }
 for(int s=16;s>0;s>>=1) mx=fmaxf(mx,__shfl_xor_sync(0xffffffffu,mx,s));
 float sum=0.f;
 for(int j=t*4;j<m;j+=128){
  float4 v=*reinterpret_cast<const float4*>(xr+j);
  sum+=expf(v.x-mx)+expf(v.y-mx)+expf(v.z-mx)+expf(v.w-mx);
 }
 for(int s=16;s>0;s>>=1) sum+=__shfl_xor_sync(0xffffffffu,sum,s);
 float inv=1.f/sum;
 for(int j=t*4;j<m;j+=128){
  float4 v=*reinterpret_cast<const float4*>(xr+j);
  float4 o;
  o.x=expf(v.x-mx)*inv;
  o.y=expf(v.y-mx)*inv;
  o.z=expf(v.z-mx)*inv;
  o.w=expf(v.w-mx)*inv;
  *reinterpret_cast<float4*>(yr+j)=o;
 }
}
