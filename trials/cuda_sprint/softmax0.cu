extern "C" __global__ void run(const float* x,float* y,int n,int m){
 int r=blockIdx.x*blockDim.x+threadIdx.x;
 if(r>=n)return;
 x+=r*m; y+=r*m;
 float mx=-1e30f,s=0;
 for(int j=0;j<m;j++) mx=fmaxf(mx,x[j]);
 for(int j=0;j<m;j++) s+=expf(x[j]-mx);
 for(int j=0;j<m;j++) y[j]=expf(x[j]-mx)/s;
}
