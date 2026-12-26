"""Run the first-drive effects job with synthetic particles on the ARM64 NRO.

The original game schedules a job and waits for its event before drawing.
Model the queue, kernel calls and libc. Keep both sides of the game logic,
including the particle updates, culling, iteration and signal, in ARM64.
For a negative control 0.3.6 needs the additional symbols from its ELF nm
listing in job.sym and --expect-stall. The new build uses audit.py directly.
"""
from pathlib import Path
import sys, struct, json
from zipfile import ZipFile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import UC_CPU_ARM64_MAX,UC_ARM64_REG_PC,UC_ARM64_REG_LR,UC_ARM64_REG_SP,UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2

p=Path(sys.argv[1])
s=json.loads((p.parent/'test.json').read_text())
negative='--expect-stall' in sys.argv
if negative:
    for row in (p.parent/'job.sym').read_text().splitlines():
        addr,_,k=row.split(maxsplit=2)
        s[k]=int(addr,16)
if '--archive' in sys.argv:
    import hashlib
    with ZipFile(sys.argv[sys.argv.index('--archive')+1]) as z:
        # SD updates leave the user's existing settings intact.
        expected=['switch/FH2/FH2.nro']
        if 'Performance-SD' in Path(z.filename).name:
            expected+=['switch/FH2/fh2_shaders.nfsp']
        assert z.namelist()==expected,z.namelist()
        if len(expected)==2:
            assert hashlib.sha256(z.read(expected[1])).hexdigest()==(p.parent/'fh2_shaders.sha256').read_text().split()[0]
        image=z.read(z.namelist()[0])
    assert hashlib.sha256(image).hexdigest()==json.loads((p.parent/'audit.json').read_text())['sha256']
else:
    image=p.read_bytes()
sz=struct.unpack_from('<I',image,24)[0]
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
instruction_count=0
if '--count' in sys.argv:
    def count_instruction(machine,address,size,data):
        global instruction_count
        instruction_count+=1
    m.hook_add(UC_HOOK_CODE,count_instruction)
m.mem_map(0,(sz+bss+4095)&~4095)
m.mem_write(0,image[:sz])
ctx,sp,stop,ram=0x50001000,0x5001fff0,0x50020000,0x400000000
m.mem_map(0x50000000,0x30000)
for a,n in [(0,0x10000),(0x1000000,0x100000),(0x70000000,0x30000),(0x82000000,0x100000)]:
    m.mem_map(ram+a,n)

def reg(n,v=None):
    off=ctx+8*{3:0,0:1,1:2,2:3}.get(n,n)
    if v is not None:m.mem_write(off,struct.pack('<Q',v))
    return int.from_bytes(m.mem_read(off,8),'little')
def set32(a,v): m.mem_write(ram+a,struct.pack('>I',v))
def f32(a,v): m.mem_write(ram+a,struct.pack('>f',v))
def get(a):return int.from_bytes(m.mem_read(ram+a,4),'big')

parent,node,root,child=0x1010000,0x1020000,0x1021000,0x1030000
event=0xf80019f0
calls=[]
waiting=False
queued=[]
stress='--stress' in sys.argv and not negative
sorted_items=0
def counters():
    return struct.unpack('<8I',m.mem_read(s['_ZN8fh2stall7effectsE'],32))

def stub(m,addr,size,k):
    global waiting,sorted_items
    if k=='sub_823F0000':
        # Synthetic material vtable. Request the game's sorting pass.
        assert reg(32) in (0x82E9034C,0x823F8154)
        if reg(32)==0x82E9034C:sorted_items+=1
        reg(3,1)
        m.reg_write(UC_ARM64_REG_PC,m.reg_read(UC_ARM64_REG_LR))
        return
    # Bypass only the diagnostic TLS wrappers. The original routines run
    # through their imports, including turning -1 into an infinite wait.
    if k in ('sub_8248A468','sub_823F4E38','sub_82475738'):
        m.reg_write(UC_ARM64_REG_PC,s['__imp__'+k])
        return
    if k=='memmove':
        d,src,n=[m.reg_read(x) for x in (UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2)]
        assert n<0x1000
        m.mem_write(d,bytes(m.mem_read(src,n)))
    elif k=='__imp__NtClearEvent':
        assert reg(3)&0xffffffff==event
        waiting=True
        calls.append(('clear',event))
        reg(3,0)
    elif k=='sub_82F73568':
        queued.append(tuple(reg(k)&0xffffffff for k in [4,6,7]))
        m.emu_stop()
        return
    elif k=='__imp__NtSetEvent':
        assert waiting and reg(3)&0xffffffff==event
        waiting=False
        calls.append(('signal',reg(3)&0xffffffff))
        reg(3,0)
    elif k=='__imp__NtWaitForSingleObjectEx':
        assert not waiting and reg(3)&0xffffffff==event and reg(6)==0
        calls.append(('wait',event))
        reg(3,0)
    elif k=='sub_8247FC98':
        calls.append(('render',))
        m.emu_stop()
        return
    elif k.startswith('__imp__Rtl'):
        calls.append((k,reg(3)&0xffffffff))
        reg(3,0)
    else:
        calls.append((k,reg(30)&0xffffffff,reg(31)&0xffffffff))
        if len(calls)>80:m.emu_stop()
        return
    m.reg_write(UC_ARM64_REG_PC,m.reg_read(UC_ARM64_REG_LR))

for k in ['memmove','__imp__RtlEnterCriticalSection','__imp__RtlLeaveCriticalSection',
          'sub_8248A468','sub_82E971A0','sub_82E8FEA0','sub_824153F8','sub_827919C8','sub_823F7260',
          'sub_823F4E38','sub_82475738','__imp__NtSetEvent','__imp__NtClearEvent',
          'sub_82F73568','__imp__NtWaitForSingleObjectEx','sub_8247FC98']:
    m.hook_add(UC_HOOK_CODE,stub,k,begin=s[k],end=s[k])

def invoke(name,dt,*args):
    m.mem_write(ctx,bytes(8192))
    for k in range(14,32): reg(k,0x18000+k)
    reg(1,0x70020000)
    for i,x in enumerate(args,3):reg(i,x)
    reg(13,0x30c99000)
    reg(32,0x82d937dc)
    m.mem_write(ctx+4816,struct.pack('<d',dt))
    m.reg_write(UC_ARM64_REG_X0,ctx)
    m.reg_write(UC_ARM64_REG_X1,ram)
    m.reg_write(UC_ARM64_REG_LR,stop)
    m.reg_write(UC_ARM64_REG_SP,sp)
    m.emu_start(s[name],stop,count=500000)

def setup(n,active=False):
    m.mem_write(ram+parent-16,bytes(0x50000))
    f32(0x82000000+2888,0.5)
    f32(0x82000000+2872,1.)
    set32(parent+8800,event)
    set32(parent+8036,root)
    set32(parent+8040,n)
    m.mem_write(ram+root+45,b'\1')
    # Small ascending tree, with a sentinel as parent of the root.
    for offset in [0,4,8]:set32(root+offset,node if n else root)
    if n:set32(root+8,node+(n-1)*64)
    for index in range(n):
        here=node+index*64
        item=child+index*0x4000
        set32(here,root)
        set32(here+4,here-64 if index else root)
        set32(here+8,here+64 if index+1<n else root)
        set32(here+40,item)
        set32(item+148,parent)
        set32(item+40,item+1024)
        set32(item+52,8)
        set32(item+56,1)
        set32(item+100,item+2048)
        f32(item+396,1.)
        m.mem_write(ram+item+1024+40,struct.pack('>e',1.))
        m.mem_write(ram+item+1024+58,struct.pack('>e',1.))
        if active:
            set32(item+56,8)
            set32(item+36,item+3072)
            set32(item+3072,item+3088)
            set32(item+3088+16,0x823F0000)
            set32(item+3088+24,0x823F0000)
            for i in range(8):
                position=item+1024+64*i
                for offset in (0,4,8,12): f32(position+offset,float(i+1))
                m.mem_write(ram+position+40,struct.pack('>e',1024.))
                m.mem_write(ram+position+58,struct.pack('>e',1024.))
                m.mem_write(ram+position+60,b'\1')

def run(identity,dt,n=1,continued=False):
    if not negative: previous=counters()
    if not continued:setup(n)
    for index in range(n):
        item=child+index*0x4000
        for i in range(4):
            f32(item+544+i*20,1.0 if identity else 0.75)
    calls.clear()
    queued.clear()
    invoke('sub_823F60B0',dt,parent-16)
    assert waiting and queued==[(0x82e97350,parent,parent+8800)]
    set32(parent+8808,1)
    invoke('sub_82E97350',dt,0,*queued[0][1:])
    if negative and identity and n:
        assert waiting and reg(30)==child and get(reg(1)+80)==root
        assert sum(k[0]=='sub_827919C8' for k in calls)>40
        return
    assert m.reg_read(UC_ARM64_REG_PC)==stop,('job stalled',hex(m.reg_read(UC_ARM64_REG_PC)),hex(reg(30)),hex(reg(31)),hex(get(reg(1)+80)),calls[:9])
    assert calls[-1]==('signal',event),calls
    assert sum(k[0]=='sub_827919C8' for k in calls)==n,calls
    assert sum(k[0]=='sub_824153F8' for k in calls)==(n if identity else 0),calls
    assert sum(k[0]=='sub_823F7260' for k in calls)==(n if dt>0 else 0),calls
    assert all(k[1]==parent for k in calls if k[0]=='sub_827919C8')
    assert reg(1)==0x70020000 and reg(3)==1 and reg(32)==0x82d937dc
    if not negative: assert all(reg(i)==0x18000+i for i in range(14,32))
    if continued:
        for index in range(n):
            item=child+index*0x4000
            assert get(item+104)==8 and get(item+56)==8
            assert sorted(get(item+2048+i*8) for i in range(8))==list(range(8))
    invoke('sub_8247DAB0',dt,parent-16)
    assert calls[-3:]==[('signal',event),('wait',event),('render',)],calls
    if not negative:
        j=previous[0]+1
        assert counters()==(j,j,0x30c99000,parent,j,j,event,0),counters()

for dt in [0.,1/60,1/30,0.052]:
    run(False,dt,0)
    for identity in (False,True):
        run(identity,dt)
        if not negative:run(identity,dt,4)
if negative:print('Reproduced 0.3.6 lost parent and missing signal at all four time steps')
else:print('PASS: 20 ARM64 effects jobs, original list traversal, completion signal and render wait')
if '--count' in sys.argv:
    print('ARM64 instruction callbacks for the 20-job fixture:',instruction_count)

if stress:
    for guest in (0x823F0000,0x82E88BC8):
        table=ram+0x83700000+2*(guest-0x823F0000)
        m.mem_map(table&~4095,4096)
        m.mem_write(table,struct.pack('<Q',s['sub_%08X'%guest]))
    m.hook_add(UC_HOOK_CODE,stub,'sub_823F0000',begin=s['sub_823F0000'],end=s['sub_823F0000'])
    setup(4,active=True)
    for i in range(1024):
        run(i%3!=0,[0.,1/60,1/30,0.052][i%4],4,continued=True)
    assert sorted_items==4096 and get(parent+8036)==root
    print('PASS: 1024 consecutive ARM64 job handoffs and 4096 particle list sorts with persistent state')
