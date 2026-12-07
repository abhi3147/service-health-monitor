#include "tracker.hpp"

#include <algorithm>

#include "geo.hpp"

namespace skybridge {

Phase Tracker::classify(const Observation& observation, double distance_nm) {
    if (observation.on_ground) return Phase::Ground;
    if (!observation.alt_ft) return Phase::Unknown;
    const double altitude = *observation.alt_ft;
    const double rate = observation.rate_fpm.value_or(0.0);
    if (rate < -300.0 && altitude < 4000.0 && distance_nm < 25.0) return Phase::Approach;
    if (rate > 500.0) return Phase::Climb;
    if (rate < -500.0) return Phase::Descent;
    if (altitude >= 18000.0) return Phase::Cruise;
    return Phase::Level;
}

void Tracker::record_event(const char* type, const Observation& observation, const std::string& airport, double now) {
    Event event;
    event.id = ++next_event_id_;
    event.type = type;
    event.hex = observation.hex;
    event.callsign = observation.callsign;
    event.airport = airport;
    event.time = now;
    event.lat = observation.lat;
    event.lon = observation.lon;
    events_.push_back(std::move(event));
    while (events_.size() > config_.max_events) events_.pop_front();
    ++event_counts_[{airport, type}];
}

Tracker::IngestResult Tracker::ingest(const Airport& airport, const std::vector<Observation>& batch, double now) {
    std::lock_guard<std::mutex> lock(mutex_);
    IngestResult result;
    for (const auto& observation : batch) {
        const double distance = haversine_nm(airport.lat, airport.lon, observation.lat, observation.lon);
        const Phase phase = classify(observation, distance);
        auto it = tracked_.find(observation.hex);
        if (it == tracked_.end()) {
            Tracked tracked;
            tracked.last = observation;
            tracked.phase = phase;
            tracked.airport = airport.icao;
            tracked.first_seen = now;
            tracked.last_seen = now;
            tracked.distance_nm = distance;
            tracked_.emplace(observation.hex, std::move(tracked));
            ++result.accepted;
            continue;
        }
        Tracked& tracked = it->second;
        if (observation.observed_at < tracked.last.observed_at) {
            ++result.ignored_stale;
            continue;
        }
        const bool was_on_ground = tracked.last.on_ground;
        if (!was_on_ground && observation.on_ground && distance <= config_.arrival_radius_nm) {
            record_event("arrival", observation, airport.icao, now);
        } else if (was_on_ground && !observation.on_ground && distance <= config_.departure_radius_nm) {
            record_event("departure", observation, airport.icao, now);
        }
        tracked.last = observation;
        tracked.phase = phase;
        tracked.airport = airport.icao;
        tracked.last_seen = now;
        tracked.distance_nm = distance;
        ++result.accepted;
    }
    return result;
}

std::size_t Tracker::expire(double now) {
    std::lock_guard<std::mutex> lock(mutex_);
    std::size_t removed = 0;
    for (auto it = tracked_.begin(); it != tracked_.end();) {
        if (now - it->second.last_seen > config_.expire_seconds) {
            it = tracked_.erase(it);
            ++removed;
        } else {
            ++it;
        }
    }
    return removed;
}

std::vector<Tracked> Tracker::snapshot(const std::string& airport) const {
    std::lock_guard<std::mutex> lock(mutex_);
    std::vector<Tracked> out;
    for (const auto& entry : tracked_) {
        if (airport.empty() || entry.second.airport == airport) out.push_back(entry.second);
    }
    std::sort(out.begin(), out.end(), [](const Tracked& a, const Tracked& b) {
        if (a.distance_nm != b.distance_nm) return a.distance_nm < b.distance_nm;
        return a.last.hex < b.last.hex;
    });
    return out;
}

std::vector<Event> Tracker::events_since(long long since_id, const std::string& airport, std::size_t limit) const {
    std::lock_guard<std::mutex> lock(mutex_);
    std::vector<Event> out;
    for (const auto& event : events_) {
        if (event.id <= since_id) continue;
        if (!airport.empty() && event.airport != airport) continue;
        out.push_back(event);
        if (out.size() >= limit) break;
    }
    return out;
}

Tracker::Stats Tracker::stats() const {
    std::lock_guard<std::mutex> lock(mutex_);
    Stats stats;
    for (const auto& entry : tracked_) {
        ++stats.tracked[entry.second.airport];
        ++stats.by_phase[{entry.second.airport, entry.second.phase}];
    }
    stats.events = event_counts_;
    return stats;
}

}  // namespace skybridge
