#pragma once

#include <algorithm>
#include <cmath>

namespace skybridge {

constexpr double kPi = 3.14159265358979323846;
constexpr double kEarthRadiusNm = 3440.065;

inline double deg2rad(double degrees) { return degrees * kPi / 180.0; }

inline double haversine_nm(double lat1, double lon1, double lat2, double lon2) {
    const double dlat = deg2rad(lat2 - lat1);
    const double dlon = deg2rad(lon2 - lon1);
    const double a = std::sin(dlat / 2.0) * std::sin(dlat / 2.0) +
                     std::cos(deg2rad(lat1)) * std::cos(deg2rad(lat2)) * std::sin(dlon / 2.0) * std::sin(dlon / 2.0);
    return 2.0 * kEarthRadiusNm * std::asin(std::min(1.0, std::sqrt(a)));
}

}  // namespace skybridge
