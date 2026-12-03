#!/usr/bin/env python3
"""APIL 0.2.16: stable recorded-route cruise and geometric turn preview."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from tempfile import TemporaryDirectory
import os, subprocess

archive=Path("source/APIL-source.zip")
with ZipFile(archive) as z:
    assert z.testzip() is None
    files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
version=files['src/apil_release.hpp'].decode().split('apilVersion[]="',1)[1].split('"',1)[0]
if tuple(map(int,version.split('.')))>=(0,2,16):
    print("Already applied",version)
    raise SystemExit(0)
assert version=="0.2.15", "Expected APIL 0.2.15, got "+version

def change(path,old,new):
    s=files[path].decode('utf-8-sig')
    if s.count(old)!=1:
        raise RuntimeError(f"{path}: expected exactly one anchor: {old[:120]}")
    files[path]=s.replace(old,new,1).encode('utf-8')

# The turn preview must start on the locked route, not at the actual vehicle
# position. Cross-track corrections are steering, not road curvature.
change('src/driving.hpp',
'''    float target=anticipate?anticipatedSpeed(r,bestI,pos,speed,cap,end):cap;''',
'''    const Point projected{a.x+(b.x-a.x)*bestT,a.y+(b.y-a.y)*bestT,a.z+(b.z-a.z)*bestT,0};
    float target=anticipate?anticipatedSpeed(r,bestI,projected,speed,cap,end):cap;''')
change('src/driving.hpp',
'''    if(anticipate){target=std::min(target,bendSpeedLimit(angle,std::hypot(dx,dy),cap,best));if(std::abs(angle)>1.4f)target=std::min(target,3.0f);}''',
'''    if(anticipate){
        // Geometry already handles genuine bends. Do not slow down just
        // because the truck is correcting a slight cross-track error.
        if(best>2.5f&&std::abs(angle)>.35f)
            target=std::min(target,bendSpeedLimit(angle,std::hypot(dx,dy),cap,best));
        if(std::abs(angle)>1.4f)target=std::min(target,3.0f);
    }''')
# Existing distance-resampled chords remain route-local. Give high speed
# traffic time to see actual upcoming curves without looking at saved neighbors.
change('src/speed_profile.hpp',
''' float horizon=std::clamp(30.0f+speed*2.0f,30.0f,90.0f),arc=0,next=2;''',
''' float horizon=std::clamp(30.0f+speed*2.0f,30.0f,110.0f),arc=0,next=2;''')
change('src/speed_profile.hpp','struct SpeedDemand {',r'''// Distinguish steady cruise at ANY local pace from genuine upcoming limits.
inline bool routeClearCruise(float target,float localCap,bool clear){
    return clear&&localCap>.15f&&target>=localCap-.35f;
}
// Hysteresis eliminates alternate W/S taps at the set speed. Emergency
// stops, traffic and explicit upcoming lower caps bypass the cruise latch.
struct RouteCruiseBrake {
    bool latched=false;
    void reset(){latched=false;}
    float update(float actual,float target,bool cruise){
        const float excess=actual-target;
        if(!cruise){reset();return routeBrakeDuty(actual,target,false);}
        if(latched&&excess<=.55f)latched=false;
        if(!latched&&excess>1.4f)latched=true;
        return latched?std::clamp((excess-.55f)*.38f,.12f,1.0f):0.0f;
    }
};
struct SpeedDemand {''')
change('src/controller.cpp','GpsTurnPace gpsTurnPace;','GpsTurnPace gpsTurnPace;\n RouteCruiseBrake routeCruiseBrake;')
change('src/controller.cpp','void release(){cancelHorn();speedDemand.reset();','void release(){cancelHorn();speedDemand.reset();routeCruiseBrake.reset();')
change('src/controller.cpp','contactBackoff.reset();speedDemand.reset();','contactBackoff.reset();speedDemand.reset();routeCruiseBrake.reset();')
# Both normal tracking calls in the Drive state had anticipation disabled.
path='src/controller.cpp'
s=files[path].decode('utf-8-sig')
old='driveDirection,navigationStop,false,lookLimit,braking);'
assert s.count(old)==1
s=s.replace(old,'driveDirection,navigationStop,!gpsDriving&&smartEnabled(improvements.anticipatorySpeed),lookLimit,braking);')
old='driveDirection,pendingStop,false,lookLimit,braking);'
assert s.count(old)==1
s=s.replace(old,'driveDirection,pendingStop,!gpsDriving&&smartEnabled(improvements.anticipatorySpeed),lookLimit,braking);')
files[path]=s.encode('utf-8')
change(path,
'''        const bool clearCruise=!gpsDriving&&!enterApproachActive&&!obstacleNearby&&
            !forwardDetour.active()&&!trafficRisk.entity&&requestedTarget>=maximum()-.15f;''',
'''        float localCap=maximum();
        if(!gpsDriving&&activeRoute.size()>1&&segment<activeRoute.size()-1){
            const auto localProjection=projectRouteEdge(activeRoute[segment],activeRoute[segment+1],point());
            localCap=routeSpeedAt(activeRoute[segment],activeRoute[segment+1],localProjection.t,maximum());
        }
        const bool clearCruise=routeClearCruise(requestedTarget,localCap,
            !gpsDriving&&!enterApproachActive&&!obstacleNearby&&
            !forwardDetour.active()&&!trafficRisk.entity&&!output.arrived);''')
change(path,
'''routeBrakeDuty(speed,requestedTarget,clearCruise);''',
'''routeCruiseBrake.update(speed,requestedTarget,clearCruise);''')
# In steady cruise use the unfiltered set point with a small coast band;
# elsewhere keep existing acceleration ramp and all safety constraints.
change(path,
'''                float throttle=std::clamp((output.targetSpeed-speed-(gpsDriving?.18f:0))*0.6f,0.0f,1.0f);''',
'''                const float throttleError=output.targetSpeed-speed-(gpsDriving?.18f:(clearCruise?.25f:0));
                float throttle=std::clamp(throttleError*.6f,0.0f,1.0f);''')
# Release the other pedal before pressing a new one, including reverse.
change(path,
'''                bool ok=outputKey(driveDirection>0?0:1,gas);
                ok=outputKey(driveDirection>0?1:0,phase<brakeDuty&&speed>0.4f)&&ok;''',
'''                const size_t gasKey=driveDirection>0?0:1,brakeKey=driveDirection>0?1:0;
                bool ok=true;
                if(brake){ok=outputKey(gasKey,false);ok=outputKey(brakeKey,phase<brakeDuty&&speed>0.4f)&&ok;}
                else{ok=outputKey(brakeKey,false);ok=outputKey(gasKey,gas)&&ok;}''')
# Do not change GPS behavior or saved route data.
for path in ('src/apil_release.hpp','ui/app.js','ui/index.html'):
    s=files[path].decode('utf-8-sig')
    assert version in s, path
    files[path]=s.replace(version,'0.2.16').encode('utf-8')
files['src/straight_cruise_tests.cpp']=r'''#include "driving.hpp"
#include <cassert>
#include <cmath>
int main(){
    std::vector<Point> straight;
    for(int i=0;i<=200;++i)straight.push_back({float(i),.12f*std::sin(float(i)),0,20});
    auto on=driveOutput(straight,10,{10,0,0,0},1,0,20,20);
    assert(on.targetSpeed>19.9f);
    auto off=driveOutput(straight,10,{10,1.6f,0,0},1,0,20,20);
    assert(off.targetSpeed>19.9f);
    // Nearby parallel return is beyond the current route arc; cannot win.
    std::vector<Point> parallel;
    for(int i=0;i<=150;++i)parallel.push_back({float(i),0,0,20});
    for(int i=150;i>=0;--i)parallel.push_back({float(i),3,0,20});
    auto p=driveOutput(parallel,20,{20,1.7f,0,0},1,0,20,20);
    assert(p.segment==20&&p.targetSpeed>19.9f);
    std::vector<Point> bend{{0,0,0,20},{10,0,0,20},{20,0,0,20},{20,10,0,20},{20,100,0,20}};
    auto t=driveOutput(bend,0,{0,0,0,0},1,0,20,20);
    assert(t.targetSpeed<19);
    auto end=driveOutput(straight,195,{195,0,0,0},1,0,20,20);
    assert(end.targetSpeed<10);
    auto stop=driveOutput(straight,10,{10,0,0,0},1,0,20,20,12);
    assert(stop.targetSpeed<10);
    auto limited=straight;
    limited[11].speedLimit=12;
    auto local=driveOutput(limited,10,{10,0,0,0},1,0,12,20);
    assert(local.targetSpeed<=12);
    assert(routeClearCruise(12,12,true));
    assert(!routeClearCruise(10,12,true));
    assert(!routeClearCruise(12,12,false));
    RouteCruiseBrake brake;
    assert(brake.update(12.8f,12,true)==0);
    assert(brake.update(13.5f,12,true)>0);
    assert(brake.update(13.0f,12,true)>0);
    assert(brake.update(12.5f,12,true)==0);
    assert(brake.update(12.9f,12,true)==0);
    assert(brake.update(12,10,false)==1);
    assert(brake.update(12,0,false)==1);
    assert(brake.update(12.8f,12,true)==0);
}
'''.encode('utf-8')
with TemporaryDirectory() as folder:
    root=Path(folder)
    for name,body in files.items():
        if name.startswith('src/') and name.endswith(('.hpp','.cpp','.h')):
            p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(body)
    for test in ('straight_cruise_tests','cruise_braking_tests','route_lock_merge_tests','seamless_loop_tests','section_regressions_tests','no_recorded_braking_tests','no_braking_key_policy_tests'):
        subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-I',str(root/'src'),str(root/'src'/f'{test}.cpp'),'-o',str(root/test)],check=True)
        subprocess.run([str(root/test)],check=True)
tmp=archive.with_suffix('.0.2.16.tmp')
with ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(tmp) as z:
    assert z.testzip() is None and b'0.2.16' in z.read('src/apil_release.hpp')
os.replace(tmp,archive)
print("APIL 0.2.16: stable cruise, route-local curvature and regression tests")
