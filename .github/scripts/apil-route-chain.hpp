#pragma once
#include "route_merge.hpp"
struct RouteChainDraft {
    std::vector<Point> points;
    std::vector<size_t> seams;
    static constexpr size_t maxJoins=8;
    bool append(size_t exit,const std::vector<Point>& target,size_t entry){
        if(seams.size()>=maxJoins||(!seams.empty()&&exit<=seams.back()))return false;
        std::vector<Point> candidate;
        if(!mergeRouteAt(points,exit,target,entry,candidate))return false;
        const size_t seam=exit+(distance(points[exit],target[entry])>.05f?1:0);
        points=std::move(candidate);seams.push_back(seam);return true;
    }
};
