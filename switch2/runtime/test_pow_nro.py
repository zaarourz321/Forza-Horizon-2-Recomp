"""Exercise the linked Ounce display exponent shortcut and verify dispatch scope."""
from pathlib import Path
import json,math,random,struct,sys
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm64_const import UC_CPU_ARM64_MAX,UC_ARM64_REG_PC,UC_ARM64_REG_LR,UC_ARM64_REG_SP,UC_ARM64_REG_X0,UC_ARM64_REG_X1
p=Path(sys.argv[1])
sym=json.loads((p.parent/'test.json').read_text())
m=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
m.ctl_set_cpu_model(UC_CPU_ARM64_MAX)
image=p.read_bytes()
size=struct.unpack_from('<I',image,24)[0]
m.mem_map(0,(size+4095)&~4095)
m.mem_write(0,image[:size])
del image
ctx=0x50000000
stop=ctx+0x30000
m.mem_map(ctx,0x40000)
original=sym['__imp__sub_82448CA8']
def fallback(uc,pc,n,user):
    uc.emu_stop()
m.hook_add(UC_HOOK_CODE,fallback,begin=original,end=original)
def check(caller,x,y,fast):
    m.mem_write(ctx+256,struct.pack('<Q',caller))
    m.mem_write(ctx+4816,struct.pack('<dd',x,y))
    before=bytes(m.mem_read(ctx,8192))
    for reg,v in [(UC_ARM64_REG_SP,ctx+0x20000),(UC_ARM64_REG_X0,ctx),(UC_ARM64_REG_X1,0x400000000),(UC_ARM64_REG_LR,stop)]:
        m.reg_write(reg,v)
    m.emu_start(sym['sub_82448CA8'],stop,count=8000)
    assert m.reg_read(UC_ARM64_REG_PC)==(stop if fast else original)
    after=bytes(m.mem_read(ctx,8192))
    if fast:
        assert after[:4816]==before[:4816] and after[4824:]==before[4824:]
        assert math.isclose(struct.unpack_from('<d',after,4816)[0],math.pow(x,y),rel_tol=4e-15)
    else: assert after==before
rng=random.Random(502)
for caller in [0x82DAF688,0x82DAF85C,0x82DAE570]:
    for i in range(300):
        x=2**rng.uniform(-32,32)
        y=rng.uniform(-16,16)
        check(caller,x,y,True)
        check(caller+4,x,y,False)
    for x,y in [(0,2),(-1,0.5),(2,17),(2,-17),(float('nan'),1),(1,float('inf')),(1e30,1)]:
        check(caller,x,y,False)
print('PASS: 900 ARM64 display powers, 921 original-path dispatches and register guards')
