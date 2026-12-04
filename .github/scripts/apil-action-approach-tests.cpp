#include "route_actions.hpp"
#include <cassert>
#include <iostream>

static std::vector<Point> straight(float spacing,size_t count){
    std::vector<Point> route;
    for(size_t i=0;i<=count;++i)route.push_back({float(i)*spacing,0,0,30});
    route.back().enterCount=1;
    return route;
}

// Keep the old implementation only to demonstrate that the regression fixture
// really reproduces the reported 70-75 km/h acceleration/braking cycle.
static bool legacyApproach(const std::vector<Point>& route,size_t segment,
                           Point car,size_t action,float speed){
    float ahead=0;
    Point previous=car;
    for(size_t i=std::min(segment+1,action);i<=action;++i){
        ahead+=distance(previous,route[i]);previous=route[i];
        if(ahead>80)break;
    }
    return ahead<=std::max(12.0f,speed*1.4f+speed*speed/8+2);
}

int main(){
    auto distant=straight(1,1000);
    const Point origin{0,0,0,0};
    assert(!legacyApproach(distant,0,origin,1000,70/3.6f));
    assert(legacyApproach(distant,0,origin,1000,75/3.6f));
    assert(!routeActionInApproachRange(distant,0,origin,1000,70/3.6f));
    assert(!routeActionInApproachRange(distant,0,origin,1000,75/3.6f));
    assert(!routeActionInApproachRange(distant,0,origin,1000,100/3.6f));
    assert(routeActionInApproachRange(distant,0,origin,30,75/3.6f));
    // At higher speed, genuine approach may start beyond the old 80 m cutoff.
    assert(routeActionInApproachRange(distant,0,origin,110,100/3.6f));
    assert(!routeActionInApproachRange(distant,0,origin,SIZE_MAX,20));
    assert(!routeActionInApproachRange({},0,origin,0,20));
    assert(routeActionInApproachRange(distant,0,origin,12,0));
    assert(!routeActionInApproachRange(distant,0,origin,13,0));
    assert(routeActionInApproachRange(distant,0,origin,80,20));
    assert(!routeActionInApproachRange(distant,0,origin,81,20));
    // Use the current active segment, including a partial first edge.
    assert(routeActionInApproachRange(distant,950,{950.5f,0,0,0},1000,20));
    assert(!routeActionInApproachRange(distant,850,{850.5f,0,0,0},1000,20));
    // A nearby world-space point can be far ahead along a looped route.
    std::vector<Point> loop{{0,0,0,20},{100,0,0,20},{100,100,0,20},{0,100,0,20},{0,1,0,20}};
    assert(!routeActionInApproachRange(loop,0,origin,4,20));
    // Preserve 3D route distance and the original action-consumption behavior.
    std::vector<Point> climb{{0,0,0,20},{0,0,90,20}};
    climb.back().enterCount=2;
    assert(!routeActionInApproachRange(climb,0,origin,1,20));
    assert(routeActionInApproachRange(climb,0,origin,1,30));
    RouteActions actions;
    assert(actions.next(climb)==1);
    assert(actions.consume(climb,1)==2);
    assert(actions.next(climb)==climb.size());
    assert(actions.consume(climb,1)==0);

    unsigned checks=0;
    for(float kmh:{0.f,10.f,30.f,70.f,72.f,75.f,100.f,150.f,225.f}){
        const float speed=kmh/3.6f;
        const float range=std::max(12.0f,speed*1.4f+speed*speed/8+2);
        for(float spacing:{.25f,1.f,3.f,10.f,90.f}){
            for(size_t count:{1u,2u,10u,40u,100u,1000u}){
                auto route=straight(spacing,count);
                assert(routeActionInApproachRange(route,0,origin,count,speed)==
                       (spacing*float(count)<=range));
                ++checks;
            }
        }
    }
    std::cout<<"Action approach regression passed; "<<checks<<" full-distance comparisons\n";
}
