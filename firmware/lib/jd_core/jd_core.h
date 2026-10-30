// jd_core: the pure logic of the JAL-DRISHTI firmware (F01, blueprint §3).
//
// No Arduino calls in here, so every function is unit-tested on a PC (test/test_core) and the
// shared constants are checked against the Python backend (tests/test_firmware_constants.py).
// The Arduino glue (sensors, SD card, Wi-Fi, Firebase) lives in src/main.cpp.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace jd {

// ---------------------------------------------------------------- shared constants
// Each one must equal its backend twin; a Python test fails if they drift apart.

// P-11 (decisions.md D-041): TDS = k x EC, one factor everywhere (config/chemistry.yaml).
constexpr float EC_TDS_FACTOR = 0.5f;
// §3.3 cubic voltage-to-TDS polynomial and temperature compensation 1 + 0.02 (T - 25).
constexpr float TDS_POLY_A3 = 133.42f;
constexpr float TDS_POLY_A2 = -255.86f;
constexpr float TDS_POLY_A1 = 857.39f;
constexpr float TDS_TEMP_COEFF_PER_C = 0.02f;
constexpr float TDS_REF_TEMP_C = 25.0f;
// §5.1: the present pH equation pH = -5.70 x V + 12.73 (the backend recalibrates from raw mV).
constexpr float PH_INITIAL_SLOPE_PER_V = -5.70f;
constexpr float PH_INITIAL_OFFSET = 12.73f;
// §5.2 physical ranges (same values as config/thresholds.yaml); relative turbidity is 0-100 % (§1.3).
constexpr float PH_MIN = 0.0f;
constexpr float PH_MAX = 14.0f;
constexpr float TDS_MIN_PPM = 0.0f;
constexpr float TDS_MAX_PPM = 5000.0f;
constexpr float TURB_MIN_PCT = 0.0f;
constexpr float TURB_MAX_PCT = 100.0f;
// DS18B20 datasheet range; the DallasTemperature library reports -127 C when the sensor is missing.
constexpr float DS18B20_MIN_C = -55.0f;
constexpr float DS18B20_MAX_C = 125.0f;
constexpr float DS18B20_DISCONNECTED_C = -127.0f;
// ESP32 ADC is 12-bit: a raw count of 0 or 4095 means the input is at a rail (§5.2 "ADC not at rails").
constexpr uint16_t ADC_MAX_COUNT = 4095;
// Any time before 2020-09-13 means the clock was never set by NTP.
constexpr uint32_t MIN_VALID_EPOCH = 1600000000u;

// quality_flag bits, blueprint §3.2 (the backend adds bits from 64 up, P-8).
constexpr uint32_t FLAG_PH_OUT_OF_RANGE = 1u;
constexpr uint32_t FLAG_TDS_OUT_OF_RANGE = 2u;
constexpr uint32_t FLAG_TURBIDITY_OUT_OF_RANGE = 4u;
constexpr uint32_t FLAG_TEMP_SENSOR_ERROR = 8u;
constexpr uint32_t FLAG_ADC_SATURATED = 16u;
constexpr uint32_t FLAG_SD_ERROR_RECOVERED = 32u;

// ---------------------------------------------------------------- one reading

struct Record {
    uint32_t ts = 0;         // UTC epoch seconds; 0 = not known yet (P-17)
    uint32_t boot_id = 0;    // which power-on this row belongs to (P-17)
    uint32_t uptime_ms = 0;  // millis() when it was taken (P-17)
    float ph = 0, ph_mv = 0;
    float tds_ppm = 0, tds_mv = 0;
    float temp_c = 0;
    float turb_pct = 0, turb_mv = 0;  // relative turbidity (P-18) and raw millivolts
    uint32_t quality_flag = 0;
};

// ---------------------------------------------------------------- conversions

bool temp_valid(float temp_c);
float ph_from_mv(float ph_mv, float slope_per_v, float offset);
// §3.3; without a valid temperature the compensation uses 25 C.
float tds_ppm_from_mv(float tds_mv, float temp_c, bool temp_ok, float correction);
// P-18: 100 x (V_clear - V) / V_clear, never clipped (QC flags out-of-range values).
float turb_pct_from_mv(float turb_mv, float v_clear_mv);
float mean(const float *values, size_t n);
bool any_saturated(const uint16_t *counts, size_t n);
// Bits 1, 2, 4 (range) and 8 (temperature sensor error).
uint32_t range_flags(float ph, float tds_ppm, float turb_pct, bool temp_ok);

// ---------------------------------------------------------------- formats

std::string ts_key(uint32_t ts);                 // 10-digit Firebase key (decisions.md D-024)
std::string firebase_json(const Record &r);      // /readings/{device}/{ts} body, §4.1 fields
std::string latest_json(const Record &r);        // /devices/{device}/latest body (+ ts)
std::string csv_header();                        // SD file header (§3.2 amended by P-17)
std::string csv_line(const Record &r, const std::string &device_id, const std::string &area_id);
bool parse_csv_line(const std::string &line, Record &out);  // false for header or bad lines

// ---------------------------------------------------------------- time (P-17)

bool clock_valid(uint32_t epoch);
// Real time of a row taken at row_uptime_ms, given that the clock read anchor_epoch at
// anchor_uptime_ms in the same boot. Survives one millis() wrap-around.
uint32_t backfill_ts(uint32_t anchor_epoch, uint32_t anchor_uptime_ms, uint32_t row_uptime_ms);

struct Anchor {
    bool known;
    uint32_t epoch;
    uint32_t uptime_ms;
};
enum class UploadAction { Upload, Wait, SkipUntimed };
// Decides what to do with the oldest unsynced row. Fills in r.ts when it can be back-filled.
UploadAction decide_upload(Record &r, uint32_t current_boot_id, const Anchor &anchor_of_row_boot);

// ---------------------------------------------------------------- Wi-Fi

// Seconds to wait before reconnect attempt n (n >= 1): 5, 10, 20, ... capped at 300.
uint32_t backoff_s(uint32_t attempt);

}  // namespace jd
