#pragma once
#include "route.hpp"
constexpr float REVERSE_SECTION_MAX_SPEED=12.f/3.6f;
inline bool editReverseRouteSection(std::vector<Point>& points,size_t from,size_t to,int direction){
    if(points.size()<2||from>to||to>=points.size()-1||(direction!=1&&direction!=-1))return false;
    for(size_t i=from+1;i<=to+1;++i)points[i].direction=direction;
    return true;
}
struct ReverseRoutePedals {bool gas=false,brake=false;};
struct ReverseRouteThrottle {
    bool driving=false;
    void reset(){driving=false;}
    ReverseRoutePedals update(float speed,float signedSpeed,float target,bool clearCruise){
        if(target<=.12f){driving=false;return {false,speed>.12f};}
        if(!clearCruise&&speed>target+.3f){driving=false;return {false,true};}
        if(-signedSpeed<.5f||speed<target-.45f)driving=true;
        if(speed>=target+.12f&&-signedSpeed>=.5f)driving=false;
        return {driving,false};
    }
};
