"""Dense, immutable per-draw constants for the existing FH2 shader ABI."""
def apply(source, *pairs):
    for before, after in pairs:
        assert source.count(before)==1,(before,source.count(before))
        source=source.replace(before,after)
    return source

def header(s):
    return apply(s,('#pragma once','#pragma once\n#include "fh2_live.h"'),
                 ('  uint32_t constantes_bytes = 256 * 16;',
                  '  uint32_t constantes_bytes = 256 * 16;\n  fh2live::Layout layout{};'))

def shaders(s,console):
    # Build the access plan exactly once. Sky/bloom replacements, the color
    # treatment copy and vegetation fade use original register numbers.
    s=apply(s,('REXCVAR_DEFINE_BOOL(fh2_nativo_desenfoque_tras_coche,',
    '''REXCVAR_DEFINE_BOOL(fh2_live_ubo, true, "FH2", "Pack statically addressed shader constants")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(fh2_nativo_desenfoque_tras_coche,'''),
    ('  uint32_t con_kill = 0, sin_kill = 0;','''  uint32_t packedCount=0;
  const bool compact=REXCVAR_GET(fh2_live_ubo);
  uint32_t con_kill = 0, sin_kill = 0;'''),
    ('    (e.vertices ? vertex : pixel) += 1;','''    const auto key=e.shader->huella;
    if(compact && e.fh2_fade_vegetacion<0 && key!=0x19C0C358044A29BFull &&
        key!=0xE849A9F6D3323B87ull && key!=0x28AA3CDAC6C19705ull) {
      e.layout=fh2live::compact(d.biblioteca.shaders_editables()[i].spirv,e.vertices,e.constantes_bytes);
      packedCount+=e.layout.count!=0;
    }
    (e.vertices ? vertex : pixel) += 1;'''),
    ('  d.candidatos.clear();','''  REXLOG_INFO("[FH2] compact shader constants {}/{} programs",packedCount,d.entradas.size());
  d.candidatos.clear();'''))
    if console:
        s=apply(s,('  d.cargada = !d.entradas.empty();',
                   '  d.cargada = d.entradas.size()>=3700 && vertex && pixel && d.entradas.size()==shaders.size();'))
    return s

def draws(s):
    s=apply(s,
       ('  uint64_t constantes_vs_generacion_ = UINT64_MAX;',
        '  fh2live::Bank vsBank_, psBank_;\n  uint64_t constantes_vs_generacion_ = UINT64_MAX;'),
       ('      vegetacion_escalada = true;',
        '      vsBank_.prior=nullptr;\n      vegetacion_escalada = true;'),
       ('    constantes_ps_offset_ = offset;',
        '    psBank_.prior=nullptr;\n    constantes_ps_offset_ = offset;'))
    for k,shader,num in [('vs','p.vs','0'),('ps','ps','1')]:
        src='r + kRegConstantes'+k.title()
        kbytes='bytes_'+k
        decl='std::min<uint32_t>('+shader+'->constantes_bytes, kRegistrosConstantes * 4)'
        offset='constantes_'+k+'_offset_'
        guard='|| bytes_'+k+' > constantes_'+k+'_bytes_)) {'
        old='if (!BloqueConstantesRepetido('+num+', '+src+', '+kbytes+', '+offset+')) {'
        new=('const auto* bank='+k+'Bank_.read('+shader+'->layout, '+src+');\n      '+
             old.replace(src,'bank'))
        transfer='std::memcpy(subida_datos_ + '+offset+', '+src+', '+kbytes+');'
        if k=='vs':
            # The first copy is the vegetation path. It is never compact.
            i=s.index('    if (!vegetacion_escalada &&')
            s=s[:i]+apply(s[i:],(transfer,transfer.replace(src,'bank')))
        else:s=apply(s,(transfer,transfer.replace(src,'bank')))
        s=apply(s,(decl,shader+'->layout.size('+decl+')'),
                (guard,'|| '+k+'Bank_.different('+shader+'->layout) '+guard),
                (old,new))
    # FH2 generates a separate velocity field. The older NFS composition
    # specialization alone never touches the driving effect in this game.
    s=apply(s,
        ('  fh2live::Bank vsBank_, psBank_;',
         '  fh2live::Bank vsBank_, psBank_;\n  bool velocityOff_ = false;'),
        ('    if (ps && (constantes_ps_generacion_ != p.generacion_constantes_ps ||',
         '''    const bool noMotion = sin_desenfoque_fotograma_ && ps && ps->shader &&
                            ps->shader->huella==kFh2HuellaVelocidad;
    if (ps && (velocityOff_!=noMotion || constantes_ps_generacion_ != p.generacion_constantes_ps ||'''),
        ('      const auto* bank=psBank_.read(ps->layout, r + kRegConstantesPs);',
         '''      velocityOff_=noMotion;
      const auto* bank=noMotion ? psBank_.noMotion(ps->layout,r+kRegConstantesPs,bytes_ps)
                                : psBank_.read(ps->layout,r+kRegConstantesPs);'''))
    return s
