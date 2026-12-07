#pragma once

#include <optional>
#include <string>

namespace skybridge {

struct Airport {
    std::string icao;
    double lat = 0.0;
    double lon = 0.0;
};

struct Observation {
    std::string hex;
    std::string callsign;
    std::string registration;
    std::string type;
    double lat = 0.0;
    double lon = 0.0;
    std::optional<double> alt_ft;
    bool on_ground = false;
    std::optional<double> gs_kt;
    std::optional<double> track_deg;
    std::optional<double> rate_fpm;
    std::string squawk;
    double observed_at = 0.0;
};

enum class Phase { Ground = 0, Climb, Cruise, Descent, Approach, Level, Unknown };

constexpr int kPhaseCount = 7;

inline const char* phase_name(Phase phase) {
    switch (phase) {
        case Phase::Ground: return "ground";
        case Phase::Climb: return "climb";
        case Phase::Cruise: return "cruise";
        case Phase::Descent: return "descent";
        case Phase::Approach: return "approach";
        case Phase::Level: return "level";
        case Phase::Unknown: return "unknown";
    }
    return "unknown";
}

struct Tracked {
    Observation last;
    Phase phase = Phase::Unknown;
    std::string airport;
    double first_seen = 0.0;
    double last_seen = 0.0;
    double distance_nm = 0.0;
};

struct Event {
    long long id = 0;
    std::string type;
    std::string hex;
    std::string callsign;
    std::string airport;
    double time = 0.0;
    double lat = 0.0;
    double lon = 0.0;
};

}  // namespace skybridge
