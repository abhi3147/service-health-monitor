#pragma once

#include <nlohmann/json.hpp>
#include <optional>
#include <string>
#include <vector>

#include "types.hpp"

namespace skybridge {

struct IngestRequest {
    Airport airport;
    std::string source;
    std::vector<Observation> observations;
    std::size_t rejected = 0;
};

std::optional<IngestRequest> parse_ingest(const std::string& body, double default_time, std::string& error);
nlohmann::json to_json(const Tracked& tracked);
nlohmann::json to_json(const Event& event);

}  // namespace skybridge
