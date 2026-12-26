"""Check generated call boundaries and exercise nested local/shared register handoffs."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from guest_abi import MARKER, protect

def group(regs, target):
    return ''.join(f'\tctx.{r} = {r};\n' for r in regs) + f'\t{target}(ctx, base);\n' + ''.join(
        f'\t{r} = ctx.{r};\n' for r in regs)

def rejects(code):
    try:
        protect(code)
    except ValueError:
        return
    raise AssertionError('accepted malformed transfer')

io=group(['r24','r27','r30','r31'],'sub_824153F8')
other=group(['r14','r31'],'sub_82345678')
assert protect('ctx.r3 = temp;\n')[1]==0
assert protect(io+other)[1]==2
rejects(io.replace('r31 = ctx.r31;', ''))
rejects(io.replace('r27 = ctx.r27;', 'r27 = ctx.r31;'))
rejects(io.replace('sub_824153F8(ctx, base);',''))
rejects(group(['r30','r30'],'sub_824153F8'))
rejects(protect(other)[0])

# In the helper the values from the local registers must be visible, and
# deliberate helper results must reach *those* locals before restoring ctx.
code=r"""
#include <cassert>
#include <cstdint>
struct Context { uint64_t r3,r14,r24,r27,r30,r31; };
void sub_82345678(Context& ctx,int* base) {
    assert(ctx.r14==14 && ctx.r31==3131);
    ctx.r14=99;
    ctx.r31=32;
    ctx.r3=7;
    ++*base;
}
void sub_824153F8(Context& ctx,int* base) {
    assert(ctx.r24==24 && ctx.r27==27 && ctx.r30==30 && ctx.r31==31);
    uint64_t r14=14,r31=3131;
""" + protect(other)[0] + r"""
    assert(ctx.r14==114 && ctx.r31==31);
    assert(r14==99 && r31==32);
    ctx.r30=33;
    ctx.r31=34;
}
int main(){
    Context ctx{0,114,124,127,130,131};
    uint64_t r24=24,r27=27,r30=30,r31=31;
    int count=0;
    int* base=&count;
""" + protect(io)[0] + r"""
    assert(ctx.r3==7 && count==1);
    assert(ctx.r14==114 && ctx.r24==124 && ctx.r27==127 && ctx.r30==130 && ctx.r31==131);
    assert(r24==24 && r27==27 && r30==33 && r31==34);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    binary=Path(tmp)/'check'
    subprocess.run(['g++','-x','c++','-std=c++20','-O2','-','-o',str(binary)],
                   input=code,text=True,check=True)
    subprocess.run([str(binary)],check=True)
print('PASS: nested register values, helper results, memory side effects and malformed input')

if len(sys.argv)>1:
    d=Path(sys.argv[1])
    count=files=slots=0
    for src in sorted(d.glob('*_recomp.*.cpp')):
        text=src.read_text()
        if MARKER not in text:continue
        assert src.with_suffix('.o').stat().st_mtime_ns >=src.stat().st_mtime_ns,src
        files+=1
        for part in text.split(MARKER)[1:]:
            block=part.split('\n\t}',1)[0]
            before=re.findall(r'const auto fh2_outer_(r\d+) = ctx\.\1;',block)
            write=re.findall(r'ctx\.(r\d+) = \1;',block)
            read=re.findall(r'\b(r\d+) = ctx\.\1;',block)
            after=re.findall(r'ctx\.(r\d+) = fh2_outer_\1;',block)
            assert before and before==write==read==after,(src,before,write,read,after)
            assert block.count('(ctx, base);')==1
            slots+=len(write)
            count+=1
    assert (files,count)==(71,102),(files,count)
    print(f'PASS: {slots} matched saves and restores at {count} calls in {files} recompiled files')
