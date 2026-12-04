#include "route_catalog.hpp"
#include "route_sections.hpp"
#include "driving.hpp"
#include <cassert>
#include <iostream>

int main(){
    std::vector<Point> route;
    for(int i=0;i<20;++i)route.push_back({float(i*20),0,0,30});
    route[2].ignoreObstacles=true;route[3].noRecordedBraking=true;
    const auto original=route;
    size_t from=0,to=0;float kmh=0;bool ignore=false;
    assert(parseSectionEdit(L"0",L"3",L"70",L"keep",L"20",20,from,to,kmh,ignore));
    assert(editRouteSection(route,from,to,kmh,ignore,true));
    for(size_t i=1;i<=4;++i){
        assert(std::abs(route[i].speedLimit*3.6f-70)<.001f);
        assert(route[i].ignoreObstacles==original[i].ignoreObstacles);
        assert(route[i].noRecordedBraking==original[i].noRecordedBraking);
    }
    assert(route[0].speedLimit==0&&route[5].speedLimit==0);
    assert(!parseSectionEdit(L"0",L"3",L"70",L"keep",L"21",20,from,to,kmh,ignore));
    assert(!parseSectionEdit(L"0",L"3",L"70",L"mixed",L"20",20,from,to,kmh,ignore));
    assert(!editRouteSection(route,3,2,70,false,true));
    assert(!editRouteSection(route,0,19,70,false,true));
    assert(!editRouteSection(route,0,3,-1,false,true));

    auto directory=std::filesystem::temp_directory_path()/
        ("apil-section-speed-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    RouteCatalog catalog;catalog.open(directory);
    RouteInputs timing;timing.pace=RecordedPace::Enabled;
    assert(catalog.add(original,"Section speed",0x3158ad,&timing));
    unsigned edits=0;
    for(float value:{25.f,50.f,100.f,65.f,75.5f}){
        assert(editRouteSection(route,0,3,value,false,true));
        assert(catalog.update(0,route));
        RouteCatalog reopened;reopened.open(directory);
        assert(reopened.entries.size()==1);
        const auto& points=reopened.entries[0].points;
        assert(std::abs(points[4].speedLimit*3.6f-value)<.001f);
        assert(points[2].ignoreObstacles&&points[3].noRecordedBraking);
        // The persisted value is also what route playback requests on this edge.
        assert(std::abs(routeSpeedAt(points[0],points[1],.5f,555/3.6f)*3.6f-value)<.001f);
        ++edits;
    }
    assert(editRouteSection(route,0,3,90,true));
    for(size_t i=1;i<=4;++i)assert(route[i].ignoreObstacles);
    assert(catalog.writeSectionSettings(0,route));
    const auto pace=catalog.entries[0].input.pace;
    assert(editRouteSection(route,0,3,0,false));
    for(size_t i=1;i<=4;++i)route[i].noRecordedBraking=false;
    assert(catalog.writeSectionSettings(0,route));
    RouteCatalog reset;reset.open(directory);
    assert(reset.entries[0].input.pace==pace);
    for(size_t i=1;i<=4;++i){const auto& p=reset.entries[0].points[i];assert(p.speedLimit==0&&!p.ignoreObstacles&&!p.noRecordedBraking);}

    unsigned colors=0;
    for(uint32_t base:{0u,0xffffffu,0x3158adu,0xd01838u,0x63e6a0u}){
        Point p{0,0,0,0};assert(routeSectionColor(base,p)==base);
        for(float speed:{5.f,25.f,70.f,100.f,3600.f}){
            p.speedLimit=speed/3.6f;
            const auto bright=routeSectionColor(base,p);
            for(unsigned shift:{0u,8u,16u}){
                const auto before=(base>>shift)&255,after=(bright>>shift)&255;
                assert(after>=before);if(before<255)assert(after>before);
            }
            ++colors;
        }
    }
    std::filesystem::remove_all(directory);
    std::cout<<"Section speed: "<<edits<<" persisted edits; mixed flags, reset, playback and "<<colors<<" color checks passed\n";
}
