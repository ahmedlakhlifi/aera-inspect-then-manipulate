"""Run under Ubuntu. Isolated IIIM build; only adapter + GCC compatibility edits."""
from pathlib import Path
import shutil,subprocess,hashlib,json
root=Path(__file__).resolve().parent
dest=Path.home() / '.local' / 'share' / 'aera-inspect-then-manipulate'
# Build from the pinned public engine and its submodules in a private build directory.
revision = "77b570226d12052828ff5b7ee0ca968bf1702221"
upstream = dest / "upstream"
dest.mkdir(parents=True, exist_ok=True)
if not (upstream / ".git").is_dir():
    subprocess.run(["git", "clone", "--no-checkout", "https://github.com/IIIM-IS/AERA.git", str(upstream)], check=True)
subprocess.run(["git", "-C", str(upstream), "checkout", "--detach", revision], check=True)
subprocess.run(["git", "-C", str(upstream), "submodule", "update", "--init", "--recursive"], check=True)

s = dest / "source"
for component in ("AERA", "r_code", "r_comp", "r_exec", "usr_operators", "submodules/CoreLibrary"):
    shutil.copytree(upstream / component, s / component, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(".git", "Release", "inspection-build", "*.obj", "*.dll", "*.exe"))
seeds = s / "AERA/replicode_v1.2"
shutil.copyfile(seeds / "hand-grab-sphere.replicode", seeds / "webots-planning.replicode")
adapter = root / "adapter"
for target in ("AERA/webots_io.h", "AERA/inspection_io.inc", "usr_operators/TestProgram/inspection_support.cpp"):
    shutil.copyfile(adapter / Path(target).name, s / target)
subprocess.run(["git", "apply", "--whitespace=nowarn", str(adapter / "inspection.patch")], cwd=s, check=True)

def replace(file,old,new):
    p=s/file;text=p.read_text();p.write_text(text.replace(old,new))
replace('AERA/main.cpp','#include <winsock2.h>','#ifdef _WIN32\n#include <winsock2.h>\n#endif')
replace('r_exec/context.cpp','inline bool IPGMContext::evaluate()', 'bool IPGMContext::evaluate()')
replace('r_exec/auto_focus.cpp','inline void AutoFocusController::inject_input','void AutoFocusController::inject_input')
replace('r_exec/mem.cpp','max(highest_oid, objects->size() - 1)','max<size_t>(highest_oid, objects->size() - 1)')
replace('r_exec/mem.tpl.cpp','if (state_ == RUNNING)','if (this->state_ == S::RUNNING)')
replace('r_exec/mem.tpl.cpp','  deleted_ = true;','  this->deleted_ = true;')
replace('r_exec/mem.tpl.cpp','  objects_.clear();','  this->objects_.clear();')
# Windows CRITICAL_SECTION is reentrant. Match that behavior in the Linux port;
# the original default pthread mutex deadlocks on nested engine critical sections.
replace('submodules/CoreLibrary/CoreLibrary/utils.cpp','pthread_mutex_init(&cs_, NULL);',
        'pthread_mutexattr_t attr; pthread_mutexattr_init(&attr);\n  pthread_mutexattr_settype(&attr, PTHREAD_MUTEX_RECURSIVE);\n  pthread_mutex_init(&cs_, &attr); pthread_mutexattr_destroy(&attr);')
# PipeNN expects true on timeout. Upstream Linux returned true on success,
# causing queued reasoning jobs to be discarded during nonblocking polling.
replace('submodules/CoreLibrary/CoreLibrary/utils.cpp',
        'r = sem_timedwait(&s_, &t);\n  return r == 0;',
        'r = sem_timedwait(&s_, &t);\n  return r != 0;')
(s/'CMakeLists.txt').write_text('''cmake_minimum_required(VERSION 3.16)
project(AeraInspection LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
include_directories(AERA submodules/CoreLibrary/CoreLibrary r_code r_comp r_exec)
add_compile_definitions(EXECUTIVE_EXPORTS CORELIBRARY_EXPORTS WITH_DETAIL_OID)
add_compile_options(-fpermissive)
file(GLOB CORE r_code/*.cpp r_comp/*.cpp r_exec/*.cpp)
list(FILTER CORE EXCLUDE REGEX "[.](inline|tpl)[.]cpp$")
add_library(aera_core SHARED ${CORE} submodules/CoreLibrary/CoreLibrary/base.cpp submodules/CoreLibrary/CoreLibrary/utils.cpp submodules/CoreLibrary/CoreLibrary/xml_parser.cpp)
target_link_libraries(aera_core pthread dl stdc++fs)
file(GLOB_RECURSE USR usr_operators/*.cpp)
add_library(usr_operators SHARED ${USR})
target_link_libraries(usr_operators aera_core)
add_executable(aera_inspection AERA/AERA_main.cpp AERA/main.cpp AERA/test_mem.cpp
 AERA/IODevices/TCP/tcp_io_device.cpp AERA/IODevices/TCP/AERA_Protobuf/tcp_connection.cpp
 AERA/IODevices/TCP/AERA_Protobuf/tcp_data_message.pb.cc
 AERA/IODevices/video_screen/video_screen.cpp AERA/IODevices/video_screen/video_screen_io_device.cpp)
target_link_libraries(aera_inspection aera_core)
''')
subprocess.run(['cmake','-S',str(s),'-B',str(dest/'build'),'-DCMAKE_BUILD_TYPE=Release'],check=True)
subprocess.run(['cmake','--build',str(dest/'build'),'-j','4'],check=True)
runtime_seeds = root / ".aera-seeds"
runtime_seeds.mkdir(exist_ok=True)
for filename in ("std.replicode", "user.classes.replicode", "webots-planning.replicode"):
    shutil.copyfile(seeds / filename, runtime_seeds / filename)
exe=dest/'build/aera_inspection'
operators=dest/'build/libusr_operators.so'
(root/'linux-build.json').write_text(json.dumps(dict(executable=str(exe),sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
    learner_library_sha256=hashlib.sha256(operators.read_bytes()).hexdigest()),indent=2))
