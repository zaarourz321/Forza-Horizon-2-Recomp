// Shorten the cost of high-frequency translated code without changing
// the format, count or precision of any vertex, lookup or color data.
// Keep original entry points for unusual memory mappings and differential tests.
REX_EXTERN(__imp__sub_82445C78);
REX_EXTERN(__imp__sub_83016580);
REX_EXTERN(__imp__sub_82C08658);
REX_EXTERN(__imp__sub_824788D8);

REX_HOOK_RAW(sub_82445C78) {
    const uint32_t count=ctx.r6.u32;
    if (count>=8 && count<=4096 && ctx.r4.u32<=0xFFFF) {
        const uint64_t start=uint64_t(ctx.r3.u32)+16ull*(ctx.r4.u32+120u);
        const uint64_t dst=start & ~uint64_t(15);
        const uint64_t src=ctx.r5.u32;
        const uint32_t bytes=count*16u;
        // Ordinary linear guest memory only. The physical heaps require
        // the original path to notify texture and vertex buffer watches.
        if (ctx.r3.u32>=0x10000 && dst+bytes<=0x7f000000ull &&
            src>=0x10000 && src+bytes<=0x7f000000ull &&
            (src>=dst+bytes || dst>=src+bytes)) {
            // The last full quartet writes v59-v63. Leave it and the tail
            // to the VMX code, including the game's 64-bit dirty flag store.
            const uint32_t before=(count&~3u)-4;
            std::memcpy(base+dst,base+src,before*16u);
            ctx.r4.u64+=before;
            ctx.r5.u64+=before*16u;
            ctx.r6.u64-=before;
        }
    }
    __imp__sub_82445C78(ctx,base);
}

REX_HOOK_RAW(sub_83016580) {
    const uint32_t a=ctx.r3.u32;
    if (!fh2tone::stackRange(a,68+255*8)) {
        __imp__sub_83016580(ctx,base);
        return;
    }
    const uint32_t offset=(base[a+29]&1)?68u:32u;
    const uint32_t count=base[a+31];
    const uint32_t wanted=ctx.r4.u32;
    uint32_t i=0;
    const auto* records=base+a+offset;
    // One address translation for the complete run. Stop on the first
    // match, including when duplicate identifiers are present.
    uint32_t key=0;
    for (;i<count;++i) {
        uint32_t v;
        std::memcpy(&v,records+i*8,4);
        key=__builtin_bswap32(v)>>5;
        if(key==wanted)break;
    }
    if(count)ctx.r8.u64=key;
    ctx.r9.u64=count;
    ctx.r10.u64=i;
    ctx.r11.u64=ctx.r3.u64+offset+i*8;
    ctx.r3.u64=i<count?ctx.r11.u64:0;
}

// Avoid a store-to-load dependency in the exponent helpers. Preserve the
// two guest stack locations and volatile registers bit-for-bit. Neither
// helper rounds or performs host floating-point arithmetic.
REX_HOOK_RAW(sub_82C08658) {
    if (!fh2tone::stackRange(ctx.r1.u32,24)) {
        __imp__sub_82C08658(ctx,base);
        return;
    }
    ctx.fpscr.disableFlushMode();
    const uint64_t bits=ctx.f1.u64;
    const uint64_t be=__builtin_bswap64(bits);
    std::memcpy(base+ctx.r1.u32+16,&be,8);
    ctx.r11.s64=int64_t((bits>>52)&2047)-1022;
    ctx.r3.s64=ctx.r11.s16;
}
REX_HOOK_RAW(sub_824788D8) {
    const auto a=ctx.r1.u32;
    if (!fh2tone::stackRange(a-16,40)) {
        __imp__sub_824788D8(ctx,base);
        return;
    }
    ctx.fpscr.disableFlushMode();
    const uint64_t bits=ctx.f1.u64;
    const uint64_t be=__builtin_bswap64(bits);
    std::memcpy(base+a+16,&be,8);
    ctx.r10.u64=uint32_t((ctx.r4.u32+1022u)<<4);
    ctx.r11.u64=ctx.r10.u64|((bits>>48)&32783);
    ctx.f1.u64=(bits&0x0000ffffffffffffull)|(ctx.r11.u64<<48);
    const uint64_t result=__builtin_bswap64(ctx.f1.u64);
    std::memcpy(base+a-16,&result,8);
}
