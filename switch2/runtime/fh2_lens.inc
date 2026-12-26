#include "fh2_lens.h"
REX_EXTERN(__imp__sub_829CC1B8);
REX_HOOK_RAW(sub_829CC1B8){
  const auto caller=uint32_t(ctx.lr),group=ctx.r3.u32;
  __imp__sub_829CC1B8(ctx,base);
  if(caller==fh2lens::driveCaller && fh2lens::configured.changed()){
    const auto stats=fh2lens::apply(fh2lens::configured,caller,group,
      [&](uint32_t addr){return CargarU32(base,addr);},
      [&](uint32_t addr,uint32_t value){contactWord(base,addr,value);});
    if(stats.angles||stats.layers)
      REXLOG_INFO("[camera] tuned {} angles and {} layers",stats.angles,stats.layers);
  }
}
