extern "C" __global__ void run(const float* x,float* y,int n,int m){
 int i=blockIdx.x*blockDim.x+threadIdx.x;
 if(i<n*m)y[(i%m)*n+i/m]=x[i];
}
