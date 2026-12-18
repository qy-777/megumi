extern "C" __global__ void run(const float* x,float* y,int n,int m){
 int r=blockIdx.x;
 if(r>=n)return;
 const float* xr=x+(long long)r*m;
 float* yr=y+(long long)r*m;
 int t=threadIdx.x;
 float4 v[8];
 float mx=-1e30f;
 #pragma unroll
 for(int k=0;k<8;k++){
  int j=(k*32+t)*4;
  v[k]=*reinterpret_cast<const float4*>(xr+j);
  mx=fmaxf(mx,fmaxf(fmaxf(v[k].x,v[k].y),fmaxf(v[k].z,v[k].w)));
 }
 for(int s=16;s>0;s>>=1) mx=fmaxf(mx,__shfl_xor_sync(0xffffffffu,mx,s));
 float sum=0.f;
 #pragma unroll
 for(int k=0;k<8;k++){
  sum+=expf(v[k].x-mx)+expf(v[k].y-mx)+expf(v[k].z-mx)+expf(v[k].w-mx);
 }
 for(int s=16;s>0;s>>=1) sum+=__shfl_xor_sync(0xffffffffu,sum,s);
 float inv=1.f/sum;
 #pragma unroll
 for(int k=0;k<8;k++){
  int j=(k*32+t)*4;
  float4 o;
  o.x=expf(v[k].x-mx)*inv;
  o.y=expf(v[k].y-mx)*inv;
  o.z=expf(v[k].z-mx)*inv;
  o.w=expf(v[k].w-mx)*inv;
  *reinterpret_cast<float4*>(yr+j)=o;
 }
}
