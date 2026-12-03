import ast, json, math
import numpy as np
from numba import cuda, float32
from pathlib import Path
p=str(Path(__file__).with_name('230103342_CUDA_Exam.ipynb'))
n=json.load(open(p)); env=dict(cuda=cuda,float32=float32,math=math,TILE_SIZE=256,HALO=2)
for c in n['cells']:
 if c['cell_type']=='code':
  tree=ast.parse(''.join(c['source']))
  defs=[x for x in tree.body if isinstance(x,ast.FunctionDef) and x.decorator_list]
  exec(compile(ast.Module(body=defs,type_ignores=[]),p,'exec'),env)
rng=np.random.default_rng(230103342)
for size in [1,2,255,257,513]:
 x=rng.normal(size=size).astype('f'); dx=cuda.to_device(x); out=cuda.device_array_like(dx)
 env['q1_stride_kernel'][1,64](dx,out,np.float32(1.4),5,size)
 grad=np.float32(.5)*(np.r_[x[1:],x[-1]]-np.r_[x[0],x[:-1]])
 ref=np.where(np.arange(size)%5==0,np.float32(1.4)*x+grad,x-np.float32(1.4)*grad)
 assert np.max(np.abs(out.copy_to_host()-ref))<1e-5
 w=np.array([.1,.25,.3,.25,.1],dtype='f')
 env['q2_tiled_stencil'][(size+255)//256,256](dx,cuda.to_device(w),out,size)
 pad=np.pad(x,(2,2),mode='edge'); ref=np.zeros_like(x)
 for k in range(5): ref+=w[k]*pad[k:k+size]
 assert np.max(np.abs(out.copy_to_host()-ref))<1e-5
 print('Q1/Q2 simulator passed:',size,flush=True)
for rows,cols in [(1,1),(9,33),(129,35)]:
 m=rng.normal(size=(rows,cols)).astype('f'); sq=cuda.to_device(np.full(cols,np.nan,dtype='f')); out=cuda.device_array_like(sq)
 env['reset_sq'][(cols+255)//256,256](sq)
 env['q3_partial_sq_kernel'][((cols+31)//32,(rows+127)//128),(32,8)](cuda.to_device(m),sq,rows,cols)
 env['finish_norm'][(cols+255)//256,256](sq,out)
 np.testing.assert_allclose(out.copy_to_host(),np.linalg.norm(m,axis=0),rtol=1e-4)
 print('Q3 simulator passed:',rows,cols,flush=True)
print('Simulator checks only; no GPU or timing validation.')
