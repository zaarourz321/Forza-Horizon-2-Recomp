"""Register packets and producer notifications for the native interpreter."""
from pathlib import Path

def stage(source):
    def replace(a,b):
        nonlocal source
        assert source.count(a)==1,(a,source.count(a))
        source=source.replace(a,b)
    anchor='    const uint32_t fin = indice + cuenta;\n    const auto toca = [indice, fin]'
    replace(anchor,'''    // The original guard has already excluded held reflection mips,
    // partial packets and both invalid ends. Keep its startup parity check.
    static_assert(kNumRegistros==0x5003 && kRegRampaUltimo<0x2000 &&
                  rex::graphics::XE_GPU_REG_COHER_STATUS_HOST<0x2000 &&
                  rex::graphics::XE_GPU_REG_SCRATCH_REG7<0x2000);
    if (registros_vectoriales_>0 && bloques_verificados_>=kBloquesAVerificar &&
        (!datos.mascara || cuenta<=datos.mascara+1-datos.pos)) {
      using fh2pm4::Domain;
      const Domain kind=fh2pm4::domain(indice,cuenta);
      if (kind!=Domain::slow) {
        const auto* src=datos.base+size_t(datos.pos)*4;
        auto* dst=registros_.data()+indice;
        if (kind==Domain::plain) {
          fh2pm4::copy<false>(dst,src,cuenta);
          if (indice<=kRegEncuadreUltimo && indice+cuenta>kRegEncuadrePrimero)
            encuadre_escritas_+=cuenta;
        } else {
          const bool changed=fh2pm4::copy<true>(dst,src,cuenta);
          if (kind==Domain::fetch) {
            generacion_fetch_+=changed;
            fetch_escritas_+=cuenta;
          } else if (kind==Domain::viewport) {
            generacion_encuadre_+=changed;
            encuadre_escritas_+=cuenta;
          } else {
            (kind==Domain::vertex?generacion_constantes_vs_:generacion_constantes_ps_)+=changed;
            constantes_escritas_+=cuenta;
            ++bloques_constantes_;
            bloques_constantes_sin_cambio_+=!changed;
          }
        }
        datos.Avanzar(cuenta);
        return true;
      }
    }
'''+anchor)
    # These type-3 writes formerly used a per-word store even for bulk ALU
    # and fetch constants. The existing block writer validates side effects,
    # consumes nothing on failure, and never reorders a held mip replay.
    for indent in ('          ','        '):
        original=indent+'for (uint32_t i = 1; i < palabras; ++i) {\n'+indent+'  EscribirRegistro(indice + i - 1, datos.Leer());\n'+indent+'}'
        replace(original,indent+'if (palabras>1 && (palabras==2 || !EscribirRegistrosEnBloque(indice,palabras-1,datos))) {\n'+
                '\n'.join('  '+l for l in original.splitlines())+'\n'+indent+'}')
    anchor='''          for (uint32_t i = 0; i < cantidad; ++i) {
            EscribirRegistro(indice + i, rex::memory::load_and_swap<uint32_t>(origen + size_t(i) * 4));
          }'''
    replace(anchor,'''          Lector lineal{origen,0,0,cantidad};
          if (cantidad<2 || !EscribirRegistrosEnBloque(indice,cantidad,lineal)) {
            for (uint32_t i = 0; i < cantidad; ++i)
              EscribirRegistro(indice + i, rex::memory::load_and_swap<uint32_t>(origen + size_t(i) * 4));
          }''')
    replace('''  std::mutex anillo_mutex_;
  std::condition_variable anillo_cv_;''','''  fh2pm4::Progress progress_;''')
    replace('''      {
        std::lock_guard<std::mutex> cerrojo(anillo_mutex_);
      }
      anillo_cv_.notify_all();''','''      progress_.signal();''')
    replace('''      // Taking the lock for an instant avoids losing the wakeup if the ring
      // thread is right between checking and going to sleep.
      {
        std::lock_guard<std::mutex> cerrojo(anillo_mutex_);
      }
      anillo_cv_.notify_one();''','''      progress_.signal();''')
    replace('    generacion_anillo_.fetch_add(1, std::memory_order_acq_rel);',
            '    generacion_anillo_.fetch_add(1, std::memory_order_acq_rel);\n    progress_.signal();')
    replace('        std::unique_lock<std::mutex> cerrojo(anillo_mutex_);\n','')
    replace('anillo_cv_.wait_for(cerrojo, espera_anillo,','progress_.wait(espera_anillo,')
    replace('''          const int32_t pausa_us = REXCVAR_GET(nfsmw_nativo_espera_regmem_us);
          rex::thread::Sleep(std::chrono::microseconds(pausa_us > 50 ? pausa_us : 50));
          ++vueltas;''','''          // Re-check the guest memory after arming. A command write can
          // signal us early, but success always requires the guest comparison.
          const auto d=std::chrono::microseconds(fh2pm4::pauseUS(vueltas,REXCVAR_GET(nfsmw_nativo_espera_regmem_us)));
          ++vueltas;
          if (progress_.wait(d,[&] {
                if (!(info&0x10)) return false;
                return Compara(info,LeerMemoria(sondeo)&mascara,referencia);
              },(info&0x10)!=0)) break;''')
    interrupt='    dispatcher_->ExecuteInterrupt(hilo->thread_state(), callback, argumentos, 2);'
    replace(interrupt,interrupt+'\n    progress_.memoryProgress();')
    # No cross-thread non-atomic reads of the polling word or the CP readback.
    replace('''    uint32_t valor;
    std::memcpy(&valor, memory_->TranslatePhysical(direccion & ~uint32_t(0x3)), sizeof(valor));''',
            '''    const auto* word=reinterpret_cast<const uint32_t*>(memory_->TranslatePhysical(direccion & ~3u));
    const uint32_t valor=__atomic_load_n(word,__ATOMIC_ACQUIRE);''')
    replace('        rex::memory::store_and_swap<uint32_t>(memory_->TranslatePhysical(devolver), leido);',
            '''        auto* ptr=memory_->TranslatePhysical(devolver);
        if((uintptr_t(ptr)&3u)==0)
          __atomic_store_n(reinterpret_cast<uint32_t*>(ptr),__builtin_bswap32(leido),__ATOMIC_RELEASE);
        else
          rex::memory::store_and_swap<uint32_t>(ptr,leido);''')
    anchor='  void BuferIndirecto(uint32_t direccion, uint32_t palabras, int profundidad) {'
    replace(anchor,Path(__file__).with_name('fh2_ib.inc').read_text()+'\n'+anchor)
    # Preserve Ounce's validated run coalescing. Let the upstream loop take
    # over for packet types outside our prefix before the generic decoder.
    replace('      PaquetesRapidos(lector);','''      if (paquetes_rapidos_ && !trazando_) {
        Fh2PrefijoIB(lector);
        if (lector.Pendientes()) PaquetesRapidos(lector);
      }''')
    replace('  bool RegistrosRapidos(uint32_t indice, uint32_t n, const uint8_t* origen) {',
            '''  bool RegistrosRapidos(uint32_t indice, uint32_t n, const uint8_t* origen) {
    if (!n || indice >= kNumRegistros || n > kNumRegistros-indice) return false;''')
    assert 'anillo_mutex_' not in source and 'anillo_cv_' not in source
    return '#include "fh2_pm4.h"\n#include "fh2_progress.h"\n'+source
