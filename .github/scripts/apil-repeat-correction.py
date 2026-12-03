"""APIL 0.2.22: continuous correction sessions and geometry-based validation."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os
archive=Path('source/APIL-source.zip')
with ZipFile(archive) as z:files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
version=files['src/apil_release.hpp'].decode().split('apilVersion[]="',1)[1].split('"',1)[0]
if tuple(map(int,version.split('.')))>=(0,2,22):print('Repeated correction already applied:',version);raise SystemExit(0)
assert version=='0.2.21',version
def patch(path,old,new):
    s=files[path].decode('utf-8-sig');assert s.count(old)==1,(path,s.count(old),old[:100])
    files[path]=s.replace(old,new,1).encode('utf-8')
patch('ui/route-editor.js', '''          correctionSaving=false;overviewStatus('Корректировка сохранена. Можно переместить маршрут ещё раз.');
          requestCorrection();''', '''          correctionSaving=false;
          delete correctionData.pendingOriginal;
          if(typeof reply.nextToken!=='string'||!reply.nextToken||reply.nextToken.length>64||reply.nextToken===reply.token){
              requestCorrection();return;
          }
          correctionData.token=reply.nextToken;
          overviewStatus('Корректировка сохранена. Можно сразу перетаскивать следующий участок.');''')
patch('src/route_correction.hpp', '#include <string>\nstruct RouteCorrectionSession {std::wstring token,id;uint64_t revision=0;};', r'''#include <string>
#include <cstring>
// Render refreshes must not invalidate an unchanged route's editing session.
inline uint64_t correctionGeometryStamp(const std::vector<Point>& points){
    uint64_t hash=1469598103934665603ull;
    auto mix=[&](uint32_t value){for(int i=0;i<4;++i){hash^=(value>>(i*8))&255u;hash*=1099511628211ull;}};
    mix(uint32_t(points.size()));
    for(const auto& p:points){
        for(float value:{p.x,p.y,p.z,p.speed,p.speedLimit,p.facingX,p.facingY,p.startHalfWidth,p.startHalfLength}){
            uint32_t bits=0;std::memcpy(&bits,&value,sizeof(bits));mix(bits);
        }
        mix(p.waitMs);mix(uint32_t(p.direction));mix(p.enterCount);
        mix(p.ignoreObstacles?1u:0u);mix(p.noRecordedBraking?1u:0u);
    }
    return hash;
}
struct RouteCorrectionSession {
    std::wstring token,id;uint64_t revision=0;
    inline static uint64_t serial=0;
    bool accepts(const std::wstring& request,const std::wstring& routeId,uint64_t geometry)const{
        return !token.empty()&&token==request&&id==routeId&&revision==geometry;
    }
    void advance(uint64_t geometry){
        revision=geometry;token=L"correction-native-"+std::to_wstring(++serial);
    }
};''')
patch('src/controller.cpp', '''                if(!error.empty())packet<<L",\\\"error\\\":"<<jsonString(error);
                if(points){packet<<L",\\\"points\\\":[";bool comma=false;''', '''                if(!error.empty())packet<<L",\\\"error\\\":"<<jsonString(error);
                if(!preview&&error.empty())packet<<L",\\\"nextToken\\\":"<<jsonString(routeCorrectionSession.token);
                if(points){packet<<L",\\\"points\\\":[";bool comma=false;''')
patch('src/controller.cpp','''            auto source=inputEnterMarkers(saved.points,saved.input);
            if(preview){
                routeManuallySelected=true;routeCorrectionSession={token,id,routeVisualRevision};reply(L"",&source);return;
            }
            if(routeCorrectionSession.token!=token||routeCorrectionSession.id!=id||routeCorrectionSession.revision!=routeVisualRevision){''','''            auto source=inputEnterMarkers(saved.points,saved.input);
            const auto geometry=correctionGeometryStamp(source);
            if(preview){
                routeManuallySelected=true;routeCorrectionSession={token,id,geometry};reply(L"",&source);return;
            }
            if(!routeCorrectionSession.accepts(token,id,geometry)){''')
patch('src/controller.cpp','''            ++routeVisualRevision;routeCorrectionSession={};''','''            ++routeVisualRevision;routeCorrectionSession.advance(correctionGeometryStamp(route));''')
patch('src/route_catalog.hpp','''    std::error_code ec;
    if(!std::filesystem::copy_file(target,backup,std::filesystem::copy_options::overwrite_existing,ec)||ec)return false;
    if(!replaceRouteFile(temp,target))return false;''','''    auto backupTemp=backup;backupTemp+=".tmp";
#ifdef _WIN32
    // MinGW filesystem copy_file(overwrite_existing) rejected the second save.
    // Stage the backup with the Windows API, then atomically replace it.
    if(!CopyFileW(target.c_str(),backupTemp.c_str(),FALSE))return false;
#else
    std::error_code ec;
    if(!std::filesystem::copy_file(target,backupTemp,std::filesystem::copy_options::overwrite_existing,ec)||ec)return false;
#endif
    if(!replaceRouteFile(backupTemp,backup)||!replaceRouteFile(temp,target))return false;''')
files['src/repeat_correction_tests.cpp']=r'''
#include "route_correction.hpp"
#include "route_catalog.hpp"
#include <cassert>
int main(){
    std::vector<Point> points{{0,0,10,20},{100,0,10,20},{200,0,10,20}};
    points[1].enterCount=2;points[1].waitMs=5000;
    const auto initial=correctionGeometryStamp(points);
    auto changed=points;changed[1].y=1;assert(correctionGeometryStamp(changed)!=initial);
    changed=points;changed[1].speedLimit=8;assert(correctionGeometryStamp(changed)!=initial);
    changed=points;changed[1].waitMs=0;assert(correctionGeometryStamp(changed)!=initial);
    RouteCorrectionSession session{L"preview",L"route",initial};
    for(int i=0;i<2048;++i){
        const auto old=session.token;
        assert(session.accepts(old,L"route",initial));
        session.advance(initial);
        assert(session.token.size()<64&&session.token!=old);
        assert(!session.accepts(old,L"route",initial));
        assert(!session.accepts(session.token,L"other",initial));
        assert(!session.accepts(session.token,L"route",initial+1));
    }
    const auto dir=std::filesystem::temp_directory_path()/"apil-repeated-correction-tests";
    std::filesystem::remove_all(dir);RouteCatalog catalog;catalog.open(dir);
    assert(catalog.add(points,"Repeated",0x123456));
    const auto id=catalog.entries[0].id;
    RouteInputs input;
    for(int i=1;i<=30;++i){
        const auto source=catalog.entries[0].points;
        std::vector<Point> edited;RouteInputs timing;
        assert(correctRouteGeometry(source,input,0,0,.1f,.2f,false,25,edited,timing));
        assert(catalog.replaceGeometry(0,edited,timing));
        catalog.open(dir);
        assert(catalog.entries.size()==1&&catalog.entries[0].id==id);
        const auto& saved=catalog.entries[0].points;
        assert(std::abs(saved.front().x-.1f*i)<.001f&&std::abs(saved.front().y-.2f*i)<.001f);
        assert(saved.front().z==10&&saved.back().x==200&&saved.back().y==0);
        unsigned enters=0,waits=0;for(const auto& p:saved){enters+=p.enterCount;waits+=p.waitMs;}
        assert(enters==2&&waits==5000);
        auto backup=catalog.file(0);backup+=".before-correction";
        std::vector<Point> previous;assert(loadRoute(backup,previous));
        assert(std::abs(previous.front().x-.1f*(i-1))<.001f);
    }
    std::filesystem::remove_all(dir);
}
'''.encode('utf-8')
for path in ('src/apil_release.hpp','ui/app.js','ui/index.html'):
    s=files[path].decode('utf-8-sig');assert version in s,path;files[path]=s.replace(version,'0.2.22').encode('utf-8')
tmp=archive.with_suffix('.0.2.22.tmp')
with ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(tmp) as z:assert z.testzip() is None
os.replace(tmp,archive);print('APIL 0.2.22: continuous repeatable correction sessions')
