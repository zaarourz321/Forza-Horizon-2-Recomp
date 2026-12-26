"""Cache the exact two float bit patterns that were computed on every hit.
The native renderer keeps ownership of the descriptors and their invalidation.
"""
def apply(s):
    def one(a,b):
        nonlocal s
        assert s.count(a)==1,(a,s.count(a))
        s=s.replace(a,b)
    i=s.index('  struct CacheSampler {')
    j=s.index('  bool cache_entre_fotogramas_',i)
    old=s[i:j]
    assert all(a in old for a in ['ancho','alto','generacion','fotograma','sampler','monton','valido_hasta'])
    one(old,'''  static_assert(kCapacidadMonton[3]<=65536);
  struct CacheSampler {
    std::array<uint32_t,6> fetch{};
    uint64_t fotograma=UINT64_MAX, generacion=0;
    uint32_t ranura=0;
    uint16_t monton=0, sampler=0;
    uint64_t valido_hasta=0;
    uint64_t inv_wh=0;
  };
  static_assert(sizeof(CacheSampler)==64);
''')
    one('EscribirInvTamano(compartidas, sampler.registro, cache.ancho, cache.alto);',
        'std::memcpy(compartidas+kPalabraInvTamano+sampler.registro*2,&cache.inv_wh,8);')
    one('''        ancho_host = por_fetch.ancho;
        alto_host = por_fetch.alto;''','')
    one('''        por_fetch.ancho = ancho_host;
        por_fetch.alto = alto_host;''',
        '''        por_fetch.inv_wh = FH2InvDimensions(ancho_host,alto_host);''')
    one('EscribirInvTamano(compartidas, sampler.registro, ancho_host, alto_host);',
        'std::memcpy(compartidas+kPalabraInvTamano+sampler.registro*2,&por_fetch.inv_wh,8);')
    one('''      cache.ancho = ancho_host;
      cache.alto = alto_host;''',
        '''      cache.inv_wh=por_fetch.inv_wh;''')
    one('  static void EscribirInvTamano(uint32_t* compartidas, uint32_t registro, uint32_t ancho, uint32_t alto) {',
        '  static uint64_t FH2InvDimensions(uint32_t ancho,uint32_t alto) {')
    one('    std::memcpy(compartidas + kPalabraInvTamano + registro * 2, inv, sizeof(inv));',
        '''    uint64_t pair;
    std::memcpy(&pair, inv, sizeof(inv));
    return pair;''')
    # The six-word descriptor is not guaranteed to be 64-bit aligned.
    # Hoist its equality check out of the secondary-cache diagnostics too.
    one('      if ((cache_entre_fotogramas_ ? fotograma_ <= por_fetch.valido_hasta : por_fetch.fotograma == fotograma_) &&',
        '''      const bool fh2_equal_fetch = !std::memcmp(por_fetch.fetch.data(),fetch,sizeof(por_fetch.fetch));
      if ((cache_entre_fotogramas_ ? fotograma_ <= por_fetch.valido_hasta : por_fetch.fotograma == fotograma_) &&''')
    one('std::memcmp(por_fetch.fetch.data(), fetch, sizeof(por_fetch.fetch)) == 0','fh2_equal_fetch')
    one('std::memcmp(por_fetch.fetch.data(), fetch, sizeof(por_fetch.fetch)) != 0','!fh2_equal_fetch')
    assert 'EscribirInvTamano' not in s and 'por_fetch.ancho' not in s
    assert s.count('cache.inv_wh')==2 and s.count('por_fetch.inv_wh')==3
    # The primary command processor builds one draw at a time. Publish the
    # scratch bank only after the GPU upload was made. Rejected and identical
    # draws leave the last committed copy and its epoch unchanged.
    one('    uint32_t compartidas[kPalabrasCompartidas] = {};',
        '    auto& compartidas=fh2_block_.begin();')
    one('  uint32_t compartidas_previas_[kPalabrasCompartidas] = {};',
        '  fh2draw::Uniforms<kPalabrasCompartidas> fh2_block_;')
    one('std::memcmp(compartidas, compartidas_previas_, sizeof(compartidas)) == 0',
        'fh2_block_.same()')
    one('std::memcpy(compartidas_previas_, compartidas, sizeof(compartidas));',
        'fh2_block_.publish();')
    assert 'compartidas_previas_' not in s
    s='#include "fh2_uniforms.h"\n'+s
    return s
