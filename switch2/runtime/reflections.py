"""Keep the game's six reflection faces and submit compatible copies together."""
from uniforms import apply


def system(s):
    return apply(s,('''        for (size_t k = 0; k < nivel.size(); ++k) {
          copiar(*nivel[k], true, k + 1 < nivel.size());
        }''','''        auto* group = (caras==6 && pitch==160 && nivel.size()==6 && AsegurarDestinos())
            ? destinos_.get() : nullptr;
        if(group) group->BeginReflectionLevel();
        for (size_t k = 0; k < nivel.size(); ++k) {
          copiar(*nivel[k], true, k + 1 < nivel.size());
        }
        if(group) group->EndReflectionLevel();'''))


def targets(s):
    i=s.index('    VkMemoryBarrier barrera{VK_STRUCTURE_TYPE_MEMORY_BARRIER};',
              s.index('  bool Fh2CopiarConEscala('))
    j=s.index('    ++fh2_copias_escaladas_;',i)
    assert 'vkCmdDispatch' in s[i:j] and 'constantes{{x0, y0}' in s[i:j]
    s=s[:i]+'''    const ReflectionParams params{x0,y0,int32_t(dx),int32_t(dy),int32_t(w),int32_t(h),escala,maximo};
    if(!QueueReflection(origen,destino,pipeline,it->second,params)) {
      if(reflection_.active) FlushReflection();
      DispatchScale(pipeline,fh2_escala_pipeline_layout_,&it->second,params,1);
    }
'''+s[j:]
    s=apply(s,
      ('REXCVAR_DEFINE_BOOL(fh2_nativo_variantes_limpias,', '''REXCVAR_DEFINE_BOOL(fh2_group_reflections, true, "FH2", "Resolve independent cubemap faces together")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(fh2_nativo_variantes_limpias,'''),
      ('  bool Fh2CopiarConEscala(Imagen& origen,',
       '''#include "fh2_reflections.inc"

  bool Fh2CopiarConEscala(Imagen& origen,'''),
      ('    Fh2SoltarReciclaje();\n','    Fh2SoltarReciclaje();\n    DestroyReflection();\n'),
      ('  void Fh2OlvidarSetsEscala() {','  void Fh2OlvidarSetsEscala() {\n    FlushReflection();'),
      ('  bool Fh2TrocarPoolEscala() {','  bool Fh2TrocarPoolEscala() {\n    FlushReflection();'),
      ('    const auto fh2_borrar_ahora = [&](ImagenNativa& imagen) {',
       '''    if(reflection_.count && borrar_color) FlushReflection();
    const auto fh2_borrar_ahora = [&](ImagenNativa& imagen) {'''),
      ('    TrackTransfers(DirectWork(),resuelta.imagen.imagen,VK_NULL_HANDLE);',
       '''    if(reflection_.count) FlushReflection();
    TrackTransfers(DirectWork(),resuelta.imagen.imagen,VK_NULL_HANDLE);'''))
    assert s.count('    TrackTransfers(cmd,origen,destino);')==2
    s=s.replace('    TrackTransfers(cmd,origen,destino);',
                '    if(reflection_.count) FlushReflection();\n    TrackTransfers(cmd,origen,destino);')
    t='if (dfn_.vkEndCommandBuffer(DirectWork()) != VK_SUCCESS) {'
    assert s.count(t)==2
    return s.replace(t,'if(reflection_.count) FlushReflection();\n    '+t)
