"""Scope render-target invalidations to samplers which can reference a resolve."""
from uniforms import apply


def header(s):
    return apply(s,("  virtual void InvalidarTexturas() = 0;",
      """  virtual void InvalidarTexturas() = 0;
  virtual void ObserveResolve(uint32_t base) = 0;
  virtual void TargetChanged() = 0;"""))


def targets(s):
    # Explicit full-invalidation diagnostic keeps its original semantics.
    a=s.index('  static uint64_t Fh2ClaveVariante(')
    b=s.index('  bool Grabar() {',a)
    t=s[a:b]
    assert t.count('dibujos_->InvalidarTexturas();')==6
    t=t.replace('dibujos_->InvalidarTexturas();','dibujos_->TargetChanged();')
    t=apply(t,('    auto it = resueltas_.find(base);',
               '    if(dibujos_) dibujos_->ObserveResolve(base);\n    auto it = resueltas_.find(base);'))
    return s[:a]+t+s[b:]


def draws(s):
    s=apply(s,
      ('#include "fh2_uniforms.h"','#include "fh2_uniforms.h"\n#include "fh2_samplers.h"'),
      ('REXCVAR_DEFINE_BOOL(fh2_nativo_cache_vertices_comprobar,',
       '''REXCVAR_DEFINE_BOOL(fh2_texture_epochs, true, "FH2", "Keep unrelated texture views valid when a resolve changes shape")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(fh2_nativo_cache_vertices_comprobar,'''),
      ('  void InvalidarTexturas() override { ++generacion_texturas_; }',
       '''  void InvalidarTexturas() override { lifetime_.drop(); }
  void ObserveResolve(uint32_t base) override { lifetime_.observe(base); }
  void TargetChanged() override { lifetime_.changeTarget(); }'''),
      ('    ++generacion_texturas_;  // the sampler cache could point to a retired view',
       '''    // Only C2 resolved images retire through this method. Ordinary
    // uploads retire through SoltarImagenes which always invalidates both.
    lifetime_.changeTarget();'''),
      ('    cache_entre_fotogramas_ = REXCVAR_GET(nfsmw_nativo_cache_texturas_entre_fotogramas);',
       '''    lifetime_.enabled=REXCVAR_GET(fh2_texture_epochs);
    cache_entre_fotogramas_ = REXCVAR_GET(nfsmw_nativo_cache_texturas_entre_fotogramas);'''),
      ('  uint64_t generacion_texturas_ = 0;', '  fh2sampler::Lifetimes lifetime_;'),
      ('  std::array<CacheSampler, 4096> cache_fetch_{};',
       '''  alignas(64) std::array<CacheSampler, 4096> cache_fetch_{};
  fh2sampler::Pairs<4096> samplerPairs_;'''),
      ('cache.generacion == generacion_texturas_ &&','lifetime_.current(cache.generacion) &&'),
      ('por_fetch.generacion == generacion_texturas_ &&','lifetime_.current(por_fetch.generacion) &&'),
      ('por_fetch.generacion != generacion_texturas_', '!lifetime_.current(por_fetch.generacion)'),
      ('      cache.generacion = generacion_texturas_;','      cache.generacion = por_fetch.generacion;'),
      ('        por_fetch.generacion = generacion_texturas_;',
       '        por_fetch.generacion = lifetime_.stamp(fetch[1],fh2_plain);'),
      ('''        PrepararTextura(fetch, ranura_textura, monton, bytes_texturas, muestreo_puntual, valido_hasta,
                        ancho_host, alto_host);''',
       '''        bool fh2_plain=false;
        PrepararTextura(fetch, ranura_textura, monton, bytes_texturas, muestreo_puntual, valido_hasta,
                        ancho_host, alto_host, &fh2_plain);'''),
      ('                       uint32_t& ancho_host_out, uint32_t& alto_host_out) {',
       '                       uint32_t& ancho_host_out, uint32_t& alto_host_out, bool* plain=nullptr) {'),
      ('    ranura = RanuraVista(textura.imagen.imagen, formato_host, swizzle, tf.swizzle_host, monton);',
       '''    ranura = RanuraVista(textura.imagen.imagen, formato_host, swizzle, tf.swizzle_host, monton);
    if(plain && ranura && dimension==uint32_t(xenos::DataDimension::k2DOrStacked) && !monton)
      *plain=true;'''))
    assert s.count('++generacion_texturas_;')==2
    s=s.replace('++generacion_texturas_;','lifetime_.drop();')
    # A failed view remap is exceptional. Don't let a null descriptor survive.
    s=apply(s,('      ++ranuras_perdidas_;',
               '      lifetime_.drop();\n      ++ranuras_perdidas_;'))
    i=s.index('      CacheSampler& por_fetch =')
    j=s.index('      if ((cache_entre_fotogramas_ ?',i)
    assert 'XXH3_64bits' in s[i:j] and 'fh2_equal_fetch' in s[i:j]
    s=s[:i]+'''      uint64_t valido_hasta = fotograma_;
      bool fh2_equal_fetch=false;
      CacheSampler& por_fetch = samplerPairs_.find(cache_fetch_,
          XXH3_64bits(fetch, sizeof(uint32_t)*6),fetch,fh2_equal_fetch);
'''+s[j:]
    return s
