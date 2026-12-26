"""Check each guest dispatch table and verify all guest imports in the final NRO."""
from pathlib import Path
import struct,subprocess,hashlib,json,re
out=Path('/out')
nro=Path('build/FH2.nro').read_bytes()
def nm(*args):
    return subprocess.check_output(['aarch64-none-elf-nm',*args],text=True).splitlines()
elf='build/FH2.elf'
assert not nm('-u',elf)
lines=nm('--defined-only',elf)
symbols={p[2]:int(p[0],16) for line in lines if len(p:=line.split())==3}
assert nro[16:20]==b'NRO0' and b'OUN0\x02\0\0\0\x01\0\0\0' in nro[:4096]
u32=lambda a:struct.unpack_from('<I',nro,a)[0]
size=u32(0x18)
assert nro[size:size+4]==b'ASET'
assert b'Forza Horizon 2 - Ounce' in nro[size:]
icon_offset,icon_size=struct.unpack_from('<QQ',nro,size+8)
icon_blob=nro[size+icon_offset:size+icon_offset+icon_size]
assert icon_blob[:2]==b'\xff\xd8' and icon_blob[-2:]==b'\xff\xd9'
assert hashlib.sha256(icon_blob).hexdigest()=='0b942950df9fb30f08336b681e24a3ceeeaa6f0915d7dd404d5ebb9bd4e15214'
nacp_offset,nacp_size=struct.unpack_from('<QQ',nro,size+24)
assert nacp_size>=0x3070 and nro[size+nacp_offset+0x3060:][:6]==b'0.4.8\0'
assert not any(s.startswith('__wrap_') or 'StartProfiler' in s for s in symbols)
for label in (b'Ounce FH2 0.4.8',b'Guest allocation failed',b'Swapchain result',b'Direct RAM ready',
              b'Setup result',b'Loading default.xex',b'OunceVK accepted first present',
              b'Battery reflections',b'Power=%s',b'Dynamic resolution',b'Camera motion',
              b'Frame generation',b'Interpolation state=',b'Advanced row ready',
              b'Roboto Medium\nCopyright 2011 Google Inc.',b'Apache License', b'Jorge Jimenez'):
    assert label in nro[:size],label
assert all(key in symbols for key in ['RexGmInit','RexGmCommit','_ZN6fh2mem6notifyEj','_ZN6fh2mem7watchedE'])
for a,b in [(32,40),(40,48)]:assert u32(a)+u32(a+4)==u32(b)
assert u32(48)+u32(52)==size
assert all(x in symbols for x in ['rex_gpu_create','vkGetInstanceProcAddr','vk_tramp_QueuePresentKHR','rexcrt_SwitchToFiber'])
for key in ['VulkanCommandProcessor9IssueDraw','VulkanCommandProcessor9IssueSwap','SpirvShaderTranslator','SwitchInputDriver','SwitchAudioSystem']:
    assert any(key in x for x in symbols),key
report={'nro_length':len(nro),'sha256':hashlib.sha256(nro).hexdigest(),'modules':{}}
imports=set()
assert all(k in nro[:size] for k in [b'Starting native Vulkan',b'fh2_shaders.nfsp',
    b'Starting Xenos with OunceVK',b'Native draws=',b'fh2_nativo_escala'])
for s in ('CrearSistemaGrafico','DibujosVulkanImpl','Fh2AnotarParcheVs','ShadersNativos'):
    assert any(s in x for x in symbols),s
hooks={'sub_824266B0','sub_82616D90','sub_82D93F28','sub_82BF09D0','sub_82B70280','sub_82B70468','sub_8241ACA0','sub_8248BA70',
       'sub_82478390','sub_8247A868','sub_82417A20','sub_824041C8','sub_82475730',
       'sub_82B72A90','sub_824032E0','sub_82C009E0',
       'sub_823F94A0','sub_82475738','sub_82BF0F48','sub_82BF0FB8','sub_82BF0940',
       'sub_8248A468','sub_823F4E38','sub_8248DF10','sub_8248CA30','sub_825F4E10',
       'sub_825F43E8','sub_8248BB18','sub_8248BD00','sub_82E97350','sub_82EC93F8','sub_82ECD9E8','sub_82ECEB88',
       'sub_82448CA8','sub_82DAF5A0','sub_82B79730','sub_82445C78','sub_83016580',
       'sub_82C08658','sub_824788D8','sub_82943D38','sub_8293E350','sub_829CC1B8','sub_82735E38','sub_82930B90'}
count=0
for source in Path('gen/default').glob('*_recomp.*.cpp'):
    t=source.read_bytes()
    count+=t.count(b'// FH2 nested call frame')
    if b'DEFINE_REX_FUNC(sub_82E8FEA0)' in t:
        body=t.split(b'DEFINE_REX_FUNC(sub_82E8FEA0)',1)[1].split(b'\n}',1)[0]
        assert body.index(b'fh2_outer_r30 = ctx.r30;')<body.index(b'sub_824153F8(ctx, base);')<body.index(b'ctx.r30 = fh2_outer_r30;')
assert count==102,count
simd_loads=0
for source in Path('gen').glob('*/*_recomp.*.cpp'):
    t=source.read_bytes()
    assert b'simde_mm_load_si128((simde__m128i*)REX_RAW_ADDR(' not in t
    assert b'simde_mm_store_si128((simde__m128i*)REX_RAW_READ(' not in t
    simd_loads+=t.count(b'simde_mm_load_si128((simde__m128i*)REX_RAW_READ(')
assert simd_loads==35579,simd_loads
report['direct_simd_reads']=simd_loads
assert all(x in nro[:size] for x in [b'performance.ini',b'FPS +%llds game=',b'World settings  objects=',
                                    b'game:\\media\\audio\\tracks\\Anthem\\AMB_Festival.fsb'])
report['protected_guest_calls']=count
assert b'Effects complete=' in nro[:size]
assert any('PosixConditionBase8Dispatch' in x for x in symbols)
assert all(x in nro[:size] for x in [b'Scene game=', b'Stream manager=', b'cpuPct='])
bound=set()
for name,image in [('default','PPCImageConfig'),('speechfacade_default','SpeechImage'),('xmediafacade_default','XMediaImage')]:
    code,length,base,sz,table,_,registry=struct.unpack_from('<IIIIQQQ',nro,symbols[image])
    assert (0<registry<u32(36))==(image=='PPCImageConfig')
    raw=next(Path('gen',name).glob('*_init.cpp')).read_text()
    mappings=re.findall(r'\{\s*(0x[0-9A-Fa-f]+),\s*(\w+)\s*\}',raw)
    assert len(mappings)>1000
    for i,(addr,sym) in enumerate(mappings):
        address,host=struct.unpack_from('<QQ',nro,table+16*i)
        assert address==int(addr,16) and 0<host<u32(36),(image,i,addr,host)
        if image=='PPCImageConfig' and sym in hooks:
            assert host==symbols[sym] and host!=symbols['__imp__'+sym],sym
            bound.add(sym)
        if sym.startswith('__imp__'):
            assert symbols[sym]==host,(addr,sym)
            imports.add(sym)
    assert struct.unpack_from('<QQ',nro,table+len(mappings)*16)==(0,0)
    report['modules'][name]={'base':hex(base),'mappings':len(mappings)}
assert len(imports)==413,len(imports)
assert bound==hooks,hooks-bound
report['verified_bindings']=len(bound)
assert all(x in nro[:size] for x in [b'isolate-billboard.flag',b'GPU %s display=',b'Stalled VS=',
                                     b'Pcr=%08X hits=',b'wait-memory',b'empty-ring'])
assert all(x in nro[:size] for x in [b'Load +%llds reads=', b'Scene settings  fetch=',
                                     b'game:\\media\\audio\\tracks\\Anthem\\AMB_Amalfi.fsb'])
stubs=set()
for p in Path('sdk/src/kernel').rglob('*.cpp'):
    stubs.update(re.findall(r'^\s*REX_EXPORT_STUB(?:_RETURN)?\((__imp__\w+)',p.read_text(errors='replace'),re.M))
report['linked_imports']=len(imports)
report['explicit_stubs']=len(stubs&imports)
report['other_exports']=len(imports-stubs)
(out/'imports.tsv').write_text('symbol\tNRO offset\tregistered as\n'+''.join(f"{s}\t{symbols[s]:08X}\t{'stub' if s in stubs else 'handler'}\n" for s in sorted(imports)))
(out/'audit.json').write_text(json.dumps(report,indent=2))
print(report)
test=['sub_823F0000','sub_890D38E0','sub_881EFE28','__imp__RtlDowncaseUnicodeChar','__imp__RtlUpcaseUnicodeChar']
test.extend(['FH2DrawFPS','FH2FrameAccepted','_ZN7fh2perf7visibleE','_ZN7fh2perf9deliveredE',
             '_ZN7fh2perf10slowFramesE','_ZN7fh2perf10longFramesE'])
test.extend(['sub_827BCF40','_ZN6fh2mem7watchedE'])
test.append('_ZN8fh2stall5sceneE')
test.extend(['_ZN8fh2stall7effectsE','sub_82E971A0','sub_82E8FEA0','sub_824153F8','sub_827919C8',
             'sub_823F7260','sub_8247DAB0','__imp__NtSetEvent','sub_823F60B0','sub_82F73568',
             '__imp__NtClearEvent','__imp__NtWaitForSingleObjectEx','sub_8247FC98','sub_82E88BC8'])
test.extend(sorted(hooks))
test.append('_ZN7fh2perf6pacingE')
assert b'Pacing samples=' in nro[:size]
assert b'Cost per swap' in nro[:size] and b'Renderer checks' in nro[:size]
assert b'game:\\media\\audio\\tracks\\Anthem\\AMB_Castiglione.fsb' in nro[:size]
test.extend(['__aarch64_read_tp','pow','sub_82DAF468','sub_82B79510',
             'sub_82B744E0','__imp__KeGetCurrentProcessType','_ZN7fh2tone6curvesE'])
test.extend(['FH2BadFeature','__imp__sub_82EC8960'])
test.extend('__imp__'+name for name in sorted(hooks))
test.extend(['_ZN12_GLOBAL__N_1L7OneTileEv','svcWaitForAddress','rex_cp_rptr_waiters','memmove'])
test.extend(['_ZN8fh2stall4waitERSt6atomicIjEjl','_ZN8fh2stall4wakeERSt6atomicIjE',
             '_ZN8fh2stall10frameBegunE','_ZN8fh2stall9frameDoneE','_ZN8fh2stall5pollsE',
             'svcSignalToAddress','svcSleepThread'])
test.extend(['XMediaImage','FH2CallExternal','sub_825C6FE8','sub_824803A8','sub_8241A830',
             'sub_88055CF0','sub_8805A310','sub_88059118','sub_88058310',
             '__imp__RtlInitializeCriticalSection','__imp__RtlEnterCriticalSection',
             '__imp__RtlLeaveCriticalSection','_ZN3rex7runtime23ResolveIndirectFunctionEj'])
test.extend(['RexGmInit','RexGmShutdown','RexGmBase','RexGmSize','RexGmLastResult',
             'RexGmCommit','RexGmWindowToOffset','RexGmAddView','RexGmProtect',
             'RexGmQueryProtect','RexGmCommittedBytes','RexGmShadowFor',
             'FH2BootEvent','pthread_mutex_lock','pthread_mutex_unlock','memset',
             'free','memalign','heapGetFreeSize','heapGetTotalSize','snprintf'])
(out/'test.json').write_text(json.dumps({x:symbols[x] for x in test}))
(out/'FH2.nro').write_bytes(nro)
