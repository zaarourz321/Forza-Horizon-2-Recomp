#pragma once
#include "fh2_saved.h"
#include <cstdio>
#include <string_view>

namespace fh2perf {
struct Quality {
  const char* name;
  const char* objects;
  const char* reflections;
  const char* shadows;
  const char* crowd;
  const char* faces;
};
// Performance keeps the unmodified track data. Two faces/update matches the
// 0.3.7 baseline. Original also leaves the game's face schedule untouched.
inline constexpr Quality original{"original","1.0","1.0","1.0","1.0","6"};
inline constexpr Quality balanced{"balanced","0.75","0.50","0.70","0.50","1"};
inline constexpr Quality performance{"performance","1.0","1.0","1.0","1.0","2"};
enum class Renderer { Auto, Native, Xenos };
struct Options {
  const Quality* quality=&original;
  Renderer renderer=Renderer::Auto;
  bool worker=true;
  bool split=true;
  unsigned refresh=0;
  bool fps=true;
  bool valid=true;


  fh2settings::Model model{};
  void sync() {
    using namespace fh2settings;
    auto profile=model.token(preset);
    quality=profile=="balanced"?&balanced:profile=="performance"?&performance:&original;
    auto backend=model.token(renderBackend);
    renderer=backend=="native"?Renderer::Native:backend=="xenos"?Renderer::Xenos:Renderer::Auto;
    worker=model.token(recorder)=="auto";
    split=model.token(corePlan)=="auto";
    fps=model.token(frameMeter)!="off";
    refresh=unsigned(model.value(frameLimit));
  }
  void parse(std::string_view text) {
    valid=model.parse(text)&&valid;
    sync();
  }
  void read(const char* path) {
    std::string text;
    auto r=fh2settings::load(path,text);
    if(r==fh2settings::Read::ok)parse(text);
    if(r==fh2settings::Read::bad)valid=false;
  }
};
}
