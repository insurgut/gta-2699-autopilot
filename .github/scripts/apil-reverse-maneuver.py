"""APIL 0.2.25: saved straight reverse-and-return maneuvers at route points."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os

scripts=Path(__file__).parent
archive=Path('source/APIL-source.zip')
with ZipFile(archive) as z:
    assert z.testzip() is None
    files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
version=files['src/apil_release.hpp'].decode().split('apilVersion[]="',1)[1].split('"',1)[0]
if tuple(map(int,version.split('.')))>=(0,2,25):
    print('Reverse maneuvers already applied:',version);raise SystemExit(0)
assert version=='0.2.24',version

def patch(path,old,new):
    text=files[path].decode('utf-8-sig');assert text.count(old)==1,(path,text.count(old),old[:110])
    files[path]=text.replace(old,new,1).encode('utf-8')

patch('src/route.hpp','bool noRecordedBraking=false; };','bool noRecordedBraking=false; float reverseMeters=0; unsigned maneuverLeg=0; };')
patch('src/route.hpp','&&std::isfinite(p.speedLimit)',
      '&&std::isfinite(p.reverseMeters)&&p.reverseMeters>=0&&(p.reverseMeters==0||p.reverseMeters>=1)&&p.reverseMeters<=100&&std::isfinite(p.speedLimit)')
patch('src/route.hpp','version>9','version>10')
patch('src/route.hpp','p.noRecordedBraking=v!=0;}if(!valid(p))',
      'p.noRecordedBraking=v!=0;}if(version>=10&&!(f>>p.reverseMeters))return false;if(!valid(p))')
patch('src/route.hpp','    const bool advanced=std::any_of(r.begin(),r.end(),[](const Point&p){return p.noRecordedBraking;});',
'''    const bool maneuvers=std::any_of(r.begin(),r.end(),[](const Point&p){return p.reverseMeters>0;});
    const bool advanced=maneuvers||std::any_of(r.begin(),r.end(),[](const Point&p){return p.noRecordedBraking;});''')
patch('src/route.hpp','(advanced?9:(pace?8:7))','(maneuvers?10:(advanced?9:(pace?8:7)))')
text=files['src/route.hpp'].decode('utf-8-sig')
old=next(line for line in text.splitlines() if 'for(auto&p:r) f<<p.x' in line)
new=old.replace('for(auto&p:r) f<<','for(auto&p:r) {f<<')
new=new.replace("<<'\\n';",";if(maneuvers)f<<' '<<p.reverseMeters;f<<'\\n';}")
patch('src/route.hpp',old,new)
files['src/reverse_maneuver.hpp']=(scripts/'apil-reverse-maneuver.hpp').read_bytes()
files['src/reverse_maneuver_tests.cpp']=(scripts/'apil-reverse-tests.cpp').read_bytes()

# Only actual route vertices carry actions; synthesized geometry must not duplicate them.
patch('src/route_selection.hpp','v.enterCount=0;v.waitMs=0;', 'v.enterCount=0;v.waitMs=0;v.reverseMeters=0;v.maneuverLeg=0;')
patch('src/route_correction.hpp','p.startHalfWidth,p.startHalfLength}', 'p.startHalfWidth,p.startHalfLength,p.reverseMeters}')
patch('src/route_correction.hpp','point.waitMs=0;point.enterCount=0;',
      'point.waitMs=0;point.enterCount=0;point.reverseMeters=0;point.maneuverLeg=0;')
patch('src/endpoint_settings.hpp','end.waitMs=0;end.enterCount=0;', 'end.waitMs=0;end.enterCount=0;end.reverseMeters=0;end.maneuverLeg=0;')
patch('src/seamless_loop.hpp','p.waitMs=0;p.enterCount=0;', 'p.waitMs=0;p.enterCount=0;p.reverseMeters=0;p.maneuverLeg=0;')
patch('src/waiting_stops.hpp','auto&p=route[i];if(p.waitMs<500)continue;',
      'auto&p=route[i];if(p.waitMs<500||p.reverseMeters>0||p.maneuverLeg)continue;')
patch('src/route_merge.hpp','seam.enterCount+=start.enterCount;seam.waitMs+=start.waitMs;',
'''if(seam.reverseMeters>0&&start.reverseMeters>0&&std::abs(seam.reverseMeters-start.reverseMeters)>.001f)return false;
        seam.reverseMeters=std::max(seam.reverseMeters,start.reverseMeters);
        seam.enterCount+=start.enterCount;seam.waitMs+=start.waitMs;''')
# Precision at the three maneuver stops; leave existing route-stop behavior intact.
patch('src/driving.hpp','const float necessary=target*target/(2*deceleration)+1.0f;',
'''const bool precise=r[end].reverseMeters>0||r[end].maneuverLeg>0;
    const float reserve=precise?.10f:1.0f;
    const float necessary=target*target/(2*deceleration)+reserve;''')
patch('src/driving.hpp','remaining-1.0f','remaining-reserve')
patch('src/driving.hpp','finalDist<(stopAt<r.size()?1.8f:3.0f)', 'finalDist<(precise?.35f:(stopAt<r.size()?1.8f:3.0f))')

path='src/controller.cpp'
patch(path,'#include "route_actions.hpp"','#include "route_actions.hpp"\n#include "reverse_maneuver.hpp"')
patch(path,'        if(!joinStaging){\n            auto canonical=',
      '        if(!joinStaging&&!hasReverseManeuvers(activeRoute)&&!hasReverseManeuvers(playbackRoute)){\n            auto canonical=')
patch(path,'    routeActions.reset();segment=0;pendingStop=nextStop(activeRoute,1);',
'''    if(!gpsDriving&&hasReverseManeuvers(activeRoute)){
        if(!radarEnabled()){stop(L"Для манёвров задним ходом включи проверку препятствий.");return;}
        std::vector<Point> expanded;
        if(!expandReverseManeuvers(activeRoute,expanded)){stop(L"Не удалось подготовить манёвры задним ходом.");return;}
        activeRoute=std::move(expanded);
    }
    routeActions.reset();segment=0;pendingStop=nextStop(activeRoute,!activeRoute.empty()&&activeRoute.front().reverseMeters>0?0:1);''')
# prepareLap precedes stop() in the translation unit.
patch(path,'Point point();\nLRESULT', 'Point point();bool radarEnabled();\nLRESULT')
patch(path,'    const bool markedSection=!gpsDriving&&mode!=Mode::Idle&&mode!=Mode::Record&&',
'''    const bool maneuverStop=pendingStop<activeRoute.size()&&activeRoute[pendingStop].reverseMeters>0&&
        routeActionInApproachRange(activeRoute,segment,point(),pendingStop,speed);
    const bool markedSection=!maneuverStop&&!gpsDriving&&mode!=Mode::Idle&&mode!=Mode::Record&&''')
patch(path,'prepareLap(now,&initial);forwardDetour.set', 'prepareLap(now,&initial);if(mode!=Mode::Armed)return;forwardDetour.set')
patch(path,'prepareLap(now);message=L"Круг завершён', 'prepareLap(now);if(mode==Mode::Armed)message=L"Круг завершён')
patch(path,'    if(mode==Mode::Drive&&!yieldingTraffic){',
'''    if(!gpsDriving&&mode==Mode::Drive&&straightManeuverEdge(activeRoute,segment)&&!radarEnabled())
        emergency(L"Манёвр остановлен: включи проверку препятствий.");
    if(mode==Mode::Drive&&!yieldingTraffic){''')
patch(path,'        const float lookLimit=gpsDriving?11.5f:65.0f;',
'''        const bool straightManeuver=!gpsDriving&&straightManeuverEdge(activeRoute,segment);
        if(straightManeuver)levelStraightManeuverEdge(activeRoute,segment,sample.position.z);
        const float lookLimit=straightManeuver?4.0f:gpsDriving?11.5f:65.0f;''')
patch(path,'const float braking=gpsDriving?gpsBrakeModel.planningDeceleration():4.5f;',
      'const float braking=straightManeuver?1.5f:gpsDriving?gpsBrakeModel.planningDeceleration():4.5f;')
patch(path,'        }else if(radarEnabled()){\n            enterStall.reset();',
'''        }else if(straightManeuver){
            // A configured straight maneuver never becomes a side detour or recovery.
            enterStall.reset();forwardDetour.reset();detour.clear();
            const float horizon=std::clamp(3.0f+speed*2,3.0f,10.0f);
            if(!scene.routeClear(car,activeRoute,segment,pendingStop,horizon)){
                avoidance.blocked=true;obstacleNearby=true;output.targetSpeed=0;
                message=L"Манёвр: путь перекрыт, жду освобождения прямого проезда.";
            }else message=activeRoute[segment+1].maneuverLeg==1?L"Манёвр: отъезжаю прямо назад.":L"Манёвр: возвращаюсь вперёд на маршрут.";
        }else if(radarEnabled()){
            enterStall.reset();''')
patch(path,'!gpsDriving&&!enterApproachActive&&!obstacleNearby&&!avoidance.blocked&&',
      '!gpsDriving&&!straightManeuver&&!enterApproachActive&&!obstacleNearby&&!avoidance.blocked&&')
patch(path,'else if(output.error>((forwardDetour.active()||forwardDetour.routeGoal)?35.0f:12.0f))',
      'else if(straightManeuver&&output.error>2.0f){emergency(L"Отклонение от прямой манёвра. Проверь положение машины и продолжи через End.");}\n        else if(output.error>((forwardDetour.active()||forwardDetour.routeGoal)?35.0f:12.0f))')
patch(path,'if(smartEnabled(improvements.autoRecovery)&&contactBackoff.update(now,closeToObstacle,speed))',
      'if(!straightManeuver&&smartEnabled(improvements.autoRecovery)&&contactBackoff.update(now,closeToObstacle,speed))')
patch(path,'if(smartEnabled(improvements.autoRecovery)&&radarEnabled()&&sample.radarValid&&grid.complete){\n                        size_t goalIndex=',
      'if(straightManeuver)emergency(L"Манёвр остановился. Проверь прямой путь и положение машины.");\n                    else if(smartEnabled(improvements.autoRecovery)&&radarEnabled()&&sample.radarValid&&grid.complete){\n                        size_t goalIndex=')
patch(path,'                size_t completed=pendingStop;pendingStop=nextStop(activeRoute,completed+1);',
'''                if(activeRoute[pendingStop].reverseMeters>0&&!rebaseReverseManeuver(activeRoute,pendingStop,point(),sample.forward.x,sample.forward.y)){
                    emergency(L"Не удалось определить прямое направление заднего хода.");return;
                }
                size_t completed=pendingStop;pendingStop=nextStop(activeRoute,completed+1);''')
anchor='        }else if(parts.size()>=2&&parts[0]==L"section"&&(parts[1]==L"save"||parts[1]==L"reset")){'
patch(path,anchor,(scripts/'apil-reverse-handler.inc').read_text(encoding='utf-8')+anchor)
patch(path,'<<(p.noRecordedBraking?1:0)<<L"]";comma=true;',
      '<<(p.noRecordedBraking?1:0)<<L","<<p.reverseMeters<<L"]";comma=true;')

patch('ui/app.js','    if(next.sectionEdit){',
      '    if(next.reverseManeuver){routeEditor.receiveReverseManeuver(next.reverseManeuver);return;}\n    if(next.sectionEdit){')
path='ui/route-editor.js'
anchor='  function syncCorrection(){'
patch(path,anchor,(scripts/'apil-reverse-ui.js').read_text(encoding='utf-8')+'\n'+anchor)
patch(path,'function update(){updateMapJoin();updateOverview();updateCorrection();',
      'function update(){updateMapJoin();updateOverview();updateCorrection();updateReverse();')
patch(path,'  drawWaitMarkers();drawEndpoints();}}', '  drawWaitMarkers();drawEndpoints();drawReverseMarkers();}}')
patch(path,'    if(!pan&&(s.playing||s.recording))return;const edge=nearest(x,y);',
      '    if(reverseEnabled&&!pan){pickReversePoint(x,y);e.preventDefault();return;}\n    if(!pan&&(s.playing||s.recording))return;const edge=nearest(x,y);')
patch(path,'return {draw,update,project,receiveSectionEdit,', 'return {draw,update,project,receiveReverseManeuver,receiveSectionEdit,')
files['ui/css/district.css']=files['ui/css/district.css']+b'\n.reverse-maneuver-controls{display:inline-flex;align-items:center;gap:8px}.reverse-maneuver-controls[hidden]{display:none}.reverse-maneuver-controls label{display:flex;align-items:center;gap:6px;white-space:nowrap}.reverse-maneuver-controls input{width:76px;padding:6px}.route-reverse-active{cursor:crosshair}\n'

for path in ('src/apil_release.hpp','ui/app.js','ui/index.html'):
    text=files[path].decode('utf-8-sig');assert version in text,path
    files[path]=text.replace(version,'0.2.25').encode('utf-8')
temp=archive.with_suffix('.0.2.25.tmp')
with ZipFile(temp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(temp) as z:assert z.testzip() is None
os.replace(temp,archive)
print('APIL 0.2.25: route-point reverse distance, automatic straight return and saved markers')
