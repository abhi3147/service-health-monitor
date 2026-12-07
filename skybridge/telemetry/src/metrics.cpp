#include "metrics.hpp"

#include <sstream>

namespace skybridge {

constexpr std::array<double, 8> Metrics::kBuckets;

void Metrics::record_batch(std::size_t accepted, std::size_t rejected, std::size_t ignored, double duration_seconds, double now) {
    std::lock_guard<std::mutex> lock(mutex_);
    ++batches_;
    accepted_ += accepted;
    rejected_ += rejected;
    ignored_ += ignored;
    last_ingest_ = now;
    ++duration_count_;
    duration_sum_ += duration_seconds;
    for (std::size_t i = 0; i < kBuckets.size(); ++i) {
        if (duration_seconds <= kBuckets[i]) ++bucket_counts_[i];
    }
}

void Metrics::record_error() {
    std::lock_guard<std::mutex> lock(mutex_);
    ++errors_;
}

double Metrics::last_ingest_age(double now) const {
    std::lock_guard<std::mutex> lock(mutex_);
    return now - (last_ingest_ > 0.0 ? last_ingest_ : start_time_);
}

std::string Metrics::render(const Tracker::Stats& stats, const std::vector<std::string>& airports, double now) const {
    std::lock_guard<std::mutex> lock(mutex_);
    std::ostringstream out;
    out.setf(std::ios::fixed);
    out.precision(6);

    auto counter = [&out](const char* name, const char* help, unsigned long long value) {
        out << "# HELP " << name << ' ' << help << "\n# TYPE " << name << " counter\n" << name << ' ' << value << '\n';
    };

    out << "# HELP telemetry_up Service is running\n# TYPE telemetry_up gauge\ntelemetry_up 1\n";
    counter("telemetry_ingest_batches_total", "Ingest batches accepted", batches_);
    counter("telemetry_ingest_aircraft_total", "Observations accepted", accepted_);
    counter("telemetry_ingest_rejected_total", "Observations rejected as invalid", rejected_);
    counter("telemetry_ingest_stale_total", "Observations ignored as older than the stored one", ignored_);
    counter("telemetry_ingest_errors_total", "Ingest requests rejected", errors_);

    const double age = now - (last_ingest_ > 0.0 ? last_ingest_ : start_time_);
    out << "# HELP telemetry_last_ingest_age_seconds Seconds since the last ingest batch\n"
        << "# TYPE telemetry_last_ingest_age_seconds gauge\ntelemetry_last_ingest_age_seconds " << age << '\n';

    out << "# HELP telemetry_tracked_aircraft Aircraft currently tracked\n# TYPE telemetry_tracked_aircraft gauge\n";
    for (const auto& airport : airports) {
        auto it = stats.tracked.find(airport);
        out << "telemetry_tracked_aircraft{airport=\"" << airport << "\"} " << (it == stats.tracked.end() ? 0 : it->second) << '\n';
    }

    out << "# HELP telemetry_aircraft_by_phase Tracked aircraft by flight phase\n# TYPE telemetry_aircraft_by_phase gauge\n";
    for (const auto& airport : airports) {
        for (int p = 0; p < kPhaseCount; ++p) {
            const Phase phase = static_cast<Phase>(p);
            auto it = stats.by_phase.find({airport, phase});
            out << "telemetry_aircraft_by_phase{airport=\"" << airport << "\",phase=\"" << phase_name(phase) << "\"} "
                << (it == stats.by_phase.end() ? 0 : it->second) << '\n';
        }
    }

    out << "# HELP telemetry_events_total Arrival and departure events detected\n# TYPE telemetry_events_total counter\n";
    for (const auto& airport : airports) {
        for (const char* type : {"arrival", "departure"}) {
            auto it = stats.events.find({airport, type});
            out << "telemetry_events_total{airport=\"" << airport << "\",type=\"" << type << "\"} "
                << (it == stats.events.end() ? 0 : it->second) << '\n';
        }
    }

    out << "# HELP telemetry_ingest_duration_seconds Time spent processing an ingest batch\n"
        << "# TYPE telemetry_ingest_duration_seconds histogram\n";
    for (std::size_t i = 0; i < kBuckets.size(); ++i) {
        out << "telemetry_ingest_duration_seconds_bucket{le=\"" << kBuckets[i] << "\"} " << bucket_counts_[i] << '\n';
    }
    out << "telemetry_ingest_duration_seconds_bucket{le=\"+Inf\"} " << duration_count_ << '\n'
        << "telemetry_ingest_duration_seconds_sum " << duration_sum_ << '\n'
        << "telemetry_ingest_duration_seconds_count " << duration_count_ << '\n';
    return out.str();
}

}  // namespace skybridge
