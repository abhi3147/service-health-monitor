#pragma once

#include <deque>
#include <map>
#include <mutex>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "types.hpp"

namespace skybridge {

class Tracker {
public:
    struct Config {
        double expire_seconds = 300.0;
        double arrival_radius_nm = 6.0;
        double departure_radius_nm = 10.0;
        std::size_t max_events = 500;
    };

    struct IngestResult {
        std::size_t accepted = 0;
        std::size_t ignored_stale = 0;
    };

    struct Stats {
        std::map<std::string, std::size_t> tracked;
        std::map<std::pair<std::string, Phase>, std::size_t> by_phase;
        std::map<std::pair<std::string, std::string>, unsigned long long> events;
    };

    Tracker() : Tracker(Config{}) {}
    explicit Tracker(Config config) : config_(config) {}

    IngestResult ingest(const Airport& airport, const std::vector<Observation>& batch, double now);
    std::size_t expire(double now);
    std::vector<Tracked> snapshot(const std::string& airport) const;
    std::vector<Event> events_since(long long since_id, const std::string& airport, std::size_t limit) const;
    Stats stats() const;

    static Phase classify(const Observation& observation, double distance_nm);

private:
    void record_event(const char* type, const Observation& observation, const std::string& airport, double now);

    Config config_;
    mutable std::mutex mutex_;
    std::unordered_map<std::string, Tracked> tracked_;
    std::deque<Event> events_;
    std::map<std::pair<std::string, std::string>, unsigned long long> event_counts_;
    long long next_event_id_ = 0;
};

}  // namespace skybridge
