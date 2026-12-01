// Sensor transport. The binding is set only by a Replicode accept command.
  r_code::Code* richMeasure(r_code::Code* command,unsigned args) {
    auto who=command->get_reference(command->code(args+1).asIndex());
    unsigned size=command->code(args).getAtomCount();
    auto serial=size>1 ? int(command->code(args+2).asFloat()) : 0;
    if(bound_arc_>=0 || exhausted_) return nullptr;
    if(who==h_) {
      if((size==1 && requested_!=0) || (size==2 && (serial!=received_ || serial!=requested_)) ||
         (size!=1 && size!=2)) return nullptr;
      ++requested_;
      sendLine("CMD inspect "+std::to_string(requested_)+"\n");
    } else if(who==s_ && size==3 && serial==received_ && serial==requested_) {
      int region=int(command->code(args+3).asFloat());
      if(region==-1) {exhausted_=true;sendLine("SEARCH_END "+std::to_string(serial)+"\n");}
      else {
        if(region<0 || region>=int(mask_arcs_.size()) || mask_arcs_[region]<0)
          throw std::runtime_error("Invalid Replicode mask binding");
        bound_arc_=mask_arcs_[region];
        sendLine("BOUND "+std::to_string(serial)+" "+std::to_string(region)+" "+std::to_string(bound_arc_)+"\n");
      }
    } else return nullptr;
    return command;
  }

  void readSiftState(std::istringstream& in,core::Timestamp now,double& hand,int& held) {
    using namespace r_code;
    using namespace r_exec;
    std::string tag;int serial=0;
    if(!(in>>tag)) throw std::runtime_error("Missing observation");
    if(tag=="FEEDBACK") {
      int trial,y;
      if(!grasp_outcome_ || !(in>>trial>>y>>tag) || trial!=received_ || bound_arc_<0 || (y!=0 && y!=1))
        throw std::runtime_error("Invalid post-grasp outcome");
      std::vector<Atom> values{Atom::Float(trial),Atom::Float(y)};
      _Mem::inject_marker_value_from_io_device(s_,grasp_outcome_,values,now,now+_Mem::get_sampling_period(),View::SYNC_ONCE,camera_group_);
    }
    if((tag=="LOOK" && !(in>>serial)) || !(in>>hand>>held) ||
       held<0 || held>2 || hand<0 || hand>25) throw std::runtime_error("Invalid wrist state");
    if(tag=="LOOK") {
      if(serial!=requested_ || serial!=received_+1 || bound_arc_>=0) throw std::runtime_error("Unexpected wrist frame");
      int count;if(!(in>>count) || count<0 || count>2048) throw std::runtime_error("Invalid mask count");
      mask_arcs_.clear();int chunks=0;
      auto end=now+_Mem::get_sampling_period();
      for(int mask=0;mask<count;++mask) {
        int x,y,arc,n;
        if(!(in>>x>>y>>arc>>n) || x<0 || y<0 || arc< -1 || arc>25 || n<0 || n>65535)
          throw std::runtime_error("Invalid mask measurement");
        mask_arcs_.push_back(arc);
        int offset=0;
        do {
          std::vector<Atom> chunk;
          for(int v:{serial,mask,x,y,arc,offset}) chunk.push_back(Atom::Float(v));
          int limit=std::min(n,offset+100);
          for(;offset<limit;++offset) {
            int id;if(!(in>>id) || id<=0 || id>4000000) throw std::runtime_error("Invalid SIFT id");
            chunk.push_back(Atom::Float(id));
          }
          _Mem::inject_marker_value_from_io_device(s_,members_,chunk,now,end,View::SYNC_ONCE,camera_group_);
          ++chunks;
        }while(offset<n);
      }
      received_=serial;
      std::vector<Atom> footer{Atom::Float(serial),Atom::Float(chunks)};
      _Mem::inject_marker_value_from_io_device(s_,look_end_,footer,now,end,View::SYNC_ONCE,camera_group_);
    } else if(tag=="TRACK") {
      int arc;if(bound_arc_<0 || !(in>>arc) || arc< -1 || arc>25) throw std::runtime_error("Unexpected object tracking");
      if(arc>=0) bound_arc_=arc;
    } else if(tag!="SENSE") throw std::runtime_error("Unexpected observation type");
    std::string extra;if(in>>extra) throw std::runtime_error("Trailing wrist observation data");
  }

