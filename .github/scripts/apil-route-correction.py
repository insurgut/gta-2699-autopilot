"""APIL 0.2.21: right-mouse local route correction, persisted on release."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os
archive=Path('source/APIL-source.zip')
with ZipFile(archive) as z:files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
version=files['src/apil_release.hpp'].decode().split('apilVersion[]="',1)[1].split('"',1)[0]
if tuple(map(int,version.split('.')))>=(0,2,21):print('Correction already applied:',version);raise SystemExit(0)
assert version=='0.2.20',version
root=Path('.github/scripts')
def patch(path,old,new):
    s=files[path].decode('utf-8-sig');assert s.count(old)==1,(path,s.count(old),old[:100])
    files[path]=s.replace(old,new,1).encode('utf-8')
patch('src/controller.cpp','#include "route_chain.hpp"','#include "route_chain.hpp"\n#include "route_correction.hpp"')
anchor='        }else if(parts.size()>=2&&parts[0]==L"route"&&parts[1]==L"mergeChain"){'
patch('src/controller.cpp',anchor,(root/'apil-route-correction-handler.inc').read_text(encoding='utf-8')+anchor)
files['src/route_correction.hpp']=(root/'apil-route-correction.hpp').read_bytes()
files['src/route_correction_tests.cpp']=(root/'apil-route-correction-tests.cpp').read_bytes()
patch('src/route_catalog.hpp',' bool update(size_t index,const std::vector<Point>& points){',r'''
 bool replaceGeometry(size_t index,const std::vector<Point>& points,const RouteInputs& input){
    if(index>=entries.size())return false;
    auto target=file(index),temp=target,backup=target;
    temp+=".tmp";backup+=".before-correction";
    if(!writeRoute(temp,points,&input))return false;
    std::error_code ec;
    if(!std::filesystem::copy_file(target,backup,std::filesystem::copy_options::overwrite_existing,ec)||ec)return false;
    if(!replaceRouteFile(temp,target))return false;
    entries[index].points=points;entries[index].input=input;return true;
 }
 bool update(size_t index,const std::vector<Point>& points){''')
path='ui/route-editor.js'
patch(path,'const project=q=>',(root/'apil-route-correction.js').read_text(encoding='utf-8')+'\nconst project=q=>')
patch(path,'  function cancelMapJoin(redraw=true){','''  function cancelMapJoin(redraw=true){
      if(correctionSaving)return;
      if(correctionEnabled)stopCorrection();''')
patch(path,"dock.classList.contains('is-joining'));","dock.classList.contains('is-joining')||dock.classList.contains('is-correcting'));")
patch(path,'function update(){updateMapJoin();updateOverview();','function update(){updateMapJoin();updateOverview();updateCorrection();')
patch(path,'pendingFit=true;showSelection();','pendingFit=!correctionEnabled;showSelection();')
patch(path,'   if(overviewVisible)drawOverview();','''   if(correctionEnabled){
       markerLayer.style.visibility='hidden';endpointLayer.style.visibility='hidden';drawCorrection();
   }else{
   if(overviewVisible)drawOverview();''')
patch(path,'drawWaitMarkers();drawEndpoints();}','drawWaitMarkers();drawEndpoints();}}')
patch(path,'receiveRouteChain,cancelMapJoin,select','receiveRouteChain,receiveCorrection,cancelMapJoin,select')
patch('ui/app.js','function update(next){','''function update(next){
    if(next.routeCorrection){routeEditor.receiveCorrection(next.routeCorrection);return;}''')
files['ui/css/district.css']+=b'''
.route-correction-active{cursor:grab;touch-action:none}
.route-correction-dragging{cursor:grabbing}
.route-map-dock.is-correcting .route-map-expand{display:none}
'''
for path in ('src/apil_release.hpp','ui/app.js','ui/index.html'):
    s=files[path].decode('utf-8-sig');assert version in s,path;files[path]=s.replace(version,'0.2.21').encode('utf-8')
tmp=archive.with_suffix('.0.2.21.tmp')
with ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(tmp) as z:assert z.testzip() is None
os.replace(tmp,archive);print('APIL 0.2.21: drag local route section with RMB and save on release')
