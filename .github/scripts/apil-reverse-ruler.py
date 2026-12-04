"""APIL 0.2.26: independent maneuver pedals and a live rear distance ruler."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os
scripts=Path(__file__).parent
archive=Path('source/APIL-source.zip')
with ZipFile(archive) as z:
    assert z.testzip() is None
    files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
version=files['src/apil_release.hpp'].decode().split('apilVersion[]="',1)[1].split('"',1)[0]
if tuple(map(int,version.split('.')))>=(0,2,26):
    print('Reverse control/ruler already applied:',version);raise SystemExit(0)
assert version=='0.2.25',version
def patch(path,old,new):
    text=files[path].decode('utf-8-sig');assert text.count(old)==1,(path,text.count(old),old[:110])
    files[path]=text.replace(old,new,1).encode('utf-8')

for source,target in [('apil-reverse-control.hpp','reverse_control.hpp'),('apil-reverse-ruler.hpp','reverse_ruler.hpp'),('apil-reverse-control-tests.cpp','reverse_control_tests.cpp')]:
    files['src/'+target]=(scripts/source).read_bytes()
patch('src/reverse_maneuver.hpp','back.speed=back.speedLimit=1.5f','back.speed=back.speedLimit=3.0f')
# Existing geometry/persistence tests retain their coverage at the new speed.
text=files['src/reverse_maneuver_tests.cpp'].decode('utf-8-sig').replace('==1.5f','==3.0f').replace('targetSpeed<=1.5f','targetSpeed<=3.0f')
files['src/reverse_maneuver_tests.cpp']=text.encode('utf-8')
path='src/controller.cpp'
patch(path,'#include "reverse_maneuver.hpp"','#include "reverse_maneuver.hpp"\n#include "reverse_control.hpp"')
patch(path,' RouteCruiseBrake routeCruiseBrake;',
      ' RouteCruiseBrake routeCruiseBrake;ManeuverPedalLatch maneuverPedals;\nbool reverseRulerEditing=false;')
patch(path,'routeCruiseBrake.reset();fullGasSince=0;', 'routeCruiseBrake.reset();maneuverPedals.reset();fullGasSince=0;')
patch(path,'void prepareLap(uint64_t now,const std::vector<Point>*initial=nullptr){',
      'void prepareLap(uint64_t now,const std::vector<Point>*initial=nullptr){\n    reverseRulerEditing=false;overlay.reverseRuler(false,5);')
patch(path,'    tripHistory.observe(valid?sample.sampleBeat:now,',
'''    if(reverseRulerEditing&&(mode!=Mode::Idle||gpsDriving)){reverseRulerEditing=false;overlay.reverseRuler(false,5);}
    tripHistory.observe(valid?sample.sampleBeat:now,''')
patch(path,'if(gpsEnabled&&!gpsMarkerSuppressed&&mode==Mode::Idle&&',
      'if(gpsEnabled&&!reverseRulerEditing&&!gpsMarkerSuppressed&&mode==Mode::Idle&&')
patch(path,'auto output=gearDriveOutput(activeRoute,segment,point(),sample.forward.x,sample.forward.y,speed,maximum(),driveDirection,navigationStop,!gpsDriving&&smartEnabled(improvements.anticipatorySpeed),lookLimit,braking);',
'''auto output=straightManeuver?straightManeuverOutput(activeRoute,segment,point(),sample.forward.x,sample.forward.y,speed,maximum()):
            gearDriveOutput(activeRoute,segment,point(),sample.forward.x,sample.forward.y,speed,maximum(),driveDirection,navigationStop,!gpsDriving&&smartEnabled(improvements.anticipatorySpeed),lookLimit,braking);''')
patch(path,'        output.targetSpeed=speedDemand.update(now,output.targetSpeed,speed,gpsDriving||smartEnabled(improvements.anticipatorySpeed));',
'''        if(straightManeuver&&!avoidance.blocked)traceSpeedReason=driveDirection<0?L"Прямой отъезд назад":L"Прямой возврат на маршрут";
        if(straightManeuver){speedDemand.reset();output.targetSpeed=requestedTarget;}
        else output.targetSpeed=speedDemand.update(now,output.targetSpeed,speed,gpsDriving||smartEnabled(improvements.anticipatorySpeed));''')
patch(path,'            if(forwardDetour.active()){predictionPath.push_back(point());',
'''            if(straightManeuver){predictionPath={point(),activeRoute[segment+1]};path=&predictionPath;start=0;}
            else if(forwardDetour.active()){predictionPath.push_back(point());''')
patch(path,'                const float brakeDuty=gpsDriving?gpsBrakeModel.brakeDuty(speed,output.targetSpeed):routeCruiseBrake.update(speed,requestedTarget,clearCruise);',
'''                const auto dedicated=straightManeuver?maneuverPedals.update(driveDirection,speed,signedSpeed,requestedTarget,
                    straightManeuverGeometry(activeRoute,segment,point()).remaining,trafficRisk.entity!=0):ManeuverPedals{};
                const float brakeDuty=straightManeuver?(dedicated.brake?1.f:0.f):gpsDriving?gpsBrakeModel.brakeDuty(speed,output.targetSpeed):routeCruiseBrake.update(speed,requestedTarget,clearCruise);''')
patch(path,'                const float throttle=gpsDriving?std::clamp(',
      '                const float throttle=straightManeuver?(dedicated.gas?1.f:0.f):gpsDriving?std::clamp(')
patch(path,'                bool gas=!brake&&phase<throttle;',
      '                bool gas=!brake&&(straightManeuver?dedicated.gas:phase<throttle);')
patch(path,'if(raw==L"ready"){historyCursor=0;',
      'if(raw==L"ready"){reverseRulerEditing=false;overlay.reverseRuler(false,5);historyCursor=0;')
patch(path,'webPage=raw.substr(5);if(webPage==L"route")',
      'webPage=raw.substr(5);if(webPage!=L"route"){reverseRulerEditing=false;overlay.reverseRuler(false,5);}if(webPage==L"route")')
anchor='        }else if(parts.size()>=2&&parts[0]==L"reverse"&&parts[1]==L"set"){'
patch(path,anchor,'''        }else if(parts.size()==4&&parts[0]==L"reverse"&&parts[1]==L"preview"){
            if(parts[2]!=L"0"&&parts[2]!=L"1")return;
            size_t used=0;float meters=std::stof(parts[3],&used);
            if(used!=parts[3].size()||!validReverseMeters(meters)||meters==0)return;
            reverseRulerEditing=parts[2]==L"1"&&mode==Mode::Idle&&!gpsDriving;
            overlay.reverseRuler(reverseRulerEditing,meters);return;
'''+anchor)
patch(path,r'''<<sample.position.y<<L"],\"path\":[";''',
      r'''<<sample.position.y<<L"],\"heading\":["<<sample.forward.x<<L","<<sample.forward.y<<L"],\"vehicleHalfLength\":"<<sample.ownHalfLength<<L",\"path\":[";''')

path='src/overlay.hpp'
patch(path,'#include "gps_navigation.hpp"','#include "gps_navigation.hpp"\n#include "reverse_ruler.hpp"')
patch(path,'    GpsRibbonOverlay gpsBand;', '    bool reverseRulerEnabled=false;float reverseRulerMeters=5;\n    GpsRibbonOverlay gpsBand;')
patch(path,'    void gpsPrediction(',
      '    void reverseRuler(bool enabled,float meters){reverseRulerEnabled=enabled;reverseRulerMeters=std::clamp(meters,1.f,100.f);}\n    void gpsPrediction(')
anchor='        SelectObject(dc,oldFont);DeleteObject(font);ReleaseDC(hwnd,target);'
patch(path,anchor,(scripts/'apil-reverse-ruler-overlay.inc').read_text(encoding='utf-8')+anchor)

path='ui/route-editor.js'
patch(path,'  function syncReverse(){',
      (scripts/'apil-reverse-ruler-ui.js').read_text(encoding='utf-8')+'\n  function syncReverse(){')
patch(path,"      canvas.classList.toggle('route-reverse-active',reverseEnabled);",
      "      canvas.classList.toggle('route-reverse-active',reverseEnabled);syncReversePreview();")
patch(path,'drawEndpoints();drawReverseMarkers();}}','drawEndpoints();drawReverseMarkers();drawReverseRuler();}}')
patch(path,"'Укажи метры и нажми точку на маршруте. Затем выключи «Отъезд назад».'",
      "'Линейка позади машины: шаг 1 м, подписи 5 м. Укажи метры, выбери точку и выключи кнопку.'")
patch(path,"overviewStatus('Отъезд на '+request.meters+' м сохранён. Выключи кнопку, когда закончишь разметку.');",
      "overviewStatus('Отъезд на '+request.meters+' м сохранён.');")
patch(path,'return {draw,update,project,receiveReverseManeuver,',
      'return {draw,update,project,stopReversePreview,receiveReverseManeuver,')
patch('ui/app.js',"if(page!=='route')routeEditor.cancelMapJoin(false);",
      "if(page!=='route'){routeEditor.stopReversePreview();routeEditor.cancelMapJoin(false);}")

for path in ('src/apil_release.hpp','ui/app.js','ui/index.html'):
    text=files[path].decode('utf-8-sig');assert version in text,path
    files[path]=text.replace(version,'0.2.26').encode('utf-8')
temp=archive.with_suffix('.0.2.26.tmp')
with ZipFile(temp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(temp) as z:assert z.testzip() is None
os.replace(temp,archive)
print('APIL 0.2.26: dedicated reverse drive, continuous launch and live rear metre ruler')
