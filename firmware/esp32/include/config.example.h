#pragma once

// Copy to the ignored local_config.h on the build machine. Use only a private
// lab broker and a device-specific account. Blanks leave the radio disabled.
namespace settings {
constexpr char wifiName[] = "";
constexpr char wifiPass[] = "";
constexpr char brokerHost[] = "";
constexpr unsigned brokerPort = 8883;
constexpr char brokerCa[] = "";  // PEM CA for this private broker
constexpr char timeHost[] = "";  // reachable, trusted SNTP server
#if GRIDGUARD_MOCK
constexpr char device[] = "MOCK_DC_001";
constexpr char mqttPass[] = "";
#else
constexpr char device[] = "DC_001";
constexpr char mqttPass[] = "";
#endif
}  // namespace settings
