extern "C" __global__ void run(const float* x,float* y,int n,int m){
 int r=blockIdx.x;
 if(r>=n)return;
 const float* xr=x+(long long)r*m;
 float* yr=y+(long long)r*m;
 __shared__ float sm[32];
 int t=threadIdx.x;
 float mx=-1e30f;
 for(int j=t;j<m;j+=32) mx=fmaxf(mx,xr[j]);
 sm[t]=mx;
 __syncthreads();
 for(int s=16;s>0;s>>=1){ if(t<s) sm[t]=fmaxf(sm[t],sm[t+s]); __syncthreads(); }
 mx=sm[0];
 float sum=0.f;
 for(int j=t;j<m;j+=32) sum+=expf(xr[j]-mx);
 sm[t]=sum;
 __syncthreads();
 for(int s=16;s>0;s>>=1){ if(t<s) sm[t]+=sm[t+s]; __syncthreads(); }
 float inv=1.f/sm[0];
 for(int j=t;j<m;j+=32) yr[j]=expf(xr[j]-mx)*inv;
}
