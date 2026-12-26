"""Two most recent complete sampler bindings per shader set, scoped to a frame."""
from uniforms import apply


def header(s):
    return apply(s,('  fh2formats::Guard formatGuard{};',
                    '  fh2formats::Guard formatGuard{};\n  uint16_t materialSlots{};'))


def shaders(s):
    return apply(s,('    const auto key=e.shader->huella;',
     '''    if(!e.vertices && e.samplers.size()>=3 && e.samplers.size()<=16) {
      for(const auto& slot:e.samplers) {
        if(slot.registro>=16 || (e.materialSlots&(1u<<slot.registro))) {e.materialSlots=0;break;}
        e.materialSlots|=1u<<slot.registro;
      }
    }
    const auto key=e.shader->huella;'''))


def draws(s):
    a=s.index('    for (const SamplerShader& sampler :',s.index('    bool lee_reflejo = false;'))
    b=s.index('    if (composicion_sin_desenfoque) {',a)
    body=s[a:b]
    assert 'samplerPairs_.find' in body and 'PrepararTextura' in body
    # Readback, cubemap and vertex texture paths are intentionally separate.
    body='\n'.join('  '+l if l else '' for l in body.splitlines())
    s=s[:a]+'''    const unsigned materialMask=ps && materials_.enabled && !composicion_sin_desenfoque
        ? ps->materialSlots:0;
    const auto* cached=materialMask
        ? materials_.find(ps,ps->numero,fotograma_,materialMask,r+kRegFetch,lifetime_):nullptr;
    if(cached) {
      cached->value.restore(compartidas);
      lee_reflejo=cached->reflection;
      samplers_preparados_+=ps->samplers.size();
      samplers_cache_+=ps->samplers.size();
      ++material_hits_;
    } else {
'''+body+'''
      if(materialMask && texturas_a_subir_.empty()) {
        materials_.remember(ps,ps->numero,fotograma_,materialMask,r+kRegFetch,lifetime_,
                            cache_samplers_,compartidas,lee_reflejo);
      }
    }
'''+s[b:]
    return apply(s,
      ('#include "fh2_samplers.h"', '#include "fh2_samplers.h"\n#include "fh2_materials.h"'),
      ('REXCVAR_DEFINE_BOOL(fh2_texture_epochs,','''REXCVAR_DEFINE_BOOL(fh2_materials, true, "FH2", "Reuse verified bindings for nearby draws of the same material")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(fh2_texture_epochs,'''),
      ('    lifetime_.enabled=REXCVAR_GET(fh2_texture_epochs);',
       '''    materials_.enabled=REXCVAR_GET(fh2_materials) && !REXCVAR_GET(fh2_nativo_diag_luces);
    lifetime_.enabled=REXCVAR_GET(fh2_texture_epochs);'''),
      ('  fh2sampler::Lifetimes lifetime_;',
       '''  fh2material::Cache materials_;
  uint64_t material_hits_=0;
  fh2sampler::Lifetimes lifetime_;'''),
      ('  void InvalidarImagenes(VkImage a, VkImage b) override {',
       '  void InvalidarImagenes(VkImage a, VkImage b) override {\n    materials_.invalidate();'),
      ('    REXLOG_INFO("[FH2] Vulkan pipelines reused={} ready={} mismatch={}",',
       '''    REXLOG_INFO("[FH2] material bindings restored {}",material_hits_);
    REXLOG_INFO("[FH2] Vulkan pipelines reused={} ready={} mismatch={}",'''))
