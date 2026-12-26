"""Verify Ounce's ARM64 NEON shader register path and fast memory aliases."""
from pathlib import Path
import random,sys
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM
from unicorn.arm64_const import UC_CPU_ARM64_MAX,UC_ARM64_REG_PC,UC_ARM64_REG_LR,UC_ARM64_REG_SP,UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2
base=Path(sys.argv[1])
symbols={k:int(a,16) for row in (base/'probe.sym').read_text().splitlines()
         if len(t:=row.split())==3 for a,_,k in [t]}
m=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
m.ctl_set_cpu_model(UC_CPU_ARM64_MAX)
m.mem_map(0x100000,0x200000)
m.mem_write(0x100000,(base/'probe.bin').read_bytes())
def invoke(name,a=0,b=0,c=0):
    m.reg_write(UC_ARM64_REG_X0,a);m.reg_write(UC_ARM64_REG_X1,b);m.reg_write(UC_ARM64_REG_X2,c)
    m.reg_write(UC_ARM64_REG_LR,0x2ff000);m.reg_write(UC_ARM64_REG_SP,0x2ffff0)
    m.emu_start(symbols[name],0x2ff000,count=60000)
    assert m.reg_read(UC_ARM64_REG_PC)==0x2ff000,name
    return m.reg_read(UC_ARM64_REG_X0)
rng=random.Random(38)
for i in range(256):
    for offset in (0,1,4095,4096,0xffefff,0xfff000,0xfff001,0xffffff,rng.randrange(0x1000000)):
        a=(i<<24)+offset
        if a<0x7f000000: want=a
        elif a<0x80000000: want=0x100000000+(a&0xffffff)
        elif a<0xa0000000: want=a&0xefffffff
        else:want=0x100000000+((a+(0x1000 if a>=0xe0000000 else 0))&0x1fffffff)
        assert invoke('read_at',a)==want
        assert invoke('write_at',a)==want
print('PASS: ARM64 loads and monitored stores in all 256 regions including the last biased page')
for n in list(range(129))+[255,256,257,511,512,513,1023,1024,1025,2047,2048]:
    for unaligned in range(4):
        src=0x200000+4*unaligned
        dest=0x210010+4*(3-unaligned)
        inp=rng.randbytes(4*n)
        out=b''.join(inp[i:i+4][::-1] for i in range(0,len(inp),4))
        m.mem_write(src,inp)
        sentinel=bytes([0xa5])*8
        m.mem_write(dest-8,sentinel+out+sentinel)
        assert not invoke('upload_registers',dest,src,n)
        if n:
            for k in {0,n*4-1,rng.randrange(n*4)}:
                m.mem_write(dest+k,bytes([out[k]^0x40]))
                assert invoke('upload_registers',dest,src,n)==1
                assert m.mem_read(dest-8,4*n+16)==sentinel+out+sentinel
            assert not invoke('upload_registers',dest,src,n)
        assert not invoke('pm4_track',dest,src,n)
        if n:
            for k in {0,n*4-1,rng.randrange(n*4)}:
                m.mem_write(dest+k,bytes([out[k]^0x04]))
                assert invoke('pm4_track',dest,src,n)==1
                assert m.mem_read(dest-8,4*n+16)==sentinel+out+sentinel
            m.mem_write(dest,bytes([0xcc])*(4*n))
            assert not invoke('pm4_plain',dest,src,n)
            assert m.mem_read(dest-8,4*n+16)==sentinel+out+sentinel
print('PASS: native PM4 plain and tracked ARM64 packets, guarded buffers and changes in all four SIMD lanes')
print('PASS: NEON uploads from 0 to 2048 words, alignment, byte order, changed lanes and guard bytes')
import struct
trials=0
for n in [*range(33),41,95,127,128,129,256,257,511,512,999,1024]:
    for width,order in [(2,0),(2,1),(4,0),(4,1),(4,2),(4,3)]:
        for mode in range(4):
            restart=mode!=0
            off=[0,1,0xff0000,0xffffff][mode]
            marker=rng.randrange(1<<16)
            raw=bytearray()
            result=[]
            for i in range(n):
                value=marker if mode==3 or i%7==5 else rng.getrandbits(8*width)
                little=value.to_bytes(width,'little')
                if order==1:
                    little=b''.join(little[j:j+2][::-1] for j in range(0,width,2))
                elif order==2: little=little[::-1]
                elif order==3: little=little[2:]+little[:2]
                raw.extend(little)
                v=value&0xffffff
                result.append(0xffffffff if restart and v==marker else (v+off)&0xffffff)
            out=struct.pack('<'+'I'*n,*result)
            good=[v for v in result if v!=0xffffffff]
            bounds=(min(good,default=0xffffffff)<<32)|max(good,default=0)
            dest=0x222010
            # End-of-mapping source catches loads past the last index.
            src=0x310000-len(raw)
            m.mem_map(0x30e000,8192)
            if n: m.mem_write(src,bytes(raw))
            m.mem_write(dest-8,sentinel+b'\xcd'*len(out)+sentinel)
            m.mem_write(0x221000,struct.pack('<6I',n,width==4,order,off,restart,marker))
            got=invoke('expand_indices',dest,src,0x221000)
            m.mem_unmap(0x30e000,8192)
            assert got==bounds,(n,width,order,off,hex(got),hex(bounds))
            assert m.mem_read(dest-8,len(out)+16)==sentinel+out+sentinel
            trials+=1
for flags in range(32):
    for bias in (0,1,37,0x7fffff,0xff0000,0xff0001,0xffffff):
        for first,low in [(0,0),(17,33),(10000000,42),(0,0xffff)]:
            v=invoke('draw_offset',flags|(low<<16),first,bias)&0xffffffff
            if flags&7 or (flags>>3)>=2 or bias>0xff0000:
                assert v==0x80000000
            else:
                for i in [low,0xffff,rng.randint(low,0xffff)]:
                    assert (i+v)&0xffffffff==((i+bias)&0xffffff)+first-(low+bias)
print(f'PASS: ARM64 {trials} index streams and 896 draw offsets, restart, endian, bounds, wrap and tails')
