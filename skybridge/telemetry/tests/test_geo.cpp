#include <gtest/gtest.h>

#include "geo.hpp"

using skybridge::haversine_nm;

TEST(Geo, ZeroDistance) { EXPECT_NEAR(haversine_nm(13.205, 77.704, 13.205, 77.704), 0.0, 1e-9); }

TEST(Geo, OneDegreeOfLatitudeIsAboutSixtyNauticalMiles) { EXPECT_NEAR(haversine_nm(0.0, 0.0, 1.0, 0.0), 60.04, 0.05); }

TEST(Geo, IsSymmetric) {
    EXPECT_NEAR(haversine_nm(13.205, 77.704, 17.24, 78.43), haversine_nm(17.24, 78.43, 13.205, 77.704), 1e-9);
}

TEST(Geo, BengaluruToHyderabad) {
    const double distance = haversine_nm(13.205, 77.704, 17.2403, 78.4294);
    EXPECT_GT(distance, 240.0);
    EXPECT_LT(distance, 252.0);
}
