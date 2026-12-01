// AERA user program. Aggregate registered feature evidence per individual mask.
#include "test_program.h"
#include "../../r_exec/mem.h"
#include <algorithm>
#include <array>
#include <fstream>
#include <map>
#include <mutex>
#include <set>
#include <sstream>
#include <limits>

namespace {
using namespace r_code;
using namespace r_exec;
struct Region { int arc=-1; std::set<int> ids; };
struct Look {
  int expected=-1;
  bool published=false;
  std::set<std::pair<int,int>> chunks;
  std::map<int,Region> masks;
};

class InspectionSupport : public Controller {
  Code *subject_, *members_, *end_, *score_, *group_;
  Code *forecast_=nullptr, *outcome_=nullptr;
  struct Example {int target,margin,label;};
  struct Evidence {int mask,target,rival;};
  std::vector<Example> examples_;
  std::map<int,Evidence> observed_;
  std::set<int> labelled_;
  std::map<int,int> registry_;
  std::map<int,Look> looks_;
  std::recursive_mutex lock_;
  std::ofstream log_{"inspection-support.txt"};

  Evidence evidence(int serial, const Look& look) {
    struct Vote {int mask,arc,atlas,other;};
    std::vector<Vote> votes;
    for (const auto& pair : look.masks) {
      std::array<int,4> n{};
      for (int id:pair.second.ids) {
        auto it=registry_.find(id);
        if(it!=registry_.end()) ++n[it->second];
      }
      int rival=std::max(n[2],n[3]);
      log_<<"mask "<<serial<<" "<<pair.first<<" "<<pair.second.arc<<" "<<n[1]<<" "<<n[2]<<" "<<n[3]<<"\n";
      if (pair.second.arc>=0) votes.push_back({pair.first,pair.second.arc,n[1],rival});
    }
    // Prefer the mask with the largest advantage over a distractor.
    Vote best{-1,-1,0,0};
    if (!votes.empty()) best=*std::max_element(votes.begin(),votes.end(),[](const Vote& a,const Vote& b){
      if(a.atlas-a.other!=b.atlas-b.other) return a.atlas-a.other<b.atlas-b.other;
      return a.atlas<b.atlas;
    });
    int competing=best.other;
    for(const auto& v:votes) if(std::abs(v.arc-best.arc)>1 && v.atlas>v.other)
      competing=std::max(competing,v.atlas);
    return {best.mask,best.atlas,competing};
  }
  void learn(const Evidence& e,int y) {
    if(e.mask<0 || (y!=0 && y!=1)) throw std::runtime_error("Invalid grasp experience");
    examples_.push_back({e.target,e.target-e.rival,y});
    log_<<"learn "<<examples_.size()<<" "<<e.target<<" "<<e.target-e.rival<<" "<<y<<std::endl;
  }
  void load_lessons() {
    std::ifstream file("grasp-lessons.txt");
    if(!file) throw std::runtime_error("Missing grasp-lessons.txt");
    std::string line;
    while(std::getline(file,line)){
      std::istringstream row(line);
      int y,count;
      if(!(row>>y>>count) || count<1 || count>2048) throw std::runtime_error("Invalid grasp lesson");
      Look look;
      for(int i=0;i<count;++i){
        auto& region=look.masks[i];int n;
        if(!(row>>region.arc>>n) || n<0 || n>65535) throw std::runtime_error("Invalid teaching mask");
        for(int j=0;j<n;++j){
          int id;if(!(row>>id) || id<=0) throw std::runtime_error("Invalid teaching feature");
          region.ids.insert(id);
        }
      }
      std::string extra;
      if(row>>extra) throw std::runtime_error("Trailing teaching data");
      learn(evidence(-int(examples_.size())-1,look),y);
    }
  }
  void emit(Code* property,std::initializer_list<int> values) {
    auto marker=new LObject(_Mem::Get());
    marker->code(0)=Atom::Marker(GetOpcode("mk.val"),4);
    marker->code(1)=Atom::RPointer(0);marker->set_reference(0,subject_);
    marker->code(2)=Atom::RPointer(1);marker->set_reference(1,property);
    marker->code(3)=Atom::IPointer(5);marker->code(4)=Atom::Float(1);
    marker->code(5)=Atom::Set(values.size());
    unsigned k=6;
    for(int v:values) marker->code(k++)=Atom::Float(v);
    auto now=Now();
    auto fact=new Fact(marker,now,now+_Mem::Get()->get_sampling_period(),1,1);
    _Mem::Get()->inject(new View(View::SYNC_ONCE,now,1,1,group_,nullptr,fact));
  }
  void publish(int serial, Look& look) {
    if(look.published || int(look.chunks.size())!=look.expected) return;
    look.published=true;
    Evidence e=evidence(serial,look);
    log_<<"support "<<serial<<" "<<e.mask<<" "<<e.target<<" "<<e.rival<<std::endl;
    emit(score_,{serial,e.mask,e.target,e.rival});
    if(!forecast_) return;
    observed_[serial]=e;
    int distance=std::numeric_limits<int>::max(),yes=0,no=0;
    for(const auto& ex:examples_) {
      int d=std::abs(ex.target-e.target)+std::abs(ex.margin-(e.target-e.rival));
      if(d<distance){distance=d;yes=0;no=0;}
      if(d==distance){if(ex.label)++yes;else ++no;}
    }
    int accept=e.mask>=0 && yes>no;
    log_<<"forecast "<<serial<<" "<<examples_.size()<<" "<<yes<<" "<<no<<" "<<accept<<std::endl;
    emit(forecast_,{serial,e.mask,accept,int(examples_.size())});
  }
public:
  InspectionSupport(r_code::_View* v):Controller(v) {
    auto pgm=get_object();auto pos=pgm->code(ICPP_PGM_ARGS).asIndex();
    auto arg=[&](int i){return pgm->get_reference(pgm->code(pos+i).asIndex());};
    subject_=arg(1);members_=arg(2);end_=arg(3);score_=arg(4);group_=arg(5);
    std::ifstream catalog("registered-sift-ids.txt");
    int id,cls;while(catalog>>id>>cls) {
      if(id<=0 || cls<1 || cls>3 || !registry_.emplace(id,cls).second)
        throw std::runtime_error("Invalid registered SIFT vocabulary");
    }
    if(registry_.empty() || !catalog.eof()) throw std::runtime_error("Missing or incomplete SIFT vocabulary");
    if(pgm->code(pos).getAtomCount()==7) {
      forecast_=arg(6);outcome_=arg(7);load_lessons();
    }
  }
  Code* get_core_object() const override {return get_object();}
  void take_input(View* input) override {
    std::lock_guard<std::recursive_mutex> guard(lock_);
    Code* item=input->object_;
    if(item->code(0).asOpcode()==GetOpcode("fact")) item=item->get_reference(0);
    if(item->code(0).asOpcode()!=GetOpcode("mk.val") || item->get_reference(0)!=subject_) return;
    Code* prop=item->get_reference(1);
    if(prop!=members_ && prop!=end_ && prop!=outcome_) return;
    auto k=item->code(3).asIndex();
    auto val=[&](int i){return int(item->code(k+i).asFloat());};
    int serial=val(1);
    if(prop==outcome_){
      if(observed_.count(serial) && labelled_.insert(serial).second) learn(observed_.at(serial),val(2));
      return;
    }
    auto& look=looks_[serial];
    if(look.published) return;
    if(prop==end_) look.expected=val(2);
    else {
      int mask=val(2),offset=val(6);
      if(!look.chunks.emplace(mask,offset).second) return;
      auto& region=look.masks[mask];region.arc=val(5);
      for(unsigned i=7;i<=item->code(k).getAtomCount();++i) region.ids.insert(val(i));
    }
    publish(serial,look);
  }
};
}
r_exec::Controller* inspection_support(r_code::_View* v){return new InspectionSupport(v);}

