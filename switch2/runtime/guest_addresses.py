"""Use the same address translation for generated scalar, MMIO and SIMD operations."""
import re

def stage_simd_reads(d):
    # Only the load intrinsic is unambiguously read-only. Raw stores and
    # atomic read-modify-write operations must still notify the GPU.
    source='simde_mm_load_si128((simde__m128i*)REX_RAW_ADDR('
    target=source.replace('REX_RAW_ADDR','REX_RAW_READ')
    loads=0
    for path in sorted(d.glob('*_recomp.*.cpp')):
        data=path.read_text()
        if source in data:
            data=data.replace(source,target)
            path.write_text(data)
        loads+=data.count(target)
    if d.name=='default' and not loads:
        raise ValueError('No translated SIMD loads found')
    print(f'{d.name}: {loads} direct SIMD reads',flush=True)

def translate(s, module='default'):
    if module in ('xmediafacade_default', 'speechfacade_default'):
        # Local calls already agree on register storage. Only calls leaving
        # the facade can reach the main image's local-register translation.
        assert '#define REX_CONFIG_NON_VOLATILE_AS_LOCAL' not in s
        marker='#define REX_CALL_INDIRECT_FUNC(x)'
        outside='      rex_indirect_func_ = nullptr;'
        assert s.count(marker)==1 and s.count(outside)==1
        s=s.replace(marker, 'extern "C" void FH2CallExternal(PPCContext&, uint8_t*, PPCFunc*);\n'+marker)
        s=s.replace(outside, ' \\\n'.join([
            '      ctx.last_indirect_target = rex_indirect_target_;',
            '      rex_indirect_func_ = rex::runtime::ResolveIndirectFunction(rex_indirect_target_);',
            '      FH2CallExternal(ctx, base, rex_indirect_func_);',
            '      break;']))
    i=s.index('#define REX_RAW_ADDR(')
    j=s.index('#define REX_CALL_FUNC(',i)
    a=s[i:j]
    def emit(m):
        line=m.string[m.string.rfind('\n',0,m.start())+1:m.start()]
        arg=m[1]
        store=re.search(r'volatile u(8|16|32|64)',line)
        if 'REX_STORE_' in line or arg=='_mmio_addr':
            return 'fh2mem::store<%d>(base,%s)'%(int(store[1])//8,arg)
        if 'REX_RAW_ADDR' in line:
            # The generator uses a single raw-pointer macro for both SIMD loads and stores.
            return 'fh2mem::store<16>(base,%s)'%arg
        return 'base + fh2mem::offset(%s)'%arg
    a=re.sub(r'base \+ (?:\(u32\))?\(?(\w+)\)? \+ REX_PHYS_HOST_OFFSET\(\1\)',emit,a)
    assert 'REX_PHYS_HOST_OFFSET(' not in a and a.count('fh2mem::store<')==9
    return ('#include <fh2_memory.h>\n'+s[:i]+
            '#define REX_RAW_READ(x) (base + fh2mem::offset(x))\n'+a+s[j:])
