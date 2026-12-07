#include "json_codec.hpp"

#include <cmath>

namespace skybridge {

using nlohmann::json;

namespace {

std::optional<double> number_field(const json& object, const char* key) {
    auto it = object.find(key);
    if (it == object.end() || !it->is_number()) return std::nullopt;
    const double value = it->get<double>();
    if (!std::isfinite(value)) return std::nullopt;
    return value;
}

std::string string_field(const json& object, const char* key) {
    auto it = object.find(key);
    if (it == object.end() || !it->is_string()) return "";
    return it->get<std::string>();
}

double round1(double value) { return std::round(value * 10.0) / 10.0; }

json optional_number(const std::optional<double>& value) {
    if (!value) return nullptr;
    return round1(*value);
}

bool parse_observation(const json& item, double default_time, Observation& out) {
    if (!item.is_object()) return false;
    out.hex = string_field(item, "hex");
    if (out.hex.empty()) return false;
    const auto lat = number_field(item, "lat");
    const auto lon = number_field(item, "lon");
    if (!lat || !lon || std::fabs(*lat) > 90.0 || std::fabs(*lon) > 180.0) return false;
    out.lat = *lat;
    out.lon = *lon;
    out.callsign = string_field(item, "callsign");
    out.registration = string_field(item, "registration");
    out.type = string_field(item, "type");
    out.squawk = string_field(item, "squawk");
    out.alt_ft = number_field(item, "alt_baro_ft");
    out.gs_kt = number_field(item, "gs_kt");
    out.track_deg = number_field(item, "track_deg");
    out.rate_fpm = number_field(item, "baro_rate_fpm");
    auto ground = item.find("on_ground");
    out.on_ground = ground != item.end() && ground->is_boolean() && ground->get<bool>();
    out.observed_at = number_field(item, "observed_at").value_or(default_time);
    return true;
}

}  // namespace

std::optional<IngestRequest> parse_ingest(const std::string& body, double default_time, std::string& error) {
    const json document = json::parse(body, nullptr, false);
    if (document.is_discarded() || !document.is_object()) {
        error = "invalid JSON body";
        return std::nullopt;
    }
    auto airport = document.find("airport");
    if (airport == document.end() || !airport->is_object()) {
        error = "missing airport object";
        return std::nullopt;
    }
    IngestRequest request;
    request.airport.icao = string_field(*airport, "icao");
    const auto lat = number_field(*airport, "lat");
    const auto lon = number_field(*airport, "lon");
    if (request.airport.icao.empty() || !lat || !lon) {
        error = "airport needs icao, lat and lon";
        return std::nullopt;
    }
    request.airport.lat = *lat;
    request.airport.lon = *lon;
    request.source = string_field(document, "source");
    auto aircraft = document.find("aircraft");
    if (aircraft == document.end() || !aircraft->is_array()) {
        error = "missing aircraft array";
        return std::nullopt;
    }
    for (const auto& item : *aircraft) {
        Observation observation;
        if (parse_observation(item, default_time, observation)) {
            request.observations.push_back(std::move(observation));
        } else {
            ++request.rejected;
        }
    }
    return request;
}

json to_json(const Tracked& tracked) {
    const Observation& o = tracked.last;
    return json{{"hex", o.hex},
                {"callsign", o.callsign},
                {"registration", o.registration},
                {"type", o.type},
                {"airport", tracked.airport},
                {"lat", o.lat},
                {"lon", o.lon},
                {"alt_ft", optional_number(o.alt_ft)},
                {"on_ground", o.on_ground},
                {"gs_kt", optional_number(o.gs_kt)},
                {"track_deg", optional_number(o.track_deg)},
                {"rate_fpm", optional_number(o.rate_fpm)},
                {"squawk", o.squawk},
                {"phase", phase_name(tracked.phase)},
                {"distance_nm", round1(tracked.distance_nm)},
                {"observed_at", o.observed_at},
                {"first_seen", tracked.first_seen},
                {"last_seen", tracked.last_seen}};
}

json to_json(const Event& event) {
    return json{{"id", event.id},
                {"type", event.type},
                {"hex", event.hex},
                {"callsign", event.callsign},
                {"airport", event.airport},
                {"time", event.time},
                {"lat", event.lat},
                {"lon", event.lon}};
}

}  // namespace skybridge
