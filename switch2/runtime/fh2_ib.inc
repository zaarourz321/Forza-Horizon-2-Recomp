// Hot path for already-validated, linear indirect buffers only. It consumes
// a prefix, stopping BEFORE any unsupported or partial packet. In particular
// draws, events, guest callbacks, predication, IB recursion and wrapped reads
// still go through Paquete. The consumer is the sole writer of these counts.
  void Fh2PrefijoIB(Lector& in) {
    if (in.mascara || in.pos>=in.fin || !mips_reflejo_.empty() || trazando_ ||
        registros_vectoriales_<=0 || registros_en_bloque_<=0 ||
        bloques_verificados_<kBloquesAVerificar) return;
    static_assert(rex::graphics::XE_GPU_REG_SCRATCH_REG0==0x578 &&
                  rex::graphics::XE_GPU_REG_SCRATCH_REG7==0x57f &&
                  rex::graphics::XE_GPU_REG_COHER_STATUS_HOST<0x2000 &&
                  kRegRampaUltimo<0x2000 && kNumRegistros==0x5003);
    static_assert(xenos::PM4_SET_BIN_MASK_LO==0x60 && xenos::PM4_SET_BIN_MASK_HI==0x61);
    using fh2pm4::word;
    using fh2pm4::Domain;
    const auto* p=in.base+size_t(in.pos)*4;
    uint32_t left=in.fin-in.pos;
    // Allow the normal sampler to see every scheduled sample. Never execute
    // an IB as linear input if the command ring hasn't finished validation.
    const uint32_t limit=(kCronometroPaquetesCada-1)&~cronometro_paquetes_;
    uint32_t consumed=0;
    while (left && consumed<limit) {
      const uint32_t h=word(p);
      if (h>>30==2) {
        // Type 2 is a single word even if the payload bits are nonzero.
        ++consumed; --left; p+=4;
        continue;
      }
      if (h>>30==0) {
        const uint32_t n=(h>>16)+1;
        if (n>=left || !h) break;
        uint32_t i=h&0xffff;
        if (i<0x2000 || i>=kNumRegistros) {
          // Repeated SCRATCH6/7 writes are ordinary register updates ONLY
          // when the CPU writeback bit is clear. Never drop enabled stores.
          const uint32_t sc=i&0x7fff;
          if ((sc!=0x57e && sc!=0x57f) || (!(i&0x8000) && n>1) ||
              (registros_[rex::graphics::XE_GPU_REG_SCRATCH_UMSK] & (1u<<(sc-0x578)))) break;
          registros_[sc]=word(p+4*n);
          palabras_sueltas_+=n;
        } else if (n==1) {
          const uint32_t v=word(p+4);
          const bool same=registros_[i]==v;
          if (i>=0x4000 && i<0x4800) {
            (i<0x4400?generacion_constantes_vs_:generacion_constantes_ps_)+=!same;
            ++constantes_escritas_; constantes_sin_cambio_+=same;
          } else if (i>=kRegFetchPrimero && i<=kRegFetchUltimo) {
            generacion_fetch_+=!same;
            ++fetch_escritas_; fetch_sin_cambio_+=same;
          } else if (EsRegistroDeEncuadre(i)) {
            generacion_encuadre_+=!same;
            ++encuadre_escritas_; encuadre_sin_cambio_+=same;
          }
          registros_[i]=v;
          ++palabras_sueltas_;
        } else {
          const auto kind=fh2pm4::domain(i,n);
          if (kind==Domain::slow) break;
          auto* dst=registros_.data()+i;
          if (kind==Domain::plain) {
            // The common 3/4/6/16/32-word packets can use fixed-width
            // transfers. Preserve the generic writer for every other size.
            if(n==3) fh2pm4::copy<false>(dst,p+4,3);
            else if(n==4) fh2pm4::copy<false>(dst,p+4,4);
            else fh2pm4::copy<false>(dst,p+4,n);
            if (i<=kRegEncuadreUltimo && i+n>kRegEncuadrePrimero) encuadre_escritas_+=n;
          } else {
            const bool change=n==16?fh2pm4::copy<true>(dst,p+4,16):
                              n==6?fh2pm4::copy<true>(dst,p+4,6):
                              n==32?fh2pm4::copy<true>(dst,p+4,32):
                                    fh2pm4::copy<true>(dst,p+4,n);
            if (kind==Domain::fetch) {
              generacion_fetch_+=change; fetch_escritas_+=n;
            } else if (kind==Domain::viewport) {
              generacion_encuadre_+=change; encuadre_escritas_+=n;
            } else {
              (kind==Domain::vertex?generacion_constantes_vs_:generacion_constantes_ps_)+=change;
              constantes_escritas_+=n;
              ++bloques_constantes_;
              bloques_constantes_sin_cambio_+=!change;
              // FH2 aligns constant runs with three single-word type-2 packets.
              // Combine only consecutive padding inside this span and sample
              // window. Load the two header bytes from the little-endian pair.
              if(left>=n+4 && limit-consumed>=4) {
                auto* q=p+(n+1)*4;
                uint64_t pad;
                std::memcpy(&pad,q,8);
                if(((pad&0xc0000000c0ULL)==0x8000000080ULL) & ((q[8]&0xc0)==0x80)) {
                  left-=3;p+=12;consumed+=3;
                }
              }
            }
          }
          palabras_bloque_+=n;
        }
        ++cuenta_registros_;
        left-=n+1; p+=4*(n+1);
      } else if ((h&~0x100u)==0xc0006000u && left>=2) {
        // Only exact one-word, unpredicated BIN_MASK_LO / BIN_MASK_HI.
        const uint32_t op=(h>>8)&127;
        const uint64_t value=word(p+4);
        if (op==0x60) bin_mask_=(bin_mask_&0xffffffff00000000ULL)|value;
        else bin_mask_=(bin_mask_&0xffffffffULL)|(value<<32);
        SumarSoloAnillo(opcodes_[op]); ++cuenta_opcode_[op];
        left-=2; p+=8;
      } else {
        break;
      }
      ++consumed;
    }
    if (!consumed) return;
    in.pos=in.fin-left;
    cronometro_paquetes_+=consumed;
    SumarSoloAnillo(paquetes_,uint64_t(consumed));
  }
