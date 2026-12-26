"""Differential ARM64 tests of the original, optimized and cache-hit color paths.
Use the real translated loops. Provide controlled responses from the math and
device callbacks so the test needs neither a console display nor an XEX image.
"""
import json,random,math,struct,sys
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
tls=0x50030000
m.mem_map(0x50000000,0x40000)
for a,n in [(0x1000000,0x30000),(0x70000000,0x40000),(0x82000000,0x100000)]:
    m.mem_map(ram+a,n)
rng=random.Random(372)
def reg(i,v):
    m.mem_write(ctx+8*{3:0,0:1,1:2,2:3}.get(i,i),struct.pack('<Q',v&((1<<64)-1)))
def f(i,v):m.mem_write(ctx+4808+8*i,struct.pack('<d',v))
def gf(i):return struct.unpack('<d',m.mem_read(ctx+4808+8*i,8))[0]
def word(a,v):m.mem_write(ram+a,struct.pack('>I',v))
def flt(a,v):m.mem_write(ram+a,struct.pack('>f',v))
def ret():m.reg_write(UC_ARM64_REG_PC,m.reg_read(UC_ARM64_REG_LR))
obj=0x1001000
dev=0x1003000
table=0x1010000
top=0x70030000
word(obj+92,(10280<<16)+310)
word(obj+20,dev)
flt(0x82000000+2872,1)
flt(0x82000000+2888,0.5)
flt(0x82000000+2908,1.0/128.0)
flt(0x82000000+3152,0)
flt(0x820d0000+4892,65535)
def observe(uc,a,size,label):
    if label=='__aarch64_read_tp':
        uc.reg_write(UC_ARM64_REG_X0,tls)
    elif label=='sub_82B79730':
        if original:uc.reg_write(UC_ARM64_REG_PC,sym['__imp__sub_82B79730'])
        return
    elif label=='sub_82448CA8':
        counters[0]+=1
        f(1,math.pow(max(0,gf(1)),gf(2)))
    elif label=='sub_82DAF468':
        reg(3,min(65535,max(0,round(gf(1)*65535))))
    elif label=='sub_82B79510':
        reg(3,table)
        counters[1]+=1
    elif label=='__imp__KeGetCurrentProcessType':
        reg(3,2)
        counters[2]+=1
    else:raise AssertionError(label)
    ret()
for label in ('__aarch64_read_tp','sub_82B79730','sub_82448CA8','sub_82DAF468',
              'sub_82B79510','__imp__KeGetCurrentProcessType'):
    m.hook_add(UC_HOOK_CODE,observe,label,begin=sym[label],end=sym[label])
initial=bytes(0x2000)
def run(orig,power,shift,contrast,a,b,device):
    global original,counters
    original=orig
    counters=[0,0,0]
    m.mem_write(ctx,initial)
    reg(1,top);reg(3,obj);reg(4,a);reg(5,b)
    f(1,power);f(2,shift);f(3,contrast)
    m.mem_write(ram+dev,device)
    m.mem_write(ram+top-8192,b'\x37'*8192)
    m.reg_write(UC_ARM64_REG_X0,ctx)
    m.reg_write(UC_ARM64_REG_X1,ram)
    m.reg_write(UC_ARM64_REG_SP,sp)
    m.reg_write(UC_ARM64_REG_LR,stop)
    try:m.emu_start(sym[('__imp__' if orig else '')+'sub_82DAF5A0'],stop,count=1500000)
    except UcError:
        print('pc',hex(m.reg_read(UC_ARM64_REG_PC)),'original',orig,'calls',counters)
        raise
    assert m.reg_read(UC_ARM64_REG_PC)==stop
    assert counters[1]==1 and counters[0] in [1,128],counters
    return (bytes(m.mem_read(ram+top-3328+128,1536)),
            bytes(m.mem_read(ram+top-3328-1648+80,1536)),
            bytes(m.mem_read(ram+dev,len(device))),
            bytes(m.mem_read(ctx,len(initial))),counters[1:]),counters[0]
old=rng.randbytes(0x6400)
hits=0; uploads=0
for i in range(200):
    power,contrast,a,b=[(1.0,-0.0,2,4),(1.7,-0.25,2,4),(2.25,-0.85,1,3),
                        (1.25,-0.2,1,4),(0.6,-0.15,2,1)][i//40]
    if i%7==0:
        m.mem_write(ram+table,struct.pack('>1024H',*(rng.randrange(1024) for _ in range(1024))))
    if i%4!=1:shift=[-1,0,1,-0.0001,0.0001,0.04000001028,rng.uniform(-1,1)][i%7]
    params=(power,shift,contrast,a,b,old)
    ref,full=run(True,*params)
    opt,actual=run(False,*params)
    for label,u,v in zip(('ramp','table','device','registers','calls'),ref,opt):
        if u!=v:
            j=next(q for q,(aa,bb) in enumerate(zip(u,v)) if aa!=bb)
            raise AssertionError((i,actual,label,j,u[j:j+12],v[j:j+12]))
    assert full==128
    hits+=int(actual==1)
    uploads+=opt[4][1]
    old=opt[2]
assert hits>=160 and 0<uploads<200,(hits,uploads)
print('ARM color: 200 exact ramp, LUT, device, register and upload comparisons;',hits,'cache hits,',uploads,'changed uploads')
