// ESP32-C5 receiver. Only channel estimates from the associated AP are exported.
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "driver/uart.h"
#include "esp_event.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_rom_crc.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "ping/ping_sock.h"

enum { ONLINE = 1, LOST = 2, IQ_BYTES = 106, HOST_TIMEOUT_S = 15 };
static EventGroupHandle_t events;
static QueueHandle_t samples;
static uint8_t router[6];
static volatile uint32_t rejected, overflows, seen, replies;
static volatile uint8_t reason;

typedef struct {
    uint32_t number, rx_us;
    int64_t time_us;
    int8_t rssi, noise;
    uint8_t channel, format, invalid;
    uint16_t rx_seq;
    uint8_t iq[IQ_BYTES];
} sample_t;

static void clear_secret(void *p, size_t n) {
    volatile uint8_t *v = p;
    while (n--) *v++ = 0;
}

static void tx(const char *line) {
    uart_write_bytes(UART_NUM_0, line, strlen(line));
}

static void fail(const char *stage, int code) {
    char out[80];
    snprintf(out, sizeof(out), "@ERR,%s,%d\n", stage, code);
    tx(out);
    vTaskDelay(pdMS_TO_TICKS(350));
    esp_restart();
}

#define CHECK(expr) do { esp_err_t e_ = (expr); if (e_ != ESP_OK) fail(#expr, e_); } while (0)

// Lines are read without a shell or console echo. Discard overlong commands.
static bool read_line(char *output, size_t cap) {
    static char buffer[260];
    static size_t n;
    uint8_t c;
    while (uart_read_bytes(UART_NUM_0, &c, 1, 0) == 1) {
        if (c == '\r') continue;
        if (c == '\n') {
            bool good = n > 0 && n < sizeof(buffer) && n < cap;
            if (good) { memcpy(output, buffer, n); output[n] = 0; }
            clear_secret(buffer, sizeof(buffer));
            n = 0;
            if (good) return true;
        } else if (n < sizeof(buffer)) buffer[n++] = c;
    }
    return false;
}

static int nibble(char v) {
    if (v >= '0' && v <= '9') return v - '0';
    if (v >= 'a' && v <= 'f') return 10 + v - 'a';
    return -1;
}

static int decode(const char *text, uint8_t *dst, size_t limit) {
    if (!text) return -1;
    size_t len = strlen(text);
    if (!len || (len & 1) || len > 2 * limit) return -1;
    for (size_t i = 0; i < len; i += 2) {
        int a = nibble(text[i]), b = nibble(text[i + 1]);
        if (a < 0 || b < 0) return -1;
        dst[i / 2] = a * 16 + b;
    }
    return len / 2;
}

static void get_profile(wifi_config_t *cfg) {
    uint8_t mac[6];
    CHECK(esp_read_mac(mac, ESP_MAC_WIFI_STA));
    char ready[80], line[260];
    snprintf(ready, sizeof(ready), "\n@C5READY,1,%02x%02x%02x%02x%02x%02x\n",
             mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    for (int tick = 0;; tick++) {
        if (!(tick % 50)) tx(ready);
        if (read_line(line, sizeof(line))) {
            char *save = NULL, *cmd = strtok_r(line, ",", &save);
            char *chan = strtok_r(NULL, ",", &save);
            char *ap = strtok_r(NULL, ",", &save);
            char *ssid = strtok_r(NULL, ",", &save);
            char *pass = strtok_r(NULL, ",", &save);
            int ch = chan ? atoi(chan) : 0;
            bool ok = cmd && !strcmp(cmd, "@JOIN") && ch > 0 && ch <= 177 &&
                decode(ap, cfg->sta.bssid, 6) == 6 &&
                decode(ssid, cfg->sta.ssid, sizeof(cfg->sta.ssid)) > 0 &&
                decode(pass, cfg->sta.password, sizeof(cfg->sta.password)) >= 8;
            clear_secret(line, sizeof(line));
            if (ok) {
                cfg->sta.channel = ch;
                cfg->sta.bssid_set = true;
                cfg->sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
                cfg->sta.pmf_cfg.capable = true;
                cfg->sta.sae_pwe_h2e = WPA3_SAE_PWE_BOTH;
                memcpy(router, cfg->sta.bssid, 6);
                return;
            }
            clear_secret(cfg, sizeof(*cfg));
        }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}

static void link_event(void *arg, esp_event_base_t base, int32_t id, void *event) {
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        reason = ((wifi_event_sta_disconnected_t *)event)->reason;
        xEventGroupSetBits(events, LOST);
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        xEventGroupSetBits(events, ONLINE);
    }
}

// This runs on the Wi-Fi task. Copy only receive metadata and I/Q, never payloads.
static void capture(void *arg, wifi_csi_info_t *c) {
    if (!c || memcmp(c->mac, router, 6)) return;
    if (!c->buf || c->len != IQ_BYTES || !c->rx_ctrl.rx_channel_estimate_info_vld) {
        ++rejected;
        return;
    }
    sample_t s = {
        .number = ++seen, .time_us = esp_timer_get_time(), .rx_us = c->rx_ctrl.timestamp,
        .channel = c->rx_ctrl.channel, .format = c->rx_ctrl.cur_bb_format,
        .rssi = c->rx_ctrl.rssi, .noise = c->rx_ctrl.noise_floor,
        .invalid = c->first_word_invalid, .rx_seq = c->rx_seq,
    };
    memcpy(s.iq, c->buf, IQ_BYTES);
    if (xQueueSend(samples, &s, 0) != pdTRUE) ++overflows;
}

static void send_sample(const sample_t *s) {
    const char hex[] = "0123456789abcdef";
    char out[380];
    int n = snprintf(out, sizeof(out), "@CSI,%" PRIu32 ",%" PRId64 ",%" PRIu32
            ",%d,%d,%u,%u,%u,%u,", s->number, s->time_us, s->rx_us, s->rssi, s->noise,
            s->channel, s->format, s->invalid, s->rx_seq);
    for (int j = 0; j < IQ_BYTES; j++) {
        out[n++] = hex[s->iq[j] >> 4];
        out[n++] = hex[s->iq[j] & 15];
    }
    uint32_t check = esp_rom_crc32_le(0, (const uint8_t *)out, n);
    snprintf(out + n, sizeof(out) - n, ",%08" PRIx32 "\n", check);
    tx(out);
}

static void on_reply(esp_ping_handle_t handle, void *args) { ++replies; }

static void start_sampling(esp_netif_t *netif) {
    // Force 8-bit L-LTF, including for HT, VHT and HE frames, for a common grid.
    wifi_csi_config_t csi = {
        .enable = true, .acquire_csi_legacy = true, .acquire_csi_force_lltf = true,
        .acquire_csi_ht20 = true, .acquire_csi_vht = true, .acquire_csi_su = true,
        .acquire_csi_mu = true, .acquire_csi_dcm = true, .acquire_csi_beamformed = true,
        .lltf_bit_mode = 1,
    };
    CHECK(esp_wifi_set_csi_config(&csi));
    CHECK(esp_wifi_set_csi_rx_cb(capture, NULL));
    CHECK(esp_wifi_set_csi(true));
    esp_netif_ip_info_t ip;
    CHECK(esp_netif_get_ip_info(netif, &ip));
    if (!ip.gw.addr) fail("gateway", 0);
    esp_ping_config_t ping = ESP_PING_DEFAULT_CONFIG();
    ip_addr_set_ip4_u32(&ping.target_addr, ip.gw.addr);
    ping.interval_ms = 50;
    ping.timeout_ms = 100;
    ping.count = ESP_PING_COUNT_INFINITE;
    ping.data_size = 32;
    ping.ttl = 1;
    esp_ping_callbacks_t callbacks = { .on_ping_success = on_reply };
    esp_ping_handle_t handle = NULL;
    CHECK(esp_ping_new_session(&ping, &callbacks, &handle));
    CHECK(esp_ping_start(handle));
}

void app_main(void) {
    CHECK(uart_driver_install(UART_NUM_0, 2048, 4096, 0, NULL, 0));
    CHECK(uart_set_baudrate(UART_NUM_0, 460800));
    events = xEventGroupCreate();
    samples = xQueueCreate(32, sizeof(sample_t));
    if (!events || !samples) fail("memory", 0);
    wifi_config_t profile = {0};
    get_profile(&profile);
    tx("@JOINING\n");
    CHECK(esp_netif_init());
    CHECK(esp_event_loop_create_default());
    esp_netif_t *netif = esp_netif_create_default_wifi_sta();
    if (!netif) fail("netif", 0);
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    init.nvs_enable = 0;
    CHECK(esp_wifi_init(&init));
    CHECK(esp_event_handler_register(WIFI_EVENT, WIFI_EVENT_STA_DISCONNECTED, link_event, NULL));
    CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, link_event, NULL));
    CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    CHECK(esp_wifi_set_config(WIFI_IF_STA, &profile));
    wifi_band_mode_t band = profile.sta.channel > 14 ? WIFI_BAND_MODE_5G_ONLY : WIFI_BAND_MODE_2G_ONLY;
    clear_secret(&profile, sizeof(profile));
    CHECK(esp_wifi_start());
    CHECK(esp_wifi_set_band_mode(band));
    wifi_bandwidths_t bw = {.ghz_2g = WIFI_BW20, .ghz_5g = WIFI_BW20};
    CHECK(esp_wifi_set_bandwidths(WIFI_IF_STA, &bw));
    CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    CHECK(esp_wifi_connect());
    EventBits_t state = xEventGroupWaitBits(events, ONLINE | LOST, pdFALSE, pdFALSE, pdMS_TO_TICKS(20000));
    if ((state & LOST) || !(state & ONLINE)) fail("join", reason);
    wifi_ap_record_t ap;
    CHECK(esp_wifi_sta_get_ap_info(&ap));
    if (memcmp(ap.bssid, router, 6)) fail("wrong_ap", 0);
    tx("@LINK\n");
    start_sampling(netif);
    int64_t last_host = esp_timer_get_time(), last_stats = 0;
    for (;;) {
        sample_t frame;
        if (xQueueReceive(samples, &frame, pdMS_TO_TICKS(30))) send_sample(&frame);
        int64_t now = esp_timer_get_time();
        char cmd[32];
        while (read_line(cmd, sizeof(cmd))) {
            if (!strcmp(cmd, "@KEEP")) last_host = now;
            if (!strcmp(cmd, "@STOP")) esp_restart();
        }
        if (now - last_host > HOST_TIMEOUT_S * 1000000LL) esp_restart();
        if (xEventGroupGetBits(events) & LOST) fail("disconnect", reason);
        if (now - last_stats >= 1000000) {
            char msg[100];
            int rssi = 0;
            esp_wifi_sta_get_rssi(&rssi);
            snprintf(msg, sizeof(msg), "@STAT,%u,%d,%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%" PRIu32 "\n",
                    ap.primary, rssi, seen, rejected, overflows, replies);
            tx(msg);
            last_stats = now;
        }
    }
}
