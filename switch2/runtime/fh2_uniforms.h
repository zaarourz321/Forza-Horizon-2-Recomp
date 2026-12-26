#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace fh2draw {
// Per-renderer, used only on the command processor. The command recorder
// receives device offsets. Neither CPU scratch buffer is passed to Vulkan.
template<size_t N> class Uniforms {
  using Fields=uint32_t[N];
  Fields banks_[2]{};
  unsigned latest_{};
 public:
  Fields& begin() {
    auto& f=banks_[latest_^1u];
    std::memset(f,0,sizeof(f));
    return f;
  }
  bool same() const {
    return !std::memcmp(banks_[0],banks_[1],sizeof(Fields));
  }
  void publish() { latest_^=1u; }
};
}
