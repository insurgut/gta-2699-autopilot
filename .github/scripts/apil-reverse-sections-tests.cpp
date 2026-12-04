#include "reverse_sections.hpp"
#include "route_catalog.hpp"
#include "route_selection.hpp"
#include "route_correction.hpp"
#include "driving.hpp"
#include <cassert>
#include <iostream>

int main(){
    std::vector<Point> source;
    for(float x:{0.f,10.f,20.f,10.f,0.f,-10.f,0.f,10.f})source.push_back({x,0,10,8});
    source[3].speedLimit=2;source[3].ignoreObstacles=true;source[4].enterCount=1;
    source[3].noRecordedBraking=true;
    auto points=source;
    assert(editReverseRouteSection(points,2,4,-1));
    assert(points.size()==source.size());
    for(size_t i=0;i<points.size();++i){
        assert(points[i].x==source[i].x&&points[i].y==source[i].y&&points[i].z==source[i].z);
        assert(points[i].speed==source[i].speed&&points[i].speedLimit==source[i].speedLimit);
        assert(points[i].ignoreObstacles==source[i].ignoreObstacles&&points[i].enterCount==source[i].enterCount);
        assert(points[i].noRecordedBraking==source[i].noRecordedBraking);
        assert(points[i].direction==(i>=3&&i<=5?-1:1));
    }
    assert(nextStop(points,1)==2&&nextStop(points,3)==5&&nextStop(points,6)==SIZE_MAX);
    auto reverse=gearDriveOutput(points,2,{15,0,10,0},1,0,1,REVERSE_SECTION_MAX_SPEED,-1,5);
    assert(reverse.segment==2&&std::abs(reverse.steering)<.001f&&reverse.targetSpeed>0&&!reverse.arrived);
    auto nearEnd=gearDriveOutput(points,4,{-9.5f,0,10,0},1,0,.4f,REVERSE_SECTION_MAX_SPEED,-1,5);
    assert(!nearEnd.arrived&&nearEnd.targetSpeed>0);
    auto reached=gearDriveOutput(points,4,{-9.8f,0,10,0},1,0,.1f,REVERSE_SECTION_MAX_SPEED,-1,5);
    assert(reached.arrived);
    // At crossings, the later forward strand cannot win while the reverse
    // interval is current and its gear-change stop bounds route progression.
    assert(lockedRouteSegment(points,3,{1,0,10,0},5)==3);
    auto continuation=continueRoute(points,{2,.5f,0,0,0,true},false);
    assert(continuation.front().direction==-1&&continuation[1].direction==-1);
    auto returned=returnRoute(points);
    assert(returned[points.size()-3].direction==1);
    ReverseRouteThrottle throttle;
    for(int i=0;i<100;++i){auto p=throttle.update(0,0,1,true);assert(p.gas&&!p.brake);}
    auto coast=throttle.update(3.6f,-3.6f,3.3f,true);assert(!coast.gas&&!coast.brake);
    auto slow=throttle.update(3,-3,1,false);assert(!slow.gas&&slow.brake);

    assert(!editReverseRouteSection(points,4,2,-1));
    assert(!editReverseRouteSection(points,0,points.size()-1,-1));
    assert(!editReverseRouteSection(points,0,SIZE_MAX,-1));
    assert(!editReverseRouteSection(points,0,1,0));
    assert(editReverseRouteSection(points,2,4,1));
    for(const auto& p:points)assert(p.direction==1);
    assert(editReverseRouteSection(points,2,4,-1));

    auto directory=std::filesystem::temp_directory_path()/
        ("apil-reverse-sections-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    RouteCatalog catalog;catalog.open(directory);RouteInputs timing;timing.pace=RecordedPace::Enabled;
    assert(catalog.add(source,"Reverse sections",0x63e6a0,&timing));
    assert(catalog.writeSectionSettings(0,points));
    RouteCatalog reopened;reopened.open(directory);assert(reopened.entries.size()==1);
    assert(reopened.entries[0].input.pace==RecordedPace::Enabled);
    for(size_t i=0;i<points.size();++i)assert(reopened.entries[0].points[i].direction==points[i].direction);
    assert(reopened.clearSectionSettings(0,2,4));
    RouteCatalog cleared;cleared.open(directory);
    for(const auto& p:cleared.entries[0].points)assert(p.direction==1);

    // Legacy distance actions are read only for format compatibility. The
    // reader produces exactly the saved route, without any added return legs.
    std::ofstream legacy(directory/"legacy.txt");
    legacy<<"GTA_AUTOPILOT 10 2\n"
        <<"0 0 0 8 0 1 0 1 0 1 2 0 0 0 8\n"
        <<"10 0 0 8 0 1 0 1 0 1 2 0 0 0 0\n"
        <<"INPUTS 1 0 0 0\nPACE 2\n";legacy.close();
    std::vector<Point> loaded;assert(loadRoute(directory/"legacy.txt",loaded));
    assert(loaded.size()==2&&loaded[0].x==0&&loaded[1].x==10);
    assert(loaded[0].direction==1&&loaded[1].direction==1);
    assert(writeRoute(directory/"rewritten.txt",loaded));
    std::ifstream rewrite(directory/"rewritten.txt");std::string tag;unsigned version=0;rewrite>>tag>>version;assert(version<10);rewrite.close();
    std::filesystem::remove_all(directory);
    std::cout<<"Reverse route sections passed: saved geometry, direction boundaries, ordered progression, launch, persistence, reset and retired v10 actions\n";
}
