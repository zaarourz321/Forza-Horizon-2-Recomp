// Static ReXGlue modules. XEX loading and its image checks remain in KernelState.
#include <rex/platform/dynlib.h>
#include <rex/image_info.h>
#include <rex/ppc/func.h>
#include <rex/ppc/context.h>
#include <rex/system/function_dispatcher.h>
#include <cstring>
#include <type_traits>
extern const rex::PPCImageInfo SpeechImage, XMediaImage;

// default.xex uses local nonvolatile registers. Its heap routines spill
// their locals to the shared PPCContext when calling an exception helper,
// then return without restoring the caller's context-backed registers.
// Both facades keep live objects there. Preserve the PPC nonvolatile GPRs
// around external calls, leaving return registers and memory writes intact.
extern "C" void FH2CallExternal(PPCContext& ctx, uint8_t* base, PPCFunc* fn) {
  constexpr auto begin = offsetof(PPCContext, r14);
  constexpr auto size = 18 * sizeof(PPCRegister);
  static_assert(offsetof(PPCContext, r31) + sizeof(PPCRegister) == begin + size);
  static_assert(std::is_trivially_copyable_v<PPCRegister>);
  auto* regs = reinterpret_cast<unsigned char*>(&ctx) + begin;
  alignas(16) unsigned char saved[size];
  std::memcpy(saved, regs, size);
  fn(ctx, base);
  std::memcpy(regs, saved, size);
}

namespace {
template<const rex::PPCImageInfo& Info>
void install(rex::runtime::IModuleRegistrar* registrar) {
  for (auto* p = Info.func_mappings; p && p->host; ++p)
    registrar->SetFunction(static_cast<uint32_t>(p->guest), p->host);
}
struct Module {
  const char* key;
  void (*bind)(rex::runtime::IModuleRegistrar*);
  const rex::PPCImageInfo* (*info)();
};
Module modules[] = {
  {"forzahorizon2_SpeechFacade_default",install<SpeechImage>,[](){return &SpeechImage;}},
  {"forzahorizon2_XMediaFacade_default",install<XMediaImage>,[](){return &XMediaImage;}}
};
}
namespace rex::platform {
DynamicLibrary::~DynamicLibrary() { Close(); }
DynamicLibrary::DynamicLibrary(DynamicLibrary&& other) noexcept : handle_(other.handle_) {
  other.handle_=nullptr;
}
DynamicLibrary& DynamicLibrary::operator=(DynamicLibrary&& other) noexcept {
  if (this!=&other) { Close(); handle_=other.handle_; other.handle_=nullptr; }
  return *this;
}
bool DynamicLibrary::Load(const std::filesystem::path& path,SymbolResolution) {
  Close();
  for (auto& m: modules) if (path == m.key) { handle_=&m; return true; }
  return false;
}
void DynamicLibrary::Close() { handle_=nullptr; }
void* DynamicLibrary::GetRawSymbol(const char* key) const {
  const auto* m=static_cast<Module*>(handle_);
  if (m && key) {
    if (!std::strcmp(key,"ReXModule_Register")) return reinterpret_cast<void*>(m->bind);
    if (!std::strcmp(key,"ReXModule_GetImageInfo")) return reinterpret_cast<void*>(m->info);
  }
  return nullptr;
}
}
