"""APIL 0.2.24: reliable section saves and conspicuous custom-speed sections."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os

archive=Path('source/APIL-source.zip')
scripts=Path(__file__).parent
with ZipFile(archive) as z:
    assert z.testzip() is None
    files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
version=files['src/apil_release.hpp'].decode().split('apilVersion[]="',1)[1].split('"',1)[0]
if tuple(map(int,version.split('.')))>=(0,2,24):
    print('Section speed fixes already applied:',version)
    raise SystemExit(0)
assert version=='0.2.23',version

def patch(path,old,new):
    text=files[path].decode('utf-8-sig')
    assert text.count(old)==1,(path,text.count(old),old[:120])
    files[path]=text.replace(old,new,1).encode('utf-8')

patch('src/route_sections.hpp','float kmh,bool ignore){','float kmh,bool ignore,bool preserveIgnore=false){')
patch('src/route_sections.hpp','r[i].speedLimit=kmh/3.6f;r[i].ignoreObstacles=ignore;',
      'r[i].speedLimit=kmh/3.6f;if(!preserveIgnore)r[i].ignoreObstacles=ignore;')
patch('src/route_sections.hpp','(i!=L"0"&&i!=L"1")','(i!=L"0"&&i!=L"1"&&i!=L"keep")')
patch('src/route_sections.hpp',' if(p.speedLimit<=0&&!p.ignoreObstacles&&!p.noRecordedBraking)return rgb;',
''' if(p.speedLimit>0){
    auto channel=[](unsigned c){return unsigned(std::lround(float(c)+(255-float(c))*.55f));};
    return (channel((rgb>>16)&255)<<16)|(channel((rgb>>8)&255)<<8)|channel(rgb&255);
 }
 if(!p.ignoreObstacles&&!p.noRecordedBraking)return rgb;''')
patch('src/route_catalog.hpp',' bool update(size_t index,const std::vector<Point>& points){',
''' bool writeSectionSettings(size_t index,const std::vector<Point>& points){
    if(index>=entries.size()||!writeSettings(index,points))return false;
    entries[index].points=points;return true;
 }
 bool update(size_t index,const std::vector<Point>& points){''')
anchor='        }else if(parts.size()==6&&parts[0]==L"section"&&parts[1]==L"clear"){'
handler=(scripts/'apil-section-save-handler.inc').read_text(encoding='utf-8')
patch('src/controller.cpp',anchor,handler+anchor)
patch('src/overlay.hpp','auto edgePen=CreatePen(PS_SOLID,3,RGB((color>>16)&255,(color>>8)&255,color&255));',
      'auto edgePen=CreatePen(PS_SOLID,originalB.speedLimit>0?5:3,RGB((color>>16)&255,(color>>8)&255,color&255));')
# Keep the existing overview geometry fields; append speed policy for highlighting.
patch('src/controller.cpp','packet<<L"["<<p.x<<L","<<p.y<<L","<<p.z<<L","<<p.direction<<L","<<p.enterCount<<L","<<p.waitMs<<L"]";',
      'packet<<L"["<<p.x<<L","<<p.y<<L","<<p.z<<L","<<p.direction<<L","<<p.enterCount<<L","<<p.waitMs<<L","<<p.speedLimit*3.6f<<L"]";')

patch('ui/app.js','    if(next.routeCorrection){',
      '    if(next.sectionEdit){routeEditor.receiveSectionEdit(next.sectionEdit);return;}\n    if(next.routeCorrection){')
patch('ui/app.js','id="section-speed" min="0" max="3600" step="1"','id="section-speed" min="0" max="3600" step="any"')
path='ui/route-editor.js'
text=files[path].decode('utf-8-sig')
start=text.index(' function apply(reset){')
end=text.index(" $('section-apply').onclick=",start)
text=text[:start]+(scripts/'apil-section-save-ui.js').read_text(encoding='utf-8')+text[end:]
files[path]=text.encode('utf-8')
patch(path,' function color(hex,p){if(!(p[2]>0)&&!p[3])return hex;',
''' function color(hex,p){if(p[2]>0)return '#'+[1,3,5].map(i=>{const c=parseInt(hex.slice(i,i+2),16);return Math.round(c+(255-c)*.55).toString(16).padStart(2,'0');}).join('');if(!p[3])return hex;''')
patch(path,"if(selected){ctx.strokeStyle='#ffffff';ctx.lineWidth=6;ctx.stroke();}ctx.strokeStyle=color(state.routeColor,p[i+1]);ctx.lineWidth=3;ctx.stroke();",
"const customSpeed=p[i+1][2]>0;if(customSpeed||selected){ctx.strokeStyle=selected?'#ffffff':'#111820';ctx.lineWidth=selected?10:8;ctx.stroke();}ctx.strokeStyle=color(state.routeColor,p[i+1]);ctx.lineWidth=customSpeed?5:3;ctx.stroke();")
patch(path,'const state=getState(),disabled=state.playing||state.recording||!selection||!state.selectedRoute;',
      'const state=getState(),disabled=Boolean(pendingSectionEdit)||state.playing||state.recording||!selection||!state.selectedRoute;')
patch(path,'if(key!==next){dismissBraking();',
      'if(key!==next){if(pendingSectionEdit){clearTimeout(pendingSectionEdit.timer);pendingSectionEdit=null;}dismissBraking();')
patch(path,"else $('section-editor').disabled=state.playing||state.recording||!selection||!state.selectedRoute;",
      "else $('section-editor').disabled=Boolean(pendingSectionEdit)||state.playing||state.recording||!selection||!state.selectedRoute;")
text=files[path].decode('utf-8-sig')
# New saves are acknowledged by token; a previous message cannot finish them.
text='\n'.join(line for line in text.split('\n') if not (
    "$('section-feedback').dataset.pending==='1'" in line or
    "if(state.message==='Параметры участка сохранены.'" in line))
files[path]=text.encode('utf-8')
patch(path,"for(const id of ['section-from','section-to'])$(id).onchange=()=>{const from=Number($('section-from').value)-1,to=Number($('section-to').value)-1;if(Number.isInteger(from)&&Number.isInteger(to)&&from>=0&&to>=from&&to<getState().path.length-1){selection={from,to};showSelection();draw();}};",
'''for(const id of ['section-from','section-to'])$(id).onchange=()=>{
     const bounds=sectionBounds();if(!bounds)return;
     selection=bounds;drawSectionPreview();draw();
 };''')
patch(path,'return {draw,update,project,beginMapJoin,',
      'return {draw,update,project,receiveSectionEdit,beginMapJoin,')
patch(path,"          strokeJoinPath(r.points,0,r.points.length-1,c,d?.steps.length ? .35 : .85,3,false,true);",
'''          strokeJoinPath(r.points,0,r.points.length-1,c,d?.steps.length ? .35 : .85,3,false,true);
          for(let i=1;i<r.points.length;){
              if(!(r.points[i][6]>0)){++i;continue;}
              let j=i;while(j+1<r.points.length&&r.points[j+1][6]>0)++j;
              strokeJoinPath(r.points,i-1,j,'#111820',d?.steps.length ? .35 : 1,8,false,false);
              strokeJoinPath(r.points,i-1,j,color(c,[0,0,r.points[i][6],0,0]),d?.steps.length ? .35 : 1,5,false,false);
              i=j+1;
          }''')

files['src/section_speed_save_tests.cpp']=(scripts/'apil-section-speed-tests.cpp').read_bytes()
for path in ('src/apil_release.hpp','ui/app.js','ui/index.html'):
    text=files[path].decode('utf-8-sig');assert version in text,path
    files[path]=text.replace(version,'0.2.24').encode('utf-8')
temp=archive.with_suffix('.0.2.24.tmp')
with ZipFile(temp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(temp) as z:assert z.testzip() is None
os.replace(temp,archive)
print('APIL 0.2.24: correlated section saves, preserved mixed policies and bright speed sections')
