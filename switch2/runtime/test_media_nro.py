"""Run the movie-open path in the linked ARM64 NRO through both stream initializers.

The fixture models a loaded image, thread-local state, locks and free heap bins.
It calls the game's actual small allocator, including its register-spilling
cleanup helper. No decoder, OS service or display is emulated here.
"""
from pathlib import Path
import json, struct, sys
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (UC_CPU_ARM64_MAX, UC_ARM64_REG_PC, UC_ARM64_REG_LR,
                                 UC_ARM64_REG_SP, UC_ARM64_REG_X0, UC_ARM64_REG_X1)

path = Path(sys.argv[1])
symbols = json.loads((path.parent/'test.json').read_text())
image = path.read_bytes()
size = struct.unpack_from('<I', image, 24)[0]
bss = struct.unpack_from('<I', image, 56)[0]
m = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
m.ctl_set_cpu_model(UC_CPU_ARM64_MAX)
m.mem_map(0, (size+bss+4095)&~4095)
m.mem_write(0, image[:size])
ctx, stack, stop, ram = 0x50001000, 0x5001fff0, 0x50020000, 0x400000000
m.mem_map(0x50000000, 0x30000)
for start, length in [(0,0x20000), (0x1010000,0x400000), (0x70000000,0x30000),
                      (0x82000000,0x2000000), (0x88000000,0x900000)]:
    m.mem_map(ram+start,length)

def reg(n, value=None):
    address = ctx+8*{3:0,0:1,1:2,2:3}.get(n,n)
    if value is not None:
        m.mem_write(address,struct.pack('<Q',value))
    return struct.unpack('<Q',m.mem_read(address,8))[0]

def put(a,v):
    m.mem_write(ram+a,struct.pack('>I',v))

# Map the translated XMedia functions from the actual NRO dispatch list.
code, _, base, length, table = struct.unpack_from('<IIIIQ', image, symbols['XMediaImage'])
while True:
    guest, host = struct.unpack_from('<QQ', image, table)
    if not guest:
        break
    m.mem_write(ram+base+length+2*(guest-code),struct.pack('<Q',host))
    table += 16

# Only the slots used by the constructors and stream setup are populated.
for slot, target in [
        (0x1a8c,0x88057908), (0x1ad4,0x88057a50),
        (0x20a4,0x88059118), (0x20b4,0x88059218), (0x20c4,0x88059380),
        (0x20c8,0x8805a860), (0x20fc,0x880590b8),
        (0x21e4,0x8805a310), (0x21f4,0x8805a408), (0x2204,0x8805a7c0),
        (0x2208,0x8805a860), (0x223c,0x88059df0)]:
    put(0x88000000+slot,target)
put(0x882844e0+236,0x825c6fe8)
m.mem_write(ram+0x835f0000+15067,b'\1')
reg(13,0x1100000)
put(reg(13),0x1110000)
put(0x1110000+12380,8)
put(0x83420000+8180,1)
put(0x83420000+8128,0x820013d4)
put(0x820013dc,0x8241a830)
m.mem_write(ram+0x83700000+2*(0x8241a830-0x823f0000),struct.pack('<Q',symbols['sub_8241A830']))
heap = 0x1120000
put(0x83420000+8128+44,heap)
put(heap+24,1)  # single-threaded fixture
blocks, stages = [], []

def hook(m, addr, length, name):
    if name == 'sub_824803A8':
        assert reg(3)==heap
        request = reg(5)
        b = 0x1010000+len(blocks)*0x10000
        blocks.append(request)
        if request < 1800:
            # Provide one exact-fit entry for the real small allocation logic.
            count = (request+31)>>4
            head = heap+(count+48)*8
            put(head,b+8)
            put(head+4,b+8)
            put(b+8,head)
            put(b+12,head)
            put(b,count<<16)
            return
        # Large decoder buffers would need the guest page allocator.
        assert request==65536+19
        reg(3,b+16)
    elif 'ResolveIndirectFunction' in name:
        target=m.reg_read(UC_ARM64_REG_X0)
        assert target==0x825c6fe8, f'Unexpected call to {target:08X} at LR={reg(32):08X}, r27={reg(27):08X}'
        m.reg_write(UC_ARM64_REG_X0,symbols['sub_825C6FE8'])
    elif name.startswith('__imp__Rtl'):
        reg(3,0)
    else:
        stages.append(name)
        assert reg(27)==0x1030020 and reg(26)==0x1050020
        assert reg(3)=={'sub_8805A310':reg(27),'sub_88059118':reg(26),'sub_88058310':reg(21)}[name]
        if name=='sub_88058310':
            m.emu_stop()
        return
    m.reg_write(UC_ARM64_REG_PC,m.reg_read(UC_ARM64_REG_LR))

for name,addr in symbols.items():
    if name.startswith('__imp__Rtl') or 'ResolveIndirectFunction' in name or name in (
            'sub_824803A8','sub_8805A310','sub_88059118','sub_88058310'):
        m.hook_add(UC_HOOK_CODE,hook,name,begin=addr,end=addr)
for n,v in [(1,0x70020000),(3,0x1300000),(4,0x1310000),(5,0x1320000),(6,1),(7,2),(8,0x1330000)]:
    reg(n,v)
for n,v in [(UC_ARM64_REG_SP,stack),(UC_ARM64_REG_LR,stop),
            (UC_ARM64_REG_X0,ctx),(UC_ARM64_REG_X1,ram)]:
    m.reg_write(n,v)
m.emu_start(symbols['sub_88055CF0'],stop,count=1000000)
assert stages==['sub_8805A310','sub_88059118','sub_88058310'],stages
assert blocks==[315,363,699,683,571,395,65555,65555],blocks
print('PASS: six movie objects survived game allocation, both stream initializers returned successfully')
