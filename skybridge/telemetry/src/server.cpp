#include "server.hpp"

#include <algorithm>
#include <chrono>
#include <cstdlib>

#include "json_codec.hpp"

namespace skybridge {

using nlohmann::json;

double wall_clock_seconds() {
    using namespace std::chrono;
    return duration_cast<duration<double>>(system_clock::now().time_since_epoch()).count();
}

namespace {

void send_json(httplib::Response& response, const json& body, int status = 200) {
    response.status = status;
    response.set_content(body.dump(), "application/json");
}

std::size_t limit_param(const httplib::Request& request, std::size_t fallback, std::size_t maximum) {
    if (!request.has_param("limit")) return fallback;
    const long value = std::strtol(request.get_param_value("limit").c_str(), nullptr, 10);
    if (value <= 0) return fallback;
    return std::min<std::size_t>(static_cast<std::size_t>(value), maximum);
}

std::vector<std::string> airport_codes(const App& app) {
    std::vector<std::string> codes;
    for (const auto& airport : app.airports) codes.push_back(airport.icao);
    return codes;
}

}  // namespace

void register_routes(httplib::Server& server, App& app) {
    server.set_payload_max_length(5 * 1024 * 1024);

    server.set_exception_handler([](const httplib::Request&, httplib::Response& response, std::exception_ptr) {
        send_json(response, json{{"error", "internal error"}}, 500);
    });

    server.Get("/health", [](const httplib::Request&, httplib::Response& response) {
        send_json(response, json{{"status", "ok"}, {"service", "telemetry"}});
    });

    server.Get("/ready", [&app](const httplib::Request&, httplib::Response& response) {
        const double now = app.now();
        const auto stats = app.tracker.stats();
        std::size_t tracked = 0;
        for (const auto& entry : stats.tracked) tracked += entry.second;
        send_json(response, json{{"status", "ok"},
                                 {"tracked", tracked},
                                 {"last_ingest_age_seconds", app.metrics.last_ingest_age(now)}});
    });

    server.Post("/ingest", [&app](const httplib::Request& request, httplib::Response& response) {
        const double started = app.now();
        std::string error;
        auto parsed = parse_ingest(request.body, started, error);
        if (!parsed) {
            app.metrics.record_error();
            send_json(response, json{{"error", error}}, 400);
            return;
        }
        const auto result = app.tracker.ingest(parsed->airport, parsed->observations, started);
        app.tracker.expire(started);
        const double finished = app.now();
        app.metrics.record_batch(result.accepted, parsed->rejected, result.ignored_stale, finished - started, finished);
        send_json(response, json{{"accepted", result.accepted},
                                 {"rejected", parsed->rejected},
                                 {"ignored_stale", result.ignored_stale}});
    });

    server.Get("/aircraft", [&app](const httplib::Request& request, httplib::Response& response) {
        const std::string airport = request.has_param("airport") ? request.get_param_value("airport") : "";
        auto snapshot = app.tracker.snapshot(airport);
        const std::size_t limit = limit_param(request, 200, 2000);
        if (snapshot.size() > limit) snapshot.resize(limit);
        json items = json::array();
        for (const auto& tracked : snapshot) items.push_back(to_json(tracked));
        send_json(response, json{{"count", items.size()}, {"aircraft", items}});
    });

    server.Get("/events", [&app](const httplib::Request& request, httplib::Response& response) {
        const std::string airport = request.has_param("airport") ? request.get_param_value("airport") : "";
        const long long since = request.has_param("since") ? std::strtoll(request.get_param_value("since").c_str(), nullptr, 10) : 0;
        const auto events = app.tracker.events_since(since, airport, limit_param(request, 200, 500));
        json items = json::array();
        long long next = since;
        for (const auto& event : events) {
            items.push_back(to_json(event));
            next = std::max(next, event.id);
        }
        send_json(response, json{{"count", items.size()}, {"next_since", next}, {"events", items}});
    });

    server.Get("/summary", [&app](const httplib::Request&, httplib::Response& response) {
        const auto stats = app.tracker.stats();
        json airports = json::array();
        for (const auto& airport : app.airports) {
            json phases = json::object();
            for (int p = 0; p < kPhaseCount; ++p) {
                const Phase phase = static_cast<Phase>(p);
                auto it = stats.by_phase.find({airport.icao, phase});
                phases[phase_name(phase)] = it == stats.by_phase.end() ? 0 : it->second;
            }
            json events = json::object();
            for (const char* type : {"arrival", "departure"}) {
                auto it = stats.events.find({airport.icao, type});
                events[type] = it == stats.events.end() ? 0 : it->second;
            }
            auto tracked = stats.tracked.find(airport.icao);
            airports.push_back(json{{"icao", airport.icao},
                                    {"tracked", tracked == stats.tracked.end() ? 0 : tracked->second},
                                    {"phases", phases},
                                    {"events", events}});
        }
        send_json(response, json{{"airports", airports}});
    });

    server.Get("/metrics", [&app](const httplib::Request&, httplib::Response& response) {
        response.set_content(app.metrics.render(app.tracker.stats(), airport_codes(app), app.now()), "text/plain; version=0.0.4");
    });
}

}  // namespace skybridge
