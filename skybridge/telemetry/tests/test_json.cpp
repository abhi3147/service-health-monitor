#include <gtest/gtest.h>

#include "json_codec.hpp"
#include "tracker.hpp"

using namespace skybridge;

TEST(Json, ParsesValidBatchWithNullsAndGround) {
    const std::string body = R"({
        "airport": {"icao": "VOBL", "lat": 13.205, "lon": 77.704},
        "source": "adsb.lol",
        "aircraft": [
            {"hex": "80173e", "callsign": "IGO5388", "registration": "VT-ICM", "type": "A21N",
             "lat": 13.22, "lon": 77.43, "alt_baro_ft": 7150, "on_ground": false, "gs_kt": 193.7,
             "track_deg": 141.7, "baro_rate_fpm": -1024, "squawk": "2464", "observed_at": 1796669607.0},
            {"hex": "8014fd", "callsign": "AKJ1344", "lat": 13.19, "lon": 77.72, "alt_baro_ft": null,
             "on_ground": true, "gs_kt": 18.5}
        ]})";
    std::string error;
    const auto request = parse_ingest(body, 42.0, error);
    ASSERT_TRUE(request.has_value()) << error;
    EXPECT_EQ(request->airport.icao, "VOBL");
    EXPECT_EQ(request->source, "adsb.lol");
    ASSERT_EQ(request->observations.size(), 2u);
    EXPECT_EQ(request->rejected, 0u);
    const auto& airborne = request->observations[0];
    EXPECT_EQ(airborne.callsign, "IGO5388");
    EXPECT_DOUBLE_EQ(*airborne.alt_ft, 7150.0);
    EXPECT_FALSE(airborne.on_ground);
    EXPECT_DOUBLE_EQ(airborne.observed_at, 1796669607.0);
    const auto& ground = request->observations[1];
    EXPECT_TRUE(ground.on_ground);
    EXPECT_FALSE(ground.alt_ft.has_value());
    EXPECT_DOUBLE_EQ(ground.observed_at, 42.0);
}

TEST(Json, CountsInvalidAircraftAsRejected) {
    const std::string body = R"({
        "airport": {"icao": "VOBL", "lat": 13.205, "lon": 77.704},
        "aircraft": [
            {"hex": "", "lat": 1, "lon": 1},
            {"hex": "aa", "lat": "north", "lon": 1},
            {"hex": "bb", "lat": 95, "lon": 1},
            {"lat": 1, "lon": 1},
            "garbage",
            {"hex": "ok", "lat": 13.2, "lon": 77.7}
        ]})";
    std::string error;
    const auto request = parse_ingest(body, 0.0, error);
    ASSERT_TRUE(request.has_value());
    EXPECT_EQ(request->observations.size(), 1u);
    EXPECT_EQ(request->rejected, 5u);
}

TEST(Json, RejectsMalformedRequests) {
    std::string error;
    EXPECT_FALSE(parse_ingest("not json", 0.0, error).has_value());
    EXPECT_EQ(error, "invalid JSON body");
    EXPECT_FALSE(parse_ingest(R"({"aircraft": []})", 0.0, error).has_value());
    EXPECT_FALSE(parse_ingest(R"({"airport": {"icao": "VOBL"}, "aircraft": []})", 0.0, error).has_value());
    EXPECT_FALSE(parse_ingest(R"({"airport": {"icao": "VOBL", "lat": 1, "lon": 1}})", 0.0, error).has_value());
    EXPECT_EQ(error, "missing aircraft array");
}

TEST(Json, SerialisesTrackedAircraft) {
    Observation o;
    o.hex = "abc";
    o.callsign = "TST1";
    o.lat = 13.2;
    o.lon = 77.7;
    o.alt_ft = 5000.0;
    o.rate_fpm = 1500.0;
    Tracker tracker;
    tracker.ingest({"VOBL", 13.205, 77.704}, {o}, 10.0);
    const auto snapshot = tracker.snapshot("VOBL");
    ASSERT_EQ(snapshot.size(), 1u);
    const auto json = to_json(snapshot[0]);
    EXPECT_EQ(json["hex"], "abc");
    EXPECT_EQ(json["phase"], "climb");
    EXPECT_TRUE(json["gs_kt"].is_null());
    EXPECT_EQ(json["airport"], "VOBL");
}
