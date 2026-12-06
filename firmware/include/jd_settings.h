// jd_settings.h: non-secret firmware settings (F01). Secrets live in config.h (git-ignored).
#pragma once

#include <cstdint>

namespace jd {

// ---- Frozen hardware (project rules §1; blueprint §3). A test fails if any of these change. ----
constexpr int PIN_PH = 33;
constexpr int PIN_TDS = 35;
constexpr int PIN_TURBIDITY = 32;
constexpr int PIN_DS18B20 = 13;
constexpr int PIN_SD_CS = 5;

// ---- Sampling (§3.2: one row every 30-60 s) ----
// Must equal gaps.expected_interval_s in config/thresholds.yaml (checked by a test).
constexpr uint32_t SAMPLE_INTERVAL_S = 60;
// Analog channels are averaged over 20 samples, as in the mid-semester firmware (§1.1).
constexpr int ADC_SAMPLES = 20;
// DS18B20 12-bit conversion needs up to 750 ms; we wait 800 ms without blocking.
constexpr uint32_t DS18B20_CONVERSION_MS = 800;

// ---- Relative turbidity (P-18) ----
// PLACEHOLDER until HUMAN TASK HT-19: the module voltage in clear (distilled) water, in mV.
constexpr float TURB_V_CLEAR_MV = 2500.0f;

// ---- Storage (store-and-forward, §3.1) ----
constexpr const char *DATA_DIR = "/jd";
constexpr const char *DATA_FILE = "/jd/data.csv";
constexpr const char *SYNC_POINTER_FILE = "/jd/sync.ptr";  // byte offset of the first unsynced row
constexpr uint32_t SD_RETRY_S = 30;                          // re-mount attempt interval
constexpr int RAM_BUFFER_ROWS = 240;                         // 4 h of rows while the SD card is out

// ---- Network ----
constexpr uint32_t UPLOAD_INTERVAL_S = 10;  // how often to try uploading unsynced rows
constexpr int MAX_ROWS_PER_PASS = 20;       // bounded work per pass keeps the loop responsive
constexpr const char *NTP_SERVER_1 = "pool.ntp.org";
constexpr const char *NTP_SERVER_2 = "time.google.com";

// ---- Watchdog (§3.1 "task watchdog") ----
// Longer than the slowest single network call (TLS handshake + request), shorter than "hung".
constexpr uint32_t WATCHDOG_TIMEOUT_S = 120;

// ---- NVS (Preferences) keys ----
constexpr const char *NVS_NAMESPACE = "jd";
constexpr int ANCHOR_SLOTS = 8;  // sync points kept for the last 8 boots (P-17)

}  // namespace jd
