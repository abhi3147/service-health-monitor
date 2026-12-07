#pragma once

#include <functional>
#include <httplib.h>
#include <string>
#include <vector>

#include "metrics.hpp"
#include "tracker.hpp"
#include "types.hpp"

namespace skybridge {

double wall_clock_seconds();

struct App {
    App(std::vector<Airport> configured, Tracker::Config tracker_config, std::function<double()> clock = wall_clock_seconds)
        : airports(std::move(configured)), tracker(tracker_config), metrics(clock()), now(std::move(clock)) {}

    std::vector<Airport> airports;
    Tracker tracker;
    Metrics metrics;
    std::function<double()> now;
};

void register_routes(httplib::Server& server, App& app);

}  // namespace skybridge
