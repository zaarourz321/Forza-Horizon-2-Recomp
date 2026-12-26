"""Exercise the actual ARM64 RAM setup code. Model only the host SDK calls.
This tests the memory bookkeeping, not the availability of RAM on hardware."""
from pathlib import Path
import json,struct,sys
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import *
p=Path(sys.argv[1])
s=json.loads((p.parent/'test.json').read_text())
image=p.read_bytes()
sz=struct.unpack_from('<I',image,24)[0]
bss=struct.unpack_from('<I',image,56)[0]
m=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
m.ctl_set_cpu_model(UC_CPU_ARM64_MAX)  # Cortex-A78C uses LSE atomic instructions.
m.mem_map(0,(sz+bss+0xfff)&~0xfff)
m.mem_write(0,image[:sz])
scratch=0x50000000
stop=scratch+0x20000
m.mem_map(scratch,0x30000)
ram=0x400000000
size=0x120001000
events=[]
allow=False
cleared=False
freed=False
def mock(m,addr,n,name):
    global cleared,freed
    a,b,c=(m.reg_read(r) for r in (UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2))
    v=0
    if name=='memalign':
        assert a==65536 and b==size
        v=ram if allow else 0
    elif name=='memset':
        if a==ram:
            assert b==0 and c==size
            cleared=True
        else:
            assert c<0x300000 and a>=sz and a+c<=sz+bss,(hex(a),hex(c),hex(sz),hex(bss))
            m.mem_write(a,bytes([b&255])*c)
        v=a
    elif name=='free':
        assert a==ram
        freed=True
    elif name.startswith('heapGet'):
        v=(8907<<20)
    elif name=='snprintf':
        m.mem_write(a,b'heap\0')
    elif name=='FH2BootEvent':
        events.append(bytes(m.mem_read(a,80)).split(b'\0')[0].decode())
    m.reg_write(UC_ARM64_REG_X0,v)
    m.reg_write(UC_ARM64_REG_PC,m.reg_read(UC_ARM64_REG_LR))
for k in ('memalign','memset','free','heapGetTotalSize','heapGetFreeSize','snprintf',
          'FH2BootEvent','pthread_mutex_lock','pthread_mutex_unlock'):
    m.hook_add(UC_HOOK_CODE,mock,k,begin=s[k],end=s[k])
def call(name,*args):
    m.reg_write(UC_ARM64_REG_SP,scratch+0x1fff0)
    m.reg_write(UC_ARM64_REG_LR,stop)
    for i,a in enumerate(args):
        m.reg_write(UC_ARM64_REG_X0+i,a)
    try:
        m.emu_start(s[name],stop,count=250000)
    except Exception:
        print(name,hex(m.reg_read(UC_ARM64_REG_PC)),events)
        raise
    assert m.reg_read(UC_ARM64_REG_PC)==stop,name
    return m.reg_read(UC_ARM64_REG_X0)
def readq():return struct.unpack('<Q',m.mem_read(scratch,8))[0]
assert call('RexGmInit',size)==0 and call('RexGmLastResult')==0xffff0001
assert events[-1]=='Direct RAM allocation failed' and not cleared
allow=True
assert call('RexGmInit',size)==ram and cleared
assert call('RexGmBase')==ram and call('RexGmSize')==size
windows=[(0,0),(0x40000000,0x40000000),(0x7f000000,0x100000000),
         (0x80000000,0x80000000),(0x90000000,0x80000000),(0xa0000000,0x100000000),
         (0xc0000000,0x100000000),(0xe0000000,0x100001000),(0x100000000,0x100000000)]
for i,(view,off) in enumerate(windows):
    end=windows[i+1][0] if i+1<len(windows) else 0x120000000
    assert call('RexGmAddView',ram+view,off,end-view)==1
    assert call('RexGmWindowToOffset',ram+view,scratch)==1 and readq()==off
for pos,n,access in [(0,65536,0),(0x100000000,0x1000000,3),(0x80000000,0x40000,3)]:
    assert call('RexGmCommit',pos,n,access)==1
    assert call('RexGmProtect',ram+pos,n,access,0)==1
    m.mem_write(scratch,struct.pack('<Q',n))
    assert call('RexGmQueryProtect',ram+pos,scratch,scratch+16)==1
    assert readq()==n and m.mem_read(scratch+16,1)[0]==access
assert call('RexGmCommittedBytes')==0x1050000
assert call('RexGmShadowFor',ram+0xe0001000)==ram+0x100002000
assert call('RexGmCommit',size-1,10,3)==0
# This translated leaf stores a 32-bit value through the caller's pointer.
# Its single physical destination is mapped. Any unfurled guest alias faults.
phys=ram+0x100001000
m.mem_map(phys,4096)
for i,address in enumerate([0x7f001000,0xa0001000,0xc0001000,0xe0000000]):
    value=0x12345678+i
    m.mem_write(scratch,struct.pack('<QQQQQQ',address,0,0,0,value,0))
    call('sub_827BCF40',scratch,ram)
    assert m.mem_read(phys,4)==struct.pack('>I',value)
print('Translated guest writes reached the same backing page through all four physical views.')
call('RexGmShutdown')
assert freed and call('RexGmBase')==0
print("ARM64 RAM tests passed for failed and successful allocation, 9 views, boot commits and teardown.")
