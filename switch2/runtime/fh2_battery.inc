// UI-thread only. Read charger type on change and fall back to a sparse
// read if the host doesn't expose an event. Never change any clock or PSM
// setting. An unavailable power service leaves all regular settings active.
struct PowerStatus {
  PsmSession event{};
  bool active{},bound{},attempted{};
  int value=-1;
  unsigned checks{};
  Result last{};
};
static PowerStatus source;
void closePower(){
  if(source.bound){psmUnbindStateChangeEvent(&source.event);source.bound=false;}
  if(source.active){psmExit();source.active=false;}
}
int checkPower(unsigned& result){
  auto& p=source;
  if(!p.attempted) {
    p.attempted=true;
    p.last=psmInitialize();
    if(!p.last){
      p.active=true;
      p.bound=psmBindStateChangeEvent(&p.event,true,false,false)==0;
    }
  }
  if(p.active && (!p.bound || p.value<0 || ++p.checks>=10 ||
                  !psmWaitStateChangeEvent(&p.event,0))){
    p.checks=0;
    PsmChargerType type=PsmChargerType_Unconnected;
    p.last=psmGetChargerType(&type);
    if(p.last){closePower();p.value=-1;}
    else p.value=type==PsmChargerType_Unconnected?0:
       type==PsmChargerType_EnoughPower||type==PsmChargerType_LowPower?1:-1;
  }
  result=p.last;
  return p.value;
}