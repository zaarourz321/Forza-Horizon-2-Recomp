"""Speculative vertex declaration and texture exponent constant folding."""
from uniforms import apply


def header(s):
    return apply(s,('#include "fh2_live.h"','#include "fh2_live.h"\n#include "fh2_formats.h"'),
        ('  fh2live::Layout layout{};', '  fh2live::Layout layout{};\n  fh2formats::Guard formatGuard{};\n  uint32_t sharedLines=fh2formats::allLines;'))


def shaders(s):
    return apply(s,
        ('REXCVAR_DEFINE_BOOL(fh2_live_ubo,', '''REXCVAR_DEFINE_BOOL(fh2_specialize_formats, true, "FH2", "Guarded shader folding for vertex declarations and texture exponents")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(fh2_live_ubo,'''),
        ('  uint32_t packedCount=0;', '''  uint32_t formatPrograms=0;
  const bool fold=REXCVAR_GET(fh2_specialize_formats);
  uint32_t packedCount=0;'''),
        ('    (e.vertices ? vertex : pixel) += 1;', '''    if(fold || compact) {
      e.formatGuard=fh2formats::prepare(d.biblioteca.shaders_editables()[i].spirv,e.vertices,i,key,
                                         compact?&e.sharedLines:nullptr,fold);
      formatPrograms+=e.formatGuard.count!=0;
    }
    (e.vertices ? vertex : pixel) += 1;'''),
        ('  d.candidatos.clear();','''  REXLOG_INFO("[FH2] guarded input declarations {} programs",formatPrograms);
  d.candidatos.clear();'''))


def draws(s):
    return apply(s,
        ('  fh2draw::Uniforms<kPalabrasCompartidas> fh2_block_;',
         '  uint32_t previous_lines_=0;\n  fh2draw::Uniforms<kPalabrasCompartidas> fh2_block_;'),
        ('''    if (compartidas_epoca_ == epoca_subida_ &&
        fh2_block_.same()) {''',
         '''    const uint32_t lines=(especializacion&(kSpecResplandorNatural|kSpecResplandorSuave))
        ? fh2formats::allLines : p.vs->sharedLines | (ps?ps->sharedLines:0u);
    if (compartidas_epoca_ == epoca_subida_ && !(lines&~previous_lines_) &&
        fh2_block_.same()) {'''),
        ('std::memcpy(compartidas_datos_ + offset_compartidas, compartidas, sizeof(compartidas));',
         'fh2formats::writeLines(compartidas_datos_ + offset_compartidas,compartidas,lines);'),
        ('std::memcpy(subida_datos_ + offset_compartidas, compartidas, sizeof(compartidas));',
         'fh2formats::writeLines(subida_datos_ + offset_compartidas,compartidas,lines);'),
        ('      fh2_block_.publish();','      previous_lines_=lines;\n      fh2_block_.publish();'),
        ('  return codigo;\n}\n\nVkFormat FormatoAtributo',
         '  return fh2formats::canonical(codigo);\n}\n\nVkFormat FormatoAtributo'),
        ('    clave.muestras_reserva = a2c_real ? 1u : 0u;  // bit 0: alphaToCoverageEnable',
         '''    clave.muestras_reserva = a2c_real ? 1u : 0u;  // bit 0: alphaToCoverageEnable
    clave.muestras_reserva |= p.vs->formatGuard.select(compartidas,fh2formats::vertexFlag);
    if(ps) clave.muestras_reserva |= ps->formatGuard.select(compartidas,fh2formats::pixelFlag);'''),
        ('        if (indice_lista_.emplace(XXH3_64bits(&r.clave, sizeof(r.clave)), lista_archivo_.size()).second) {',
        '''        if(!(r.clave.muestras_reserva&fh2formats::flags) && REXCVAR_GET(fh2_specialize_formats))
          r.clave.muestras_reserva |= fh2formats::predict(r.clave.vs,r.huella_vs,r.clave.ps,r.huella_ps);
        if (indice_lista_.emplace(XXH3_64bits(&r.clave, sizeof(r.clave)), lista_archivo_.size()).second) {'''),
        ('''    const uint32_t valores[2] = {clave.especializacion, clave.relleno};
    const VkSpecializationMapEntry mapas[2] = {{0, 0, sizeof(uint32_t)}, {1, sizeof(uint32_t), sizeof(uint32_t)}};
    const VkSpecializationInfo especializacion{2, mapas, sizeof(valores), valores};''',
        '''    const uint32_t valores[4] = {clave.especializacion, clave.relleno,
        (clave.muestras_reserva & fh2formats::vertexFlag) ? VK_TRUE : VK_FALSE,
        (clave.muestras_reserva & fh2formats::pixelFlag) ? VK_TRUE : VK_FALSE};
    const VkSpecializationMapEntry mapas[4] = {{0,0,4},{1,4,4},{2,8,4},{3,12,4}};
    const VkSpecializationInfo especializacion{4, mapas, sizeof(valores), valores};'''),
        ('namespace nfsmw::nativo {','REXCVAR_DECLARE(bool, fh2_specialize_formats);\nnamespace nfsmw::nativo {'))
