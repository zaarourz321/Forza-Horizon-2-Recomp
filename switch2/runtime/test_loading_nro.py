"""Exercise the NRO's Ounce scene wrappers with modeled game/OS entry points."""
from pathlib import Path
import json, struct, sys
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3,
    UC_ARM64_REG_LR, UC_ARM64_REG_SP, UC_ARM64_REG_PC, UC_CPU_ARM64_MAX)

path=Path(sys.argv[1])
s=json.loads((path.parent/'test.json').read_text())
image=path.read_bytes()
size=struct.unpack_from('<I',image,24)[0]
bss=struct.unpack_from('<I',image,56)[0]
m=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
m.ctl_set_cpu_model(UC_CPU_ARM64_MAX)
# The frame wait now checks per-thread affinity state. Reproduce the
# libounce TLS pointer for __aarch64_read_tp, leaving game code intact.
from unicorn.arm64_const import UC_ARM64_REG_TPIDRRO_EL0
tls=0x51000000
m.mem_map(tls,0x11000)
m.reg_write(UC_ARM64_REG_TPIDRRO_EL0,tls)
m.mem_write(tls+0x1f8,struct.pack('<Q',tls+4096))
m.mem_map(0,(size+bss+4095)&~4095)
m.mem_write(0,image[:size])
ctx,stop,ram=0x50000000,0x50020000,0x400000000
m.mem_map(ctx,0x30000)
m.mem_map(ram+0x10000,0x40000)
m.mem_map(ram+0x833f9000,0x3000)
table=0x833f9380
rects=table+0x20
def reg(n,v=None):
    addr=ctx+8*(0 if n==3 else n)
    if v is not None:m.mem_write(addr,struct.pack('<Q',v))
    return struct.unpack('<Q',m.mem_read(addr,8))[0]
def put(addr,v):m.mem_write(ram+addr,struct.pack('>I',v))
def get(addr):return struct.unpack('>I',m.mem_read(ram+addr,4))[0]
def invoke(name,*args):
    m.mem_write(ctx,bytes(4096))
    for n,v in enumerate(args,3):reg(n,v)
    reg(32,pc)
    m.reg_write(UC_ARM64_REG_X0,ctx)
    m.reg_write(UC_ARM64_REG_X1,ram)
    m.reg_write(UC_ARM64_REG_LR,stop)
    m.reg_write(UC_ARM64_REG_SP,stop-16)
    m.emu_start(s[name],stop,count=4000)
    assert m.reg_read(UC_ARM64_REG_PC)==stop
calls=[]
def stub(m,addr,z,k):
    if k.endswith('OneTileEv'):
        m.reg_write(UC_ARM64_REG_X0,1)
    elif k=='svcSleepThread':
        assert m.reg_read(UC_ARM64_REG_X0)==50000
        calls.append('yield')
    elif k=='svcSignalToAddress':
        assert m.reg_read(UC_ARM64_REG_X0)==ctx+0x300
        calls.append('wake')
        m.reg_write(UC_ARM64_REG_X0,0)
    elif k=='svcWaitForAddress' and m.reg_read(UC_ARM64_REG_X0)==ctx+0x300:
        calls.append(('flip',m.reg_read(UC_ARM64_REG_X2),m.reg_read(UC_ARM64_REG_X3)))
        m.reg_write(UC_ARM64_REG_X0,0)
    elif k=='svcWaitForAddress':
        assert m.reg_read(UC_ARM64_REG_X3)==500000
        assert struct.unpack('<I',m.mem_read(s['rex_cp_rptr_waiters'],4))[0]==1
        calls.append('wait')
        m.reg_write(UC_ARM64_REG_X0,0)
    else:
        calls.append((k,tuple(reg(i) for i in range(3,10)),get(table+16),
                      tuple(get(rects+4*i) for i in range(4))))
    m.reg_write(UC_ARM64_REG_PC,m.reg_read(UC_ARM64_REG_LR))
for k,addr in s.items():
    if k.startswith('__imp__sub_') or k.endswith('OneTileEv') or k.startswith('svc'):
        m.hook_add(UC_HOOK_CODE,stub,k,begin=addr,end=addr)
pc=0
put(table+16,3)
for i,v in enumerate([0,0,1280,256,0,256,1280,512,0,512,1280,720]):put(rects+4*i,v)
saved=m.mem_read(ram+table,80)
invoke('sub_8247A868',0,0,3,rects)
assert calls[-1][1][2]==1 and calls[-1][2:]==(1,(0,0,1280,720)),calls[-1]
assert m.mem_read(ram+table,80)==saved
invoke('sub_82478390',0,0,0,0,0,rects,3)
assert calls[-1][1][-1]==1 and calls[-1][3]==(0,0,1280,720)
assert m.mem_read(ram+table,80)==saved
for w,h,new_h in [(1280,256,720),(1280,128,128),(640,256,256)]:
    invoke('sub_82417A20',0,0,0,0,0,w,h)
    assert calls[-1][1][-2:]==(w,new_h)
invoke('sub_8247A868',0,0,1,rects)
assert calls[-1][3]==(0,0,1280,256) and calls[-1][2]==3
# Exercise the guest fast-copy path, preserving overlap semantics and GPU watches.
data=bytes(range(128))
for name in ('sub_824032E0','sub_82C009E0'):
    m.mem_write(ram+0x11000,data)
    invoke(name,0x12000,0x11000,len(data))
    assert m.mem_read(ram+0x12000,len(data))==data
    invoke(name,0x11000,0x11004,100)
    assert m.mem_read(ram+0x11000,100)==data[4:104]
    for dst,src in [(0x11002,0x11000),(0xa0000000,0x11000),(0x11000,0x7efffff8)]:
        calls.clear()
        invoke(name,dst,src,32)
        assert calls[0][0]=='__imp__'+name
put(0x13000,0x14000)
put(0x13008,0x12)
put(0x14000+0x2b10,0x18000)
for pc,seen,wait in [(0x823f9568,0x12,True),(0x82419164,0x12,True),(0x8241c9f8,0x12,True),
                     (0x82b6ec3c,0x12,True),(0x823f9568,0x13,False),(0x80000000,0x12,False)]:
    calls.clear()
    put(0x18000,seen)
    invoke('sub_82B72A90',0x13000)
    assert ('wait' in calls)==wait and calls[-1][0]=='__imp__sub_82B72A90',calls
    assert m.mem_read(s['rex_cp_rptr_waiters'],4)==bytes(4)
print('PASS: tile union, table restoration, scoped clears, virtual copies, fallback paths and bounded ring waits')
def counter(name):return int.from_bytes(m.mem_read(s[name],4),'little')
for pc,expected in [(0x823fdd48,1),(0x80000000,1)]:
    invoke('sub_82475730',0x123456)
    assert counter('_ZN8fh2stall10frameBegunE')==counter('_ZN8fh2stall9frameDoneE')==expected
calls.clear()
for pc in (0x82b77c80,0x82b781cc,0x82b72824):
    for _ in range(64):invoke('sub_82B72A90',0x13000)
assert calls.count('yield')==3 and calls.count('wait')==0
assert len(calls)==195 and counter('_ZN8fh2stall5pollsE')==192
calls.clear()
for ns in (0,50000,50000000,None):
    m.reg_write(UC_ARM64_REG_X0,ctx+0x300)
    m.reg_write(UC_ARM64_REG_X1,7)
    m.reg_write(UC_ARM64_REG_X2,ns or 0)
    m.reg_write(UC_ARM64_REG_LR,stop)
    func='_ZN8fh2stall4waitERSt6atomicIjEjl' if ns!=None else '_ZN8fh2stall4wakeERSt6atomicIjE'
    m.emu_start(s[func],stop,count=500)
    assert m.reg_read(UC_ARM64_REG_PC)==stop
assert calls==[('flip',7,50000),('flip',7,17000000),'wake'],calls
print('PASS: simulation counters, three fence poll sites, timed swap waits and signals')

# Run each scene trace in the compiled NRO, with only the original guest
# body replaced. The hook must keep the argument and call it exactly once.
m.mem_map(ram+0x82000000,0x1000)
m.mem_map(ram+0x83424000,0x1000)
m.mem_map(ram+0x83607000,0x1000)
game,manager=0x21000,0x29000
put(0x82000790,0x2c000)
put(0x2c010,61801)
put(game+664,0x01000000)
put(0x83424378,12)
put(0x83607a88,manager)
put(manager+84,0xf8001614)
put(manager+88,0xf8001618)
put(manager+1552,0x101)
for i,offset in enumerate((580,600,680,700)):
    put(manager+offset+4,0x30000)
    put(manager+offset+8,0x30000+(i+1)*16)
put(game+4,0x32100)
put(game+448,0x3d000000)
put(game+600,0x33200)
put(game+668,0x34000)
put(game+672,0x34010)
put(game+684,0x01010000)
for pc,k in [(0x823fdd18,'8248DF10'),(0x823fe068,'825F43E8'),(0x823fe3d8,'8248BB18'),
             (0x823fe5d8,'8248CA30'),(0x8248cacc,'825F4E10'),(0x823fe648,'8248BD00')]:
    calls.clear()
    invoke('sub_'+k,game)
    assert len(calls)==1 and calls[0][0]=='__imp__sub_'+k and calls[0][1][0]==game
def scene():
    return struct.unpack('<26I',m.mem_read(s['_ZN8fh2stall5sceneE'],26*4))
assert scene()==(1,1,1,1,1,game,0x32100,0x33200,16,0x010100,0x3d000000,61801,0,1,
                 0x0100,12,1,1,0x123456,manager,0xf8001614,0xf8001618,0x101,1,2,3),scene()
assert int.from_bytes(m.mem_read(s['_ZN8fh2stall5sceneE']+104,4),'little')==4
pc=0
invoke('sub_8248CA30',0)
assert scene()[2]==1
print('PASS: scene progress, timer, heap state, event handles, stream queues and caller scope')
