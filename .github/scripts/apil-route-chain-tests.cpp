#include "route_chain.hpp"
#include "route_catalog.hpp"
#include <cassert>
static std::vector<Point> route(int n){return {{float(n*100),0,0,10},{float((n+1)*100),0,0,10},{float((n+2)*100),0,0,10}};}
int main(){
    RouteChainDraft chain;chain.points=route(0);
    chain.points[1].speedLimit=8;
    for(size_t n=1;n<=8;++n){
        auto target=route(int(n));target[1].noRecordedBraking=true;
        assert(chain.append(n,target,0));
        assert(chain.seams.size()==n&&chain.points.front().x==0);
        assert(chain.points.back().x==float((n+2)*100));
        assert(chain.points[1].speedLimit==8);
        assert(chain.points[n+1].noRecordedBraking);
        for(size_t i=0;i<chain.seams.size();++i)assert(chain.seams[i]==i+1);
    }
    const auto size=chain.points.size();
    assert(!chain.append(9,route(9),0));assert(chain.points.size()==size&&chain.seams.size()==8);
    RouteChainDraft invalid;invalid.points=route(0);
    assert(invalid.append(1,route(1),0));
    assert(!invalid.append(1,route(1),0)); // Earlier seams cannot be cut away.
    auto other=route(2);other[0].z=5;
    assert(!invalid.append(2,other,0));assert(invalid.seams.size()==1);
    other=route(2);other[1].direction=-1;
    assert(!invalid.append(2,other,0));
    assert(!invalid.append(2,route(2),99));
    std::vector<Point> overlap;
    for(int i=0;i<11;++i)overlap.push_back({float(i*100),0,0,10});
    RouteChainDraft repeated;repeated.points=overlap;
    for(size_t n=1;n<=8;++n)assert(repeated.append(n,overlap,n));
    assert(repeated.points.size()==11&&repeated.seams.size()==8);
    const auto dir=std::filesystem::temp_directory_path()/"apil-chain-tests";
    std::filesystem::remove_all(dir);RouteCatalog catalog;catalog.open(dir);
    assert(catalog.add(route(0),"Original"));
    assert(catalog.add(chain.points,catalog.nextJoinedRouteName()));
    catalog.open(dir);assert(catalog.entries.size()==2);
    assert(catalog.entries[1].points.size()==size&&catalog.entries[1].points.back().x==1000);
    assert(catalog.entries[0].points.size()==3);
    assert(catalog.erase(1)&&catalog.nextJoinedRouteName()==u8"Склеенный маршрут 1");
    std::filesystem::remove_all(dir);
}
