extern "C" __global__ void run(const float* x,float* y,int n,int m){
 int r=blockIdx.x;
 if(r>=n)return;
 const float* xr=x+(long long)r*m;
 float* yr=y+(long long)r*m;
 int t=threadIdx.x;
 float mx=-1e30f;
 for(int j=t;j<m;j+=32){
  mx=fmaxf(mx,xr[j]);
 }
 for(int s=16;s>0;s>>=1) mx=fmaxf(mx,__shfl_xor_sync(0xffffffffu,mx,s));
 float sum=0.f;
 for(int j=t;j<m;j+=32){
  sum+=expf(xr[j]-mx);
 }
 for(int s=16;s>0;s>>=1) sum+=__shfl_xor_sync(0xffffffffu,sum,s);
 float inv=1.f/sum;
 for(int j=t;j<m;j+=32){
  yr[j]=expf(xr[j]-mx)*inv;
 }
}
