// JAL-DRISHTI firmware — PLACEHOLDER created in F00 (project setup).
//
// This file exists only so that `pio run` can check the toolchain and CI.
// The real unified sketch (sensor, storage and network tasks; NTP; store-and-forward)
// is written in F01 following blueprint §3. The original sketches go in firmware/legacy/.
#include <Arduino.h>

void setup() {
    Serial.begin(115200);
    Serial.println("JAL-DRISHTI placeholder firmware (F00). Real sketch arrives in F01.");
}

void loop() {
    delay(1000);
}
