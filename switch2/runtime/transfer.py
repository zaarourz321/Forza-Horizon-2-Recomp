"""Explicit transfer-to-transfer dependencies for native resolves and readbacks."""
from uniforms import apply


def targets(s):
    declaration = '  void Fh2CopiarImagen(VkCommandBuffer cmd, VkImage origen, VkImageLayout lo, VkImage destino, VkImageLayout ld,'
    return apply(s,(declaration,'''  // Subpass dependencies cover attachment access, not consecutive transfers.
  // Keep the hazard set across submissions on the graphics queue. A collision
  // is conservative and may insert one extra dependency, never hide one.
  // Only the ring owns this tracker. No host wait or bottom-of-pipe drain.
  struct TransferEpoch {
    uint32_t epoch=1;
    uint32_t access[1024]{};
    static uint32_t slot(VkImage image) {
      uint64_t x=0;
      static_assert(sizeof(image)<=sizeof(x));
      std::memcpy(&x,&image,sizeof(image));
      x^=x>>32;
      return uint32_t(uint32_t(x)*0x9e3779b9u)>>22;
    }
    bool hazard(VkImage src, VkImage dst) const {
      // bit 0 is set for writes. A read of a previously read image is safe.
      return (src && access[slot(src)]==((epoch<<1)|1u)) ||
             (dst && (access[slot(dst)]>>1)==epoch);
    }
    void clear() {
      if(++epoch>=0x7fffffffu) {
        std::memset(access,0,sizeof(access));
        epoch=1;
      }
    }
  } transfers_;
  void TrackTransfers(VkCommandBuffer cmd,VkImage src,VkImage dst) {
    auto& t=transfers_;
    if(t.hazard(src,dst)) {
      VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
      b.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;
      b.dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT|VK_ACCESS_TRANSFER_WRITE_BIT;
      dfn_.vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,
                                0,1,&b,0,nullptr,0,nullptr);
      t.clear();
    }
    if(src) t.access[t.slot(src)]=t.epoch<<1;
    if(dst) t.access[t.slot(dst)]=(t.epoch<<1)|1u;
  }
'''+declaration),
       ('    copiar_imagen_(cmd, origen, lo, destino, ld, n, regiones);',
        '''    TrackTransfers(cmd,origen,destino);
    copiar_imagen_(cmd, origen, lo, destino, ld, n, regiones);'''),
       ('    blit_(cmd, origen, lo, destino, ld, n, regiones, filtro);',
        '''    TrackTransfers(cmd,origen,destino);
    blit_(cmd, origen, lo, destino, ld, n, regiones, filtro);'''),
       ('    dfn_.vkCmdCopyImageToBuffer(DirectWork(), resuelta.imagen.imagen, VK_IMAGE_LAYOUT_GENERAL,',
        '''    TrackTransfers(DirectWork(),resuelta.imagen.imagen,VK_NULL_HANDLE);
    dfn_.vkCmdCopyImageToBuffer(DirectWork(), resuelta.imagen.imagen, VK_IMAGE_LAYOUT_GENERAL,'''))


def draws(s):
    """Permit TRANSFER clears immediately after creating the persistent
    multisample surface. A transient attachment has no transfer usage."""
    start=s.index('        barrera.image = img->ms_imagen;')
    end=s.index('                                  0, 0, nullptr, 0, nullptr, 1, &barrera);',start)
    patch=apply(s[start:end],
      ('        dfn_.vkCmdPipelineBarrier(DirectDraw(cmd), VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,',
       '''        if(persistente)barrera.dstAccessMask |= VK_ACCESS_TRANSFER_WRITE_BIT;
        dfn_.vkCmdPipelineBarrier(DirectDraw(cmd), VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                                  (persistente ? VK_PIPELINE_STAGE_TRANSFER_BIT : 0u) |'''),
      ('                                  profundidad ? (VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT |',
       '                                  (profundidad ? (VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT |'),
      ('                                              : VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,',
       '                                              : VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT),'))
    s=s[:start]+patch+s[end:]
    anchor='            copiar_imagen_(subida, caras[c]->imagen, VK_IMAGE_LAYOUT_GENERAL,'
    start=s.rindex('          for (uint32_t c = 0; c < 6; ++c) {',0,s.index(anchor))
    # Freshly allocated cube faces may only have a transfer clear. There
    # is no intervening render pass for faces deferred by the rolling update.
    return s[:start]+'''          VkMemoryBarrier faces{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
          faces.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;
          faces.dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT|VK_ACCESS_TRANSFER_WRITE_BIT;
          dfn_.vkCmdPipelineBarrier(subida,VK_PIPELINE_STAGE_TRANSFER_BIT,
              VK_PIPELINE_STAGE_TRANSFER_BIT,0,1,&faces,0,nullptr,0,nullptr);
'''+s[start:]
