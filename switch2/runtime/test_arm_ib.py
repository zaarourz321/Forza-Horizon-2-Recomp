"""Compare compiled ARM64 register paths. Each input is a list of supported
linear packet spans. Report instructions only. This is not a GPU timings test."""
from pathlib import Path
import sys
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_BLOCK
from unicorn.arm64_const import UC_CPU_ARM64_MAX,UC_ARM64_REG_PC,UC_ARM64_REG_LR,UC_ARM64_REG_SP,UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2
base=Path(sys.argv[1])
sym={w[3]:int(w[0],16) for row in (base/'commands.sym').read_text().splitlines()
     if len(w:=row.split())==4 and w[3].startswith('replay')}
m=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
m.ctl_set_cpu_model(UC_CPU_ARM64_MAX)
m.mem_map(0x100000,0xb00000)
m.mem_write(0x100000,(base/'commands.bin').read_bytes())
def trace(cpu,addr,size,userdata):
    global executed
    executed+=size
m.hook_add(UC_HOOK_BLOCK,trace)
total=[0]*len(sym)
assert len(sys.argv)>2 and total
for name in sys.argv[2:]:
    data=Path(name).read_bytes()
    assert len(data)<0x800000
    m.mem_write(0x400000,data)
    for i,k in enumerate(sorted(sym,key=lambda k:int(k[6:]))):
        m.mem_write(0x200000,bytes(0x20000))
        m.reg_write(UC_ARM64_REG_X0,0x200000);m.reg_write(UC_ARM64_REG_X1,0x400000);m.reg_write(UC_ARM64_REG_X2,len(data))
        m.reg_write(UC_ARM64_REG_LR,0x2ff000);m.reg_write(UC_ARM64_REG_SP,0x2ffff0)
        executed=0
        m.emu_start(sym[k],0x2ff000,timeout=45000000)
        assert m.reg_read(UC_ARM64_REG_PC)==0x2ff000,k
        end=m.reg_read(UC_ARM64_REG_X0)
        assert end==len(data), (k,name,end,data[end:end+24].hex())
        state=m.mem_read(0x200000,0x20000)
        if not i:ref=state
        assert state==ref,k
        total[i]+=executed//4
    print(Path(name).name,total,flush=True)
print("Instruction deltas", [round((n/total[0]-1)*100,2) for n in total])
