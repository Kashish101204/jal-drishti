// jd_core implementation (F01). See jd_core.h for what each function is for.
#include "jd_core.h"

#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <vector>

namespace jd {

namespace {
constexpr uint32_t BACKOFF_FIRST_S = 5;
constexpr uint32_t BACKOFF_MAX_S = 300;
constexpr size_t CSV_FIELDS = 13;

std::string format(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

std::string format(const char *fmt, ...) {
    char buf[256];
    va_list args;
    va_start(args, fmt);
    vsnprintf(buf, sizeof(buf), fmt, args);
    va_end(args);
    return std::string(buf);
}

bool is_digits(const std::string &s) {
    if (s.empty()) return false;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
    }
    return true;
}

bool to_u32(const std::string &s, uint32_t &out) {
    if (!is_digits(s)) return false;
    out = static_cast<uint32_t>(std::strtoul(s.c_str(), nullptr, 10));
    return true;
}

bool to_float(const std::string &s, float &out) {
    if (s.empty()) return false;
    char *end = nullptr;
    out = std::strtof(s.c_str(), &end);
    return end != nullptr && *end == '\0' && std::isfinite(out);
}

// The value part shared by the Firebase bodies: exactly the eight §4.1 fields.
std::string json_fields(const Record &r) {
    return format(
        "\"pH\":%.3f,\"pH_mV\":%.1f,\"TDS_ppm\":%.2f,\"tds_mV\":%.1f,\"temp_C\":%.4f,"
        "\"turb_pct\":%.3f,\"turb_mV\":%.1f,\"q\":%lu",
        r.ph, r.ph_mv, r.tds_ppm, r.tds_mv, r.temp_c, r.turb_pct, r.turb_mv,
        static_cast<unsigned long>(r.quality_flag));
}
}  // namespace

// ---------------------------------------------------------------- conversions

bool temp_valid(float temp_c) {
    return std::isfinite(temp_c) && temp_c != DS18B20_DISCONNECTED_C && temp_c >= DS18B20_MIN_C &&
           temp_c <= DS18B20_MAX_C;
}

float ph_from_mv(float ph_mv, float slope_per_v, float offset) {
    return slope_per_v * (ph_mv / 1000.0f) + offset;
}

float tds_ppm_from_mv(float tds_mv, float temp_c, bool temp_ok, float correction) {
    const float t = temp_ok ? temp_c : TDS_REF_TEMP_C;
    const float comp = 1.0f + TDS_TEMP_COEFF_PER_C * (t - TDS_REF_TEMP_C);
    const float vc = (tds_mv / 1000.0f) / comp;
    const float ppm = (TDS_POLY_A3 * vc * vc * vc + TDS_POLY_A2 * vc * vc + TDS_POLY_A1 * vc) *
                      EC_TDS_FACTOR;
    return ppm * correction;
}

float turb_pct_from_mv(float turb_mv, float v_clear_mv) {
    return 100.0f * (v_clear_mv - turb_mv) / v_clear_mv;
}

float mean(const float *values, size_t n) {
    float sum = 0.0f;
    for (size_t i = 0; i < n; ++i) sum += values[i];
    return n ? sum / static_cast<float>(n) : 0.0f;
}

bool any_saturated(const uint16_t *counts, size_t n) {
    for (size_t i = 0; i < n; ++i) {
        if (counts[i] == 0 || counts[i] >= ADC_MAX_COUNT) return true;
    }
    return false;
}

uint32_t range_flags(float ph, float tds_ppm, float turb_pct, bool temp_ok) {
    uint32_t flags = 0;
    if (!(ph >= PH_MIN && ph <= PH_MAX)) flags |= FLAG_PH_OUT_OF_RANGE;
    if (!(tds_ppm >= TDS_MIN_PPM && tds_ppm <= TDS_MAX_PPM)) flags |= FLAG_TDS_OUT_OF_RANGE;
    if (!(turb_pct >= TURB_MIN_PCT && turb_pct <= TURB_MAX_PCT)) flags |= FLAG_TURBIDITY_OUT_OF_RANGE;
    if (!temp_ok) flags |= FLAG_TEMP_SENSOR_ERROR;
    return flags;
}

// ---------------------------------------------------------------- formats

std::string ts_key(uint32_t ts) { return format("%010lu", static_cast<unsigned long>(ts)); }

std::string firebase_json(const Record &r) { return "{" + json_fields(r) + "}"; }

std::string latest_json(const Record &r) {
    return "{" + json_fields(r) + format(",\"ts\":%lu", static_cast<unsigned long>(r.ts)) + "}";
}

std::string csv_header() {
    return "timestamp,boot_id,uptime_ms,device_id,area_id,pH,pH_mV,TDS_ppm,tds_mV,temp_C,turb_pct,"
           "turb_mV,quality_flag";
}

std::string csv_line(const Record &r, const std::string &device_id, const std::string &area_id) {
    return format("%lu,%lu,%lu,", static_cast<unsigned long>(r.ts),
                  static_cast<unsigned long>(r.boot_id), static_cast<unsigned long>(r.uptime_ms)) +
           device_id + "," + area_id +
           format(",%.3f,%.1f,%.2f,%.1f,%.4f,%.3f,%.1f,%lu", r.ph, r.ph_mv, r.tds_ppm, r.tds_mv,
                  r.temp_c, r.turb_pct, r.turb_mv, static_cast<unsigned long>(r.quality_flag));
}

bool parse_csv_line(const std::string &line, Record &out) {
    std::vector<std::string> f;
    std::string cur;
    for (char c : line) {
        if (c == '\r' || c == '\n') continue;
        if (c == ',') {
            f.push_back(cur);
            cur.clear();
        } else {
            cur += c;
        }
    }
    f.push_back(cur);
    if (f.size() != CSV_FIELDS || f[3].empty() || f[4].empty()) return false;

    Record r;
    return to_u32(f[0], r.ts) && to_u32(f[1], r.boot_id) && to_u32(f[2], r.uptime_ms) &&
           to_float(f[5], r.ph) && to_float(f[6], r.ph_mv) && to_float(f[7], r.tds_ppm) &&
           to_float(f[8], r.tds_mv) && to_float(f[9], r.temp_c) && to_float(f[10], r.turb_pct) &&
           to_float(f[11], r.turb_mv) && to_u32(f[12], r.quality_flag) && (out = r, true);
}

// ---------------------------------------------------------------- time (P-17)

bool clock_valid(uint32_t epoch) { return epoch >= MIN_VALID_EPOCH; }

uint32_t backfill_ts(uint32_t anchor_epoch, uint32_t anchor_uptime_ms, uint32_t row_uptime_ms) {
    // Unsigned subtraction then a signed view gives the right answer across one millis() wrap.
    const int32_t delta_ms = static_cast<int32_t>(row_uptime_ms - anchor_uptime_ms);
    const int32_t delta_s = (delta_ms >= 0 ? delta_ms + 500 : delta_ms - 500) / 1000;  // rounded
    return static_cast<uint32_t>(static_cast<int64_t>(anchor_epoch) + delta_s);
}

UploadAction decide_upload(Record &r, uint32_t current_boot_id, const Anchor &anchor_of_row_boot) {
    if (r.ts != 0) return UploadAction::Upload;
    if (anchor_of_row_boot.known) {
        r.ts = backfill_ts(anchor_of_row_boot.epoch, anchor_of_row_boot.uptime_ms, r.uptime_ms);
        return UploadAction::Upload;
    }
    // Same boot: NTP may still arrive, and every later row of this boot is untimed too, so wait.
    // An older boot that never reached NTP can never be timed: keep it on SD, skip it.
    return r.boot_id == current_boot_id ? UploadAction::Wait : UploadAction::SkipUntimed;
}

// ---------------------------------------------------------------- Wi-Fi

uint32_t backoff_s(uint32_t attempt) {
    uint32_t wait = BACKOFF_FIRST_S;
    for (uint32_t i = 1; i < attempt && wait < BACKOFF_MAX_S; ++i) wait *= 2;
    return wait < BACKOFF_MAX_S ? wait : BACKOFF_MAX_S;
}

}  // namespace jd
