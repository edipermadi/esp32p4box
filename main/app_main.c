/*
 * LVGL MIDI music box player for the Waveshare ESP32-P4-WIFI6-Touch-LCD-4B.
 */
#include "esp_log.h"
#include "bsp/esp-bsp.h"

#include "player.h"
#include "screenshot.h"
#include "settings.h"
#include "songs.h"
#include "ui.h"

static const char *TAG = "app";

void app_main(void)
{
    settings_init();
    songs_init();

    if (player_init() != 0) {
        ESP_LOGE(TAG, "audio init failed, continuing without sound");
    }

    lv_display_t *disp = bsp_display_start();
    if (!disp) {
        ESP_LOGE(TAG, "display init failed");
        return;
    }
    bsp_display_backlight_on();

    bsp_display_lock(-1);
    ui_init();
    bsp_display_unlock();

    screenshot_init();
    ESP_LOGI(TAG, "ready");
}
