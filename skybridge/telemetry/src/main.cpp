#include <csignal>
#include <cstdlib>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

#include "server.hpp"

namespace {

httplib::Server* g_server = nullptr;

void handle_signal(int) {
    if (g_server != nullptr) g_server->stop();
}

std::string env_or(const char* name, const char* fallback) {
    const char* value = std::getenv(name);
    return value != nullptr && *value != '\0' ? value : fallback;
}

std::vector<skybridge::Airport> parse_airports(const std::string& spec) {
    std::vector<skybridge::Airport> airports;
    std::stringstream entries(spec);
    std::string entry;
    while (std::getline(entries, entry, ',')) {
        std::stringstream fields(entry);
        std::string icao, lat, lon;
        if (!std::getline(fields, icao, ':') || !std::getline(fields, lat, ':') || !std::getline(fields, lon, ':')) {
            std::cerr << "ignoring malformed airport entry: " << entry << '\n';
            continue;
        }
        airports.push_back({icao, std::strtod(lat.c_str(), nullptr), std::strtod(lon.c_str(), nullptr)});
    }
    return airports;
}

}  // namespace

int main() {
    const int port = std::atoi(env_or("PORT", "8200").c_str());
    skybridge::Tracker::Config config;
    config.expire_seconds = std::atof(env_or("EXPIRE_SECONDS", "300").c_str());
    config.arrival_radius_nm = std::atof(env_or("ARRIVAL_RADIUS_NM", "6").c_str());
    config.departure_radius_nm = std::atof(env_or("DEPARTURE_RADIUS_NM", "10").c_str());

    auto airports = parse_airports(env_or("AIRPORTS", "VOBL:13.205:77.704,KJFK:40.6398:-73.7789"));
    skybridge::App app(airports, config);

    httplib::Server server;
    g_server = &server;
    std::signal(SIGINT, handle_signal);
    std::signal(SIGTERM, handle_signal);
    skybridge::register_routes(server, app);

    std::cout << "telemetry listening on :" << port << " for " << airports.size() << " airports" << std::endl;
    if (!server.listen("0.0.0.0", port)) {
        std::cerr << "failed to bind port " << port << '\n';
        return 1;
    }
    return 0;
}
