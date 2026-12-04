#pragma once
#include "route.hpp"
struct ReverseRulerTick {Point center{},left{},right{};float meters=0;bool major=false,selected=false;};
inline float reverseRulerLength(float selected){
    return std::clamp(std::ceil(std::max(20.f,selected+5)/5)*5,20.f,100.f);
}
inline std::vector<ReverseRulerTick> reverseRulerTicks(Point car,float fx,float fy,float halfLength,float selected){
    const float heading=std::hypot(fx,fy);
    if(heading<.5f||!std::isfinite(selected)||selected<1||selected>100)return {};
    fx/=heading;fy/=heading;halfLength=std::clamp(halfLength,.5f,30.f);
    std::vector<ReverseRulerTick> ticks;
    auto add=[&](float meters){
        const bool chosen=std::abs(meters-selected)<.01f;
        const bool major=std::abs(meters/5-std::round(meters/5))<.001f;
        const float width=chosen?1.5f:major?1.1f:.55f;
        Point center{car.x-fx*(halfLength+meters),car.y-fy*(halfLength+meters),car.z-.65f,0};
        Point left=center,right=center;
        left.x-=fy*width;left.y+=fx*width;right.x+=fy*width;right.y-=fx*width;
        ticks.push_back({center,left,right,meters,major,chosen});
    };
    const float length=reverseRulerLength(selected);
    for(int meter=0;meter<=int(length);++meter)add(float(meter));
    if(std::abs(selected-std::round(selected))>.01f)add(selected);
    return ticks;
}
