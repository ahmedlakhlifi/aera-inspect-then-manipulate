// Demo-specific transport only. Learning, prediction and planning remain in IIIM r_exec.
#pragma once
#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#include <sys/socket.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <unistd.h>
using SOCKET = int;
#ifndef INVALID_SOCKET
constexpr int INVALID_SOCKET = -1;
#endif
#ifndef closesocket
inline void closesocket(int s) { close(s); }
#endif
inline void WSACleanup() {}
#endif
#include <sstream>
#include <stdexcept>
#include "../r_exec/mem.h"
#pragma comment(lib, "Ws2_32.lib")

template<class O, class S> class WebotsIo : public r_exec::MemExec<O, S> {
  SOCKET peer_ = INVALID_SOCKET;
  bool started_ = false;
  core::Timestamp last_{};
  r_code::Code *h_=nullptr, *c_=nullptr, *s_=nullptr, *position_=nullptr, *holding_=nullptr;
  unsigned ready_, move_, grab_, release_;
  unsigned measure_;
  r_code::Code *localized_=nullptr;
  r_code::Code *members_=nullptr,*look_end_=nullptr,*grasp_outcome_=nullptr;
  r_exec::Group *camera_group_=nullptr;
  int requested_=0,received_=0,bound_arc_=-1;
  bool exhausted_=false;
  std::vector<int> mask_arcs_;
  std::string input_buffer_;
  void sendLine(const std::string& line) {
    size_t n=0;
    while(n<line.size()) {
      int r=send(peer_, line.data()+n, (int)(line.size()-n), 0);
      if(r<=0) throw std::runtime_error("Webots connection closed while sending");
      n+=r;
    }
  }
  std::string receiveLine() {
    while(input_buffer_.size()<1048576) {
      auto split=input_buffer_.find('\n');
      if(split!=std::string::npos){
        std::string line=input_buffer_.substr(0,split);input_buffer_.erase(0,split+1);return line;
      }
      char data[8192];int n=recv(peer_,data,sizeof(data),0);
      if(n<=0) throw std::runtime_error("Webots connection closed while receiving");
      input_buffer_.append(data,n);
    }
    throw std::runtime_error("Invalid oversized Webots state");
  }
#include "inspection_io.inc"
public:
  ~WebotsIo() { if(peer_!=INVALID_SOCKET) closesocket(peer_); WSACleanup(); }
  bool load(const std::vector<r_code::Code*>* objects, core::uint32 in, core::uint32 out, core::uint32 self) override {
    if(!r_exec::MemExec<O,S>::load(objects,in,out,self)) return false;
    h_=r_exec::_Mem::find_object(objects,"h"); c_=r_exec::_Mem::find_object(objects,"c");
    s_=r_exec::_Mem::find_object(objects,"s"); position_=r_exec::_Mem::find_object(objects,"position");
    holding_=r_exec::_Mem::find_object(objects,"holding");
    localized_=r_exec::_Mem::find_object(objects,"localized");
    members_=r_exec::_Mem::find_object(objects,"sift_members");
    if(members_) {
      look_end_=r_exec::_Mem::find_object(objects,"look_end");
      grasp_outcome_=r_exec::_Mem::find_object(objects,"grasp_outcome");
      camera_group_=(r_exec::Group*)r_exec::_Mem::find_object(objects,"wrist_evidence");
      if(!look_end_ || !camera_group_) throw std::runtime_error("Incomplete SIFT inspection seed");
    }
    if(!localized_) throw std::runtime_error("Inspection seed lacks localized ontology");
    if(!h_ || !c_ || !s_ || !position_ || !holding_) throw std::runtime_error("Seed lacks required entities");
    ready_=r_exec::GetOpcode("ready"); move_=r_exec::GetOpcode("move");
    grab_=r_exec::GetOpcode("grab"); release_=r_exec::GetOpcode("release");
    measure_=r_exec::GetOpcode("measure");
#ifdef _WIN32
    WSADATA data; if(WSAStartup(MAKEWORD(2,2),&data)) return false;
#endif
    SOCKET listener=::socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);
#ifndef _WIN32
    int reuse=1; setsockopt(listener,SOL_SOCKET,SO_REUSEADDR,&reuse,sizeof(reuse));
#endif
    sockaddr_in addr{}; addr.sin_family=AF_INET; addr.sin_port=htons(8096);
    addr.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
    if(::bind(listener,(sockaddr*)&addr,sizeof(addr)) || listen(listener,1)) {
      closesocket(listener); throw std::runtime_error("Port 8096 unavailable; close the previous IIIM demo first");
    }
    std::cout<<"IIIM AERA Webots adapter listening on 127.0.0.1:8096"<<std::endl;
    peer_=accept(listener,nullptr,nullptr); closesocket(listener);
    if(peer_==INVALID_SOCKET) return false;
#ifdef _WIN32
    DWORD timeout=300000;
#else
    timeval timeout{300,0};
#endif
    setsockopt(peer_,SOL_SOCKET,SO_RCVTIMEO,(char*)&timeout,sizeof(timeout));
    int yes=1; setsockopt(peer_,IPPROTO_TCP,TCP_NODELAY,(char*)&yes,sizeof(yes));
    sendLine("HELLO IIIM-AERA 1\n"); return true;
  }
  r_code::Code* eject(r_code::Code* command) override {
    unsigned fn=(command->code(CMD_FUNCTION).atom_>>8)&0xff;
    auto args=command->code(CMD_ARGS).asIndex();
    if(fn==ready_) { started_=true; sendLine("START\n"); return command; }
    if(members_ && fn==measure_) return richMeasure(command,args);
    if(command->get_reference(command->code(args+1).asIndex())!=h_) return nullptr;
    std::ostringstream line;
    if(fn==move_) {
      float requested=command->code(args+2).asFloat();
      float actual=requested>20?20:(requested<-20?-20:requested);
      if(actual!=requested) {
        r_code::Code* executed=new r_exec::LObject(this);
        executed->code(0)=r_code::Atom::Object(r_exec::GetOpcode("cmd"),3);
        executed->code(1)=r_code::Atom::DeviceFunction(move_);
        executed->code(2)=r_code::Atom::IPointer(4);
        executed->code(3)=r_code::Atom::Float(1);
        executed->code(4)=r_code::Atom::Set(2);
        executed->code(5)=r_code::Atom::RPointer(0);
        executed->code(6)=r_code::Atom::Float(actual);
        executed->set_reference(0,h_);
        command=executed;
      }
      line<<"CMD move "<<actual<<"\n";
    }
    else if(fn==measure_) line<<"CMD inspect 0\n";
    else if(fn==grab_) line<<"CMD grab 0\n";
    else if(fn==release_) line<<"CMD release 0\n";
    else return nullptr;
    sendLine(line.str()); std::cout<<line.str(); return command;
  }
  void on_diagnostic_time_tick() override {
    if(!started_) return;
    auto now=r_exec::Now();
    if(last_!=core::Timestamp{} && now<last_+r_exec::_Mem::get_sampling_period()*8/10) return;
    sendLine("TICK\n");
    std::istringstream input(receiveLine()); std::string tag; double ph,pc,ps; int held,known;
    if(members_) {
      readSiftState(input,now,ph,held);
      pc=100;known=bound_arc_>=0;ps=bound_arc_;
    }
    else if(!(input>>tag>>ph>>pc>>ps>>held>>known) || tag!="STATE" || held<0 || held>2 || known<0 || known>1)
      throw std::runtime_error("Invalid Webots observation");
    auto end=now+r_exec::_Mem::get_sampling_period();
    r_exec::_Mem::inject_marker_value_from_io_device(h_,position_,r_code::Atom::Float((float)ph),now,end,r_exec::View::SYNC_PERIODIC,r_exec::_Mem::get_stdin());
    r_exec::_Mem::inject_marker_value_from_io_device(c_,position_,r_code::Atom::Float((float)pc),now,end,r_exec::View::SYNC_PERIODIC,r_exec::_Mem::get_stdin());
    // An unknown position is absent, never injected as a fake zero coordinate.
    if(known) r_exec::_Mem::inject_marker_value_from_io_device(s_,position_,r_code::Atom::Float((float)ps),now,end,r_exec::View::SYNC_PERIODIC,r_exec::_Mem::get_stdin());
    r_exec::_Mem::inject_marker_value_from_io_device(s_,localized_,r_code::Atom::Float((float)known),now,end,r_exec::View::SYNC_PERIODIC,r_exec::_Mem::get_stdin());
    std::vector<r_code::Code*> value;
    if(held) value.push_back(held==1?c_:s_);
    r_exec::_Mem::inject_marker_value_from_io_device(h_,holding_,value,now,end,r_exec::View::SYNC_PERIODIC,r_exec::_Mem::get_stdin());
    last_=now;
  }
};
