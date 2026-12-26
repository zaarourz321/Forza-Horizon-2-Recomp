"""Execute functions directly in the final NRO without running Horizon services."""
from pathlib import Path
import json,sqlite3,struct,sys
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM
from unicorn.arm64_const import UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_SP,UC_ARM64_REG_LR,UC_ARM64_REG_PC
nro=Path(sys.argv[1])
blob=nro.read_bytes()
functions=json.loads((nro.parent/'test.json').read_text())
base=0x1000000
ctx=0x30000000
page=ctx+0x10000
stop=ctx+0x20000
mu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
mu.mem_map(base,(len(blob)+4095)&~4095)
mu.mem_write(base,blob)
mu.mem_map(ctx,0x40000)
def call(name,a,b=0,c=0):
    mu.mem_write(ctx,struct.pack('<QQQQQQ',a,0,0,0,b,c))
    for reg,val in [(UC_ARM64_REG_SP,ctx+0x3fff0),(UC_ARM64_REG_LR,stop),(UC_ARM64_REG_X0,ctx),(UC_ARM64_REG_X1,page)]:mu.reg_write(reg,val)
    mu.emu_start(base+functions[name],stop,count=1500)
    assert mu.reg_read(UC_ARM64_REG_PC)==stop,name
    return struct.unpack('<I',mu.mem_read(ctx,4))[0]
db=sqlite3.connect(Path(sys.argv[2]).resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
cars=db.execute('SELECT c.Id,c.MediaName FROM Data_Car c JOIN CarClasses k ON k.Id=c.ClassID ORDER BY c.MediaName').fetchall()
assert len(cars)==216
mu.mem_write(page+0x44,struct.pack('>I',0x80))
mu.mem_write(page+0x80+28,struct.pack('>II',0x100,1021))
for i,(key,name) in enumerate(cars):
    addr=page+0x100+4*(key%1021)
    mu.mem_write(addr,struct.pack('>HH',key,i))
    assert call('sub_823F0000',0x40,key)==i
    mu.mem_write(addr,struct.pack('>HH',key^1,i))
    assert call('sub_823F0000',0x40,key)==0xffffffff
    assert call('sub_890D38E0',0,key,key)==1
    assert call('sub_890D38E0',0,key,key+1)==0
for ch in range(128):assert call('sub_881EFE28',ch)==ord(chr(ch).upper())
print('Passed 992 calls into the 3 ARM64 modules using 216 cars.')
for ch in range(1024):
    for direction,case in [('Upcase',str.upper),('Downcase',str.lower)]:
        c=case(chr(ch))
        expected=ord(c) if len(c)==1 else (105 if ch==304 else ch)
        assert call('__imp__Rtl'+direction+'UnicodeChar',ch)==expected,(ch,direction)
print('Passed 2048 Unicode import checks.')
# Each guest pointer in the chain comes from a different alias. Only map the
# canonical backing so any remaining direct base+address load faults in Unicorn.
ram=page+0x100000000+0x1000
mu.mem_map(ram,0x3000)
mu.mem_map(page+0x80000000,0x1000)
aliases=[0x7f001000,0xa0001000,0xc0001000,0xe0000000]
for first in aliases:
    for second in aliases:
        for third in aliases:
            mu.mem_write(ram+0x44,struct.pack('>I',second+0x80))
            mu.mem_write(ram+0x80+28,struct.pack('>II',third+0x100,1021))
            for i,(key,name) in enumerate(cars):
                mu.mem_write(ram+0x100+4*(key%1021),struct.pack('>HH',key,i))
                assert call('sub_823F0000',first+0x40,key)==i,(first,second,third,key)
for addr in [0x80000000,0x90000000]:
    mu.mem_write(page+0x80000044,struct.pack('>I',0xa0001080))
    assert call('sub_823F0000',addr+0x40,key)==i
print('Passed 13824 physical alias lookups and both XEX views.')
