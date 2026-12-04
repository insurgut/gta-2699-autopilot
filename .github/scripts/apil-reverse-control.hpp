#pragma once
#include "driving.hpp"
#include "reverse_maneuver.hpp"

struct StraightManeuverGeometry {
    float ux=0,uy=0,length=0,progress=0,remaining=0,error=0;
    bool valid=false;
};
inline StraightManeuverGeometry straightManeuverGeometry(const std::vector<Point>& points,size_t segment,Point car){
    if(!straightManeuverEdge(points,segment))return {};
    const auto& a=points[segment];const auto& b=points[segment+1];
    const float dx=b.x-a.x,dy=b.y-a.y,length=std::hypot(dx,dy);
    if(length<.01f)return {};
    const float ux=dx/length,uy=dy/length;
    const float progress=(car.x-a.x)*ux+(car.y-a.y)*uy;
    return {ux,uy,length,progress,std::max(0.f,length-progress),
            std::abs((car.x-a.x)*uy-(car.y-a.y)*ux),true};
}
// Only this frozen straight leg controls the maneuver. No ordinary route
// projection, saved speed, upcoming curve or return leg can choose the target.
inline DriveOutput straightManeuverOutput(const std::vector<Point>& points,size_t segment,
                                         Point car,float fx,float fy,float speed,float globalCap){
    const auto g=straightManeuverGeometry(points,segment,car);
    if(!g.valid)return {0,0,1e6f,segment,false};
    const int gear=points[segment+1].maneuverLeg==1?-1:1;
    const float along=std::clamp(g.progress+std::max(1.0f,speed*.7f),0.f,g.length);
    const auto& a=points[segment];
    const float dx=a.x+g.ux*along-car.x,dy=a.y+g.uy*along-car.y;
    const float angle=std::atan2((fy*gear)*dx-(fx*gear)*dy,(fx*gear)*dx+(fy*gear)*dy);
    const float target=std::min(std::min(3.0f,globalCap),std::sqrt(3.2f*std::max(0.f,g.remaining-.10f)));
    const bool arrived=g.remaining<=.30f&&g.error<=.6f;
    return {std::clamp(angle*1.45f*gear,-1.f,1.f),arrived?0:target,g.error,segment,arrived};
}
struct ManeuverPedals {bool gas=false,brake=false;};
struct ManeuverPedalLatch {
    bool driving=false;int gear=0;
    void reset(){driving=false;gear=0;}
    ManeuverPedals update(int direction,float speed,float signedSpeed,float target,float remaining,bool safetyLimited=false){
        if(gear!=direction){reset();gear=direction;}
        if(target<=.05f||remaining<=.25f){driving=false;return {false,speed>.12f};}
        const bool nearEnd=remaining<=speed*speed/3.2f+.8f;
        if((nearEnd||safetyLimited)&&speed>target+.25f){driving=false;return {false,true};}
        // Keep the intended key down long enough to engage reverse and move
        // a heavy vehicle. A 160 ms PWM release must not reset that launch.
        if(signedSpeed*direction<.5f||speed<target-.45f)driving=true;
        if(speed>=target+.12f&&signedSpeed*direction>=.5f)driving=false;
        // On the clear middle of the leg, coast instead of pressing the
        // opposite (forward) key merely to regulate the reverse cruise speed.
        return {driving,false};
    }
};
