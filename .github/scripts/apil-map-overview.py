"""APIL 0.2.19: all saved routes on the map and toggle-to-save joining."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os

archive = Path('source/APIL-source.zip')
with ZipFile(archive) as z:
    files = {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
version = files['src/apil_release.hpp'].decode().split('apilVersion[]="', 1)[1].split('"', 1)[0]
if tuple(map(int, version.split('.'))) >= (0, 2, 19):
    print('Map overview already applied:', version)
    raise SystemExit(0)
assert version == '0.2.18', version

def patch(path, old, new):
    s = files[path].decode('utf-8-sig')
    assert s.count(old) == 1, (path, s.count(old), old[:100])
    files[path] = s.replace(old, new, 1).encode('utf-8')

patch('src/route_catalog.hpp', ' static constexpr float launchRadius=15.0f;', '''
 std::string nextJoinedRouteName()const{
    // Reuse the first free number. Deletion and reopening need no counter file.
    for(size_t number=1;;++number){
        auto name=std::string(u8"Склеенный маршрут ")+std::to_string(number);
        if(std::none_of(entries.begin(),entries.end(),[&](const auto& r){return r.name==name;}))return name;
    }
 }
 static constexpr float launchRadius=15.0f;''')
patch('src/controller.cpp', 'u8"Объединённый маршрут "+std::to_string(routeCatalog.entries.size()+1)',
      'routeCatalog.nextJoinedRouteName()')
anchor = '''        }else if(parts.size()==5&&parts[0]==L"route"&&parts[1]==L"mapPair"){'''
patch('src/controller.cpp', anchor, r'''        }else if(parts.size()==3&&parts[0]==L"route"&&parts[1]==L"mapAll"){
            std::wostringstream packet;
            packet<<std::setprecision(9)<<L"{\"routeMapOverview\":{\"token\":"<<jsonString(parts[2]);
            size_t total=0;
            bool tooLarge=false;
            std::vector<std::vector<Point>> geometry;
            for(const auto& saved:routeCatalog.entries){
                geometry.push_back(inputEnterMarkers(saved.points,saved.input));
                total+=geometry.back().size();
                if(geometry.back().size()>100000||total>500000){tooLarge=true;break;}
            }
            if(tooLarge){
                packet<<L",\"error\":"<<jsonString(L"Слишком много точек для одновременного показа маршрутов (лимит 500 000).")<<L"}}";
                webUi.send(packet.str());return;
            }
            packet<<L",\"routes\":[";
            bool comma=false;
            for(size_t index=0;index<routeCatalog.entries.size();++index){
                const auto& saved=routeCatalog.entries[index];
                const auto& points=geometry[index];
                if(points.size()<2)continue;
                if(comma)packet<<L",";
                comma=true;
                auto wide=[](const std::string& value){
                    int count=MultiByteToWideChar(CP_UTF8,0,value.data(),int(value.size()),nullptr,0);
                    std::wstring out(size_t(count),L'\0');
                    if(count)MultiByteToWideChar(CP_UTF8,0,value.data(),int(value.size()),out.data(),count);
                    return out;
                };
                packet<<L"{\"id\":"<<jsonString(wide(saved.id))<<L",\"name\":"<<jsonString(wide(saved.name))
                      <<L",\"color\":"<<jsonString(wide(routeHex(saved.color)))<<L",\"points\":[";
                bool pointComma=false;
                for(const auto& p:points){
                    if(pointComma)packet<<L",";
                    pointComma=true;
                    packet<<L"["<<p.x<<L","<<p.y<<L","<<p.z<<L","<<p.direction<<L","<<p.enterCount<<L","<<p.waitMs<<L"]";
                }
                packet<<L"]}";
            }
            packet<<L"]}}";webUi.send(packet.str());return;
''' + anchor)
patch('ui/app.js', 'function update(next){', '''function update(next){
    if(next.routeMapOverview){routeEditor.receiveAllRoutes(next.routeMapOverview);return;}''')
editor = Path('.github/scripts/apil-map-overview.js').read_text(encoding='utf-8')
patch('ui/route-editor.js', 'const project=q=>', editor+'\nconst project=q=>')
patch('ui/route-editor.js', 'function update(){updateMapJoin();', 'function update(){updateMapJoin();updateOverview();')
patch('ui/route-editor.js', '      if(!a||!b)return;\n      const token=', '''      if(!a||!b)return;
      overviewEditing=false;overviewFirst=null;overviewVisible=false;
      ++overviewToken;overviewLoading=false;overviewStatus('');syncOverview();
      const token=''')
patch('ui/route-editor.js', '      pendingFit=true;\n      if(redraw)draw();', '      if(!overviewVisible)pendingFit=true;\n      if(redraw)draw();')
patch('ui/route-editor.js', 'const ready=!!(d.a&&d.b),both=ready&&d.exit!==null&&d.entry!==null;', '''const ready=!!(d.a&&d.b),both=ready&&d.exit!==null&&d.entry!==null;
      joinButton('exit').hidden=!!d.fromOverview;joinButton('entry').hidden=!!d.fromOverview;''')
patch('ui/route-editor.js', 'beginMapJoin,receiveMapJoin,cancelMapJoin,select',
      'beginMapJoin,receiveMapJoin,receiveAllRoutes,cancelMapJoin,select')
patch('ui/route-editor.js', 'if(!joinDraft)return;\n      joinDraft=null;', '''if(overviewEditing){overviewEditing=false;overviewFirst=null;syncOverview();}
      if(!joinDraft){dock.classList.remove('is-joining');syncExpansion();return;}
      joinDraft=null;''')
patch('ui/route-editor.js', 'cancelMapJoin(false);return;\n          }\n          if(s.message!==d.baselineMessage', '''const fromOverview=d.fromOverview;
              cancelMapJoin(false);
              if(fromOverview){overviewStatus('Склеенный маршрут сохранён.');requestOverview(false);}
              return;
          }
          if(s.message!==d.baselineMessage''')
patch('ui/route-editor.js', "joinButton('reset').onclick=()=>{if(joinDraft)", "joinButton('reset').onclick=()=>{if(joinDraft?.fromOverview){joinDraft=null;joinPanel.hidden=true;overviewFirst=null;overviewStatus('Нажми точку выхода первого маршрута.');draw();return;}if(joinDraft)")
patch('ui/route-editor.js', 'function fit(city=false){', 'function fit(city=false){if(!city&&overviewVisible&&overviewRoutes.length){fitOverview();draw();return;}')
patch('ui/route-editor.js', '   if(joinDraft?.a&&joinDraft.b){', '''   if(overviewVisible)drawOverview();
   if(joinDraft?.a&&joinDraft.b){''')
patch('ui/route-editor.js', "   }else{\n   markerLayer.style.visibility='';", "   }else if(overviewVisible){markerLayer.style.visibility='hidden';endpointLayer.style.visibility='hidden';\n   }else{\n   markerLayer.style.visibility='';")
patch('ui/route-editor.js', '    if(joinDraft&&!pan){', '''    if(overviewVisible&&!pan){
        if(overviewEditing&&pickOverviewPoint(x,y)){e.preventDefault();return;}
        pan=true;
    }
    if(joinDraft&&!pan){''')
patch('ui/route-editor.js', "if(event.key!=='Escape')return;", "if(event.key!=='Escape')return;if(overviewEditing){cancelOverview();return;}")
files['ui/css/district.css'] += b'''
.route-overview-toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:10px 0;background:var(--surface,#25282c)}
.route-overview-toolbar [role=status]{flex:1 1 240px;font-size:12px;color:#c4cbd3}
.route-overview-toolbar [aria-pressed=true]{border-color:#60aaff;background:#31465e;color:#fff}
.route-overview-toolbar [hidden]{display:none}
'''
for path in ('src/apil_release.hpp', 'ui/app.js', 'ui/index.html'):
    text=files[path].decode('utf-8-sig')
    assert version in text, path
    files[path]=text.replace(version,'0.2.19').encode('utf-8')
files['src/map_overview_tests.cpp']=r'''
#include "route_catalog.hpp"
#include "route_merge.hpp"
#include <cassert>
int main(){
    const auto dir=std::filesystem::temp_directory_path()/"apil-overview-number-tests";
    std::filesystem::remove_all(dir);
    RouteCatalog c;c.open(dir);
    std::vector<Point> a{{0,0,0,10},{10,0,0,10},{20,0,0,10}},b{{10,0,0,10},{20,0,0,10},{30,0,0,10}};
    assert(c.add(a,"Original A")&&c.add(b,"Original B"));
    assert(c.nextJoinedRouteName()==u8"Склеенный маршрут 1");
    std::vector<Point> joined;assert(mergeRouteAt(a,1,b,0,joined));
    assert(c.add(joined,c.nextJoinedRouteName()));
    assert(c.entries[2].name==u8"Склеенный маршрут 1");
    assert(c.add(joined,c.nextJoinedRouteName()));
    assert(c.entries[3].name==u8"Склеенный маршрут 2");
    assert(c.erase(2));
    RouteCatalog reopened;reopened.open(dir);
    assert(reopened.nextJoinedRouteName()==u8"Склеенный маршрут 1");
    assert(reopened.entries[0].name=="Original A"&&reopened.entries[0].points.size()==a.size());
    assert(reopened.entries[1].name=="Original B"&&reopened.entries[1].points.size()==b.size());
    assert(reopened.erase(2));
    assert(reopened.nextJoinedRouteName()==u8"Склеенный маршрут 1");
    std::filesystem::remove_all(dir);
}
'''.encode('utf-8')
tmp = archive.with_suffix('.0.2.19.tmp')
with ZipFile(tmp, 'w', compression=ZIP_DEFLATED, compresslevel=6) as z:
    for name, body in sorted(files.items()): z.writestr(name, body)
with ZipFile(tmp) as z: assert z.testzip() is None
os.replace(tmp, archive)
print('APIL 0.2.19: map overview and toggle-to-save route joining')
