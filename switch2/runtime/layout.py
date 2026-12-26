"""Place frequently visited translated routines together in the relocatable object.
Keep the platform linker script, boot sequence and all guest entry points unchanged.
Only the list of IDs is needed for a clean build. No live profiling on the console.
"""
from collections import Counter
from pathlib import Path
import argparse,json,re,subprocess as sp
from collections import defaultdict

def generate(profile,out):
    data=json.loads(profile.read_text())['cpu']
    # Capped ticks avoid over-ranking host preemption and sleeps. Weight
    # frequency too so tiny common leaf routines stay near their callers.
    weights={int(k,16):v[2]+24*v[0] for k,v in data.items() if re.fullmatch('[0-9A-Fa-f]{8}',k) and v[0]>=4}
    pc=sorted(weights,key=lambda k:(-weights[k],k))[:2304]
    # The capture discounts time in explicit waits. Keep them close to the
    # rest of the render loop despite not being high on the sampling list.
    pc+= [k for k in [0x82451780,0x82B72A90,0x82DAF5A0,0x82B79730,0x82445C78] if k not in pc]
    for k in pc:weights.setdefault(k,100000)
    groups=defaultdict(list)
    # Split by popularity first so a giant block of cold call targets does
    # not dilute the locality of the hottest 100. Then keep near PC groups.
    for i,p in enumerate(pc):
        rank=0 if i<96 else 1 if i<512 else 2 if i<1200 else 3
        groups[rank,p>>14].append(p)
    order=[]
    for g in sorted(groups,key=lambda g:(g[0],-sum(weights[p] for p in groups[g]),g[1])):
        order.extend(sorted(groups[g]))
    assert len(order)==len(set(order)) and len(order)>1600
    out.write_text(''.join(f'{x:08X}\n' for x in order),encoding='ascii')
    print('routine order:',len(order),'sample coverage %.2f%%'%(100*sum(weights[k] for k in order)/sum(weights.values())))

def symbols(obj):
    raw=sp.check_output(['aarch64-none-elf-nm','-gS','--defined-only',obj],text=True)
    return Counter(tuple(r.split()[1:]) for r in raw.splitlines() if r.strip())

def layout(ids):
    src=Path('guest/default.o')
    dst=Path('guest/drive.o')
    assert src.is_file() and src.stat().st_size>100000000
    lines=ids.read_text(encoding='ascii').splitlines()
    assert len(lines)==len(set(lines)) and all(re.fullmatch(r'[0-9A-F]{8}',p) for p in lines)
    raw=sp.check_output(['aarch64-none-elf-readelf','-SW',src],text=True)
    present=set(re.findall(r'\.text\.__imp__sub_([0-9A-F]{8})\s+PROGBITS',raw))
    hot=[x for x in lines if x in present]
    assert len(hot)>len(lines)*0.86,(len(hot),len(lines))
    generated=dst.with_suffix('.ld')
    script='SECTIONS {\n .text.fh2drive : ALIGN(64) {\n'
    script+=''.join(' *(.text.__imp__sub_'+x+')\n' for x in hot)
    script+=' }\n}\n'
    generated.write_text(script)
    tmp=dst.with_suffix('.tmp')
    sp.run(['aarch64-none-elf-ld','-r','-T',generated,src,'-o',tmp],check=True)
    srcsymbols=symbols(src);out=symbols(tmp)
    assert srcsymbols==out,(list((srcsymbols-out).items())[:3],list((out-srcsymbols).items())[:3])
    tmp.replace(dst)
    print('ordered',len(hot),'of',len(lines),'profiled functions,',sum(out.values()),'global symbols and sizes unchanged')

def measure(ids,old,new):
    def extract(path):
        raw=sp.check_output(['aarch64-none-elf-nm','-S','--defined-only',path],text=True)
        loc={}
        for row in raw.splitlines():
            s=row.split()
            if len(s)==4 and s[3].startswith('sub_') and s[2] in ('T','W'):
                loc[s[3][4:]]=(int(s[0],16),int(s[1],16))
        return loc
    a,b=extract(old),extract(new)
    lines=[x for x in ids.read_text().splitlines() if x in a and x in b]
    for n in (96,512,1200,len(lines)):
        def count(loc):
            pages=set()
            for k in lines[:n]:
                p,size=loc[k]
                pages.update(range(p//4096,(p+size-1)//4096+1))
            return len(pages)
        print('first',n,'hot routines use',count(a),'->',count(b),'unique 4 KiB pages including full routine extents')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--generate',type=Path)
    ap.add_argument('--compare',nargs=2,type=Path)
    ap.add_argument('--file',type=Path,default=Path(__file__).with_name('drive_order.txt'))
    p=ap.parse_args()
    if p.generate:generate(p.generate,p.file)
    elif p.compare:measure(p.file,*p.compare)
    else:layout(p.file)
