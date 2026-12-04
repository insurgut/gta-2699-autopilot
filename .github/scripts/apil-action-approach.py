"""APIL 0.2.23: brake only when the next Enter action is actually in range."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import os

archive = Path('source/APIL-source.zip')
with ZipFile(archive) as z:
    assert z.testzip() is None
    files = {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
version = files['src/apil_release.hpp'].decode().split('apilVersion[]="', 1)[1].split('"', 1)[0]
if tuple(map(int, version.split('.'))) >= (0, 2, 23):
    print('Action approach fix already applied:', version)
    raise SystemExit(0)
assert version == '0.2.22', version


def patch(path, old, new):
    text = files[path].decode('utf-8-sig')
    assert text.count(old) == 1, (path, text.count(old), old[:100])
    files[path] = text.replace(old, new, 1).encode('utf-8')


patch('src/route_actions.hpp', 'struct RouteActions {', '''// A partial route distance is only a lower bound. Stop scanning once the
// actual speed-dependent approach range is exceeded, and reject that action.
// A fixed 80 m cutoff falsely activated distant actions above about 72 km/h.
inline bool routeActionInApproachRange(const std::vector<Point>& route,size_t segment,
                                      Point car,size_t action,float speed){
    if(action>=route.size())return false;
    const float range=std::max(12.0f,speed*1.4f+speed*speed/8+2);
    float ahead=0;
    Point previous=car;
    for(size_t i=std::min(segment+1,action);i<=action;++i){
        ahead+=distance(previous,route[i]);
        if(ahead>range)return false;
        previous=route[i];
    }
    return true;
}
struct RouteActions {''')
patch('src/controller.cpp', '''        float ahead=0;Point from=point();for(size_t i=std::min(segment+1,enterIndex);i<=enterIndex;i++){ahead+=distance(from,activeRoute[i]);from=activeRoute[i];if(ahead>80)break;}
        enterApproachActive=ahead<=std::max(12.0f,speed*1.4f+speed*speed/8+2);''',
      '''        enterApproachActive=routeActionInApproachRange(activeRoute,segment,point(),enterIndex,speed);''')
files['src/action_approach_tests.cpp'] = Path(__file__).with_name('apil-action-approach-tests.cpp').read_bytes()
for path in ('src/apil_release.hpp', 'ui/app.js', 'ui/index.html'):
    text = files[path].decode('utf-8-sig')
    assert version in text, path
    files[path] = text.replace(version, '0.2.23').encode('utf-8')
temp = archive.with_suffix('.0.2.23.tmp')
with ZipFile(temp, 'w', compression=ZIP_DEFLATED, compresslevel=6) as z:
    for name, body in sorted(files.items()):
        z.writestr(name, body)
with ZipFile(temp) as z:
    assert z.testzip() is None
    assert b'routeActionInApproachRange(activeRoute,segment,point(),enterIndex,speed)' in z.read('src/controller.cpp')
    assert b'if(ahead>80)break;' not in z.read('src/controller.cpp')
os.replace(temp, archive)
print('APIL 0.2.23: distant Enter actions no longer trigger false approach braking')
