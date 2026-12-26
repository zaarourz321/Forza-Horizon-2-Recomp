#pragma once
#include "fh2_saved.h"

namespace fh2settings {
enum class Action { none,left,right,up,down,prev,next,reset,defaults,apply,exit,panic };
enum class Prompt { none,discard,reset };
enum class Event { none,save,close };
struct Editor {
  Model saved,edit;
  unsigned selected=0;
  Prompt prompt=Prompt::none;
  Save failure=Save::ok;
  bool confirmed=false;
  std::array<unsigned,unsigned(Page::count)> cursors{};
  explicit Editor(const Model& model) : saved(model),edit(model) {}
  unsigned page() const{return unsigned(rows[selected].page);}
  bool dirty() const{return !(edit==saved);}
  unsigned start() const{
    unsigned id=selected;
    while(id && rows[id-1].page==rows[selected].page)--id;
    return id;
  }
  unsigned end() const{
    unsigned id=selected+1;
    while(id<fields && rows[id].page==rows[selected].page)++id;
    return id;
  }
  void switchTo(unsigned p){
    if(p>=unsigned(Page::count) || prompt!=Prompt::none)return;
    cursors[page()]=selected-start();
    for(unsigned i=0;i<fields;++i)if(unsigned(rows[i].page)==p){
      selected=i;
      selected=std::min(i+cursors[p],end()-1);
      return;
    }
  }
  void change(int delta){
    edit.change(selected,delta);
    if(selected==adaptiveFloor && edit.value(adaptiveFloor)>edit.value(renderScale)){
      edit.set(renderScale,edit.token(adaptiveFloor));
    }else if(selected==renderScale && edit.value(adaptiveFloor)>edit.value(renderScale)){
      edit.set(adaptiveFloor,edit.token(renderScale));
    }
    failure=Save::ok;
    confirmed=false;
  }
  void savedResult(Save result){
    failure=result;
    if(result!=Save::ok)return;
    confirmed=true;
    saved=edit;
  }
  Event push(Action a){
    if(a==Action::panic)return Event::close;
    if(prompt!=Prompt::none){
      if(a==Action::exit)prompt=Prompt::none;
      if(a==Action::apply){
        if(prompt==Prompt::discard)return Event::close;
        edit={};
        confirmed=false;
        failure=Save::ok;
        prompt=Prompt::none;
      }
      return Event::none;
    }
    constexpr auto count=unsigned(Page::count);
    switch(a){
      case Action::prev:switchTo((page()+count-1)%count);break;
      case Action::next:switchTo((page()+1)%count);break;
      case Action::up:selected=selected==start()?end()-1:selected-1;break;
      case Action::down:selected=selected+1==end()?start():selected+1;break;
      case Action::left:change(-1);break;
      case Action::right:change(1);break;
      case Action::reset:change(0);break;
      case Action::defaults:prompt=Prompt::reset;break;
      case Action::apply:if(dirty())return Event::save;break;
      case Action::exit:if(!dirty())return Event::close;
                        prompt=Prompt::discard;break;
      default:break;
    }
    return Event::none;
  }
};
}
