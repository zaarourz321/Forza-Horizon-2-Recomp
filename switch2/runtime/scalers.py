"""Use the precompiled spatial CAS, EASU and RCAS passes in the Vulkan SDK.

These are standalone shaders included in the pinned source. No temporal
FidelityFX runtime is linked. The flow and its public types must agree in
every translation unit, including the game and the SDK support libraries.
"""
from pathlib import Path


def stage():
    files = ("include/rex/ui/presenter.h", "include/rex/ui/vulkan/presenter.h",
             "src/ui/presenter.cpp", "src/ui/vulkan/vulkan_presenter.cpp")
    for name in files:
        file=Path("sdk")/name
        original=file.read_text(encoding="utf-8")
        guard="defined(REX_HAS_FIDELITYFX_SDK)"
        marker="1 /* FH2 spatial filters */"
        if marker in original:
            if guard in original:
                raise ValueError("inconsistent spatial filter guard in "+name)
            continue
        if guard not in original:
            raise ValueError("missing spatial filter source in "+name)
        current=original.replace(guard,marker)
        file.write_bytes(current.encode("utf-8"))

    # Allow a spatial EASU pass to go directly to the swapchain. No second
    # sampling pass for Lite. Only the non-temporal FSR1 path can opt in.
    from uniforms import apply
    h=Path('sdk/include/rex/ui/presenter.h')
    p=Path('sdk/src/ui/presenter.cpp')
    before=h.read_text(encoding='utf-8')
    if 'SetFh2Lite(' not in before:
        patched=apply(before,('    bool GetDither() const { return dither_; }',
        '''    bool GetFh2Lite() const { return fh2_lite_; }
    void SetFh2Lite(bool enable) { fh2_lite_=enable; }
    bool GetDither() const { return dither_; }'''),
          ('    bool dither_ = false;', '    bool fh2_lite_ = false, dither_ = false;'),
          ('''      case GuestOutputPaintEffect::kFsrEasu:
        return false;''','''      case GuestOutputPaintEffect::kFsrEasu:
        return true;'''))
        h.write_bytes(patched.encode('utf-8'))
    before=p.read_text(encoding='utf-8')
    if 'present_fh2_lite' not in before:
        patched=apply(before,
          ('REXCVAR_DEFINE_DOUBLE(present_cas_additional_sharpness,',
           '''REXCVAR_DEFINE_BOOL(present_fh2_lite, false, "UI/Presenter", "FSR 1 EASU without RCAS");
REXCVAR_DEFINE_DOUBLE(present_cas_additional_sharpness,'''),
          ('  config.SetFsrQualityMode(ParsePresentFsrQualityMode',
           '''  config.SetFh2Lite(REXCVAR_GET(present_fh2_lite));
  config.SetFsrQualityMode(ParsePresentFsrQualityMode'''),
          ('  if (guest_output_paint_config_.GetEffect() != new_config.GetEffect()) {',
           '''  if (guest_output_paint_config_.GetEffect() != new_config.GetEffect() ||
      guest_output_paint_config_.GetFh2Lite() != new_config.GetFh2Lite() ||
      guest_output_paint_config_.GetFsrMaxUpsamplingPasses() != new_config.GetFsrMaxUpsamplingPasses()) {'''),
          ('''      assert_true(flow.effect_count < flow.effects.size());
      flow.effect_output_sizes[flow.effect_count] = ffx_last_size;
      flow.effects[flow.effect_count++] = GuestOutputPaintEffect::kFsrRcas;''',
           '''      if(!config.GetFh2Lite() || config.GetEffect()!=GuestOutputPaintConfig::Effect::kFsr) {
        assert_true(flow.effect_count < flow.effects.size());
        flow.effect_output_sizes[flow.effect_count] = ffx_last_size;
        flow.effects[flow.effect_count++] = GuestOutputPaintEffect::kFsrRcas;
      }'''))
        p.write_bytes(patched.encode('utf-8'))
