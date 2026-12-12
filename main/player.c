#include "player.h"

#include <math.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "bsp/esp-bsp.h"
#include "esp_codec_dev.h"

#include "midi_file.h"
#include "songs.h"
#include "synth.h"

static const char *TAG = "player";

#define BLOCK_FRAMES   256
#define TAIL_US        2500000u     /* let the last notes ring before advancing */

typedef enum {
    CMD_PLAY, CMD_PAUSE_TOGGLE, CMD_STOP, CMD_NEXT, CMD_PREV, CMD_SEEK, CMD_VOLUME,
} cmd_type_t;

typedef struct {
    cmd_type_t type;
    int32_t arg;
} cmd_t;

static QueueHandle_t s_queue;
static esp_codec_dev_handle_t s_spk;

static midi_song_t s_song;
static size_t s_next_event;
static double s_pos_us;

static volatile player_state_t s_state = PLAYER_STOPPED;
static volatile int s_song_index = -1;
static volatile uint32_t s_pos_ms, s_len_ms;
static volatile int s_tempo_pct = 100;
static volatile int s_transpose;
static volatile int s_load_pct;

static float s_left[BLOCK_FRAMES], s_right[BLOCK_FRAMES];
static int16_t s_out[BLOCK_FRAMES];

static void send(cmd_type_t type, int32_t arg)
{
    cmd_t c = { .type = type, .arg = arg };
    if (s_queue) {
        xQueueSend(s_queue, &c, pdMS_TO_TICKS(50));
    }
}

void player_play(int i)            { send(CMD_PLAY, i); }
void player_toggle_pause(void)     { send(CMD_PAUSE_TOGGLE, 0); }
void player_stop(void)             { send(CMD_STOP, 0); }
void player_next(void)             { send(CMD_NEXT, 0); }
void player_prev(void)             { send(CMD_PREV, 0); }
void player_seek(float f)          { send(CMD_SEEK, (int32_t)(f * 10000.0f)); }
void player_set_volume(int pct)    { send(CMD_VOLUME, pct); }
void player_set_tempo(int pct)     { s_tempo_pct = pct; }
void player_set_transpose(int st)  { s_transpose = st; }
void player_set_instrument(int inst)   { synth_set_instrument((synth_instrument_t)inst); }

player_state_t player_get_state(void)  { return s_state; }
int player_get_song(void)              { return s_song_index; }
uint32_t player_get_position_ms(void)  { return s_pos_ms; }
uint32_t player_get_length_ms(void)    { return s_len_ms; }
int player_get_load(void)              { return s_load_pct; }

float player_note_level(uint8_t note)
{
    return synth_note_level(note);
}

static void load_and_play(int index)
{
    int n = songs_count();
    if (n == 0) {
        return;
    }
    index = ((index % n) + n) % n;
    synth_all_off();
    midi_song_free(&s_song);
    s_state = PLAYER_STOPPED;
    s_song_index = index;
    s_next_event = 0;
    s_pos_us = 0.0;
    s_pos_ms = 0;
    if (songs_load(index, &s_song) != 0) {
        ESP_LOGE(TAG, "failed to load song %d", index);
        s_len_ms = 0;
        return;
    }
    s_len_ms = s_song.length_us / 1000;
    ESP_LOGI(TAG, "playing '%s' (%u events, %lu ms)", songs_name(index),
             (unsigned)s_song.count, (unsigned long)s_len_ms);
    s_state = PLAYER_PLAYING;
}

static void seek_to(double us)
{
    synth_all_off();
    s_pos_us = us;
    s_next_event = 0;
    while (s_next_event < s_song.count && s_song.events[s_next_event].time_us < us) {
        s_next_event++;
    }
}

static void handle_cmd(const cmd_t *c)
{
    switch (c->type) {
    case CMD_PLAY:
        load_and_play(c->arg);
        break;
    case CMD_PAUSE_TOGGLE:
        if (s_state == PLAYER_PLAYING) {
            s_state = PLAYER_PAUSED;
        } else if (s_state == PLAYER_PAUSED) {
            s_state = PLAYER_PLAYING;
        } else {
            load_and_play(s_song_index < 0 ? 0 : s_song_index);
        }
        break;
    case CMD_STOP:
        synth_all_off();
        s_state = PLAYER_STOPPED;
        s_pos_us = 0.0;
        s_next_event = 0;
        s_pos_ms = 0;
        break;
    case CMD_NEXT:
        load_and_play(s_song_index + 1);
        break;
    case CMD_PREV:
        /* Restart the current song unless we are near its beginning. */
        if (s_state != PLAYER_STOPPED && s_pos_us > 3e6) {
            seek_to(0.0);
        } else {
            load_and_play(s_song_index - 1);
        }
        break;
    case CMD_SEEK:
        if (s_song.count) {
            seek_to((double)s_song.length_us * c->arg / 10000.0);
        }
        break;
    case CMD_VOLUME:
        if (s_spk) {
            esp_codec_dev_set_out_vol(s_spk, c->arg);
        }
        break;
    }
}

/* Advance the sequencer and synthesise one block with sample-accurate note timing. */
static void render_block(void)
{
    memset(s_left, 0, sizeof(s_left));
    memset(s_right, 0, sizeof(s_right));

    const double dt = 1e6 / SYNTH_SAMPLE_RATE * (s_tempo_pct / 100.0);
    int i = 0;
    while (i < BLOCK_FRAMES) {
        int frames = BLOCK_FRAMES - i;
        if (s_state == PLAYER_PLAYING) {
            while (s_next_event < s_song.count &&
                    s_song.events[s_next_event].time_us <= s_pos_us) {
                const midi_event_t *e = &s_song.events[s_next_event++];
                int note = e->note + s_transpose;
                /* Struck / plucked metal rings out: note-offs and the sustain
                 * pedal have no effect on these instruments. */
                if (e->type == MIDI_EV_NOTE_ON && note >= 0 && note <= 127) {
                    synth_note_on((uint8_t)note, e->velocity);
                }
            }
            if (s_next_event < s_song.count) {
                double gap = (s_song.events[s_next_event].time_us - s_pos_us) / dt;
                int to_next = (int)ceil(gap);
                if (to_next < 1) {
                    to_next = 1;
                }
                if (to_next < frames) {
                    frames = to_next;
                }
            }
        }
        synth_render(s_left + i, s_right + i, frames);
        if (s_state == PLAYER_PLAYING) {
            s_pos_us += frames * dt;
        }
        i += frames;
    }

    /* The ES8311 is a mono DAC driving one speaker: fold to mono with soft clipping. */
    for (int k = 0; k < BLOCK_FRAMES; k++) {
        float x = (s_left[k] + s_right[k]) * 0.5f;
        if (x > 3.0f) {
            x = 3.0f;
        } else if (x < -3.0f) {
            x = -3.0f;
        }
        float y = x * (27.0f + x * x) / (27.0f + 9.0f * x * x);   /* tanh approximation */
        s_out[k] = (int16_t)(y * 32000.0f);
    }

    if (s_state != PLAYER_STOPPED) {
        s_pos_ms = (uint32_t)(s_pos_us / 1000.0);
    }
}

static void audio_task(void *arg)
{
    cmd_t c;
    int64_t busy_us = 0, window_start = esp_timer_get_time();
    while (1) {
        while (xQueueReceive(s_queue, &c, 0) == pdTRUE) {
            handle_cmd(&c);
        }

        int64_t t0 = esp_timer_get_time();
        render_block();
        busy_us += esp_timer_get_time() - t0;

        if (s_state == PLAYER_PLAYING && s_next_event >= s_song.count &&
                s_pos_us >= (double)s_song.length_us + TAIL_US) {
            load_and_play(s_song_index + 1);   /* auto-advance, wraps around */
        }

        esp_codec_dev_write(s_spk, s_out, sizeof(s_out));

        int64_t now = esp_timer_get_time();
        if (now - window_start >= 500000) {
            s_load_pct = (int)(busy_us * 100 / (now - window_start));
            busy_us = 0;
            window_start = now;
        }
    }
}

int player_init(void)
{
    i2s_std_config_t i2s_cfg = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(SYNTH_SAMPLE_RATE),
        .slot_cfg = I2S_STD_PHILIP_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = {
            .mclk = BSP_I2S_MCLK,
            .bclk = BSP_I2S_SCLK,
            .ws = BSP_I2S_LCLK,
            .dout = BSP_I2S_DOUT,
            .din = BSP_I2S_DSIN,
        },
    };
    if (bsp_audio_init(&i2s_cfg) != ESP_OK) {
        ESP_LOGE(TAG, "I2S init failed");
        return -1;
    }
    s_spk = bsp_audio_codec_speaker_init();
    if (!s_spk) {
        ESP_LOGE(TAG, "speaker codec init failed");
        return -1;
    }
    esp_codec_dev_sample_info_t fs = {
        .bits_per_sample = 16,
        .channel = 1,
        .sample_rate = SYNTH_SAMPLE_RATE,
    };
    if (esp_codec_dev_open(s_spk, &fs) != ESP_CODEC_DEV_OK) {
        ESP_LOGE(TAG, "codec open failed");
        return -1;
    }
    esp_codec_dev_set_out_vol(s_spk, 70);

    synth_init();

    s_queue = xQueueCreate(16, sizeof(cmd_t));
    /* Core 1, high priority: LVGL renders on the other core. */
    if (xTaskCreatePinnedToCore(audio_task, "audio", 6144, NULL, 20, NULL, 1) != pdPASS) {
        return -1;
    }
    return 0;
}
