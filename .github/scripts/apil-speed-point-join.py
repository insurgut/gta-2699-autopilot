#!/usr/bin/env python3
"""APIL 0.2.17: cruise diagnostics, route progression and explicit map joins."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from tempfile import TemporaryDirectory
import os, subprocess
archive=Path("source/APIL-source.zip")
with ZipFile(archive) as z:
    assert z.testzip() is None
    files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
version=files['src/apil_release.hpp'].decode().split('apilVersion[]="',1)[1].split('"',1)[0]
if tuple(map(int,version.split('.')))>=(0,2,17):
    print('Already applied',version)
    raise SystemExit(0)
assert version=="0.2.16",version
def change(path,old,new):
    s=files[path].decode('utf-8-sig')
    if s.count(old)!=1:
        raise RuntimeError(f'{path}: expected one anchor, found {s.count(old)}: {old[:140]}')
    files[path]=s.replace(old,new,1).encode('utf-8')

# A single long edge used to be rejected BEFORE advancing, permanently
# stranding the cursor. Bound the total walk, not the first completed edge.
change('src/route_progress_lock.hpp',
'''        traveled+=current.length;
        if(traveled>45.0f)break;
        ++i;''',
'''        traveled+=current.length;
        ++i;
        if(traveled>45.0f)break;''')
change('src/route_progress_lock.hpp',
'''const bool duplicate=current.length<.01f&&current.gap<=1.2f;''',
'''const bool duplicate=current.length<.01f&&
            (current.gap<=1.2f||(next.raw>=0&&next.gap<=2.5f));''')

# Preview only route geometry, with a wider chord and median rejection of
# isolated recording jitter. Keep real bends, stops and explicit policies.
change('src/speed_profile.hpp',
''' for(size_t i=3;i+3<samples.size();i++){auto a=samples[i-3],b=samples[i],c=samples[i+3];float ax=b.x-a.x,ay=b.y-a.y,bx=c.x-b.x,by=c.y-b.y;
  if(std::hypot(ax,ay)<1||std::hypot(bx,by)<1)continue;
  float angle=std::abs(std::atan2(ax*by-ay*bx,ax*bx+ay*by));
  float mix=std::clamp((angle-10*3.14159265359f/180)/(10*3.14159265359f/180),0.0f,1.0f);mix=mix*mix*(3-2*mix);if(mix<=0)continue;
  float curvature=angle/6,turn=std::min(cap,std::sqrt(3.2f/std::max(.001f,curvature)));turn=cap+(turn-cap)*mix;
  float before=std::max(0.0f,float(i)*2-6);result=std::min(result,std::sqrt(turn*turn+2*3.2f*before));
 }''',
''' const size_t chord=5;
 auto bend=[&](size_t i){
    auto a=samples[i-chord],b=samples[i],c=samples[i+chord];
    const float ax=b.x-a.x,ay=b.y-a.y,bx=c.x-b.x,by=c.y-b.y;
    if(std::hypot(ax,ay)<1||std::hypot(bx,by)<1)return 0.0f;
    return std::abs(std::atan2(ax*by-ay*bx,ax*bx+ay*by));
 };
 for(size_t i=chord;i+chord<samples.size();++i){
    float angle=bend(i);
    if(i>chord&&i+chord+1<samples.size()){
        const float left=bend(i-1),right=bend(i+1);
        angle=std::max(std::min(left,angle),std::min(std::max(left,angle),right));
    }
    float mix=std::clamp((angle-12*3.14159265359f/180)/(12*3.14159265359f/180),0.0f,1.0f);
    mix=mix*mix*(3-2*mix);if(mix<=0)continue;
    const float curvature=angle/10.0f;
    float turn=std::min(cap,std::sqrt(3.2f/std::max(.001f,curvature)));turn=cap+(turn-cap)*mix;
    const float before=std::max(0.0f,float(i)*2-10.0f);
    result=std::min(result,std::sqrt(turn*turn+2*3.2f*before));
 }''')
change('src/speed_profile.hpp','struct SpeedDemand {',r'''// Clear cruise must use the real local target, not a stale acceleration ramp.
 // A small positive pedal floor overcomes drag at modest speed deficits.
inline float routeThrottleDuty(float actual,float requested,float filtered,bool cruise){
    if(!cruise)return std::clamp((filtered-actual)*.6f,0.0f,1.0f);
    const float error=requested-actual-.25f;
    if(error<=0)return 0;
    return std::clamp(.24f+error*.65f,0.0f,1.0f);
}
struct SpeedDemand {''')
change('src/driving.hpp',
'''struct DriveOutput {float steering,targetSpeed,error;size_t segment;bool arrived;};''',
'''struct DriveOutput {float steering,targetSpeed,error;size_t segment;bool arrived;
    float policyCap=1e9f,curveCap=1e9f,stopCap=1e9f;};''')
change('src/driving.hpp',
'''    float target=anticipate?anticipatedSpeed(r,bestI,projected,speed,cap,end):cap;
    target=std::min(target,routeSpeedAheadCap(r,bestI,pos,defaultCap,end));''',
'''    float curveCap=anticipate?anticipatedSpeed(r,bestI,projected,speed,cap,end):cap;
    const float policyCap=routeSpeedAheadCap(r,bestI,projected,defaultCap,end);
    float target=std::min(curveCap,policyCap);''')
change('src/driving.hpp',
'''            target=std::min(target,bendSpeedLimit(angle,std::hypot(dx,dy),cap,best));
        if(std::abs(angle)>1.4f)target=std::min(target,3.0f);
    }
    // Measure remaining path length, rather than distance through a corner.
    float remaining=distance(pos,r[bestI+1]);
    for(size_t j=bestI+1;j<end;j++)remaining+=distance(r[j],r[j+1]);
    target=std::min(target,std::sqrt(2*stopDeceleration*std::max(0.0f,remaining-1.0f)));''',
'''            curveCap=std::min(curveCap,bendSpeedLimit(angle,std::hypot(dx,dy),cap,best));
        if(std::abs(angle)>1.4f)curveCap=std::min(curveCap,3.0f);
    }
    target=std::min(target,curveCap);
    // Only scan as far as a stop could affect the current target.
    const float deceleration=std::max(.1f,stopDeceleration);
    const float necessary=target*target/(2*deceleration)+1.0f;
    float remaining=distance(projected,r[bestI+1]);
    for(size_t j=bestI+1;j<end&&remaining<necessary;j++)remaining+=distance(r[j],r[j+1]);
    const float stopCap=remaining>=necessary?1e9f:
        std::sqrt(2*deceleration*std::max(0.0f,remaining-1.0f));
    target=std::min(target,stopCap);''')
change('src/driving.hpp',
'''    return {steering,arrived?0:target,best,bestI,arrived};''',
'''    return {steering,arrived?0:target,best,bestI,arrived,policyCap,curveCap,stopCap};''')

# The merge is a new canonical route: no runtime nearest-route jumps and no
# artificial finish at the transition. Original route files remain untouched.
change('src/route_merge.hpp',
'''    if(a.size()<2||b.size()<2||a.size()+b.size()>100000)return false;''',
'''    if(a.size()<2||b.size()<2||a.size()+b.size()>100000)return false;
    if(a.back().direction!=b[1].direction)return false;''')
files['src/route_merge.hpp']+=r'''
inline bool mergeRouteAt(const std::vector<Point>&a,size_t exit,
                         const std::vector<Point>&b,size_t entry,std::vector<Point>&out){
    if(a.size()<2||b.size()<2||exit==0||exit>=a.size()||entry>=b.size()-1)return false;
    std::vector<Point> prefix(a.begin(),a.begin()+exit+1);
    std::vector<Point> suffix(b.begin()+entry,b.end());
    return mergeRoutePoints(prefix,suffix,out);
}
'''.encode()
path='src/controller.cpp'
change(path,
'''float traceTarget=0,traceSteer=0,traceError=0;''',
'''float traceTarget=0,traceSteer=0,traceError=0;
 const wchar_t* traceSpeedReason=L"";
 float traceRawTarget=0,traceGasDuty=0,traceBrakeDuty=0,fullGasStartSpeed=0;
 uint64_t fullGasSince=0;''')
change(path,
'''void release(){cancelHorn();speedDemand.reset();routeCruiseBrake.reset();''',
'''void release(){cancelHorn();speedDemand.reset();routeCruiseBrake.reset();fullGasSince=0;traceGasDuty=traceBrakeDuty=0;''')
change(path,
'''        if(radarEnabled()&&smartEnabled(improvements.trafficPrediction)&&trafficRisk.entity){output.targetSpeed''',
'''        if(!radarEnabled()||!smartEnabled(improvements.trafficPrediction)||!freshWaitScene)trafficRisk={};
        if(radarEnabled()&&smartEnabled(improvements.trafficPrediction)&&trafficRisk.entity){output.targetSpeed''')
change(path,
'''        const bool clearCruise=routeClearCruise(requestedTarget,localCap,
            !gpsDriving&&!enterApproachActive&&!obstacleNearby&&
            !forwardDetour.active()&&!trafficRisk.entity&&!output.arrived);
        output.targetSpeed=speedDemand.update(now,output.targetSpeed,speed,gpsDriving||smartEnabled(improvements.anticipatorySpeed));traceTarget=output.targetSpeed;traceSteer=output.steering;traceError=output.error;''',
'''        const bool clearCruise=routeClearCruise(requestedTarget,localCap,
            !gpsDriving&&!enterApproachActive&&!obstacleNearby&&!avoidance.blocked&&
            !forwardDetour.active()&&!trafficRisk.entity&&!output.arrived);
        traceRawTarget=requestedTarget;
        traceSpeedReason=L"Заданная скорость";
        if(!gpsDriving&&activeRoute.size()>1&&segment<activeRoute.size()-1){
            const auto& a=activeRoute[segment];const auto& b=activeRoute[segment+1];
            if(b.speedLimit>0)traceSpeedReason=L"Лимит участка";
            else if(recordedSpeedEdge(a,b))traceSpeedReason=L"Записанный темп";
            if(output.policyCap<localCap-.35f)traceSpeedReason=L"Ограничение впереди";
            if(output.curveCap<localCap-.35f&&output.curveCap<=output.policyCap&&output.curveCap<=output.stopCap)traceSpeedReason=L"Поворот";
            if(output.stopCap<localCap-.35f&&output.stopCap<=output.policyCap&&output.stopCap<=output.curveCap)traceSpeedReason=L"Остановка или финиш";
            if(forwardDetour.active())traceSpeedReason=L"Объезд";
            if(trafficRisk.entity&&trafficRisk.cap<=requestedTarget+.05f)traceSpeedReason=L"Трафик";
            if(enterApproachActive)traceSpeedReason=L"Подъезд к действию";
            if(avoidance.blocked)traceSpeedReason=L"Препятствие";
        }
        output.targetSpeed=speedDemand.update(now,output.targetSpeed,speed,gpsDriving||smartEnabled(improvements.anticipatorySpeed));
        if(clearCruise)output.targetSpeed=requestedTarget;
        traceTarget=output.targetSpeed;traceSteer=output.steering;traceError=output.error;''')
change(path,
'''                const float throttleError=output.targetSpeed-speed-(gpsDriving?.18f:(clearCruise?.25f:0));
                float throttle=std::clamp(throttleError*.6f,0.0f,1.0f);''',
'''                const float throttle=gpsDriving?std::clamp((output.targetSpeed-speed-.18f)*.6f,0.0f,1.0f):
                    routeThrottleDuty(speed,requestedTarget,output.targetSpeed,clearCruise);
                traceGasDuty=brake?0:throttle;traceBrakeDuty=brakeDuty;
                if(!gpsDriving&&clearCruise&&!brake&&throttle>=.99f&&requestedTarget-speed>2.0f){
                    if(!fullGasSince||speed>fullGasStartSpeed+.6f){fullGasSince=now;fullGasStartSpeed=speed;}
                    else if(now-fullGasSince>=3000)traceSpeedReason=L"Газ 100%: предел машины/игры или подъём";
                }else fullGasSince=0;''')
change(path,
'''<<L",\"navigatorTarget\":"<<(mode==Mode::Drive?traceTarget:maximum())*3.6f''',
'''<<L",\"speedReason\":"<<jsonString(mode==Mode::Drive&&!gpsDriving?traceSpeedReason:L"")
         <<L",\"rawTarget\":"<<(mode==Mode::Drive?traceRawTarget:maximum())*3.6f
         <<L",\"gasDuty\":"<<traceGasDuty*100<<L",\"brakeDuty\":"<<traceBrakeDuty*100
         <<L",\"navigatorTarget\":"<<(mode==Mode::Drive?traceTarget:maximum())*3.6f''')
change(path,
'''frame.reason=utf8(message);''',
'''frame.reason=utf8(message);
        if(mode==Mode::Drive&&!gpsDriving){
            frame.reason+=" | "+utf8(std::wstring(traceSpeedReason))+ " target="+std::to_string(traceRawTarget*3.6f)+
                " gas="+std::to_string(traceGasDuty*100)+" brake="+std::to_string(traceBrakeDuty*100);
        }''')
change(path,
'''        }else if((parts.size()==3||parts.size()==4)&&parts[0]==L"route"){''',
'''        }else if((parts.size()==3||parts.size()==4||parts.size()==8)&&parts[0]==L"route"){''')
change(path,
'''else if(parts[1]==L"merge"&&parts.size()==4&&index!=SIZE_MAX){''',
'''else if(((parts[1]==L"merge"&&parts.size()==4)||(parts[1]==L"mergeAt"&&parts.size()==8))&&index!=SIZE_MAX){''')
change(path,
'''                if(!mergeRoutePoints(inputEnterMarkers(a.points,a.input),inputEnterMarkers(b.points,b.input),merged)){
                    message=L"Финиш первого и старт второго должны совпадать по направлению и находиться не дальше 3 м.";updateWebState();return;
                }''',
'''                auto firstPoints=inputEnterMarkers(a.points,a.input);
                auto secondPoints=inputEnterMarkers(b.points,b.input);
                bool joined=false;
                if(parts[1]==L"mergeAt"){
                    auto parseIndex=[](const std::wstring& value,size_t& result){
                        if(value.empty()||value.find_first_not_of(L"0123456789")!=std::wstring::npos)return false;
                        try{const auto n=std::stoull(value);if(n>100000)return false;result=size_t(n);return true;}catch(...){return false;}
                    };
                    size_t exit=0,entry=0,firstCount=0,secondCount=0;
                    if(!parseIndex(parts[4],exit)||!parseIndex(parts[5],entry)||!parseIndex(parts[6],firstCount)||
                       !parseIndex(parts[7],secondCount)||firstCount!=firstPoints.size()||secondCount!=secondPoints.size()){
                        message=L"Маршрут изменился. Выбери обе точки заново.";updateWebState();return;
                    }
                    joined=mergeRouteAt(firstPoints,exit,secondPoints,entry,merged);
                }else joined=mergeRoutePoints(firstPoints,secondPoints,merged);
                if(!joined){
                    message=L"Точки перехода должны быть на одной дороге, совпадать по направлению и находиться не дальше 3 м.";updateWebState();return;
                }''')
# UI: use the existing map-selection state. The outgoing end of the selected
# segment and incoming start of the selected segment are explicit vertices.
path='ui/app.js'
change(path,"let routeSignature='';","let routeSignature='';let routeLinkDraft=null;")
change(path,
'''     tools.append(select,join,hint);''',
'''     const pointJoin=document.createElement('button');pointJoin.type='button';pointJoin.className='button button-small';
     pointJoin.disabled=state.playing||state.recording;
     pointJoin.textContent=routeLinkDraft?'Соединить в выбранной точке':'Запомнить точку выхода';
     pointJoin.onclick=()=>{
         const selected=routeEditor.selection;
         if(!selected||!state.path||state.path.length<2){hint.textContent='Сначала выбери отрезок на карте.';return;}
         if(!routeLinkDraft){
             routeLinkDraft={id:first.id,name:first.name,point:selected.to+1,count:state.path.length};
             routeSignature='';renderSavedRoutes();return;
         }
         if(routeLinkDraft.id===first.id){hint.textContent='Выбери второй маршрут в списке, затем его отрезок на карте.';return;}
         send(['route','mergeAt',routeLinkDraft.id,first.id,routeLinkDraft.point,selected.from,routeLinkDraft.count,state.path.length].join('|'));
         routeLinkDraft=null;routeSignature='';renderSavedRoutes();
     };
     const pointHint=document.createElement('p');pointHint.className='description';
     pointHint.textContent=routeLinkDraft?'Выход: '+routeLinkDraft.name+' · точка '+(routeLinkDraft.point+1)+'. Выбери другой маршрут, затем отрезок входа на карте.':'Для перехода внутри маршрута выбери отрезок на карте и запомни его конец.';
     tools.append(select,join,hint,pointJoin,pointHint);
     if(routeLinkDraft){
         const cancel=document.createElement('button');cancel.type='button';cancel.className='button button-small';cancel.textContent='Отменить выбор перехода';
         cancel.onclick=()=>{routeLinkDraft=null;routeSignature='';renderSavedRoutes();};tools.append(cancel);
     }''')
change(path,
'''setText(document.getElementById('navigator-target'),'Цель '+Math.round(state.navigatorTarget||0));''',
'''setText(document.getElementById('navigator-target'),'Цель '+Math.round(state.navigatorTarget||0)+(state.playing&&state.speedReason?' · '+state.speedReason:''));
     document.getElementById('navigator-target').title=state.playing?'Расчётная цель '+Math.round(state.rawTarget||0)+' км/ч · газ '+Math.round(state.gasDuty||0)+'% · тормоз '+Math.round(state.brakeDuty||0)+'%':'';''')
for path in ('src/apil_release.hpp','ui/app.js','ui/index.html'):
    s=files[path].decode('utf-8-sig')
    assert version in s,path
    files[path]=s.replace(version,'0.2.17').encode('utf-8')
files['src/speed_and_point_join_tests.cpp']=r'''
#include "driving.hpp"
#include "route_merge.hpp"
#include <cassert>
int main(){
    std::vector<Point> sparse{{0,0,0,20},{80,0,0,20},{160,0,0,20},{240,0,0,20}};
    assert(lockedRouteSegment(sparse,0,{90,0,0,0})==1);
    assert(driveOutput(sparse,0,{90,0,0,0},1,0,20,30).targetSpeed>29.9f);
    assert(routeThrottleDuty(19.44f,30,19.44f,true)==1);
    assert(routeThrottleDuty(19.44f,30,19.44f,false)==0);
    assert(routeThrottleDuty(20,20,20,true)==0);
    std::vector<Point> a{{0,0,0,20},{10,0,0,20},{20,0,0,20},{30,0,0,20}};
    std::vector<Point> b{{-10,0,0,20},{10,0,0,20},{25,0,0,20},{40,0,0,20}};
    a[1].speedLimit=8;b[2].noRecordedBraking=true;
    std::vector<Point> out;
    assert(mergeRouteAt(a,1,b,1,out));
    assert(out.size()==4&&out[1].speedLimit==8&&out[2].noRecordedBraking);
    assert(out.back().x==40&&a.size()==4&&b.size()==4);
    assert(!mergeRouteAt(a,0,b,1,out));
    assert(!mergeRouteAt(a,1,b,3,out));
    auto other=b;other[1].y=5;
    assert(!mergeRouteAt(a,1,other,1,out));
    auto reverse=b;reverse[2].direction=-1;
    assert(!mergeRouteAt(a,1,reverse,1,out));
}
'''.encode()
with TemporaryDirectory() as folder:
    root=Path(folder)
    for name,body in files.items():
        if name.startswith('src/') and name.endswith(('.hpp','.cpp','.h')) or name in ('ui/app.js','ui/route-editor.js'):
            p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(body)
    for test in ('speed_and_point_join_tests','straight_cruise_tests','cruise_braking_tests','route_lock_merge_tests','seamless_loop_tests','section_regressions_tests','no_recorded_braking_tests','no_braking_key_policy_tests','traffic_horn_tests'):
        exe=root/test
        subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-I',str(root/'src'),str(root/'src'/f'{test}.cpp'),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
    subprocess.run(['node','--check',str(root/'ui/app.js')],check=True)
tmp=archive.with_suffix('.0.2.17.tmp')
with ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(tmp) as z:
    assert z.testzip() is None and b'0.2.17' in z.read('src/apil_release.hpp')
os.replace(tmp,archive)
print('APIL 0.2.17: cruise diagnostics, throttle, ordered progress and point-to-point route joins')
