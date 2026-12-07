#include <gtest/gtest.h>

#include "tracker.hpp"

using namespace skybridge;

namespace {

const Airport kBlr{"VOBL", 13.205, 77.704};

Observation make(const std::string& hex, double lat, double lon, std::optional<double> alt, bool ground, double rate, double t) {
    Observation o;
    o.hex = hex;
    o.callsign = "TST" + hex;
    o.lat = lat;
    o.lon = lon;
    o.alt_ft = alt;
    o.on_ground = ground;
    o.rate_fpm = rate;
    o.observed_at = t;
    return o;
}

}  // namespace

TEST(Classify, Phases) {
    EXPECT_EQ(Tracker::classify(make("a", 0, 0, std::nullopt, true, 0, 0), 5), Phase::Ground);
    EXPECT_EQ(Tracker::classify(make("a", 0, 0, std::nullopt, false, 0, 0), 5), Phase::Unknown);
    EXPECT_EQ(Tracker::classify(make("a", 0, 0, 3000.0, false, -700, 0), 10), Phase::Approach);
    EXPECT_EQ(Tracker::classify(make("a", 0, 0, 3000.0, false, -700, 0), 60), Phase::Descent);
    EXPECT_EQ(Tracker::classify(make("a", 0, 0, 5000.0, false, 1500, 0), 5), Phase::Climb);
    EXPECT_EQ(Tracker::classify(make("a", 0, 0, 20000.0, false, -1500, 0), 80), Phase::Descent);
    EXPECT_EQ(Tracker::classify(make("a", 0, 0, 35000.0, false, 0, 0), 200), Phase::Cruise);
    EXPECT_EQ(Tracker::classify(make("a", 0, 0, 8000.0, false, 0, 0), 30), Phase::Level);
}

TEST(Tracker, ArrivalEventNearAirport) {
    Tracker tracker;
    tracker.ingest(kBlr, {make("a1", 13.25, 77.75, 800.0, false, -600, 100)}, 100);
    tracker.ingest(kBlr, {make("a1", 13.21, 77.71, std::nullopt, true, 0, 110)}, 110);
    const auto events = tracker.events_since(0, "", 10);
    ASSERT_EQ(events.size(), 1u);
    EXPECT_EQ(events[0].type, "arrival");
    EXPECT_EQ(events[0].airport, "VOBL");
    EXPECT_EQ(events[0].hex, "a1");
}

TEST(Tracker, DepartureEventNearAirport) {
    Tracker tracker;
    tracker.ingest(kBlr, {make("d1", 13.206, 77.705, std::nullopt, true, 0, 100)}, 100);
    tracker.ingest(kBlr, {make("d1", 13.23, 77.73, 400.0, false, 1800, 115)}, 115);
    const auto events = tracker.events_since(0, "VOBL", 10);
    ASSERT_EQ(events.size(), 1u);
    EXPECT_EQ(events[0].type, "departure");
}

TEST(Tracker, NoEventFarFromAirport) {
    Tracker tracker;
    tracker.ingest(kBlr, {make("f1", 14.04, 77.7, 800.0, false, -600, 100)}, 100);
    tracker.ingest(kBlr, {make("f1", 14.04, 77.7, std::nullopt, true, 0, 110)}, 110);
    EXPECT_TRUE(tracker.events_since(0, "", 10).empty());
}

TEST(Tracker, FirstSeenOnGroundIsNotAnEvent) {
    Tracker tracker;
    tracker.ingest(kBlr, {make("g1", 13.206, 77.705, std::nullopt, true, 0, 100)}, 100);
    EXPECT_TRUE(tracker.events_since(0, "", 10).empty());
    EXPECT_EQ(tracker.snapshot("VOBL").size(), 1u);
}

TEST(Tracker, IgnoresOutOfOrderObservations) {
    Tracker tracker;
    tracker.ingest(kBlr, {make("o1", 13.3, 77.8, 5000.0, false, 0, 100)}, 100);
    const auto result = tracker.ingest(kBlr, {make("o1", 13.4, 77.9, 6000.0, false, 0, 90)}, 101);
    EXPECT_EQ(result.ignored_stale, 1u);
    EXPECT_EQ(result.accepted, 0u);
    const auto snapshot = tracker.snapshot("");
    ASSERT_EQ(snapshot.size(), 1u);
    EXPECT_DOUBLE_EQ(snapshot[0].last.lat, 13.3);
}

TEST(Tracker, ExpireRemovesSilentAircraft) {
    Tracker tracker;
    tracker.ingest(kBlr, {make("e1", 13.3, 77.8, 5000.0, false, 0, 1000)}, 1000);
    EXPECT_EQ(tracker.expire(1100), 0u);
    EXPECT_EQ(tracker.expire(1400), 1u);
    EXPECT_TRUE(tracker.snapshot("").empty());
}

TEST(Tracker, EventsSinceFiltersByIdAndAirport) {
    Tracker tracker;
    const Airport jfk{"KJFK", 40.6398, -73.7789};
    tracker.ingest(kBlr, {make("x1", 13.25, 77.75, 800.0, false, -600, 100)}, 100);
    tracker.ingest(kBlr, {make("x1", 13.21, 77.71, std::nullopt, true, 0, 110)}, 110);
    tracker.ingest(jfk, {make("y1", 40.66, -73.8, 800.0, false, -600, 120)}, 120);
    tracker.ingest(jfk, {make("y1", 40.64, -73.78, std::nullopt, true, 0, 130)}, 130);

    EXPECT_EQ(tracker.events_since(0, "", 10).size(), 2u);
    EXPECT_EQ(tracker.events_since(0, "KJFK", 10).size(), 1u);
    EXPECT_EQ(tracker.events_since(1, "", 10).size(), 1u);
    EXPECT_EQ(tracker.events_since(2, "", 10).size(), 0u);
    EXPECT_EQ(tracker.events_since(0, "", 1).size(), 1u);
}

TEST(Tracker, StatsCountPhasesPerAirport) {
    Tracker tracker;
    tracker.ingest(kBlr,
                   {make("p1", 13.3, 77.8, 35000.0, false, 0, 100), make("p2", 13.206, 77.705, std::nullopt, true, 0, 100),
                    make("p3", 13.5, 77.9, 6000.0, false, 1800, 100)},
                   100);
    const auto stats = tracker.stats();
    EXPECT_EQ(stats.tracked.at("VOBL"), 3u);
    EXPECT_EQ((stats.by_phase.at({"VOBL", Phase::Cruise})), 1u);
    EXPECT_EQ((stats.by_phase.at({"VOBL", Phase::Ground})), 1u);
    EXPECT_EQ((stats.by_phase.at({"VOBL", Phase::Climb})), 1u);
}

TEST(Tracker, EventBufferIsBounded) {
    Tracker::Config config;
    config.max_events = 3;
    Tracker tracker(config);
    for (int i = 0; i < 6; ++i) {
        const std::string hex = "b" + std::to_string(i);
        tracker.ingest(kBlr, {make(hex, 13.25, 77.75, 800.0, false, -600, 100 + i)}, 100 + i);
        tracker.ingest(kBlr, {make(hex, 13.21, 77.71, std::nullopt, true, 0, 110 + i)}, 110 + i);
    }
    EXPECT_EQ(tracker.events_since(0, "", 100).size(), 3u);
    EXPECT_EQ(tracker.stats().events.at({"VOBL", "arrival"}), 6u);
}
