"""Stage controller routing and the ImGui-supplied Roboto Medium face."""
from pathlib import Path
from uniforms import apply


def stage():
    p=Path('sdk/src/input/switch/switch_input_driver.cpp')
    s=p.read_text(encoding='utf-8')
    if '#include <fh2_menu_gate.h>' not in s:
        # The game thread sets one atomic request. The app's UI message loop
        # handles dialog creation, updates and destruction. Keep the original
        # SDK shortcuts when this menu is not active.
        s=apply(s,('''  if (!connected) {
    return;
  }

  const uint64_t held = padGetButtons(&slot.pad);
  DispatchMenuShortcuts(slot, held);''',
        '''  if (!connected) {
    if(index==0) fh2settings::gate.disconnect();
    return;
  }

  const uint64_t held = padGetButtons(&slot.pad);
  constexpr uint64_t open=HidNpadButton_L|HidNpadButton_R|HidNpadButton_Minus;
  constexpr uint64_t nav=open|HidNpadButton_A|HidNpadButton_B|HidNpadButton_X|HidNpadButton_Y|
                         HidNpadButton_Plus|HidNpadButton_Up|HidNpadButton_Down|HidNpadButton_Left|HidNpadButton_Right;
  if(index==0 && fh2settings::gate.mask((held&open)==open,(held&nav)!=0)) {
    X_INPUT_GAMEPAD zero{};
    if(std::memcmp(&zero,&slot.state.gamepad,sizeof(zero))) {
      slot.state.gamepad=zero;
      slot.state_changed=true;
    }
    slot.key_buttons=0;
    slot.repeat_state=RepeatState::kIdle;
    slot.menu_shortcuts=0;
    return;
  }
  DispatchMenuShortcuts(slot, held);'''))
        p.write_bytes(('#include <fh2_menu_gate.h>\n'+s).encode('utf-8'))
    # Keep message handling independent of overlay drawing. A skipped
    # HandlePendingPaint preserves the pending flag and its actual redraw.
    p=Path('sdk/src/ui/windowed_app_context_switch.cpp')
    s=p.read_text(encoding='utf-8')
    if 'fh2settings::MenuPacing' not in s:
        assert s.count('waitMulti(&index, kWaitTimeoutNs,')==2
        s=s.replace('waitMulti(&index, kWaitTimeoutNs,','waitMulti(&index, menu_wait,')
        s=apply(s,('int SwitchWindowedAppContext::RunMainMessageLoop() {','''int SwitchWindowedAppContext::RunMainMessageLoop() {
  fh2settings::MenuPacing menu_timing;
  auto menu_showing=[] {
    return fh2settings::gate.state.load(std::memory_order_acquire)==fh2settings::Gate::showing;
  };
  auto menu_now=[] {
    return uint64_t(std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count());
  };'''),
        ('    fh2load::poll();','''    fh2load::poll();
    const bool visible=menu_showing();
    const u64 menu_wait=menu_timing.wait(visible,visible?menu_now():0,kWaitTimeoutNs);'''),
        ('''    for (WindowSwitch* window : windows) {
      if (IsRegistered(window)) {
        window->HandlePendingPaint();''','''    const bool drawing=menu_showing();
    if (!menu_timing.paint(drawing,drawing?menu_now():0)) continue;
    for (WindowSwitch* window : windows) {
      if (IsRegistered(window)) {
        window->HandlePendingPaint();'''))
        p.write_bytes(('#include <fh2_menu_gate.h>\n#include <chrono>\n'+s).encode())
    face=Path('sdk/thirdparty/imgui/misc/fonts/Roboto-Medium.ttf').read_bytes()
    assert face[:4]==b'\x00\x01\x00\x00' and len(face)<256000
    header=Path('sdk/include/fh2_font.inc')
    code=b'// Roboto Medium, Apache-2.0. Unmodified font bundled with Dear ImGui.\n'
    code+=b'alignas(4) static constexpr unsigned char kFH2Face[]={\n'
    code+=b''.join(((','.join(str(c) for c in face[i:i+32])+',\n').encode('ascii')
                     for i in range(0,len(face),32)))
    code+=b'};\n'
    # Carry the notices with the standalone NRO as well as the SD archive.
    folder=Path(__file__).resolve().parent
    notices='Roboto Medium\nCopyright 2011 Google Inc. All Rights Reserved.\n'
    notices+=(folder/'Roboto-Apache-2.0.txt').read_text(encoding='utf-8')
    notices+='\nSMAA\n'+(folder/'SMAA-LICENSE.txt').read_text(encoding='utf-8')
    assert ')fh2txt"' not in notices
    code+=('extern "C" const char kFH2Notices[]=R"fh2txt('+
           notices+')fh2txt";\n').encode('utf-8')
    if not header.exists() or header.read_bytes()!=code:header.write_bytes(code)
