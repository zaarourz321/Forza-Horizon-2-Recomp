"""Execute the original and optimized versions of the hot Ounce functions.
Compare all PPCContext bytes and the full touched buffer, including canaries.
The host memcpy and SIMD routines are the ones linked into the final NRO.
"""
import json,random,struct,sys
from pathlib import Path
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UcError,UC_HOOK_CODE
from unicorn.arm64_const import (UC_CPU_ARM64_MAX,UC_ARM64_REG_PC,UC_ARM64_REG_LR,
          UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_SP)
image=Path(sys.argv[1])
sym=json.loads((image.parent/'test.json').read_text())
nro=image.read_bytes()
sz=struct.unpack_from('<I',nro,24)[0]
bss=struct.unpack_from('<I',nro,56)[0]
m=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
m.ctl_set_cpu_model(UC_CPU_ARM64_MAX)
m.mem_map(0,(sz+bss+4095)&~4095)
m.mem_write(0,nro[:sz])
del nro
ctx,sp,stop,ram=0x50001000,0x5001fff0,0x50020000,0x400000000
m.mem_map(0x50000000,0x30000)
for a,n in [(0x1000000,0x30000),(0x70000000,0x40000),(0x80000000,0x20000)]:
    m.mem_map(ram+a,n)
physical=ram+0x100000000+0x101000
m.mem_map(physical,0x4000)
rng=random.Random(471)
def reg(i,v):
    m.mem_write(ctx+8*{3:0,0:1,1:2,2:3}.get(i,i),struct.pack('<Q',v&((1<<64)-1)))
state=bytearray(rng.randbytes(0x2000))
state[256:4808]=bytes(4808-256)
state=bytes(state)
count={}
inst={}
def measure(*args):
    global nins
    nins+=1
m.hook_add(UC_HOOK_CODE,measure)
def compare(code,address,data,args,f1=0,bench=False,gpu=None):
    global nins
    name='sub_'+code
    count[name]=count.get(name,0)+1
    def run(fn):
        global nins
        if gpu is not None:m.mem_write(physical,gpu)
        if code=="824266B0":m.mem_write(ram+0x7002ff00,bytes([0xab])*0x120)
        m.mem_write(ctx,state)
        m.mem_write(ram+address,data)
        reg(1,0x70030000)
        for k,v in args.items():reg(k,v)
        m.mem_write(ctx+4816,struct.pack('<Q',f1))
        m.reg_write(UC_ARM64_REG_X0,ctx)
        m.reg_write(UC_ARM64_REG_X1,ram)
        m.reg_write(UC_ARM64_REG_SP,sp)
        m.reg_write(UC_ARM64_REG_LR,stop)
        nins=0
        try:m.emu_start(sym[fn],stop,count=450000)
        except UcError:
            print(fn,hex(m.reg_read(UC_ARM64_REG_PC)),args)
            raise
        if bench:
            assert nins>0
            inst[fn]=inst.get(fn,0)+nins
        assert m.reg_read(UC_ARM64_REG_PC)==stop,(fn,hex(m.reg_read(UC_ARM64_REG_PC)))
        return (m.mem_read(ctx,len(state)),m.mem_read(ram+address,len(data)),
                m.mem_read(physical,len(gpu)) if gpu else b'',
                m.mem_read(ram+0x7002ff00,0x120) if code=="824266B0" else b'')
    first=run('__imp__'+name)
    second=run(name)
    for label,a,b in zip(('context','bytes','physical','stack'),first,second):
        if a!=b:
            j=next(i for i,(p,q) in enumerate(zip(a,b)) if p!=q)
            raise AssertionError((code,label,hex(j),args,hex(f1),a[j:j+16].hex(),b[j:j+16].hex()))
def check():
    for fn in ('824788D8','82C08658'):
        for i in range(640):
            x=[0,1,0x8000000000000000,0x7ff0000000000000,0x7ff8000000000000,
               0xffffffffffffffff,0x8000000000000001,0x7ff0000000000001][i] if i<8 else rng.getrandbits(64)
            compare(fn,0x7002ffa0,rng.randbytes(192),{4:rng.randrange(-1300,1320)},x,i<24)
    for n in (0,1,2,3,4,5,7,8,9,15,16,31,32,63,126,127,163,254,255):
        for t in (0,1):
            for where in (0,n//2,max(n-1,0),-1):
                for base in (0x1000004,0x1000100,0x80000000):
                    b=bytearray(rng.randbytes(2208))
                    b[29]=(b[29]&254)|t
                    b[31]=n
                    start=32+36*t
                    key=rng.getrandbits(27)
                    if n and where>=0:
                        struct.pack_into('>I',b,start+8*where,key*32+(n&31))
                        if where==0 and n>1:struct.pack_into('>I',b,start+8*(n-1),key*32)
                    compare('83016580',base,bytes(b),{3:base,4:key},bench=n==31 and base==0x1000100)
    for n in (0,1,2,3,4,5,7,8,9,10,11,12,15,16,17,21,31,32,33,48,63,113,128,241,256):
        for alignment in range(16):
            base=0x1001000
            slot=alignment*3
            for variant in (0,1,2):
                dst=base+(variant*7%16)
                target=(dst+(slot+120)*16)&~15
                src=(base+0x3000 if variant==0 else (target+16 if variant==1 else base+0x2810))+alignment
                data=rng.randbytes(0x4400)
                compare('82445C78',base,data,{3:dst,4:slot,5:src,6:n,7:rng.getrandbits(64)},
                        bench=n==48 and variant==0)
    # 64-byte dirty groups from our D3D constant gather. Also compare the
    # original path for crossing/overlapping ranges and unaligned sources.
    start=0x1001000
    for mask in [1,2,0x8000000000000000,0x9249249249249249,0xaaaaaaaaaaaaaaaa,
                 0xFFFFFFFFFFFFFFFF,0xF0300,0x7E0000,0xFEFF00,0xffffffff,0x1fffffe,
                 0xFFFFFF00FFFF0000,0xF000000000000000,0xE1,0xFFFFFFFFFFFE] + [
                 rng.getrandbits(64) or 1 for _ in range(90)]:
        for align in (0,4,8,12):
            buf=bytearray(rng.randbytes(0x5400))
            first=start+0x2e00+align
            struct.pack_into('>II',buf,48,first,first+0x2000)
            compare('824266B0',start,bytes(buf),{3:start,4:mask,5:0x4000,6:start+0x400},
                    bench=mask in (0xFFFFFFFFFFFFFFFF,0x7E0000,0xF000000000000000))
    for src in (start+0x401,start+0x40c,start+0x2800):
        buf=bytearray(rng.randbytes(0x5200))
        struct.pack_into('>II',buf,48,start+0x2814,start+0x5000)
        compare('824266B0',start,bytes(buf),{3:start,4:0xff00000000000000,5:0x4010,6:src})
    # Real packet writers normally use a physical destination. Exercise all
    # of the guest aliases (including the biased E range) and a page crossing.
    first_phys=0x101ff0
    for base,bias in [(0xa0000000,0),(0xc0000000,0),(0xe0000000,4096),(0x7f000000,0)]:
        for align in (0,4,8,12):
            for mask in [1,1<<63,0xff00,0xff00ff0000000000,0xffffffffffffffff,
                         0xaaaaaaaaaaaaaaaa,0x0000ffffe0000000] + [rng.getrandbits(64) or 1 for _ in range(16)]:
                buf=bytearray(rng.randbytes(0x1600))
                ptr=base+first_phys-bias+align
                struct.pack_into('>II',buf,48,ptr,ptr+0x2000)
                compare('824266B0',start,bytes(buf),
                        {3:start,4:mask,5:0x4000,6:start+0x400},
                        bench=True,gpu=rng.randbytes(0x4000))
    print('ARM exact register and data comparisons',sum(count.values()),count)
    for k in count:
        print(k,'sample ARM instructions',inst['__imp__'+k],'->',inst[k])
        assert inst['__imp__'+k]>inst[k]>0
if __name__=='__main__':check()
