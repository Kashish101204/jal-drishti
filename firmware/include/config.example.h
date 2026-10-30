// config.example.h — template for the firmware credentials (blueprint §3.1 "Configuration").
//
// Copy this file to `config.h` in the same folder and fill in the real values yourselves.
// `config.h` is git-ignored; never commit it and never paste its contents into chat.
// The device signs in to Firebase with its OWN account (email + password, FirebaseClient, P-16).
// That account must carry the device_id claim (scripts/set_device_claim.py, decisions.md D-022).
#pragma once

// --- Wi-Fi ---
#define WIFI_SSID          "your-wifi-name"
#define WIFI_PASSWORD      "your-wifi-password"

// --- Firebase Realtime Database (blueprint §4.1, §4.3) ---
#define FIREBASE_API_KEY       "your-web-api-key"
#define FIREBASE_DATABASE_URL  "https://your-project-default-rtdb.region.firebasedatabase.app"
#define FIREBASE_USER_EMAIL    "device-account@example.com"
#define FIREBASE_USER_PASSWORD "device-account-password"

// --- Device identity defaults (written to NVS on first boot; blueprint §3.1) ---
#define DEFAULT_DEVICE_ID  "jd-node-01"
#define DEFAULT_AREA_ID    "area-01"
