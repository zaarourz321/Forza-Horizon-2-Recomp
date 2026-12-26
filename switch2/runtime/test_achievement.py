"""Reproduce the first-unlock UI loop and exercise detach/reattach in the staged SDK."""
from pathlib import Path
import subprocess,tempfile,sys
def snippet(source,at,end):
    pos=source.index(at)
    return source[pos:source.index(end,pos)]
def exercise(folder,patched):
    ui=Path(folder)/'sdk/src/ui'
    code=(ui/'imgui_drawer.cpp').read_text()
    toast=(ui/'overlay/achievement_toast.cpp').read_text()
    app=(ui/'rex_app.cpp').read_text()
    reg=snippet(app,'              if (achievement_notification_) {','\n            });')
    methods=snippet(code,'void ImGuiDrawer::AddDialog','void ImGuiDrawer::Initialize')
    detach=snippet(code,'void ImGuiDrawer::DetachIfLastDialogRemoved()', '}  // namespace ui')
    payload=snippet(toast,'void AchievementToastDialog::Push','  float alpha = 1.0f;')
    payload=payload.replace('std::chrono::steady_clock::now()','clock_now')
    loop=snippet(code,'  dialog_loop_next_index_ = 0;','  ImGui::Render();')
    harness=r"""
#include <memory>
#include <chrono>
#include <deque>
#include <vector>
#include <string>
#include <cstdint>
#include <cassert>
#include <algorithm>
#include <mutex>
#include <optional>
#include <cstdio>
using Clock=std::chrono::steady_clock;
static Clock::time_point clock_now;
static bool testing;
#define REXCVAR_GET(x) testing
#define assert_not_null(x) assert(x)
namespace rex::system {
struct AchievementEvent {struct {std::string label; int gamerscore=0;} achievement;};
}
struct ImGuiIO {};
struct ImGuiDialog {virtual void Draw(){}};
struct Window {
  int handlers=0;
  void AddInputListener(void*,size_t){assert(!handlers);++handlers;}
  void RemoveInputListener(void*){assert(handlers==1);--handlers;}
};
struct Presenter {
  int adds=0,removes=0;bool active=false;
  void AddUIDrawerFromUIThread(void*,size_t){assert(!active);active=true;++adds;}
  void RemoveUIDrawerFromUIThread(void*){assert(active);active=false;++removes;}
};
struct ImGuiDrawer {
  Presenter* presenter_;
  Window* window_;
  size_t dialog_loop_next_index_=SIZE_MAX,z_order_=0;
  std::vector<ImGuiDialog*> dialogs_;
  bool IsDrawingDialogs()const{return dialog_loop_next_index_!=SIZE_MAX;}
  void AddDialog(ImGuiDialog*);
  void RemoveDialog(ImGuiDialog*);
  void DetachIfLastDialogRemoved();
  void SetWindowTextInputActive(bool){}
  void ClearInput(){}
  void RequestGlyphs(const std::string&){}
  void paint() {
""" +loop+ r"""
    DetachIfLastDialogRemoved();
  }
};
""" +methods+detach+ r"""
struct AchievementToastDialog : ImGuiDialog {
  ImGuiDrawer* drawer;
  explicit AchievementToastDialog(ImGuiDrawer* d):drawer(d){d->AddDialog(this);}
  ~AchievementToastDialog(){drawer->RemoveDialog(this);}
  ImGuiDrawer* imgui_drawer(){return drawer;}
  std::mutex mutex_;
  static constexpr float kDisplaySeconds=4.5f;
  struct PendingToast {
    rex::system::AchievementEvent event;
    Clock::time_point arrived;
    std::optional<Clock::time_point> visible_since;
  };
  std::deque<PendingToast> queue_;
  std::string last;
  void Push(const rex::system::AchievementEvent&);
  void OnDraw(ImGuiIO&);
  void Draw()override{ImGuiIO io;OnDraw(io);}
};
""" +payload+ r"""
  last=toast.event.achievement.label;
}
int main() {
  using namespace std::chrono_literals;
  Window w;Presenter p;ImGuiDrawer d{&p,&w};
  auto* imgui_drawer_=&d;
  auto achievement_notification_=std::make_shared<AchievementToastDialog>(&d);
  auto push=[&](const char* name) {
    rex::system::AchievementEvent copia;
    copia.achievement.label=name;
""" +reg+r"""
  };
  push("155");d.paint();assert(p.active && w.handlers==1 && p.adds==1);
  clock_now+=4400ms;d.paint();assert(p.active);
  clock_now+=117ms;d.paint();
#if EXPECT_STUCK
  assert(p.active && w.handlers==1 && achievement_notification_->queue_.empty());
  puts("Reproduced persistent drawer with empty 0.3.7 toast queue");
#else
  assert(!p.active && !w.handlers && p.removes==1);
  for(int repeat=0;repeat<200;++repeat){
    push("a");push("b");d.paint();
    assert(achievement_notification_->last=="a" && p.active && w.handlers==1);
    clock_now+=4517ms;d.paint();
    assert(achievement_notification_->last=="b" && p.active && w.handlers==1);
    clock_now+=4517ms;d.paint();
    assert(!p.active && !w.handlers && p.removes==p.adds);
  }
  ImGuiDialog other;
  d.AddDialog(&other);
  push("while paused");d.paint();clock_now+=5s;d.paint();
  assert(p.active && d.dialogs_.size()==1 && d.dialogs_.front()==&other);
  d.RemoveDialog(&other);
  assert(!p.active && !w.handlers);
  push("again");d.paint();assert(p.active);
  achievement_notification_.reset();assert(!p.active && !w.handlers);
  puts("PASS: toast expiry, 200 queued pairs, competing dialog, new unlock, shutdown");
#endif
}
"""
    with tempfile.TemporaryDirectory() as td:
        exe=Path(td)/'toast'
        subprocess.run(['g++','-std=c++23','-O2','-fsanitize=undefined','-fno-sanitize-recover=undefined',
                        '-DEXPECT_STUCK='+str(int(not patched)),'-x','c++','-','-o',str(exe)],
                       input=harness,text=True,check=True)
        subprocess.run([str(exe)],check=True)
if len(sys.argv)>1:exercise(sys.argv[1],False)
exercise('.',True)
