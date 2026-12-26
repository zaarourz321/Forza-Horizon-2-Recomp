"""Direct entry hints and generation checks for the generated renderer.

The original maps own all entries. Never cache an iterator across a rehash.
Erase clears any pointer to that node before its lifetime ends. All hints
are command-processor-only, just like the renderer's maps. Writers only
touch the page stamps and the two existing counters.
"""
def stage(s):
    split=s.index('class CacheIndicesEntreFotogramas')
    def change(c,index):
        def sub(old,new,n=1):
            nonlocal c
            assert c.count(old)==n,(index,old,c.count(old))
            c=c.replace(old,new)
        key='Clave' if index else 'uint64_t'
        base='clave.base' if index else 'direccion'
        mixed='(k.base^(uint64_t(k.cuenta)<<24)^(uint64_t(k.orden)<<5))' if index else 'k'
        # Remember a node in the existing map. Verify the full key even on
        # repeated accesses. A collision merely trades a hit for a map probe.
        sub('    const auto it = entradas_.find('+('clave' if index else 'Clave(direccion, bytes, orden)')+''');
    if (it == entradas_.end()) {
      return false;
    }
    Entrada& e = it->second;''',
            ('' if index else '    const uint64_t clave=Clave(direccion, bytes, orden);\n')+'''    auto& hint=fh2_slots_[FH2Hash(clave) >> 53];
    if (!hint || !(hint->first==clave)) {
      const auto found=entradas_.find(clave);
      if(found==entradas_.end()) return false;
      hint=&*found;
    }
    Entrada& e=hint->second;''')
        sub('        entradas_.erase(it);','''        auto& hint=fh2_slots_[FH2Hash(clave) >> 53];
        if(hint==&*it) hint=nullptr;
        entradas_.erase(it);''')
        assert c.count('entradas_.erase(')==1 and 'entradas_.clear(' not in c
        # Clock starts before stamping and completion is released after all
        # page stores. Never infer a clean region while a writer is active.
        sub('self->avisos_.fetch_add(1, std::memory_order_relaxed);',
            'self->avisos_.fetch_add(1, std::memory_order_acq_rel);')
        i=c.index('    const uint64_t ultima = ('+base+' + bytes - 1)')
        j=c.index('    if (huella != 0 && huella != e.huella)',i)
        original=c[i:j]
        sub(original,'''    const uint64_t completed=avisos_.load(std::memory_order_acquire);
    const uint32_t started=tick_.load(std::memory_order_acquire);
    const bool idle=uint32_t(completed)==started;
    if(!idle || completed!=e.fh2_checked) {
'''+''.join('  '+line+'\n' for line in original.splitlines())+'''      if(idle) e.fh2_checked=completed;
    }
''')
        entry=c.index('  struct Entrada {')
        end=c.index('\n  };',entry)
        c=c[:end]+'''\n    uint64_t fh2_checked=UINT64_MAX;'''+c[end:]
        assert c.count('e = Entrada{')==1
        m=c.index('  std::unordered_map<')
        m=c.index('\n',m)
        # Tiny negative filter avoids hashing volatile ranges in the general
        # set on every draw. All positives still use full set membership.
        c=c[:m]+'''
  std::array<decltype(entradas_)::value_type*,2048> fh2_slots_{};
  std::array<uint64_t,128> fh2_filter_{};
  static uint64_t FH2Hash(const '''+key+'''& k) {
    return '''+mixed+'''*0x9E3779B97F4A7C15ull;
  }
  bool FH2MaybeVolatile(const '''+key+'''& k) const {
    const auto h=FH2Hash(k)>>51;
    return (fh2_filter_[h>>6] & (uint64_t(1)<<(h&63)))!=0;
  }
  void FH2RecordVolatile(const '''+key+'''& k) {
    const auto h=FH2Hash(k)>>51;
    fh2_filter_[h>>6]|=uint64_t(1)<<(h&63);
  }'''+c[m:]
        val='clave' if index else 'Clave(direccion, bytes, 0) >> 2'
        find='volatiles_.find(clave) == volatiles_.end()' if index else '!volatiles_.count('+val+')'
        sub(find,'(!FH2MaybeVolatile('+val+') || '+find+')')
        sub('volatiles_.insert('+val+');','FH2RecordVolatile('+val+');\n            volatiles_.insert('+val+');')
        return c
    v=s.index('class CacheVerticesEntreFotogramas')
    return s[:v]+change(s[v:split],False)+change(s[split:],True)

def budget(s,console):
    def sub(a,b):
        nonlocal s
        assert s.count(a)==1,(a,s.count(a))
        s=s.replace(a,b)
    # With cache_buscas_activo_ both admitted and transient requests go to
    # binding 3's private buffer. Keep its complete worst-case space check.
    # Only unbound mode ever takes space in the general upload ring.
    assert 'if (cache_buscas_activo_) {\n            if (!BuscaTransitoria(bytes_busca, offset))' in '\n'.join(
        l for l in s.splitlines() if not l.lstrip().startswith('//'))
    assert 'if (!BuscaTransitoria(bytes, offset))' in s
    sub('const VkDeviceSize necesarios = bytes_buscas_fh2 + hueco_base_cero',
        'const VkDeviceSize necesarios = (cache_buscas_activo_?0:bytes_buscas_fh2) + hueco_base_cero')
    # Segments were changed from 4 to 2 MiB. Keep the low-memory 20 MiB
    # default, grow only with room after vertex and index allocations.
    sub('    const int32_t pedidos_mb = REXCVAR_GET(fh2_nativo_cache_buscas_mb);',
        '''    fh2_fetch_slice_=VkDeviceSize(large?12:6)<<20;
    const int32_t pedidos_mb = REXCVAR_GET(fh2_nativo_cache_buscas_mb);''')
    # Reserve the device descriptor limit for all transient slices and
    # one extra segment of alignment headroom, including small devices.
    sub('    cache_buscas_.Configurar(uint32_t(segmentos));',
        '''    if (caben < 3) return;
    cache_buscas_.Configurar(uint32_t(std::min(segmentos,caben-1)));''')
    sub('static constexpr VkDeviceSize kBuscasTransitoria = VkDeviceSize(6) << 20;',
        'VkDeviceSize fh2_fetch_slice_ = VkDeviceSize(6) << 20;')
    s=s.replace('kBuscasTransitoria','fh2_fetch_slice_')
    assert s.count('fh2_fetch_slice_')==8,s.count('fh2_fetch_slice_')
    # The table lookup can precede a streaming write. For the optional
    # integrity checker, sample once after the watch is installed, then use
    # exactly that snapshot for both the recorded hash and the conversion.
    # Normal rendering still copies straight into the GPU-visible buffer.
    sub('  bool cache_buscas_comprobar_ = false;',
        '''  bool cache_buscas_comprobar_ = false;
  std::vector<uint8_t> fh2_verify_upload_;''')
    sub('      CopiarVertices(TrabajoCopia{datos, cache_buscas_datos_ + offset_cache, palabras, orden});',
        '''      uint64_t uploaded_hash=0;
      if(cache_buscas_comprobar_) {
        fh2_verify_upload_.resize(bytes);
        std::memcpy(fh2_verify_upload_.data(),datos,bytes);
        datos=fh2_verify_upload_.data();
        uploaded_hash=XXH3_64bits(datos,bytes);
      }
      CopiarVertices(TrabajoCopia{datos, cache_buscas_datos_ + offset_cache, palabras, orden});''')
    sub('cache_buscas_.Anotar(direccion, bytes, uint32_t(orden), offset_cache, tick, huella);',
        'cache_buscas_.Anotar(direccion, bytes, uint32_t(orden), offset_cache, tick, uploaded_hash);')
    return s
