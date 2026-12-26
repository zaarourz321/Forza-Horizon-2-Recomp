"""Apply local optimizations to the title's translated color pipeline.
Use the user's generated source directly. Never ship a second hand-written
approximation of the display curve or alter the upload paths.
"""
from pathlib import Path
import re
def emit(console):
    folder=Path('gen/default' if console else 'app/generated/default')
    def routine(unit,addr):
        src=(folder/f'forzahorizon2_recomp.{unit}.cpp').read_text(encoding='utf-8-sig')
        header=f'DEFINE_REX_FUNC(sub_{addr})'
        lo=src.index(header)
        return src[lo:src.index('\n}',lo)+2].replace(header,f'REX_HOOK_RAW(sub_{addr})').replace('REX_FUNC_PROLOGUE();','')
    def sub(body,old,new):
        assert body.count(old)==1,(old,body.count(old))
        return body.replace(old,new)
    curve=routine(229,'82DAF5A0')
    curve=sub(curve,'// mflr r12','fh2tone::Probe ramp(base,ctx);\n\t// mflr r12')
    # Carry only the 16-bit curve before the independently varying offset.
    # Retain the last original iteration to preserve volatile register state.
    curve=sub(curve,'loc_82DAF63C:','''    if (fh2tone::stackRange(ctx.r1.u32,3328) &&
        ramp.restore(base+ctx.r1.u32+128,ctx,r27.u32)) {
      r29.u64=127;
      r28.s64+=508;
    }
loc_82DAF63C:''')
    a='// add r11,r11,r27'
    curve=sub(curve,a,'''ramp.sample(r29.u32,ctx.r11.u16);
    '''+a)
    curve=sub(curve,'loc_82DAF714:','''    ramp.commit();
    if (fh2tone::stackRange(ctx.r1.u32,3328)) {
      if(!ramp.restored) fh2tone::slopes(base+ctx.r1.u32+128);
      ctr.u64=1;
      ctx.r11.s64+=504;
    }
loc_82DAF714:''')
    # Only combine the loop with disjoint, contiguous ordinary guest arrays.
    table=routine(193,'82B79730')
    a='loc_82B79768:'
    table=sub(table,a,'''    if (fh2tone::transform(base,ctx.r7.u32,r30.u32,ctx.r5.u32)) {
      ctx.r6.u64=1;
      ctx.r7.u64+=508;
      ctx.r8.u64+=508;
    }
'''+a)
    apply=routine(33,'82B744E0')
    a='loc_82B74518:'
    apply=sub(apply,a,'''    // Match case only. A difference runs the game's original upload,
    // including its dirty flags, copy and any pending device callbacks.
    if (fh2tone::same(base,ctx.r11.u32,ctx.r10.u32)) {
      ctx.r7.u64=base[ctx.r11.u32+1535];
      ctx.r9.u64=0;
      ctx.r11.s64+=1536;
      ctx.r10.s64+=1536;
      goto loc_82B74538;
    }
'''+a)
    # Some SDK builds already have a diagnostic hook on the device upload.
    # Keep that hook intact. Only this ramp calls the specialized copy.
    apply=sub(apply,'REX_HOOK_RAW(sub_82B744E0)','static void FH2ApplyCurve(PPCContext& ctx,uint8_t* base)')
    curve=sub(curve,'sub_82B744E0(ctx, base);','FH2ApplyCurve(ctx, base);')
    code='\n\n'.join((table,apply,curve))
    intro='\n#include "fh2_gamma.h"\n'
    for token in sorted(set(re.findall(r'\b((?:sub_|__imp__)\w+)\(ctx, base\)',code))):
        intro+=f'REX_EXTERN({token});\n'
    if console:
        pos='fh2mem::offset(uint32_t(a))'
    else:
        pos='(uint32_t(a)+(uint64_t(uint32_t(a)>=0xe0000000u)<<12))' if __import__('sys').platform=='win32' else 'uint32_t(a)'
    for width in [8,16,32,64]:
        t=f'uint{width}_t'
        v=f'(*(volatile {t}*)(base+{pos}))'
        if width>8: v=f'__builtin_bswap{width}({v})'
        store='fh2mem::store<'+str(width//8)+'>(base,uint32_t(a))' if console else 'base+'+pos
        val=f'__builtin_bswap{width}({t}(b))' if width>8 else 'uint8_t(b)'
        intro+=f'#define FH2_TONE_R{width}(a) {v}\n#define FH2_TONE_W{width}(a,b) (*(volatile {t}*)({store}) = {val})\n'
    code=code.replace('REX_LOAD_U','FH2_TONE_R').replace('REX_STORE_U','FH2_TONE_W')
    assert not re.search(r'\bREX_(?:LOAD|STORE)',code)
    return intro+code+'\n'
