// JAL-DRISHTI unified firmware (F01, blueprint §3).
//
// One non-blocking program: loop() never waits. It calls small "service" steps in turn, and each step
// only does work when its own timer is due (a millis() scheduler, §3.1):
//
//   serviceWifi      connect / reconnect with back-off (5 s, 10 s, 20 s ... 300 s)
//   app.loop         keeps the Firebase sign-in token fresh (FirebaseClient, P-16)
//   serviceTime      first NTP sync of this boot -> remember the "anchor" (P-17)
//   serviceSampling  every 60 s: start the DS18B20 conversion, 800 ms later read all sensors
//   serviceSd        re-mount the SD card if it failed, then copy RAM rows onto it
//   serviceUpload    every 10 s: upload up to 20 unsynced rows, oldest first (store-and-forward)
//
// Every reading is written to the SD card FIRST (§1.2 "offline first"). Uploads follow a sync pointer
// (byte offset of the first unsynced row in /jd/data.csv). All conversions, formats and decisions live in
// lib/jd_core and are unit-tested on a PC; this file only talks to the hardware.

#define ENABLE_USER_AUTH
#define ENABLE_DATABASE

#include <Arduino.h>
#include <DallasTemperature.h>
#include <FirebaseClient.h>
#include <OneWire.h>
#include <Preferences.h>
#include <SD.h>
#include <SPI.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <esp_task_wdt.h>
#include <jd_core.h>
#include <time.h>

#include <deque>

#include "config.h"  // secrets (git-ignored); see include/config.example.h
#include "jd_settings.h"

using namespace jd;

static const char *FW_VERSION = "F01-1";

// ---------------------------------------------------------------- hardware and services

OneWire one_wire(PIN_DS18B20);
DallasTemperature ds18b20(&one_wire);
Preferences prefs;

WiFiClientSecure ssl_client;
AsyncClientClass a_client(ssl_client);
// The device signs in with its OWN Firebase account; its token carries device_id (D-022).
UserAuth user_auth(FIREBASE_API_KEY, FIREBASE_USER_EMAIL, FIREBASE_USER_PASSWORD, 3000);
FirebaseApp app;
RealtimeDatabase database;

// ---------------------------------------------------------------- state

struct Settings {
    String device_id;
    String area_id;
    float tds_correction;  // §3.3 "correction factor from NVS"
} settings;

uint32_t boot_id = 0;
Anchor current_anchor{false, 0, 0};

bool sd_ok = false;
bool sd_was_down = false;     // next row gets FLAG_SD_ERROR_RECOVERED
std::deque<Record> ram_rows;  // rows that could not be written to SD

uint32_t wifi_attempt = 0;
uint32_t next_wifi_try_ms = 0;
bool cloud_started = false;

uint32_t next_sample_ms = 0;
uint32_t conversion_due_ms = 0;
bool conversion_pending = false;
uint32_t next_upload_ms = 0;
uint32_t next_sd_retry_ms = 0;
uint32_t untimed_skipped = 0;

uint8_t last_wifi_reason = 0;  // why the last Wi-Fi attempt failed (ESP-IDF reason code)

bool due(uint32_t now, uint32_t at) { return static_cast<int32_t>(now - at) >= 0; }

// Plain-language meaning of the most common Wi-Fi failure reasons (ESP-IDF wifi_err_reason_t).
const char *wifiReasonText(uint8_t reason) {
    switch (reason) {
        case 0: return "no attempt finished yet";
        case 201: return "network not found: check the name, 2.4 GHz band, and range";
        case 2: case 15: case 202: case 204: return "password rejected or handshake failed: check the password";
        case 203: return "association failed: router refused the board";
        default: return "other (see ESP-IDF wifi_err_reason_t)";
    }
}

// One diagnostic line per reading: the values themselves are not secret and help find faulty sensors.
void logRecord(const char *where, const Record &r) {
    Serial.printf("[%s] ts=%lu pH=%.2f (%.0f mV) TDS=%.0f ppm (%.0f mV) temp=%.2f C turb=%.1f %% (%.0f mV) q=%lu\n",
                  where, (unsigned long)r.ts, r.ph, r.ph_mv, r.tds_ppm, r.tds_mv, r.temp_c, r.turb_pct,
                  r.turb_mv, (unsigned long)r.quality_flag);
}

// ---------------------------------------------------------------- settings and anchors (NVS)

void loadSettings() {
    prefs.begin(NVS_NAMESPACE, false);
    if (!prefs.isKey("device_id")) prefs.putString("device_id", DEFAULT_DEVICE_ID);
    if (!prefs.isKey("area_id")) prefs.putString("area_id", DEFAULT_AREA_ID);
    settings.device_id = prefs.getString("device_id", DEFAULT_DEVICE_ID);
    settings.area_id = prefs.getString("area_id", DEFAULT_AREA_ID);
    settings.tds_correction = prefs.getFloat("tds_corr", 1.0f);
    boot_id = prefs.getUInt("boot_id", 0) + 1;  // a new id for every power-on (P-17)
    prefs.putUInt("boot_id", boot_id);
}

struct StoredAnchor {
    uint32_t boot_id;
    uint32_t epoch;
    uint32_t uptime_ms;
};

String anchorKey(uint32_t boot) { return "anc" + String(boot % ANCHOR_SLOTS); }

Anchor loadAnchor(uint32_t boot) {
    if (boot == boot_id) return current_anchor;
    StoredAnchor s{};
    if (prefs.getBytes(anchorKey(boot).c_str(), &s, sizeof(s)) == sizeof(s) && s.boot_id == boot) {
        return Anchor{true, s.epoch, s.uptime_ms};
    }
    return Anchor{false, 0, 0};
}

void serviceTime() {
    if (current_anchor.known) return;
    const uint32_t epoch = static_cast<uint32_t>(time(nullptr));
    if (!clock_valid(epoch)) return;
    current_anchor = Anchor{true, epoch, millis()};
    StoredAnchor s{boot_id, current_anchor.epoch, current_anchor.uptime_ms};
    prefs.putBytes(anchorKey(boot_id).c_str(), &s, sizeof(s));
    Serial.printf("[time] NTP synced: %lu (boot %lu)\n", (unsigned long)epoch, (unsigned long)boot_id);
}

// ---------------------------------------------------------------- sensors

float readChannelMv(int pin, bool &saturated) {
    float mv[ADC_SAMPLES];
    uint16_t counts[ADC_SAMPLES];
    for (int i = 0; i < ADC_SAMPLES; ++i) {
        counts[i] = analogRead(pin);
        mv[i] = static_cast<float>(analogReadMilliVolts(pin));
    }
    if (any_saturated(counts, ADC_SAMPLES)) saturated = true;
    return mean(mv, ADC_SAMPLES);
}

Record takeReading() {
    Record r;
    r.boot_id = boot_id;
    r.uptime_ms = millis();
    const uint32_t epoch = static_cast<uint32_t>(time(nullptr));
    r.ts = clock_valid(epoch) ? epoch : 0;  // 0 = back-filled later (P-17)

    r.temp_c = ds18b20.getTempCByIndex(0);  // kept even when invalid; the flag says so
    const bool temp_ok = temp_valid(r.temp_c);

    bool saturated = false;
    r.ph_mv = readChannelMv(PIN_PH, saturated);
    r.tds_mv = readChannelMv(PIN_TDS, saturated);
    r.turb_mv = readChannelMv(PIN_TURBIDITY, saturated);

    r.ph = ph_from_mv(r.ph_mv, PH_INITIAL_SLOPE_PER_V, PH_INITIAL_OFFSET);
    r.tds_ppm = tds_ppm_from_mv(r.tds_mv, r.temp_c, temp_ok, settings.tds_correction);
    r.turb_pct = turb_pct_from_mv(r.turb_mv, TURB_V_CLEAR_MV);
    r.quality_flag = range_flags(r.ph, r.tds_ppm, r.turb_pct, temp_ok) |
                     (saturated ? FLAG_ADC_SATURATED : 0u);
    return r;
}

// ---------------------------------------------------------------- SD card

bool mountSd() {
    if (!SD.begin(PIN_SD_CS)) return false;
    if (!SD.exists(DATA_DIR)) SD.mkdir(DATA_DIR);
    if (!SD.exists(DATA_FILE)) {
        File f = SD.open(DATA_FILE, FILE_WRITE);
        if (!f) return false;
        f.println(csv_header().c_str());
        f.close();
    }
    return true;
}

bool appendToSd(const Record &r) {
    File f = SD.open(DATA_FILE, FILE_APPEND);
    if (!f) return false;
    const std::string line = csv_line(r, settings.device_id.c_str(), settings.area_id.c_str());
    const size_t written = f.println(line.c_str());
    f.close();
    return written > line.size();
}

uint32_t readPointer() {
    File f = SD.open(SYNC_POINTER_FILE, FILE_READ);
    if (!f) return 0;
    const uint32_t pos = static_cast<uint32_t>(f.readString().toInt());
    f.close();
    return pos;
}

void writePointer(uint32_t pos) {
    File f = SD.open(SYNC_POINTER_FILE, FILE_WRITE);  // FILE_WRITE truncates
    if (!f) return;
    f.print(pos);
    f.close();
}

void storeRecord(Record r) {
    if (sd_ok) {
        if (sd_was_down) r.quality_flag |= FLAG_SD_ERROR_RECOVERED;  // first row after re-mount
        if (appendToSd(r)) {
            sd_was_down = false;
            logRecord("sd", r);
            return;
        }
        sd_ok = false;
        SD.end();
        Serial.println("[sd] write failed: keeping rows in RAM");
    }
    sd_was_down = true;
    r.quality_flag |= FLAG_SD_ERROR_RECOVERED;  // this row only exists in RAM
    if (ram_rows.size() >= static_cast<size_t>(RAM_BUFFER_ROWS)) ram_rows.pop_front();
    ram_rows.push_back(r);
    logRecord("ram", r);
}

void serviceSd(uint32_t now) {
    if (sd_ok || !due(now, next_sd_retry_ms)) return;
    next_sd_retry_ms = now + SD_RETRY_S * 1000;
    SD.end();
    if (!mountSd()) return;
    sd_ok = true;
    Serial.println("[sd] re-mounted");
    // Copy RAM rows onto the card in order. Some may already be uploaded; uploading them again is
    // harmless (same Firebase key, same values; the backend also deduplicates).
    while (!ram_rows.empty()) {
        if (!appendToSd(ram_rows.front())) {
            sd_ok = false;
            return;
        }
        ram_rows.pop_front();
    }
}

// ---------------------------------------------------------------- sampling

void serviceSampling(uint32_t now) {
    if (!conversion_pending && due(now, next_sample_ms)) {
        ds18b20.requestTemperatures();  // returns at once (setWaitForConversion(false))
        conversion_pending = true;
        conversion_due_ms = now + DS18B20_CONVERSION_MS;
        next_sample_ms += SAMPLE_INTERVAL_S * 1000;
        if (due(now, next_sample_ms)) next_sample_ms = now + SAMPLE_INTERVAL_S * 1000;  // fell behind
    }
    if (conversion_pending && due(now, conversion_due_ms)) {
        conversion_pending = false;
        storeRecord(takeReading());
    }
}

// ---------------------------------------------------------------- network

void startCloudOnce() {
    if (cloud_started) return;
    configTime(0, 0, NTP_SERVER_1, NTP_SERVER_2);  // UTC; stored as epoch seconds (project rules §6)
    // KNOWN LIMITATION (decisions.md): TLS certificates are not verified yet. To be replaced by the
    // Google root CA in hardening (F24).
    ssl_client.setInsecure();
    initializeApp(a_client, app, getAuth(user_auth));
    app.getApp<RealtimeDatabase>(database);
    database.url(FIREBASE_DATABASE_URL);
    cloud_started = true;
}

void serviceWifi(uint32_t now) {
    if (WiFi.status() == WL_CONNECTED) {
        if (wifi_attempt != 0) Serial.printf("[wifi] connected: %s\n", WiFi.localIP().toString().c_str());
        wifi_attempt = 0;
        startCloudOnce();
        return;
    }
    if (!due(now, next_wifi_try_ms)) return;
    ++wifi_attempt;
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    next_wifi_try_ms = now + backoff_s(wifi_attempt) * 1000;
    Serial.printf("[wifi] attempt %lu, next in %lu s; last failure: %u = %s\n",
                  (unsigned long)wifi_attempt, (unsigned long)backoff_s(wifi_attempt),
                  last_wifi_reason, wifiReasonText(last_wifi_reason));
}

bool uploadRecord(const Record &r) {
    const String path = "/readings/" + settings.device_id + "/" + ts_key(r.ts).c_str();
    const bool ok = database.set<object_t>(a_client, path, object_t(String(firebase_json(r).c_str())));
    if (!ok) {
        Serial.printf("[up] %s failed: %s (%d)\n", path.c_str(), a_client.lastError().message().c_str(),
                      a_client.lastError().code());
    }
    return ok;
}

void uploadLatest(const Record &r) {
    const String path = "/devices/" + settings.device_id + "/latest";
    database.set<object_t>(a_client, path, object_t(String(latest_json(r).c_str())));
}

void uploadFromSd() {
    File f = SD.open(DATA_FILE, FILE_READ);
    if (!f) {
        sd_ok = false;
        return;
    }
    uint32_t pos = readPointer();
    if (pos > f.size()) pos = 0;  // a different card or file: start again (uploads are idempotent)
    f.seek(pos);

    Record last;
    bool uploaded_any = false;
    for (int n = 0; n < MAX_ROWS_PER_PASS && f.available(); ++n) {
        const String line = f.readStringUntil('\n');
        const uint32_t next_pos = f.position();
        Record r;
        if (!parse_csv_line(line.c_str(), r)) {  // header line or a damaged line
            writePointer(pos = next_pos);
            continue;
        }
        const UploadAction action = decide_upload(r, boot_id, loadAnchor(r.boot_id));
        if (action == UploadAction::Wait) break;  // waiting for NTP in this boot
        if (action == UploadAction::SkipUntimed) {
            ++untimed_skipped;
            writePointer(pos = next_pos);
            continue;
        }
        if (!uploadRecord(r)) break;  // try again next pass
        writePointer(pos = next_pos);
        last = r;
        uploaded_any = true;
    }
    f.close();
    if (uploaded_any) uploadLatest(last);
}

void uploadFromRam() {
    Record last;
    bool uploaded_any = false;
    for (int n = 0; n < MAX_ROWS_PER_PASS && !ram_rows.empty(); ++n) {
        Record r = ram_rows.front();
        const UploadAction action = decide_upload(r, boot_id, loadAnchor(r.boot_id));
        if (action == UploadAction::Wait) break;
        if (action == UploadAction::Upload && !uploadRecord(r)) break;
        if (action == UploadAction::SkipUntimed) ++untimed_skipped;
        ram_rows.pop_front();
        if (action == UploadAction::Upload) {
            last = r;
            uploaded_any = true;
        }
    }
    if (uploaded_any) uploadLatest(last);
}

void serviceUpload(uint32_t now) {
    if (!due(now, next_upload_ms)) return;
    next_upload_ms = now + UPLOAD_INTERVAL_S * 1000;
    if (WiFi.status() != WL_CONNECTED || !cloud_started || !app.ready()) return;
    if (sd_ok) {
        uploadFromSd();
    } else {
        uploadFromRam();  // §3.4: with the SD card pulled, the device keeps uploading
    }
}

// ---------------------------------------------------------------- Arduino entry points

void setup() {
    Serial.begin(115200);
    esp_task_wdt_init(WATCHDOG_TIMEOUT_S, true);  // reboot if loop() hangs (§3.1)
    esp_task_wdt_add(nullptr);

    loadSettings();
    analogReadResolution(12);
    analogSetAttenuation(ADC_11db);
    ds18b20.begin();
    ds18b20.setWaitForConversion(false);  // non-blocking temperature reads

    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(false);  // reconnects follow our own back-off (serviceWifi)
    WiFi.onEvent(
        [](WiFiEvent_t, WiFiEventInfo_t info) {
            last_wifi_reason = info.wifi_sta_disconnected.reason;  // shown on the next attempt
        },
        ARDUINO_EVENT_WIFI_STA_DISCONNECTED);

    sd_ok = mountSd();
    if (!sd_ok) sd_was_down = true;

    next_sample_ms = millis();
    Serial.printf("JAL-DRISHTI %s device=%s area=%s boot=%lu sd=%s\n", FW_VERSION,
                  settings.device_id.c_str(), settings.area_id.c_str(), (unsigned long)boot_id,
                  sd_ok ? "ok" : "MISSING");
}

void loop() {
    const uint32_t now = millis();
    esp_task_wdt_reset();
    serviceWifi(now);
    if (cloud_started) app.loop();
    serviceTime();
    serviceSampling(now);
    serviceSd(now);
    serviceUpload(now);
}
