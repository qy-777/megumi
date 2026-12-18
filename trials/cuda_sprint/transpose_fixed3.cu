extern "C" __global__ void run(const float* x,float* y,int n,int m){
  __shared__ float tile[32][33];
  int bx=blockIdx.x, by=blockIdx.y;
  int tx=threadIdx.x, ty=threadIdx.y;
  int col=bx*32+tx;
  int row=by*32+ty;
  if(col<n && row<m) tile[ty][tx]=x[row*n+col];
  __syncthreads();
  int outRow=bx*32+ty;
  int outCol=by*32+tx;
  if(outRow<m && outCol<n) y[outRow*m+outCol]=tile[tx][ty];
}
