"""Minimize the per-pair raster interface on both pipeline creation paths."""
from uniforms import apply


def draws(s):
    return apply(s,
        ('#include "fh2_materials.h"', '#include "fh2_materials.h"\n#include "fh2_link.h"'),
        ('REXCVAR_DEFINE_BOOL(fh2_materials,', '''REXCVAR_DEFINE_BOOL(fh2_link_stages,true,"FH2","Trim unused shader interpolators")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(fh2_materials,'''),
        ('    for (auto& [entrada, modulo] : modulos_) {',
         '''    for(auto& [key,module]:linked_) if(module) dfn_.vkDestroyShaderModule(device_,module,nullptr);
    linked_.clear();
    for (auto& [entrada, modulo] : modulos_) {'''),
        ('  VkShaderModule ModuloDe(const EntradaShader& entrada) {',
         '''  std::unordered_map<uint64_t,VkShaderModule> linked_;
  // The precompiler and the command decoder have separate, independently
  // owned module tables. Pipeline keys already include the exact shader pair.
  template<class Normal>
  VkShaderModule MatchedVertex(const ClavePipeline& key,const EntradaShader& vertex,
      const EntradaShader* pixel,std::unordered_map<uint64_t,VkShaderModule>& modules,Normal normal) {
    if(!REXCVAR_GET(fh2_link_stages) ||
       (key.especializacion&(kSpecResplandorNatural|kSpecResplandorSuave)) ||
       (key.ps && (!pixel || !pixel->shader))) return normal(vertex);
    const uint32_t mask=key.ps ? fh2link::inputs(pixel->shader->spirv) : 0u;
    if(mask==fh2link::all) return normal(vertex);
    const uint64_t id=(1ull<<63) | (uint64_t(mask)<<32) | vertex.numero;
    auto [it,fresh]=modules.try_emplace(id,VK_NULL_HANDLE);
    if(fresh) {
      const auto spv=fh2link::link(vertex.shader->spirv,mask);
      VkShaderModule result=VK_NULL_HANDLE;
      if(!spv.empty() && CrearModulo(spv.data(),spv.size()*sizeof(uint32_t),&result)==VK_SUCCESS)
        it->second=result;
    }
    if(auto result=it->second) return result;
    return normal(vertex);
  }

  VkShaderModule ModuloDe(const EntradaShader& entrada) {'''),
        ('    const VkShaderModule vs = ModuloDe(*p.vs);',
         '''    const VkShaderModule vs = MatchedVertex(clave,*p.vs,p.ps,linked_,
        [this](const EntradaShader& v){return ModuloDe(v);});'''),
        ('const VkShaderModule modulo_vs = normal(*vs);',
         'const VkShaderModule modulo_vs = MatchedVertex(r.clave,*vs,ps,modulos,normal);'))
