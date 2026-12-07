#include <gtest/gtest.h>

#include "metrics.hpp"

using namespace skybridge;

namespace {

bool contains(const std::string& text, const std::string& needle) { return text.find(needle) != std::string::npos; }

}  // namespace

TEST(Metrics, RendersZeroSeriesForConfiguredAirports) {
    Metrics metrics(100.0);
    const std::string text = metrics.render(Tracker::Stats{}, {"VOBL", "KJFK"}, 130.0);
    EXPECT_TRUE(contains(text, "telemetry_up 1"));
    EXPECT_TRUE(contains(text, "telemetry_tracked_aircraft{airport=\"VOBL\"} 0"));
    EXPECT_TRUE(contains(text, "telemetry_aircraft_by_phase{airport=\"KJFK\",phase=\"approach\"} 0"));
    EXPECT_TRUE(contains(text, "telemetry_events_total{airport=\"VOBL\",type=\"arrival\"} 0"));
    EXPECT_TRUE(contains(text, "telemetry_last_ingest_age_seconds 30."));
}

TEST(Metrics, RecordsBatchesAndHistogram) {
    Metrics metrics(100.0);
    metrics.record_batch(10, 2, 1, 0.003, 110.0);
    metrics.record_batch(5, 0, 0, 0.2, 120.0);
    metrics.record_error();
    const std::string text = metrics.render(Tracker::Stats{}, {"VOBL"}, 125.0);
    EXPECT_TRUE(contains(text, "telemetry_ingest_batches_total 2"));
    EXPECT_TRUE(contains(text, "telemetry_ingest_aircraft_total 15"));
    EXPECT_TRUE(contains(text, "telemetry_ingest_rejected_total 2"));
    EXPECT_TRUE(contains(text, "telemetry_ingest_stale_total 1"));
    EXPECT_TRUE(contains(text, "telemetry_ingest_errors_total 1"));
    EXPECT_TRUE(contains(text, "telemetry_ingest_duration_seconds_bucket{le=\"+Inf\"} 2"));
    EXPECT_TRUE(contains(text, "telemetry_ingest_duration_seconds_count 2"));
    EXPECT_TRUE(contains(text, "telemetry_last_ingest_age_seconds 5."));
    EXPECT_DOUBLE_EQ(metrics.last_ingest_age(125.0), 5.0);
}

TEST(Metrics, ReportsTrackedCountsAndEvents) {
    Tracker tracker;
    Observation o;
    o.hex = "a";
    o.lat = 13.21;
    o.lon = 77.71;
    o.alt_ft = 500.0;
    o.rate_fpm = -600.0;
    o.observed_at = 1.0;
    tracker.ingest({"VOBL", 13.205, 77.704}, {o}, 1.0);
    o.on_ground = true;
    o.alt_ft = std::nullopt;
    o.observed_at = 2.0;
    tracker.ingest({"VOBL", 13.205, 77.704}, {o}, 2.0);
    Metrics metrics(0.0);
    const std::string text = metrics.render(tracker.stats(), {"VOBL"}, 3.0);
    EXPECT_TRUE(contains(text, "telemetry_tracked_aircraft{airport=\"VOBL\"} 1"));
    EXPECT_TRUE(contains(text, "telemetry_aircraft_by_phase{airport=\"VOBL\",phase=\"ground\"} 1"));
    EXPECT_TRUE(contains(text, "telemetry_events_total{airport=\"VOBL\",type=\"arrival\"} 1"));
}
