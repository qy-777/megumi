extern "C" __global__ void run(const float* x,float* y,int n,int m){
  __shared__ float tile[64][65];
  int bx=blockIdx.x, by=blockIdx.y;
  int tx=threadIdx.x, ty=threadIdx.y;
  int col=bx*64+tx;
  int row=by*64+ty;
  if(col<n && row<m) tile[ty][tx]=x[row*n+col];
  __syncthreads();
  int outRow=bx*64+ty;
  int outCol=by*64+tx;
  if(outRow<m && outCol<n) y[outRow*m+outCol]=tile[tx][ty];
}
