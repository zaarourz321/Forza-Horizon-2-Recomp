"""Scale only at a completed native presentation. No changes to game timing."""
from uniforms import apply

def targets(s,console):
    s=apply(s,('#include "nfsmw_nativo_destinos.h"','#include "nfsmw_nativo_destinos.h"\n#include "fh2_governor.h"'+
          ('\n#include <fh2_frames.h>' if console else '')),
        ('REXCVAR_DEFINE_INT32(fh2_nativo_escala,', '''REXCVAR_DECLARE(int32_t, fh2_nativo_msaa);
REXCVAR_DEFINE_INT32(fh2_scale_floor, 0, "FH2", "Lowest permitted scene scale (0 disables)")
    .range(0, 100).lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_INT32(fh2_scale_target, 60, "FH2", "Target frame rate for scene scaling")
    .range(24, 120).lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_INT32(fh2_nativo_escala,'''),
        ('  uint32_t fh2_escala_ = 0;', '  fh2scale::Governor fh2_governor_{};\n  uint32_t fh2_escala_ = 0;'))
    begin=s.index('  void Fh2Escalar(uint32_t pitch')
    end=s.index('    if (pitch == kLadoSombrasFh2)',begin)
    init=s[begin:end]
    declaration,body=init.split('\n',1)
    body=body.replace('      if (fh2_escala_ != 100) {','''      fh2_governor_.setup(fh2_escala_,std::max(0,REXCVAR_GET(fh2_scale_floor)),
                          REXCVAR_GET(fh2_nativo_msaa)>1);
      if (fh2_escala_ != 100) {''')
    target=('std::min(fh2scale::target.load(std::memory_order_relaxed),fh2vk::realLimit.load(std::memory_order_relaxed))'
        if console else 'unsigned(REXCVAR_GET(fh2_scale_target))')
    pub='fh2perf::sceneScale.store(fh2_escala_,std::memory_order_relaxed);' if console else ''
    s=s[:begin]+'''  void Fh2ScaleInit(){
'''+body+'''  }
  void Fh2ScaleFeedback(){
    if(!fh2_governor_.enabled())return;
    const auto now=std::chrono::steady_clock::now().time_since_epoch();
    const auto us=std::chrono::duration_cast<std::chrono::microseconds>(now).count();
    const auto target='''+target+''';
    if(fh2_governor_.frame(us,gpu_trabajos_,gpu_ns_,target)){
      fh2_escala_=fh2_governor_.current;
      '''+pub+'''
      if(dibujos_) dibujos_->TargetChanged();
      REXLOG_INFO("[scale] {}% at {} FPS budget, {} GPU samples",fh2_escala_,target,gpu_trabajos_);
    }
  }
'''+declaration+'''
    Fh2ScaleInit();
'''+s[end:]
    key='    const uint64_t clave = (uint64_t(base) << 20) | (uint64_t(formato) << 16) | pitch;'
    assert s.count(key)==2
    s=s.replace(key,'''    Fh2ScaleInit();
    const uint64_t clave=fh2scale::targetKey((uint64_t(base)<<20)|(uint64_t(formato)<<16)|pitch,pitch,fh2_governor_);''')
    s=apply(s,('''    if (pintado) {
      ++presentados_;
    }
    return pintado;''','''    if (pintado) {
      ++presentados_;
      Fh2ScaleFeedback();
    }
    return pintado;'''))
    return s
