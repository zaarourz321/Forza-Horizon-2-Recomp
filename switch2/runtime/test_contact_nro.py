"""Compare the linked ARM64 contact guard to the translated geometry routines.
Only the logging callback is replaced. Guest zero is deliberately unmapped.
"""
import json, random, struct, sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UcError
from unicorn.arm64_const import (UC_CPU_ARM64_MAX, UC_ARM64_REG_PC, UC_ARM64_REG_LR,
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_SP)
image=Path(sys.argv[1])
sym=json.loads((image.parent/'test.json').read_text())
nro=image.read_bytes()
sz=struct.unpack_from('<I',nro,24)[0]
bss=struct.unpack_from('<I',nro,56)[0]
m=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
m.ctl_set_cpu_model(UC_CPU_ARM64_MAX)
m.mem_map(0,(sz+bss+4095)&~4095)
m.mem_write(0,nro[:sz])
ctx,sp,stop,ram=0x50001000,0x5001fff0,0x50020000,0x400000000
m.mem_map(0x50000000,0x30000)
for a,n in [(0x1000000,0x30000),(0x70000000,0x40000),(0x835fc000,0x4000)]:
    m.mem_map(ram+a,n)
def reg(i,v):
    m.mem_write(ctx+8*{3:0,0:1,1:2,2:3}.get(i,i),struct.pack('<Q',v))
def w(a,v):m.mem_write(ram+a,struct.pack('>I',v))
def vec(a,p):m.mem_write(ram+a,struct.pack('>4f',*p))
def b(a,v):m.mem_write(ram+a,bytes([v]))
def read(a):return int.from_bytes(m.mem_read(ram+a,4),'big')
calls=[]
def observe(uc,addr,size,name):
    calls.append(name)
    if name=='FH2BadFeature':
        uc.reg_write(UC_ARM64_REG_PC,uc.reg_read(UC_ARM64_REG_LR))
for name in ('FH2BadFeature','__imp__sub_82EC93F8','__imp__sub_82EC8960'):
    m.hook_add(UC_HOOK_CODE,observe,name,begin=sym[name],end=sym[name])
hull,verts,table,edges,faces,ids,poly,out=[0x1001000+k*4096 for k in range(8)]
count=12
def contact(feature,normal,original=False):
    calls.clear()
    m.mem_write(ctx,bytes(0x2000))
    reg(1,0x70030000)
    reg(3,hull)
    reg(4,feature)
    reg(5,out)
    m.mem_write(ctx+0x13e0,struct.pack('<4f',*normal[::-1]))
    m.mem_write(ram+out,b'\xa5'*560)
    m.reg_write(UC_ARM64_REG_X0,ctx)
    m.reg_write(UC_ARM64_REG_X1,ram)
    m.reg_write(UC_ARM64_REG_SP,sp)
    m.reg_write(UC_ARM64_REG_LR,stop)
    try:
        m.emu_start(sym[('__imp__' if original else '')+'sub_82EC93F8'],stop,count=100000)
    except UcError:
        print('pc',hex(m.reg_read(UC_ARM64_REG_PC)),'calls',calls)
        raise
    assert m.reg_read(UC_ARM64_REG_PC)==stop and m.reg_read(UC_ARM64_REG_SP)==sp
    assert bytes(m.mem_read(ram+out+544,16))==b'\xa5'*16
    return bytes(m.mem_read(ram+out,544))
for i,p in enumerate((verts,table,edges,faces)):w(hull+80+4*i,p)
b(hull+96,count)
b(hull+97,1)
b(hull+98,3)
vec(0x835fdc70,[1e15]*4)
vec(0x835fdd40,[-1.0]*4)
vec(0x835fdcb0,[0.002,0.005,0.04,0])
w(0x835fdc90+12,0xffffffff)
for i in range(count):
    vec(verts+i*16,[i+1.5,-0.75*i,i%3+0.25,1])
    for j in range(4):w(0x835fde20+16*i+j*4,i)
w(faces,poly)
b(faces+4,3)
m.mem_write(ram+poly,b'\x00\x01\x02')
m.mem_write(ram+edges,b'\x00\x01')
rng=random.Random(271)
for case in range(192):
    index=case%count
    normal=[rng.uniform(-1,1) for _ in range(3)]+[0]
    row=table+index*12
    m.mem_write(ram+row,bytes(12))
    expected=contact(index,normal,True)
    assert read(out+528)==0 and read(out+532)==1
    assert contact(index,normal)==expected and calls==['__imp__sub_82EC93F8'],calls
    # Make the face list present but remove just the nested point list.
    b(row+9,1)
    w(row+4,ids)
    w(faces,0)
    assert contact(index,normal)==expected and calls==['FH2BadFeature'],calls
    w(faces,poly)
    # A valid polygon and edge must stay on the original code path.
    w(row,ids)
    b(row+8,1)
    regular=contact(index,normal,True)
    assert contact(index,normal)==regular and calls==['__imp__sub_82EC93F8'],calls
    if case%4==0:w(row+4,0)
    if case%4==1:b(ids,3)
    if case%4==2:w(row,0)
    if case%4==3:b(row+9,9)
    assert contact(index,normal)==expected and calls==['FH2BadFeature'],calls
    b(ids,0)
    m.mem_write(ram+row,bytes(12))
for normal,selected in (([1,0,0,0],count-1),([-1,0,0,0],0)):
    expected=contact(selected,normal,True)
    for bad in range(count,256):
        got=contact(bad,normal)
        assert calls==['FH2BadFeature','__imp__sub_82EC8960','__imp__sub_82EC93F8'],calls
        assert got==expected,(bad,got[:16].hex(),expected[:16].hex())
print('ARM64 hulls: 384 unchanged contacts, 384 missing/invalid adjacency, 488 recomputed support points verified')

# Regression from real race traffic. Exercise the actual linked guest
# predicate. A fresh simplex must accept its first support pair. Perturb
# each guard independently, including the caller and cached case.
g=0x1010000
simplex=0x1011000
LR=0x82ecec38
def checkSeed(caller=LR,old=False,step=0,mask=0,flags=0,prior=0x7f7fffff,direction=(0xff7fffff,)*3):
    m.mem_write(ctx,bytes(0x2000))
    m.mem_write(ram+g,bytes(640))
    m.mem_write(ram+simplex,bytes(192))
    vec(0x835fe270,[1.0e-6]*4)
    for i in range(4):w(g+128+i*4,prior)
    w(g+144,step)
    w(g+156,simplex)
    w(simplex+144,mask)
    w(simplex+160,flags)
    for i,v in enumerate(direction):w(simplex+176+i*4,v)
    reg(1,0x70030000)
    reg(3,g)
    m.mem_write(ctx+256,struct.pack('<Q',caller))
    for v,value in [(2,[0,1,0,0]),(3,[1,0,0,0]),(4,[0]*4)]:
        m.mem_write(ctx+0x13d0+16*v,struct.pack('<4f',*value[::-1]))
    m.reg_write(UC_ARM64_REG_X0,ctx)
    m.reg_write(UC_ARM64_REG_X1,ram)
    m.reg_write(UC_ARM64_REG_SP,sp)
    m.reg_write(UC_ARM64_REG_LR,stop)
    fn=sym[('__imp__' if old else '')+'sub_82ECD9E8']
    m.emu_start(fn,stop,count=18000)
    assert m.reg_read(UC_ARM64_REG_PC)==stop
    assert m.reg_read(UC_ARM64_REG_SP)==sp
    return int.from_bytes(m.mem_read(ctx,8),'little')&255,read(g+128),bytes(m.mem_read(ram+simplex,192))
before=checkSeed(old=True)
after=checkSeed()
assert before[0:2]==(1,0x7f800000),before[0:2]
assert after[0:2]==(0,0x7f7fffff),after[0:2]
assert before[2]==after[2]
for args in (dict(caller=0x82ecec3c),dict(step=1),dict(mask=0xffffffff),dict(flags=1),
             dict(prior=0x3f800000),dict(direction=(0xff7fffff,0xff7fffff,0))):
    assert checkSeed(**args)==checkSeed(old=True,**args),args
for _ in range(256):
    direction=tuple(struct.unpack('>I',struct.pack('>f',random.uniform(-80,80)))[0] for i in range(3))
    assert checkSeed(direction=direction)==checkSeed(direction=direction,old=True)
print('ARM64 GJK: reproduced iteration-zero overflow, first support pair accepted, 262 nonempty or unrelated cases unchanged')
