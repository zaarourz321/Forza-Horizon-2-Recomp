"""Exercise the counter and the real Vulkan clear geometry in the linked NRO."""
import hashlib,json,struct,sys
from pathlib import Path
from zipfile import ZipFile
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm64_const import (UC_CPU_ARM64_MAX,UC_ARM64_REG_PC,UC_ARM64_REG_LR,UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X3,UC_ARM64_REG_X4)
p=Path(sys.argv[1])
s=json.loads((p.parent/'test.json').read_text())
if len(sys.argv)>2:
    with ZipFile(sys.argv[2]) as z:image=z.read('switch/FH2/FH2.nro')
else:image=p.read_bytes()
assert hashlib.sha256(image).hexdigest()==json.loads((p.parent/'audit.json').read_text())['sha256']
length=struct.unpack_from('<I',image,24)[0]
bss=struct.unpack_from('<I',image,56)[0]
m=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
m.ctl_set_cpu_model(UC_CPU_ARM64_MAX)
m.mem_map(0,(length+bss+4095)&~4095)
m.mem_write(0,image[:length])
del image
stop,clear,sp=0x50000000,0x50000100,0x5001fff0
m.mem_map(stop,0x20000)
args=(UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X3,UC_ARM64_REG_X4)
def get(symbol):return int.from_bytes(m.mem_read(s[symbol],8),'little')
def invoke(name,*values):
    for r,v in zip(args,values):m.reg_write(r,v&0xffffffffffffffff)
    m.reg_write(UC_ARM64_REG_LR,stop)
    m.reg_write(UC_ARM64_REG_SP,sp)
    m.emu_start(s[name],stop,count=40000)
    assert m.reg_read(UC_ARM64_REG_PC)==stop,(name,hex(m.reg_read(UC_ARM64_REG_PC)))
    assert m.reg_read(UC_ARM64_REG_SP)==sp
    return m.reg_read(UC_ARM64_REG_X0)&0xffffffff
calls=[]
def capture(u,addr,size,user):
    buf,n,ink,count,rects=[u.reg_read(r) for r in args]
    assert buf==0x1234 and n==1 and 0<count<=60
    aspect,attachment,r,g,b,a=struct.unpack('<IIffff',u.mem_read(ink,24))
    assert aspect==1 and not attachment and a==1.
    if calls: assert g==1 and b>0.8 and r<.4
    else:assert g<.1
    calls.append(list(struct.iter_unpack('<iiIIII',u.mem_read(rects,24*count))))
    u.reg_write(UC_ARM64_REG_PC,u.reg_read(UC_ARM64_REG_LR))
m.hook_add(UC_HOOK_CODE,capture,begin=clear,end=clear)
def draw(value,w=1280,h=720,show=True):
    calls.clear()
    invoke('FH2DrawFPS',0x1234,clear,w,h,value)
    if not show:
        assert not calls
        return
    assert len(calls)==2 and len(calls[0])==1
    x,y,pw,ph,base,layers=calls[0][0]
    assert 0<x<x+pw<=w and 0<y<y+ph<=h and base==0 and layers==1
    grid=set()
    for left,top,ww,hh,layer,count in calls[1]:
        assert layer==0 and count==1 and x<left<left+ww<x+pw and y<top<top+hh<y+ph
        for row in range(top,top+hh):
            for col in range(left,left+ww):
                assert (col,row) not in grid
                grid.add((col,row))
    # Sample the rendered cells, including the lower-height FPS legend.
    unit=ph//9
    nums='--' if value<0 else str(value).zfill(2)
    shapes={'0':'75557','1':'26227','2':'71747','3':'71717','4':'55711',
            '5':'74717','6':'74757','7':'71111','8':'75757','9':'75717',
            '-':'00700','F':'74644','P':'75744','S':'74717'}
    def verify(char,l,t,u):
        pattern=''.join(str(sum((4>>c) for c in range(3) if (l+c*u+u//2,t+i*u+u//2) in grid)) for i in range(5))
        assert pattern==shapes[char],(value,pattern,shapes[char])
    for i,char in enumerate(nums):verify(char,x+2*unit+i*4*unit,y+2*unit,unit)
    for i,char in enumerate('FPS'):verify(char,x+(3+4*len(nums))*unit+i*4*(unit-1),y+2*unit+2,unit-1)

# First a blank UI, then 18 new frames per second with two repeat
# presentations per frame plus a paint with no active output. The sequence
# also jumps to simulate output mailbox drops. FPS must stay at 18.
def accepted(seq,t):return invoke('FH2FrameAccepted',seq,t)
assert accepted(0,0)==0xffffffff
draw(-1)
assert accepted(1,1)==0xffffffff
t=1
seq=1
for hz in (18,19,24,27,30,60,120):
    for j in range(1,hz+1):
        seq+=3
        ti=t+j*1000000//hz
        rate=accepted(seq,ti)
        assert accepted(seq,ti+1)==rate
        assert accepted(0,ti+2)==rate
        assert accepted(seq,ti+3)==rate
    t+=1000000
    assert rate==hz,(hz,rate)
    draw(rate)
assert get('_ZN7fh2perf9deliveredE')==1+18+19+24+27+30+60+120
assert get('_ZN7fh2perf10slowFramesE')==18+19
assert get('_ZN7fh2perf10longFramesE')==0
assert accepted(seq,t+1000000)==0
assert accepted(seq+1,t+1100000)==0
assert get('_ZN7fh2perf10longFramesE')==1
hist=struct.unpack('<514I',m.mem_read(s['_ZN7fh2perf6pacingE'],514*4))
assert sum(hist)==18+19+24+27+30+60+120+1
assert hist[67]==60 and hist[34]==120 and hist[513]==1
draw(0)
for hz in range(10):draw(hz*11,1920,1080)
draw(120,640,360)
draw(30,100,75,False)
m.mem_write(s['_ZN7fh2perf7visibleE'],b'\0')
draw(30,1280,720,False)
print('PASS: linked ARM64 FPS meter and glyphs at 360p/720p/1080p, repeated UI frames, gaps, stalls and hidden HUD')
