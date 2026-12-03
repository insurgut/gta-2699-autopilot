#!/usr/bin/env python3
"""APIL 0.2.14: explicit route locking, ordered tracking, and non-destructive joins."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from tempfile import TemporaryDirectory
import os, shutil, subprocess
archive=Path("source/APIL-source.zip")
with ZipFile(archive) as z:
    assert z.testzip() is None
    files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}

def apply_cruise_fix():
    """APIL 0.2.15: brake only for real overspeed, not the acceleration ramp."""
    with ZipFile(archive) as z:
        assert z.testzip() is None
        f={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
    if b'apilVersion[]="0.2.15"' in f['src/apil_release.hpp']:
        print('APIL 0.2.15 already applied')
        return
    assert b'apilVersion[]="0.2.14"' in f['src/apil_release.hpp']
    def change(path, old, new):
        body=f[path].decode('utf-8-sig')
        assert body.count(old)==1, (path, old[:150], body.count(old))
        f[path]=body.replace(old,new,1).encode('utf-8')
    # A filtered acceleration demand can be lower than the actual speed even
    # when the route permits acceleration. It must not be a braking target.
    # Preserve the immediate brake for real limits, stops and traffic conflicts.
    change('src/speed_profile.hpp','struct SpeedDemand {',r'''// Distances and speeds are in metres and m/s. A clear-road cruise
// coasts through a small overspeed band instead of alternating W/S.
inline float routeBrakeDuty(float actual,float requested,bool cruise){
    const float excess=actual-requested;
    if(!cruise)return excess>.6f?1.0f:0.0f;
    if(excess<=1.4f)return 0.0f;
    return std::clamp((excess-1.0f)*.45f,.18f,1.0f);
}
struct SpeedDemand {''')
    change('src/controller.cpp',
        '        output.targetSpeed=speedDemand.update(now,output.targetSpeed,speed,gpsDriving||smartEnabled(improvements.anticipatorySpeed));',
        '''        const float requestedTarget=output.targetSpeed;
        const bool clearCruise=!gpsDriving&&!enterApproachActive&&!obstacleNearby&&
            !forwardDetour.active()&&!trafficRisk.entity&&requestedTarget>=maximum()-.15f;
        output.targetSpeed=speedDemand.update(now,output.targetSpeed,speed,gpsDriving||smartEnabled(improvements.anticipatorySpeed));''')
    change('src/controller.cpp',
        'const float brakeDuty=gpsDriving?gpsBrakeModel.brakeDuty(speed,output.targetSpeed):(speed>output.targetSpeed+.6f?1.0f:0.0f);',
        'const float brakeDuty=gpsDriving?gpsBrakeModel.brakeDuty(speed,output.targetSpeed):routeBrakeDuty(speed,requestedTarget,clearCruise);')
    # The old passing width intentionally yielded to adjacent lanes, even if
    # the vehicles' physical footprints could never overlap. Keep the actual
    # collision predictor and the route obstacle/stop mechanisms unchanged.
    change('src/traffic_prediction.hpp',
        'const float passingWidth=std::clamp(hw+t.box.halfWidth+2.4f,3.5f,5.5f);',
        'const float passingWidth=std::clamp(hw+t.box.halfWidth+.35f,.5f,12.0f);')
    change('src/traffic_horn_tests.cpp',
        'assert(approach(3.1f,45,-11).approaching(1200,car,6,1.05f,2.5f,0)==7);',
        '''assert(approach(3.1f,45,-11).approaching(1200,car,6,1.05f,2.5f,0)==0);
 assert(approach(1.0f,45,-11).approaching(1200,car,6,1.05f,2.5f,0)==7);''')
    change('src/traffic_horn_tests.cpp',
        'assert(approach(-3,-32,16).approaching(1200,car,6,1.05f,2.5f,0)==7);',
        '''assert(approach(-3,-32,16).approaching(1200,car,6,1.05f,2.5f,0)==0);
 assert(approach(-1,-32,16).approaching(1200,car,6,1.05f,2.5f,0)==7);''')
    f['src/cruise_braking_tests.cpp']=r'''#include "speed_profile.hpp"
#include <cassert>
int main(){
    // Clear road: actual speed 20 m/s; target slightly lower or higher.
    assert(routeBrakeDuty(20,19,true)==0);
    assert(routeBrakeDuty(20,20,true)==0);
    assert(routeBrakeDuty(20,21,true)==0);
    assert(routeBrakeDuty(20,18,true)>0&&routeBrakeDuty(20,18,true)<1);
    assert(routeBrakeDuty(25,20,true)==1);
    // A real upcoming limit or obstruction retains immediate braking.
    assert(routeBrakeDuty(20,19,false)==1);
    assert(routeBrakeDuty(20,0,false)==1);
    // The acceleration ramp may lag the actual vehicle speed.
    SpeedDemand demand;
    demand.update(1000,25,10);
    const float ramp=demand.update(1100,25,12);
    assert(ramp<12);
    assert(routeBrakeDuty(12,25,true)==0);
    assert(routeBrakeDuty(12,25,false)==0);
}
'''.encode('utf-8')
    for path,old,new in [
        ('src/apil_release.hpp','apilVersion[]="0.2.14"','apilVersion[]="0.2.15"'),
        ('src/apil_release.hpp','apilVersionWide[]=L"0.2.14"','apilVersionWide[]=L"0.2.15"'),
        ('ui/app.js',"version:'0.2.14'","version:'0.2.15'"),
        ('ui/index.html','<span data-text="version">0.2.14</span>','<span data-text="version">0.2.15</span>')]:
        change(path,old,new)
    # Test the actual source headers before publishing the archive.
    with TemporaryDirectory() as td:
        dest=Path(td)
        for name,body in f.items():
            if name.startswith('src/') and name.endswith(('.hpp','.h','.cpp')):
                p=dest/name
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(body)
        for test in ('cruise_braking_tests','traffic_horn_tests'):
            exe=dest/test
            subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra',
                str(dest/'src'/ (test+'.cpp')),'-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
    tmp=archive.with_suffix('.0.2.15.tmp')
    with ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
        for name,body in sorted(f.items()):z.writestr(name,body)
    with ZipFile(tmp) as z:
        assert z.testzip() is None and b'0.2.15' in z.read('src/apil_release.hpp')
    os.replace(tmp,archive)
    print('APIL 0.2.15: cruise overspeed coasting, actual target braking and lane-aware yielding')

if any(v in files['src/apil_release.hpp'] for v in (b'apilVersion[]="0.2.14"',b'apilVersion[]="0.2.15"')):
    apply_cruise_fix()
    raise SystemExit(0)
assert b'apilVersion[]="0.2.13"' in files['src/apil_release.hpp'], "Expected APIL 0.2.13"
def replace(path,before,after):
    source=files[path].decode('utf-8-sig')
    count=source.count(before)
    if count!=1:
        raise RuntimeError(f'{path}: expected one anchor, found {count}: {before[:120]}')
    files[path]=source.replace(before,after,1).encode('utf-8')
def put(path,body):
    files[path]=body.encode('utf-8')
put('src/route_progress_lock.hpp',r'''#pragma once
#include "route.hpp"
struct RouteProjection { float raw=0,t=0,gap=0,cross=0,length=0; };
inline RouteProjection projectRouteEdge(Point a,Point b,Point car){
    float dx=b.x-a.x,dy=b.y-a.y,dz=b.z-a.z,n=dx*dx+dy*dy+dz*dz;
    float t=n>1e-6f?((car.x-a.x)*dx+(car.y-a.y)*dy+(car.z-a.z)*dz)/n:1;
    float clamped=std::clamp(t,0.0f,1.0f);
    return {t,clamped,
       distance(car,{a.x+dx*clamped,a.y+dy*clamped,a.z+dz*clamped,0}),
       distance(car,{a.x+dx*t,a.y+dy*t,a.z+dz*t,0}),std::sqrt(n)};
}
// Advance in route order only. A nearer parallel road or a later crossing
// cannot win a global closest-point search. Respect the next stop/action.
inline size_t lockedRouteSegment(const std::vector<Point>&r,size_t from,Point car,size_t stopAt=SIZE_MAX){
    if(r.size()<2)return 0;
    const size_t end=std::min(stopAt,r.size()-1);
    if(!end)return 0;
    size_t i=std::min(from,end-1);
    float traveled=0;
    for(unsigned step=0;step<64&&i+1<end;++step){
        const auto current=projectRouteEdge(r[i],r[i+1],car);
        const auto next=projectRouteEdge(r[i+1],r[i+2],car);
        const bool passed=current.raw>=1.0f&&current.cross<=5.0f&&
                          next.gap<=current.gap+.15f;
        const bool corner=distance(car,r[i+1])<=1.2f&&current.raw>=.65f&&
                          next.raw>=0&&next.gap+.12f<current.gap;
        const bool duplicate=current.length<.01f&&current.gap<=1.2f;
        if(!passed&&!corner&&!duplicate)break;
        traveled+=current.length;
        if(traveled>45.0f)break;
        ++i;
    }
    return i;
}
''')
replace('src/route_sections.hpp','#include "route.hpp"','#include "route.hpp"\n#include "route_progress_lock.hpp"')
replace('src/route_sections.hpp',r''' if(r.size()<2)return 0;
 size_t end=std::min(r.size()-1,stopAt);if(!end)return 0;from=std::min(from,end-1);size_t best=from;float gap=1e30f;
 for(size_t i=from;i<end&&i<=from+8;i++){auto a=r[i],b=r[i+1];float dx=b.x-a.x,dy=b.y-a.y,dz=b.z-a.z,n=dx*dx+dy*dy+dz*dz,t=n>.0001f?std::clamp(((car.x-a.x)*dx+(car.y-a.y)*dy+(car.z-a.z)*dz)/n,0.0f,1.0f):0,d=distance(car,{a.x+t*dx,a.y+t*dy,a.z+t*dz,0});if(d<gap){gap=d;best=i;}}
 return best;''',' return lockedRouteSegment(r,from,car,stopAt);')
replace('src/driving.hpp',r'''    float best=std::numeric_limits<float>::infinity(),bestT=0;size_t bestI=from;
    // Limited forward search prevents jumping between remote portions of a crossing.
    size_t search=std::max(size_t(8),size_t(speed*0.2f));
    for(size_t i=from;i<end&&i<=from+search;i++){
        auto a=r[i],b=r[i+1];float dx=b.x-a.x,dy=b.y-a.y,dz=b.z-a.z;
        float length=dx*dx+dy*dy+dz*dz;
        float t=length>1e-4f?std::clamp(((pos.x-a.x)*dx+(pos.y-a.y)*dy+(pos.z-a.z)*dz)/length,0.0f,1.0f):0;
        Point p{a.x+t*dx,a.y+t*dy,a.z+t*dz,0};float d=distance(pos,p);
        if(d<best){best=d;bestT=t;bestI=i;}
    }''',r'''    const size_t bestI=lockedRouteSegment(r,from,pos,end);
    const auto projection=projectRouteEdge(r[bestI],r[bestI+1],pos);
    const float best=projection.gap,bestT=projection.t;''')
replace('src/route_catalog.hpp',r''' size_t nearestLaunch(Point position)const{
  size_t index=nearestStart(position);
  return index<entries.size()&&canLaunch(position,entries[index].points)?index:SIZE_MAX;
 }''',r''' size_t nearestLaunch(Point position,size_t preferred=SIZE_MAX,float hysteresis=0)const{
  if(preferred>=entries.size()||!canLaunch(position,entries[preferred].points))preferred=SIZE_MAX;
  size_t index=nearestStart(position,preferred,hysteresis);
  return index<entries.size()&&canLaunch(position,entries[index].points)?index:SIZE_MAX;
 }
 size_t launchIndex(Point position,size_t selected,bool manual)const{
  if(manual)return selected<entries.size()&&canLaunch(position,entries[selected].points)?selected:SIZE_MAX;
  return nearestLaunch(position,selected,3.0f);
 }''')
put('src/route_merge.hpp',r'''#pragma once
#include "route.hpp"
// Only join the actual end of A to the actual start of B; do not infer a
// connector across a median, a bridge, an opposing lane or a large gap.
inline bool mergeRoutePoints(const std::vector<Point>&a,const std::vector<Point>&b,std::vector<Point>&out){
    if(a.size()<2||b.size()<2||a.size()+b.size()>100000)return false;
    const Point&end=a.back();const Point&start=b.front();
    const float gap=distance(end,start);
    if(gap>3.0f||std::abs(end.z-start.z)>1.0f)return false;
    size_t ai=a.size()-1,bi=0;
    while(ai>0&&distance(end,a[ai])<.2f)--ai;
    while(bi+1<b.size()&&distance(start,b[bi])<.2f)++bi;
    float ax=end.x-a[ai].x,ay=end.y-a[ai].y,bx=b[bi].x-start.x,by=b[bi].y-start.y;
    float al=std::hypot(ax,ay),bl=std::hypot(bx,by);
    if(al<.1f||bl<.1f||ax*bx+ay*by<-.05f*al*bl)return false;
    if(gap>.25f){
        float dx=start.x-end.x,dy=start.y-end.y,dl=std::hypot(dx,dy);
        if(dl<.1f||ax*dx+ay*dy<.25f*al*dl||bx*dx+by*dy<.25f*bl*dl)return false;
    }
    auto joined=a;
    if(gap<=.05f){
        auto& seam=joined.back();
        if(seam.enterCount+start.enterCount>255||uint64_t(seam.waitMs)+start.waitMs>86400000)return false;
        seam.enterCount+=start.enterCount;seam.waitMs+=start.waitMs;
        joined.insert(joined.end(),b.begin()+1,b.end());
    }else{
        Point seam=start;seam.speedLimit=0;seam.ignoreObstacles=false;seam.noRecordedBraking=false;
        seam.direction=b[1].direction;
        joined.push_back(seam);joined.insert(joined.end(),b.begin()+1,b.end());
    }
    if(!std::all_of(joined.begin(),joined.end(),[](const Point&p){return valid(p);}))return false;
    out=std::move(joined);return true;
}
''')
replace('src/controller.cpp','#include "route_sections.hpp"','#include "route_sections.hpp"\n#include "route_merge.hpp"')
replace('src/controller.cpp','selectSavedRoute(routeCatalog.nearestLaunch(point()));','selectSavedRoute(routeCatalog.nearestLaunch(point(),selectedRoute,3.0f));')
replace('src/controller.cpp','const auto closest=routeCatalog.nearestLaunch(point());','const auto closest=routeCatalog.launchIndex(point(),selectedRoute,routeManuallySelected);')
replace('src/controller.cpp','        routeManuallySelected=false;\n        requestJoin(RoutePick{0,0,0,0,0,true}', '        requestJoin(RoutePick{0,0,0,0,0,true}')
replace('src/controller.cpp','else requestJoin(nearestRoutePoint(route,point()),resumeReverse,true,now);','else if(resumePick.valid)requestJoin(resumePick,resumeReverse,false,now);else stop(L"Не удалось подъехать к выбранному участку. Выбери точку через End.");') if files['src/controller.cpp'].decode().count('else requestJoin(nearestRoutePoint(route,point()),resumeReverse,true,now);')==1 else None
# The two formerly global recovery paths are deliberately treated separately:
# arming can retry the explicit point; actual tracking loss must not jump to a
# different strand of a loop. Existing forward detour / physical recovery stay.
source=files['src/controller.cpp'].decode()
needle='else requestJoin(nearestRoutePoint(route,point()),resumeReverse,true,now);'
if source.count(needle)==2:
    source=source.replace(needle,'else if(resumePick.valid)requestJoin(resumePick,resumeReverse,false,now);else stop(L"Не удалось подъехать к выбранному участку. Выбери точку через End.");',1)
    source=source.replace(needle,'else {routeManuallySelected=true;stop(L"Маршрут потерян. Соседние участки не выбираются автоматически. Выбери продолжение через End.");}',1)
    files['src/controller.cpp']=source.encode('utf-8')
else:
    raise RuntimeError('Unexpected recovery anchors')
replace('src/controller.cpp',r'''            if(parts[1]==L"select"&&index!=SIZE_MAX){routeManuallySelected=true;selectSavedRoute(index);message=L"Маршрут выбран вручную.";}''',r'''            if(parts[1]==L"auto"){routeManuallySelected=false;selectNearbyStart();message=L"Автовыбор ближайшего старта включён.";}
            else if(parts[1]==L"select"&&index!=SIZE_MAX){routeManuallySelected=true;selectSavedRoute(index);message=L"Маршрут закреплён. Del запускает только его.";}
            else if(parts[1]==L"merge"&&parts.size()==4&&index!=SIZE_MAX){
                if(overlay.selecting()){message=L"Сначала заверши выбор точки через End.";updateWebState();return;}
                size_t second=SIZE_MAX;
                for(size_t i=0;i<routeCatalog.entries.size();++i)
                    if(std::wstring(routeCatalog.entries[i].id.begin(),routeCatalog.entries[i].id.end())==parts[3])second=i;
                if(second==SIZE_MAX||second==index){message=L"Выбери два разных маршрута.";updateWebState();return;}
                const auto& a=routeCatalog.entries[index];const auto& b=routeCatalog.entries[second];
                std::vector<Point> merged;
                if(!mergeRoutePoints(inputEnterMarkers(a.points,a.input),inputEnterMarkers(b.points,b.input),merged)){
                    message=L"Финиш первого и старт второго должны совпадать по направлению и находиться не дальше 3 м.";updateWebState();return;
                }
                RouteInputs mergedInput;
                if(a.input.pace==RecordedPace::Enabled&&b.input.pace==RecordedPace::Enabled)mergedInput.pace=RecordedPace::Enabled;
                else if(a.input.pace!=RecordedPace::Unavailable||b.input.pace!=RecordedPace::Unavailable)mergedInput.pace=RecordedPace::Disabled;
                const auto endpoints=b.endpoints;
                WaitingMarkers joinedWaits;
                for(size_t id:{index,second}){
                    WaitingMarkers from;auto path=routeCatalog.file(id);path+=L".waiting";
                    from.load(path,[](uint32_t model){return passability(model)==WAIT_OBJECT;});
                    for(const auto&m:from.entries){
                        bool duplicate=std::any_of(joinedWaits.entries.begin(),joinedWaits.entries.end(),[&](const auto&old){return old.model==m.model&&distance(old.pose,m.pose)<.25f;});
                        if(!duplicate)joinedWaits.entries.push_back(m);
                    }
                }
                if(joinedWaits.entries.size()>4096){message=L"Слишком много объектов ожидания для объединения.";updateWebState();return;}
                if(!routeCatalog.add(merged,u8"Объединённый маршрут "+std::to_string(routeCatalog.entries.size()+1),0,&mergedInput)){
                    message=L"Не удалось сохранить объединённый маршрут.";updateWebState();return;
                }
                size_t newIndex=routeCatalog.entries.size()-1;auto waitPath=routeCatalog.file(newIndex);waitPath+=L".waiting";
                if(!routeCatalog.setEndpointSettings(newIndex,endpoints)||!joinedWaits.save(waitPath)){
                    routeCatalog.erase(newIndex);message=L"Не удалось сохранить настройки объединённого маршрута. Исходные маршруты не изменены.";updateWebState();return;
                }
                routeManuallySelected=true;selectSavedRoute(newIndex);
                message=L"Маршруты объединены в новый. Исходные сохранены. Проезды препятствий будут изучены заново.";
            }''')
replace('ui/app.js',"row.append(select,rename,settings,remove);target.append(row);}}",r'''row.append(select,rename,settings,remove);target.append(row);}
const tools=document.createElement('div');tools.className='route-merge-tools';
const auto=document.createElement('button');auto.type='button';auto.className='button button-small';auto.textContent='Автовыбор старта';auto.disabled=state.playing||state.recording;
auto.onclick=()=>send('route|auto|0');tools.append(auto);
const first=state.routes.find(r=>r.id===state.selectedRoute);
if(first&&state.routes.length>1){
    const select=document.createElement('select');select.setAttribute('aria-label','Маршрут для соединения с выбранным');
    select.disabled=state.playing||state.recording;
    for(const r of state.routes){if(r.id===first.id)continue;const option=document.createElement('option');option.value=r.id;option.textContent=r.name;select.append(option);}
    const join=document.createElement('button');join.type='button';join.className='button button-small';join.textContent='Соединить →';join.disabled=state.playing||state.recording;
    join.onclick=()=>{if(select.value)send('route|merge|'+first.id+'|'+select.value);};
    const hint=document.createElement('p');hint.className='description';hint.textContent='Выбранный маршрут → начало второго. Новый маршрут сохраняется отдельно. Исходные не изменяются.';
    tools.append(select,join,hint);
}
target.append(tools);}''')
files['ui/css/district.css']+=b'\n.route-merge-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:12px}.route-merge-tools select{flex:1;min-width:100px;max-width:100%}.route-merge-tools .description{flex-basis:100%;margin:2px 0}\n'
for name,before,after in [
    ('src/apil_release.hpp','apilVersion[]="0.2.13"','apilVersion[]="0.2.14"'),
    ('src/apil_release.hpp','apilVersionWide[]=L"0.2.13"','apilVersionWide[]=L"0.2.14"'),
    ('ui/app.js',"version:'0.2.13'","version:'0.2.14'"),
    ('ui/index.html','<span data-text="version">0.2.13</span>','<span data-text="version">0.2.14</span>')]:
    replace(name,before,after)
put('src/route_lock_merge_tests.cpp',r'''#include "route_catalog.hpp"
#include "route_sections.hpp"
#include "driving.hpp"
#include "route_merge.hpp"
#include <cassert>
int main(){
    std::vector<Point> a{{0,0,0,10},{10,0,0,10},{20,0,0,10}};
    std::vector<Point> b{{20,0,0,10},{30,0,0,10},{40,0,0,10}};
    a.back().waitMs=500;a.back().speedLimit=8;b.front().enterCount=1;b[1].noRecordedBraking=true;
    std::vector<Point> out;
    assert(mergeRoutePoints(a,b,out)&&out.size()==5);
    assert(out[2].waitMs==500&&out[2].enterCount==1&&out[2].speedLimit==8);
    assert(out[3].noRecordedBraking);
    auto distant=b;distant[0].y=5;assert(!mergeRoutePoints(a,distant,out));
    auto higher=b;higher[0].z=2;assert(!mergeRoutePoints(a,higher,out));
    auto opposite=b;opposite[1].x=10;assert(!mergeRoutePoints(a,opposite,out));
    auto parallel=b;for(auto&p:parallel)p.y=2;assert(!mergeRoutePoints(a,parallel,out));
    auto joined=b;joined[0].x=21;assert(mergeRoutePoints(a,joined,out)&&out.size()==6);
    // A close later strand must not steal the current segment.
    std::vector<Point> loop{{0,0,0,10},{20,0,0,10},{20,1,0,10},{0,1,0,10}};
    assert(lockedRouteSegment(loop,0,{10,.9f,0,0})==0);
    assert(routePolicySegment(loop,0,{10,.9f,0,0})==0);
    assert(driveOutput(loop,0,{10,.9f,0,0},1,0,5,20).segment==0);
    assert(lockedRouteSegment(a,0,{13,0,0,0})==1);
    assert(lockedRouteSegment(a,0,{13,0,0,0},1)==0);
    assert(lockedRouteSegment(a,1,{5,0,0,0})==1);
    RouteCatalog cat;cat.entries.resize(2);cat.entries[0].points=a;
    cat.entries[1].points={{1,2,0,10},{11,2,0,10}};
    assert(cat.launchIndex({1,2,0,0},0,true)==0);
    assert(cat.launchIndex({1,2,0,0},0,false)==0);
    cat.entries[1].points={{100,0,0,10},{110,0,0,10}};
    assert(cat.launchIndex({100,0,0,0},0,true)==SIZE_MAX);
    assert(cat.launchIndex({100,0,0,0},0,false)==1);
    return 0;
}
''')
with TemporaryDirectory() as td:
    dest=Path(td)
    for name in ('ui/app.js','src/route_lock_merge_tests.cpp'):
        (dest/Path(name).name).write_bytes(files[name])
    if shutil.which('node'):subprocess.run(['node','--check',str(dest/'app.js')],check=True)
    for name,content in files.items():
        if name.startswith('src/') and name.endswith('.hpp'):(dest/Path(name).name).write_bytes(content)
    if shutil.which('g++'):
        subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra',str(dest/'route_lock_merge_tests.cpp'),'-o',str(dest/'route-tests')],check=True)
        subprocess.run([str(dest/'route-tests')],check=True)
tmp=archive.with_suffix('.0.2.14.tmp')
with ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(tmp) as z:
    assert z.testzip() is None and b'0.2.14' in z.read('src/apil_release.hpp')
os.replace(tmp,archive)
print('APIL 0.2.14: route locking, ordered tracking, merge UI and native tests')

apply_cruise_fix()
