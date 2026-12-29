"""Small deterministic microkernels. All inputs/accumulators are exactly representable."""
import struct
import numpy as np

def bits(*args):
    return int.from_bytes(struct.pack('<'+('f' if len(args)==1 else 'ee'),*args),'little')

def program(mode,cc,steps,case):
    if cc not in (86,89) or not isinstance(steps,int) or not 1<=steps<=192 or not 0<=case<5:
        raise ValueError("Unsupported kernel parameters")
    # (A,B) vary across trials. Elements are powers of 2 or small dyadic fractions.
    x,y=[(1.,1.),(-.5,1.),(.25,-.5),(.5,.5),(-1.,-.5)][case]
    if mode=='fp16x2':
        av,bv=bits(x,-.5),bits(y,.5)
        typ='f16x2'
        ref=np.array([[i,-i] for i in range(8)],dtype='<f2')
        for _ in range(steps):
            ref+=np.array([x*y,-.25],dtype='<f2')
        ref=ref.view('<u4').ravel()
        init=[bits(i,-i) for i in range(8)]
        ops=32
    else:
        mma=mode=='mma'
        if mode not in ('fp32','mma'):
            raise ValueError(mode)
        av,bv=(bits(x,x),bits(y,y)) if mma else (bits(x),bits(y))
        typ='f32'
        ref=np.arange(8,dtype='<f4')
        dot=np.dot(np.full(16,x,dtype=np.float32),np.full(16,y,dtype=np.float32)) if mma else x*y
        for _ in range(steps):
            ref+=dot
        ref=ref.view('<u4')
        init=[bits(i) for i in range(8)]
        ops=2*2*16*8*16//32 if mma else 16
    if mode=='mma':
        step='\n'.join('mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32 '+
            v+', {%x,%x,%x,%x}, {%y,%y}, '+v+';'
            for v in ('{%a0,%a1,%a2,%a3}','{%a4,%a5,%a6,%a7}'))
    else:
        step='\n'.join(f'fma.rn.{typ} %a{i},%x,%y,%a{i};' for i in range(8))
    start='\n'.join(f'mov.b32 %a{i},{k};' for i,k in enumerate(init))
    store='\n'.join(f'st.global.u32 [%ptr+{i*4+4}],%a{i};' for i in range(8))
    # Separate stores keep all eight accumulators observable, at the cost of bandwidth.
    ptx=f""".version 8.0
.target sm_{cc}
.address_size 64
.visible .entry probe(.param .u64 buf,.param .u32 steps,.param .b32 X,.param .b32 Y){{
.reg .u32 %thread,%block,%n,%idx,%count,%sm;
.reg .pred %more;
.reg .u64 %ptr,%off;
.reg .b32 %x,%y,%a<8>;
ld.param.u64 %ptr,[buf];
ld.param.u32 %count,[steps];
ld.param.b32 %x,[X];
ld.param.b32 %y,[Y];
mov.u32 %block,%ctaid.x;
mov.u32 %thread,%tid.x;
mov.u32 %n,%ntid.x;
mad.lo.u32 %idx,%block,%n,%thread;
mul.wide.u32 %off,%idx,36;
add.u64 %ptr,%ptr,%off;
{start}
LOOP:
{step}
sub.u32 %count,%count,1;
setp.ne.u32 %more,%count,0;
@%more bra LOOP;
mov.u32 %sm,%smid;
st.global.u32 [%ptr],%sm;
{store}
ret;
}}"""
    return ptx.encode('ascii'),av,bv,ref,ops
