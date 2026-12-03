"""APIL 0.2.20: eight sequential map joins, saved as a single route."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os

archive=Path('source/APIL-source.zip')
with ZipFile(archive) as z:
    files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
version=files['src/apil_release.hpp'].decode().split('apilVersion[]="',1)[1].split('"',1)[0]
if tuple(map(int,version.split('.')))>=(0,2,20):
    print('Route chain already applied:',version);raise SystemExit(0)
assert version=='0.2.19',version
root=Path('.github/scripts')

def patch(path,old,new):
    s=files[path].decode('utf-8-sig')
    assert s.count(old)==1,(path,s.count(old),old[:100])
    files[path]=s.replace(old,new,1).encode('utf-8')

path='ui/route-editor.js'
s=files[path].decode('utf-8-sig')
start=s.index('  // Saved route overview and mouse-driven joining')
end=s.index('const project=q=>',start)
files[path]=(s[:start]+(root/'apil-route-chain.js').read_text(encoding='utf-8')+'\n'+s[end:]).encode('utf-8')
patch(path,'  function cancelMapJoin(redraw=true){','''  function cancelMapJoin(redraw=true){
      if(chainDraft?.saving)return;
      clearRouteChain();''')
s=files[path].decode('utf-8-sig')
start=s.index('  function beginMapJoin(first,second){')
end=s.index('  function receiveMapJoin(reply){',start)
files[path]=(s[:start]+'''  function beginMapJoin(first,second){
      if(busyOverview()||chainDraft?.saving||joinDraft?.saving||first===second)return;
      const routes=getState().routes;
      if(!routes.some(r=>r.id===first)||!routes.some(r=>r.id===second))return;
      cancelOverview();
      overviewButton('edit').onclick();
      overviewBar.scrollIntoView({block:'start',behavior:'smooth'});
  }
'''+s[end:]).encode('utf-8')
patch(path,'receiveAllRoutes,cancelMapJoin,select','receiveAllRoutes,receiveRouteChain,cancelMapJoin,select')
patch('ui/app.js','function update(next){','''function update(next){
    if(next.routeChainSaved){routeEditor.receiveRouteChain(next.routeChainSaved);return;}''')
patch('src/controller.cpp','#include "route_merge.hpp"','#include "route_merge.hpp"\n#include "route_chain.hpp"')
anchor='        }else if(parts.size()==3&&parts[0]==L"route"&&parts[1]==L"mapAll"){'
patch('src/controller.cpp',anchor,(root/'apil-route-chain-handler.inc').read_text(encoding='utf-8')+anchor)
files['src/route_chain.hpp']=(root/'apil-route-chain.hpp').read_bytes()
files['src/route_chain_tests.cpp']=(root/'apil-route-chain-tests.cpp').read_bytes()
files['ui/css/district.css']+=b'''
.route-chain-panel{max-width:min(360px,calc(100% - 24px))}
.route-chain-panel [data-chain=save]{width:100%;margin-top:8px}
.route-chain-pairs{font-size:12px;line-height:1.6;color:#63e6a0;margin:6px 0;overflow-wrap:anywhere}
.route-chain-panel[hidden]{display:none}
'''
for path in ('src/apil_release.hpp','ui/app.js','ui/index.html'):
    s=files[path].decode('utf-8-sig');assert version in s,path
    files[path]=s.replace(version,'0.2.20').encode('utf-8')
tmp=archive.with_suffix('.0.2.20.tmp')
with ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(tmp) as z:assert z.testzip() is None
os.replace(tmp,archive)
print('APIL 0.2.20: eight sequential map joins, atomic save, continue and undo')
