// Host-side unit tests for the pure firmware logic in lib/jd_core (F01).
// Run:  pio test -d firmware -e native      (needs a C++ compiler; runs in CI)
//
// Expected values are worked out by hand from blueprint §3.2 / §3.3 / §5.1 and decisions P-17, P-18.

#include <cmath>
#include <string>

#include <jd_core.h>
#include <unity.h>

using namespace jd;

void setUp() {}
void tearDown() {}

// ---------------------------------------------------------------- conversions

void test_tds_known_value_at_25c() {
    // v = 1.000 V, comp = 1 -> (133.42 - 255.86 + 857.39) x 0.5 = 367.475 ppm
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 367.475f, tds_ppm_from_mv(1000.0f, 25.0f, true, 1.0f));
}

void test_tds_temperature_compensation_at_30c() {
    // comp = 1.1, vc = 1/1.1 -> 334.1157 ppm (same as backend test)
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 334.1157f, tds_ppm_from_mv(1000.0f, 30.0f, true, 1.0f));
}

void test_tds_without_valid_temperature_assumes_25c() {
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 367.475f, tds_ppm_from_mv(1000.0f, -127.0f, false, 1.0f));
}

void test_tds_correction_factor_from_nvs() {
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 2.0f * 367.475f, tds_ppm_from_mv(1000.0f, 25.0f, true, 2.0f));
}

void test_ph_initial_equation() {
    // §5.1: pH = -5.70 x V + 12.73 ; 1.000 V -> 7.03 ; 1.500 V -> 4.18
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 7.03f, ph_from_mv(1000.0f, PH_INITIAL_SLOPE_PER_V, PH_INITIAL_OFFSET));
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 4.18f, ph_from_mv(1500.0f, PH_INITIAL_SLOPE_PER_V, PH_INITIAL_OFFSET));
}

void test_turbidity_percent_p18() {
    // 100 x (V_clear - V) / V_clear ; V_clear = 2500 mV
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 0.0f, turb_pct_from_mv(2500.0f, 2500.0f));
    TEST_ASSERT_FLOAT_WITHIN(0.001f, 20.0f, turb_pct_from_mv(2000.0f, 2500.0f));
    TEST_ASSERT_FLOAT_WITHIN(0.001f, -4.0f, turb_pct_from_mv(2600.0f, 2500.0f));  // never clipped
}

void test_temperature_validity() {
    TEST_ASSERT_TRUE(temp_valid(25.0f));
    TEST_ASSERT_FALSE(temp_valid(DS18B20_DISCONNECTED_C));  // -127: sensor missing
    TEST_ASSERT_FALSE(temp_valid(130.0f));
    TEST_ASSERT_FALSE(temp_valid(NAN));
}

// ---------------------------------------------------------------- quality flags (§3.2)

void test_range_flags() {
    TEST_ASSERT_EQUAL_UINT32(0, range_flags(7.0f, 300.0f, 2.0f, true));
    TEST_ASSERT_EQUAL_UINT32(FLAG_PH_OUT_OF_RANGE, range_flags(14.5f, 300.0f, 2.0f, true));
    TEST_ASSERT_EQUAL_UINT32(FLAG_TDS_OUT_OF_RANGE, range_flags(7.0f, -1.0f, 2.0f, true));
    TEST_ASSERT_EQUAL_UINT32(FLAG_TURBIDITY_OUT_OF_RANGE, range_flags(7.0f, 300.0f, 101.0f, true));
    TEST_ASSERT_EQUAL_UINT32(FLAG_TEMP_SENSOR_ERROR, range_flags(7.0f, 300.0f, 2.0f, false));
    TEST_ASSERT_EQUAL_UINT32(FLAG_PH_OUT_OF_RANGE | FLAG_TEMP_SENSOR_ERROR,
                             range_flags(-0.5f, 300.0f, 2.0f, false));
}

void test_adc_saturation() {
    const uint16_t ok[] = {1, 2048, 4094};
    const uint16_t low[] = {100, 0, 200};
    const uint16_t high[] = {100, ADC_MAX_COUNT, 200};
    TEST_ASSERT_FALSE(any_saturated(ok, 3));
    TEST_ASSERT_TRUE(any_saturated(low, 3));
    TEST_ASSERT_TRUE(any_saturated(high, 3));
}

void test_mean() {
    const float v[] = {1.0f, 2.0f, 3.0f, 6.0f};
    TEST_ASSERT_FLOAT_WITHIN(1e-6f, 3.0f, mean(v, 4));
}

// ---------------------------------------------------------------- record formats

static Record sample_record() {
    Record r;
    r.ts = 1793340000;
    r.boot_id = 7;
    r.uptime_ms = 123456;
    r.ph = 6.4f;
    r.ph_mv = 1100.0f;
    r.tds_ppm = 920.0f;
    r.tds_mv = 800.0f;
    r.temp_c = 29.0f;
    r.turb_pct = 6.5f;
    r.turb_mv = 2000.0f;
    r.quality_flag = 0;
    return r;
}

void test_ts_key_is_ten_digits() {
    TEST_ASSERT_EQUAL_STRING("1793340000", ts_key(1793340000u).c_str());
    TEST_ASSERT_EQUAL_STRING("0999999999", ts_key(999999999u).c_str());
}

void test_firebase_json_has_exactly_the_section_4_1_fields() {
    TEST_ASSERT_EQUAL_STRING(
        "{\"pH\":6.400,\"pH_mV\":1100.0,\"TDS_ppm\":920.00,\"tds_mV\":800.0,"
        "\"temp_C\":29.0000,\"turb_pct\":6.500,\"turb_mV\":2000.0,\"q\":0}",
        firebase_json(sample_record()).c_str());
}

void test_latest_json_adds_ts() {
    TEST_ASSERT_EQUAL_STRING(
        "{\"pH\":6.400,\"pH_mV\":1100.0,\"TDS_ppm\":920.00,\"tds_mV\":800.0,"
        "\"temp_C\":29.0000,\"turb_pct\":6.500,\"turb_mV\":2000.0,\"q\":0,\"ts\":1793340000}",
        latest_json(sample_record()).c_str());
}

void test_csv_line_format_p17() {
    TEST_ASSERT_EQUAL_STRING(
        "timestamp,boot_id,uptime_ms,device_id,area_id,pH,pH_mV,TDS_ppm,tds_mV,temp_C,turb_pct,"
        "turb_mV,quality_flag",
        csv_header().c_str());
    TEST_ASSERT_EQUAL_STRING(
        "1793340000,7,123456,jd-node-01,area-01,6.400,1100.0,920.00,800.0,29.0000,6.500,2000.0,0",
        csv_line(sample_record(), "jd-node-01", "area-01").c_str());
}

void test_csv_round_trip() {
    Record in = sample_record();
    in.quality_flag = FLAG_TDS_OUT_OF_RANGE | FLAG_SD_ERROR_RECOVERED;
    Record out;
    TEST_ASSERT_TRUE(parse_csv_line(csv_line(in, "jd-node-01", "area-01"), out));
    TEST_ASSERT_EQUAL_UINT32(in.ts, out.ts);
    TEST_ASSERT_EQUAL_UINT32(in.boot_id, out.boot_id);
    TEST_ASSERT_EQUAL_UINT32(in.uptime_ms, out.uptime_ms);
    TEST_ASSERT_FLOAT_WITHIN(0.001f, in.ph, out.ph);
    TEST_ASSERT_FLOAT_WITHIN(0.01f, in.tds_ppm, out.tds_ppm);
    TEST_ASSERT_FLOAT_WITHIN(0.0001f, in.temp_c, out.temp_c);
    TEST_ASSERT_FLOAT_WITHIN(0.001f, in.turb_pct, out.turb_pct);
    TEST_ASSERT_EQUAL_UINT32(in.quality_flag, out.quality_flag);
}

void test_csv_header_and_garbage_are_not_records() {
    Record out;
    TEST_ASSERT_FALSE(parse_csv_line(csv_header(), out));
    TEST_ASSERT_FALSE(parse_csv_line("", out));
    TEST_ASSERT_FALSE(parse_csv_line("1,2,3", out));
    TEST_ASSERT_FALSE(parse_csv_line("x,7,1,d,a,1,1,1,1,1,1,1,0", out));
}

// ---------------------------------------------------------------- timestamps (P-17)

void test_backfill_before_sync() {
    // anchor: epoch 1793340000 at uptime 600 000 ms ; row taken at 60 000 ms -> 540 s earlier
    TEST_ASSERT_EQUAL_UINT32(1793339460u, backfill_ts(1793340000u, 600000u, 60000u));
}

void test_backfill_survives_millis_wraparound() {
    // millis() wrapped: row at 2^32 - 1000 ms, anchor at 1000 ms -> 2 s earlier
    TEST_ASSERT_EQUAL_UINT32(1793339998u, backfill_ts(1793340000u, 1000u, 4294966296u));
}

void test_upload_decision() {
    const Anchor none{false, 0, 0};
    const Anchor known{true, 1793340000u, 600000u};

    Record timed = sample_record();
    TEST_ASSERT_TRUE(decide_upload(timed, 7, none) == UploadAction::Upload);
    TEST_ASSERT_EQUAL_UINT32(1793340000u, timed.ts);  // unchanged

    Record untimed = sample_record();
    untimed.ts = 0;
    untimed.uptime_ms = 60000u;
    TEST_ASSERT_TRUE(decide_upload(untimed, 7, known) == UploadAction::Upload);
    TEST_ASSERT_EQUAL_UINT32(1793339460u, untimed.ts);  // back-filled

    Record waiting = sample_record();
    waiting.ts = 0;  // same boot, NTP not reached yet: wait, later rows are untimed too
    TEST_ASSERT_TRUE(decide_upload(waiting, 7, none) == UploadAction::Wait);

    Record lost = sample_record();
    lost.ts = 0;
    lost.boot_id = 6;  // older boot that never reached NTP: stays on SD only
    TEST_ASSERT_TRUE(decide_upload(lost, 7, none) == UploadAction::SkipUntimed);
}

void test_clock_validity() {
    TEST_ASSERT_FALSE(clock_valid(0));
    TEST_ASSERT_FALSE(clock_valid(86400));  // 1970: clock not set yet
    TEST_ASSERT_TRUE(clock_valid(1793340000u));
}

// ---------------------------------------------------------------- Wi-Fi back-off

void test_backoff_doubles_then_caps() {
    TEST_ASSERT_EQUAL_UINT32(5, backoff_s(1));
    TEST_ASSERT_EQUAL_UINT32(10, backoff_s(2));
    TEST_ASSERT_EQUAL_UINT32(20, backoff_s(3));
    TEST_ASSERT_EQUAL_UINT32(160, backoff_s(6));
    TEST_ASSERT_EQUAL_UINT32(300, backoff_s(7));
    TEST_ASSERT_EQUAL_UINT32(300, backoff_s(50));
}

int main(int, char **) {
    UNITY_BEGIN();
    RUN_TEST(test_tds_known_value_at_25c);
    RUN_TEST(test_tds_temperature_compensation_at_30c);
    RUN_TEST(test_tds_without_valid_temperature_assumes_25c);
    RUN_TEST(test_tds_correction_factor_from_nvs);
    RUN_TEST(test_ph_initial_equation);
    RUN_TEST(test_turbidity_percent_p18);
    RUN_TEST(test_temperature_validity);
    RUN_TEST(test_range_flags);
    RUN_TEST(test_adc_saturation);
    RUN_TEST(test_mean);
    RUN_TEST(test_ts_key_is_ten_digits);
    RUN_TEST(test_firebase_json_has_exactly_the_section_4_1_fields);
    RUN_TEST(test_latest_json_adds_ts);
    RUN_TEST(test_csv_line_format_p17);
    RUN_TEST(test_csv_round_trip);
    RUN_TEST(test_csv_header_and_garbage_are_not_records);
    RUN_TEST(test_backfill_before_sync);
    RUN_TEST(test_backfill_survives_millis_wraparound);
    RUN_TEST(test_upload_decision);
    RUN_TEST(test_clock_validity);
    RUN_TEST(test_backoff_doubles_then_caps);
    return UNITY_END();
}
