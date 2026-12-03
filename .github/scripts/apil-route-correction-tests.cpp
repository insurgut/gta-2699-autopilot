#include "route_correction.hpp"
#include "route_catalog.hpp"
#include "input_enter_markers.hpp"
#include <cassert>
#include <limits>
int main(){
    std::vector<Point> source{{0,0,10,20},{100,0,10,20},{200,0,10,20}};
    source[1].enterCount=2;source[1].waitMs=5000;source[1].speedLimit=8;source[1].noRecordedBraking=true;
    RouteInputs input;input.pace=RecordedPace::Enabled;
    std::vector<Point> out;RouteInputs timing;
    assert(correctRouteGeometry(source,input,0,.5f,0,20,false,25,out,timing));
    assert(out.size()==8&&out[3].x==50&&out[3].y==20&&out[3].z==10);
    assert(out[1].x==25&&out[1].y==0&&out[5].x==75&&out[5].y==0);
    assert(out.front().x==0&&out.front().y==0&&out.back().x==200&&out.back().y==0);
    assert(out[3].enterCount==0&&out[3].waitMs==0&&out[6].enterCount==2&&out[6].waitMs==5000);
    assert(out[6].speedLimit==8&&out[6].noRecordedBraking&&timing.pace==RecordedPace::Disabled);
    assert(correctRouteGeometry(source,input,0,1,10,-10,false,50,out,timing));
    assert(out.size()==7&&out[3].x==110&&out[3].y==-10&&out[0].y==0&&out.back().y==0);
    const auto kept=out;
    assert(!correctRouteGeometry(source,input,99,0,1,1,false,25,out,timing));
    assert(!correctRouteGeometry(source,input,0,0,std::numeric_limits<float>::quiet_NaN(),1,false,25,out,timing));
    assert(!correctRouteGeometry(source,input,0,0,10001,1,false,25,out,timing));
    assert(!correctRouteGeometry(source,input,0,0,1,1,false,0,out,timing));assert(out[1].x==kept[1].x);
    // At crossings the influence follows route order, not a circle on the map.
    std::vector<Point> crossing{{0,0,0,20},{100,0,0,20},{100,100,0,20},{0,100,0,20},{0,0,0,20}};
    assert(correctRouteGeometry(crossing,{},0,0,0,10,false,25,out,timing));
    assert(out[0].y==10&&out.back().y==0);
    // Preserve timed actions while moving their recorded anchor geometry.
    RouteInputs recorded;recorded.duration=1000;recorded.pace=RecordedPace::Enabled;
    auto a=source.front(),b=source.back();a.facingX=b.facingX=1;
    recorded.anchors={{0,a},{1000,b}};recorded.events={{500,0x1c,true},{510,0x1c,false}};
    assert(validInputs(recorded));
    assert(correctRouteGeometry(source,recorded,0,0,10,20,false,25,out,timing));
    assert(timing.anchors.front().pose.x==10&&timing.anchors.front().pose.y==20);
    assert(timing.anchors.back().pose.x==200&&timing.events.size()==2);
    const auto dir=std::filesystem::temp_directory_path()/"apil-correction-tests";
    std::filesystem::remove_all(dir);RouteCatalog catalog;catalog.open(dir);
    assert(catalog.add(source,"Keep name",0x123456,&input));const auto id=catalog.entries[0].id;
    assert(catalog.replaceGeometry(0,out,timing));catalog.open(dir);
    assert(catalog.entries.size()==1&&catalog.entries[0].id==id&&catalog.entries[0].name=="Keep name"&&catalog.entries[0].color==0x123456);
    assert(catalog.entries[0].points.front().x==10&&catalog.entries[0].points.front().y==20);
    auto backup=catalog.file(0);backup+=".before-correction";std::vector<Point> original;assert(loadRoute(backup,original)&&original[0].x==0);
    auto invalid=out;invalid[0].x=std::numeric_limits<float>::infinity();
    assert(!catalog.replaceGeometry(0,invalid,timing));catalog.open(dir);assert(catalog.entries[0].points.front().x==10);
    std::filesystem::remove_all(dir);
}
