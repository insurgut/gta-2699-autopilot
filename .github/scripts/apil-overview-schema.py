"""APIL 0.2.28: accept native overview points and keep routes visible on load/error."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os

archive=Path('source/APIL-source.zip')
with ZipFile(archive) as z:
    assert z.testzip() is None
    files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
version=files['src/apil_release.hpp'].decode().split('apilVersion[]="',1)[1].split('"',1)[0]
if tuple(map(int,version.split('.')))>=(0,2,28):
    print('Overview schema fix already applied:',version);raise SystemExit(0)
assert version=='0.2.27',version
def patch(path,old,new):
    text=files[path].decode('utf-8-sig');assert text.count(old)==1,(path,text.count(old),old[:110])
    files[path]=text.replace(old,new,1).encode('utf-8')

path='ui/route-editor.js'
patch(path,"let overviewRoutes=[],overviewToken=0,overviewLoading=false,overviewSignature='',overviewFitPending=false;",
      "let overviewRoutes=[],overviewToken=0,overviewLoading=false,overviewFailed=false,overviewSignature='',overviewFitPending=false;")
patch(path,'overviewLoading=true;overviewRoutes=[];overviewSignature=routeListSignature();',
      'overviewLoading=true;overviewFailed=false;overviewSignature=routeListSignature();')
patch(path,"overviewLoading=false;overviewStatus('Маршруты не загрузились. Выключи и включи показ снова.');syncOverview();",
      "overviewLoading=false;overviewFailed=true;overviewStatus('Маршруты не загрузились. Выключи и включи показ снова.');syncOverview();draw();")
patch(path,'if(reply.error){overviewStatus(reply.error);syncOverview();return;}',
      'if(reply.error){overviewFailed=true;overviewStatus(reply.error);syncOverview();draw();return;}')
patch(path,"reply.routes.some(r=>typeof r.id!=='string'", "reply.routes.some(r=>!r||typeof r.id!=='string'")
patch(path,'r.points.some(p=>!Array.isArray(p)||p.length!==6||!p.every(Number.isFinite))))',
      'r.points.some(p=>!Array.isArray(p)||(p.length!==6&&p.length!==7)||!p.every(Number.isFinite))))')
patch(path,"overviewStatus('Не удалось прочитать маршруты.');syncOverview();return;",
      "overviewFailed=true;overviewStatus('Не удалось прочитать маршруты.');syncOverview();draw();return;")
patch(path,'overviewRoutes=reply.routes;if(overviewFitPending)fitOverview();',
      'overviewFailed=false;overviewRoutes=reply.routes;if(overviewFitPending)fitOverview();')
patch(path,'if(!overviewRoutes.length||overviewSignature!==routeListSignature())requestOverview(true);',
      'if(!overviewRoutes.length||overviewSignature!==routeListSignature()||overviewFailed)requestOverview(true);')
patch(path,'if(overviewLoading||chainDraft?.saving)return false;',
      'if(overviewLoading||overviewFailed||chainDraft?.saving)return false;')
patch(path,'}else if(overviewVisible){markerLayer.style.visibility=',
      '}else if(overviewVisible&&overviewRoutes.length){markerLayer.style.visibility=')

for path in ('src/apil_release.hpp','ui/app.js','ui/index.html'):
    text=files[path].decode('utf-8-sig');assert version in text,path
    files[path]=text.replace(version,'0.2.28').encode('utf-8')
temporary=archive.with_suffix('.0.2.28.tmp')
with ZipFile(temporary,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(temporary) as z:assert z.testzip() is None
os.replace(temporary,archive)
print('APIL 0.2.28: native 7-field overview points, legacy 6-field compatibility and visible load/error fallback')
