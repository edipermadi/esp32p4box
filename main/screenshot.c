/*
 * Debug aid: send 'S' on the console UART and the current screen is printed
 * as base64 lines ("@...") of a zlib (deflate) stream of little-endian RGB565
 * pixels, row by row, framed by "SCREENSHOT BEGIN <w> <h>" and
 * "SCREENSHOT END".
 * tools/screenshot.py turns it into a PNG.
 */
#include "screenshot.h"

#include "sdkconfig.h"

#if CONFIG_MUSICBOX_SCREENSHOT

#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "bsp/esp-bsp.h"
#include "lvgl.h"
#include "zlib.h"

static const char *TAG = "screenshot";

#define LINE_BYTES 57   /* -> 76 base64 chars per line */

static const char B64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static uint8_t s_pending[LINE_BYTES];
static int s_pending_len;

static void flush_line(void)
{
    char out[2 + LINE_BYTES / 3 * 4 + 4];
    int o = 0;
    out[o++] = '@';
    for (int i = 0; i < s_pending_len; i += 3) {
        uint32_t v = (uint32_t)s_pending[i] << 16;
        int n = s_pending_len - i;
        if (n > 1) {
            v |= (uint32_t)s_pending[i + 1] << 8;
        }
        if (n > 2) {
            v |= s_pending[i + 2];
        }
        out[o++] = B64[(v >> 18) & 63];
        out[o++] = B64[(v >> 12) & 63];
        out[o++] = n > 1 ? B64[(v >> 6) & 63] : '=';
        out[o++] = n > 2 ? B64[v & 63] : '=';
    }
    out[o] = '\0';
    puts(out);
    s_pending_len = 0;
}

static void emit(const uint8_t *b, int n)
{
    for (int i = 0; i < n; i++) {
        s_pending[s_pending_len++] = b[i];
        if (s_pending_len == LINE_BYTES) {
            flush_line();
        }
    }
}

static void take_screenshot(void)
{
    if (!bsp_display_lock(1000)) {
        ESP_LOGE(TAG, "display busy");
        return;
    }
    lv_draw_buf_t *snap = lv_snapshot_take(lv_screen_active(), LV_COLOR_FORMAT_RGB565);
    bsp_display_unlock();
    if (!snap) {
        ESP_LOGE(TAG, "snapshot failed (out of memory?)");
        return;
    }
    uint32_t w = snap->header.w, h = snap->header.h, stride = snap->header.stride;

    z_stream zs = { 0 };
    if (deflateInit(&zs, 6) != Z_OK) {
        ESP_LOGE(TAG, "deflateInit failed");
        lv_draw_buf_destroy(snap);
        return;
    }
    static uint8_t zbuf[4096];
    printf("SCREENSHOT BEGIN %lu %lu\n", (unsigned long)w, (unsigned long)h);
    s_pending_len = 0;
    size_t total = 0;
    for (uint32_t y = 0; y <= h; y++) {
        int flush = (y == h) ? Z_FINISH : Z_NO_FLUSH;
        zs.next_in = (y < h) ? (Bytef *)(snap->data + y * stride) : Z_NULL;
        zs.avail_in = (y < h) ? w * 2 : 0;
        int r;
        do {
            zs.next_out = zbuf;
            zs.avail_out = sizeof(zbuf);
            r = deflate(&zs, flush);
            size_t n = sizeof(zbuf) - zs.avail_out;
            emit(zbuf, (int)n);
            total += n;
        } while (zs.avail_out == 0 || (flush == Z_FINISH && r != Z_STREAM_END));
    }
    deflateEnd(&zs);
    if (s_pending_len) {
        flush_line();
    }
    printf("SCREENSHOT END\n");
    fflush(stdout);
    ESP_LOGI(TAG, "sent %u compressed bytes", (unsigned)total);
    lv_draw_buf_destroy(snap);
}

static void console_task(void *arg)
{
    while (1) {
        int c = getchar();
        if (c == EOF) {
            clearerr(stdin);
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        if (c == 'S') {
            take_screenshot();
        }
    }
}

void screenshot_init(void)
{
    xTaskCreatePinnedToCore(console_task, "screenshot", 4096, NULL, 2, NULL, 0);
}

#else

void screenshot_init(void)
{
}

#endif
