"""Bounded, fence-safe reuse of the native resolve image pool."""
from uniforms import apply


def header(s):
    return apply(s,('  VkImageUsageFlags fh2_uso = 0;',
      '  VkImageUsageFlags fh2_uso = 0;\n  VkDeviceSize fh2_allocation_bytes = 0;'))


def targets(s):
    a=s.index('    if (fh2_cementerio_.empty()) return;')
    b=s.index('\n  }',a)
    assert s[a:b].count('fh2_cementerio_.erase(')==1 and 'Fh2Reciclar' in s[a:b]
    # Every retirement is tagged envios_ + 1, never a partial submission.
    # A whole prefix is eligible. The same fences and strict '<' test
    # protect sampled images, descriptor updates, deferred views and copies.
    s=s[:a]+'''    if (fh2_cementerio_.empty() || (!todo && fh2_cementerio_.front().orden>envios_)) return;
    const uint64_t pending=todo?UINT64_MAX:Fh2PendienteMinima();
    auto end=fh2_cementerio_.begin();
    for(;end!=fh2_cementerio_.end();++end) {
      if(!todo && (end->orden>envios_ || end->orden>=pending)) break;
      if(dibujos_) dibujos_->OlvidarImagen(end->imagen.imagen);
      if(!todo && Fh2Reciclar(end->imagen)) ++fh2_recicladas_;
      else Destruir(end->imagen);
      ++fh2_enterradas_;
    }
    if(end!=fh2_cementerio_.begin()) fh2_cementerio_.erase(fh2_cementerio_.begin(),end);'''+s[b:]
    s=apply(s,
        ('  static uint64_t Fh2BytesReciclaje(const Imagen& imagen) { return uint64_t(imagen.ancho) * imagen.alto * 8; }',
         '''  static uint64_t Fh2BytesReciclaje(const Imagen& imagen) {
    return imagen.fh2_allocation_bytes;
  }'''),
        ('    if (libres.size() >= 2 ||',
         '''    // The six reflection faces reuse identical small shapes. Two
    // slots forced steady-state allocation/free on the racing thread.
    // Bound both the number per shape and total actual Vulkan requirements.
    if (!bytes || libres.size() >= (bytes<=262144?12u:bytes<=2097152?4u:2u) ||'''),
        ('    limpia.fh2_uso = imagen.fh2_uso;',
         '''    limpia.fh2_uso = imagen.fh2_uso;
    limpia.fh2_allocation_bytes=imagen.fh2_allocation_bytes;'''),
        ('      ++fh2_resueltas_creadas_;',
         '''      VkMemoryRequirements desc{};
      dfn_.vkGetImageMemoryRequirements(device_,resuelta.imagen.imagen,&desc);
      resuelta.imagen.fh2_allocation_bytes=desc.size;
      ++fh2_resueltas_creadas_;'''),
        ('    imagen.fh2_borrar = false;  // its held clear goes with it',
         '''    // The storage-image descriptors refer to a pair of immutable
    // VkImageViews in GENERAL. Recycling does not change either view. Erase
    // at actual destruction, including pool eviction, to prevent handle reuse.
    if(imagen.vista && !fh2_escala_sets_.empty()) {
      for(auto it=fh2_escala_sets_.begin();it!=fh2_escala_sets_.end();) {
        if(it->first.first==imagen.vista || it->first.second==imagen.vista)
          it=fh2_escala_sets_.erase(it);
        else ++it;
      }
    }
    imagen.fh2_borrar = false;  // its held clear goes with it'''))
    return s
