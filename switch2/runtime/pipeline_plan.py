"""Extract draw *descriptions* for first-launch prewarm, never driver data.

Input comes from a local FH2 test with the same translated shader library.
All shader identities must match. Only the fixed-width NFPL records make it
into the executable. Never copy the PC's NFPC or GPU binaries to the console.
"""
from pathlib import Path
from struct import Struct, pack, unpack_from, iter_unpack
import argparse, hashlib, zlib

root=Path(__file__).resolve().parent
entry=Struct('<22IQQII80I')
assert entry.size==432
def require(cond,desc):
    if not cond:
        raise ValueError(desc)

def shaders(path):
    data=path.read_bytes()
    signature,version,count,hash64=unpack_from('<8sIIQ',data)
    require(signature==b'NFSSPV\0\0' and version==1 and 0<count<=16384,'shader header')
    result=[0]
    offset=24
    for _ in range(count):
        size,words,expected=unpack_from('<IIQ',data,offset)
        require(size>=24 and words>=5,'shader size')
        offset+=16+size+words*4
        result.append(expected)
    require(offset==len(data),'shader packet')
    return result

def records(data,ids=None):
    sig,v,size,n=unpack_from('<4sIII',data)
    require((sig,v,size)==(b'NFPL',1,entry.size) and 0<n<=4096 and len(data)==16+n*size,'description header')
    for j in range(n):
        off=16+j*size
        r=entry.unpack_from(data,off)
        require(0<r[0]<=16384 and r[1]<=16384 and r[22] and (bool(r[1])==bool(r[23])),'stage IDs')
        if ids:
            require(r[0]<len(ids) and r[1]<len(ids) and r[22]==ids[r[0]] and r[23]==ids[r[1]],'shader mismatch')
        require(not any(r[18:22]),'expected one sample and static pipeline state')
        require(0<=r[4]<=10 and all(k<185 for k in r[6:11]),'fixed state')
        require(r[24]<=16 and r[25]<=16,'input extent')
        locations=set()
        for k in range(r[24]):
            loc,binding,fmt,offset=r[26+4*k:30+4*k]
            require(loc not in locations and loc<32 and binding<r[25] and 0<fmt<185 and offset<2048,'attribute range')
            locations.add(loc)
        require(all(x<=2048 for x in r[90:90+r[25]]),'vertex stride')
        require(not any(r[26+4*r[24]:90]) and not any(r[90+r[25]:]),'nonempty padding')
        yield data[off:off+size]

def extract(paths,shader_file,limit=384,previous=None):
    ids=shaders(shader_file)
    unique={}
    if previous is not None:
        baseline=zlib.decompress(previous.read_bytes())
        for row in records(baseline,ids):
            unique.setdefault(row[:88],row)
        require(len(unique)<=limit,'existing plan exceeds limit')
    for p in paths:
        with p.open('rb') as f:
            sig,v,n,device=unpack_from('<4sIQQ',f.read(24))
            require((sig,v)==(b'NFPC',1) and n<=16+4096*entry.size and
                    p.stat().st_size==24+n+device,'cache header')
            for record in records(f.read(n),ids):
                # Canonical storage only. At load the device supplies its
                # actual depth format before computing the pipeline key.
                if unpack_from('<I',record,40)[0]==130:
                    record=record[:40]+pack('<I',129)+record[44:]
                unique.setdefault(record[:88],record)
            # Do not read the trailing GPU binary.
    data=list(unique.values())[:limit]
    require(len(data) and len(data)<=384,'plan count')
    return pack('<4sIII',b'NFPL',1,entry.size,len(data))+b''.join(data)

def stage(dst):
    src=root/'first_drive.nfpl.z'
    if src.exists():
        plan=zlib.decompress(src.read_bytes())
        rows=list(records(plan))
        require(len(rows)<=384,'plan count')
        words=[f'0x{v:08x}' if v else '0' for v, in iter_unpack('<I',plan)]
        body='\n'.join('  '+','.join(words[i:i+16])+',' for i in range(0,len(words),16))
        text='alignas(8) static constexpr uint32_t kFH2Plan[] = {\n'+body+'\n};\n'
    else:
        text='static constexpr uint32_t kFH2Plan[4]={};\n'
    out=dst/'fh2_plan.inc'
    text=text.encode()
    if not out.exists() or out.read_bytes()!=text: out.write_bytes(text)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('shaders',type=Path)
    parser.add_argument('cache',type=Path,nargs='+')
    parser.add_argument('--output',type=Path,default=root/'first_drive.nfpl.z')
    parser.add_argument('--include',type=Path,help='Retain recipes in an existing compressed plan first')
    args=parser.parse_args()
    plan=extract(args.cache,args.shaders,previous=args.include)
    compressed=zlib.compress(plan,9)
    require(zlib.decompress(compressed)==plan,'compression')
    args.output.write_bytes(compressed)
    print(f'{len(list(records(plan)))} records, {len(compressed)} bytes, SHA-256 {hashlib.sha256(plan).hexdigest()}')
