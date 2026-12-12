#include "settings.h"

#include "esp_log.h"
#include "nvs.h"
#include "nvs_flash.h"

#define NAMESPACE "musicbox"

static const char *TAG = "settings";

void settings_init(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_LOGW(TAG, "NVS layout changed, erasing");
        nvs_flash_erase();
        err = nvs_flash_init();
    }
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs init failed: %s", esp_err_to_name(err));
    }
}

int32_t settings_get_int(const char *key, int32_t def)
{
    nvs_handle_t h;
    int32_t v = def;
    if (nvs_open(NAMESPACE, NVS_READONLY, &h) == ESP_OK) {
        if (nvs_get_i32(h, key, &v) != ESP_OK) {
            v = def;
        } else {
            ESP_LOGI(TAG, "loaded %s = %ld", key, (long)v);
        }
        nvs_close(h);
    }
    return v;
}

void settings_set_int(const char *key, int32_t value)
{
    nvs_handle_t h;
    if (nvs_open(NAMESPACE, NVS_READWRITE, &h) != ESP_OK) {
        ESP_LOGE(TAG, "cannot open NVS to save %s", key);
        return;
    }
    int32_t old;
    if (nvs_get_i32(h, key, &old) != ESP_OK || old != value) {
        if (nvs_set_i32(h, key, value) != ESP_OK || nvs_commit(h) != ESP_OK) {
            ESP_LOGE(TAG, "failed to save %s", key);
        } else {
            ESP_LOGI(TAG, "saved %s = %ld", key, (long)value);
        }
    }
    nvs_close(h);
}
