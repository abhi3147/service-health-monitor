#pragma once

#include <array>
#include <mutex>
#include <string>
#include <vector>

#include "tracker.hpp"

namespace skybridge {

class Metrics {
public:
    explicit Metrics(double start_time) : start_time_(start_time) {}

    void record_batch(std::size_t accepted, std::size_t rejected, std::size_t ignored, double duration_seconds, double now);
    void record_error();
    std::string render(const Tracker::Stats& stats, const std::vector<std::string>& airports, double now) const;
    double last_ingest_age(double now) const;

    static constexpr std::array<double, 8> kBuckets = {0.0005, 0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0};

private:
    mutable std::mutex mutex_;
    double start_time_;
    double last_ingest_ = 0.0;
    unsigned long long batches_ = 0;
    unsigned long long accepted_ = 0;
    unsigned long long rejected_ = 0;
    unsigned long long ignored_ = 0;
    unsigned long long errors_ = 0;
    std::array<unsigned long long, 8> bucket_counts_{};
    unsigned long long duration_count_ = 0;
    double duration_sum_ = 0.0;
};

}  // namespace skybridge
