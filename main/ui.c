/*
 * Music box player UI for the 720x720 panel.
 *
 *   header      instrument dropdown
 *   now playing song title
 *   comb        48 steel tines (C3..B6) that light up as they are plucked
 *   progress    seekable slider + time
 *   transport   prev / play-pause / stop / next
 *   bottom      song list | volume and tempo sliders
 */
#include "ui.h"

#include <stdio.h>
#include <string.h>
#include "lvgl.h"
#include "player.h"
#include "synth.h"
#include "settings.h"
#include "songs.h"

#define SCR_W 720
#define SCR_H 720

#define COMB_LOW    48          /* C3 */
#define COMB_TINES  48          /* up to B6 */

#define COL_BG       0x1e1510   /* flat: dark gradients band badly in RGB565 */
#define COL_PANEL    0x33251a
#define COL_ACCENT   0xe8b65a
#define COL_TEXT     0xf3e6d0
#define COL_MUTED    0xa89378
#define COL_TINE     0x6f6258
#define COL_TINE_HI  0xfff1c4

static lv_obj_t *s_tines[COMB_TINES];
static float s_tine_glow[COMB_TINES];
static lv_obj_t *s_title;
static lv_obj_t *s_progress;
static lv_obj_t *s_time;
static lv_obj_t *s_play_label;
static lv_obj_t *s_list;
static lv_obj_t *s_status;
static int s_shown_song = -2;

static void style_panel(lv_obj_t *o)
{
    lv_obj_set_style_bg_color(o, lv_color_hex(COL_PANEL), 0);
    lv_obj_set_style_bg_opa(o, LV_OPA_80, 0);
    lv_obj_set_style_border_width(o, 0, 0);
    lv_obj_set_style_radius(o, 16, 0);
    lv_obj_set_style_pad_all(o, 12, 0);
}

static void style_slider(lv_obj_t *s)
{
    lv_obj_set_style_bg_color(s, lv_color_hex(0x5a4636), LV_PART_MAIN);
    lv_obj_set_style_bg_color(s, lv_color_hex(COL_ACCENT), LV_PART_INDICATOR);
    lv_obj_set_style_bg_color(s, lv_color_hex(COL_TEXT), LV_PART_KNOB);
    lv_obj_set_style_pad_all(s, 6, LV_PART_KNOB);
}

/* ---------- event handlers ---------- */

static void transport_cb(lv_event_t *e)
{
    switch ((intptr_t)lv_event_get_user_data(e)) {
    case 0: player_prev(); break;
    case 1: player_toggle_pause(); break;
    case 2: player_stop(); break;
    case 3: player_next(); break;
    }
}

static void song_cb(lv_event_t *e)
{
    player_play((int)(intptr_t)lv_event_get_user_data(e));
}

static void seek_cb(lv_event_t *e)
{
    lv_obj_t *s = lv_event_get_target(e);
    player_seek(lv_slider_get_value(s) / 1000.0f);
}

static void instrument_cb(lv_event_t *e)
{
    uint32_t id = lv_dropdown_get_selected(lv_event_get_target(e));
    if (id >= SYNTH_NUM_INSTRUMENTS) {
        return;
    }
    player_set_instrument((int)id);
    settings_set_int("instrument", (int32_t)id);
}

typedef void (*setter_t)(int);

typedef struct {
    const char *name;
    int min, max, init;
    setter_t set;
    const char *fmt;
    lv_obj_t *value_label;
} knob_t;

static knob_t s_knobs[] = {
    { "Volume",      0, 100,  70, player_set_volume,          "%d%%", NULL },
    { "Tempo",      50, 150, 100, player_set_tempo,           "%d%%", NULL },
};

static void knob_cb(lv_event_t *e)
{
    knob_t *k = lv_event_get_user_data(e);
    int v = lv_slider_get_value(lv_event_get_target(e));
    k->set(v);
    lv_label_set_text_fmt(k->value_label, k->fmt, v);
}

/* ---------- periodic refresh ---------- */

static void refresh_cb(lv_timer_t *t)
{
    (void)t;

    /* Tines: fold every note into the comb's range and glow by envelope. */
    float level[COMB_TINES] = { 0 };
    for (int n = 0; n < 128; n++) {
        float l = player_note_level((uint8_t)n);
        if (l <= 0.001f) {
            continue;
        }
        int idx = n - COMB_LOW;
        while (idx < 0) {
            idx += 12;
        }
        while (idx >= COMB_TINES) {
            idx -= 12;
        }
        level[idx] += l;
    }
    for (int i = 0; i < COMB_TINES; i++) {
        float target = level[i] > 1.0f ? 1.0f : level[i];
        /* fast attack, smoothed release so short notes are still visible */
        s_tine_glow[i] = target > s_tine_glow[i] ? target : s_tine_glow[i] * 0.85f + target * 0.15f;
        uint8_t mix = (uint8_t)(s_tine_glow[i] * 255.0f);
        lv_color_t c = lv_color_mix(lv_color_hex(COL_TINE_HI), lv_color_hex(COL_TINE), mix);
        lv_obj_set_style_bg_color(s_tines[i], c, 0);
        lv_obj_set_style_shadow_opa(s_tines[i], mix, 0);
    }

    player_state_t st = player_get_state();
    int song = player_get_song();
    uint32_t pos = player_get_position_ms();
    uint32_t len = player_get_length_ms();

    if (song != s_shown_song) {
        s_shown_song = song;
        lv_label_set_text(s_title, song >= 0 ? songs_name(song) : "Choose a song");
        uint32_t cnt = lv_obj_get_child_count(s_list);
        for (uint32_t i = 0; i < cnt; i++) {
            lv_obj_t *b = lv_obj_get_child(s_list, (int32_t)i);
            if ((int)i == song) {
                lv_obj_add_state(b, LV_STATE_CHECKED);
                lv_obj_scroll_to_view(b, LV_ANIM_ON);
            } else {
                lv_obj_remove_state(b, LV_STATE_CHECKED);
            }
        }
    }

    lv_label_set_text(s_play_label, st == PLAYER_PLAYING ? LV_SYMBOL_PAUSE : LV_SYMBOL_PLAY);

    if (pos > len) {
        pos = len;
    }
    if (!lv_obj_has_state(s_progress, LV_STATE_PRESSED)) {
        lv_slider_set_value(s_progress, len ? (int32_t)((uint64_t)pos * 1000 / len) : 0, LV_ANIM_OFF);
    }
    lv_label_set_text_fmt(s_time, "%lu:%02lu / %lu:%02lu",
                          (unsigned long)(pos / 60000), (unsigned long)(pos / 1000 % 60),
                          (unsigned long)(len / 60000), (unsigned long)(len / 1000 % 60));
    lv_label_set_text_fmt(s_status, "%s   DSP %d%%",
                          st == PLAYER_PLAYING ? "Playing" : st == PLAYER_PAUSED ? "Paused" : "Stopped",
                          player_get_load());
}

/* ---------- construction ---------- */

static lv_obj_t *make_round_button(lv_obj_t *parent, const char *symbol, int size, intptr_t id,
                                   bool primary, lv_obj_t **label_out)
{
    lv_obj_t *b = lv_button_create(parent);
    lv_obj_set_size(b, size, size);
    lv_obj_set_style_radius(b, LV_RADIUS_CIRCLE, 0);
    lv_obj_set_style_bg_color(b, lv_color_hex(primary ? COL_ACCENT : COL_PANEL), 0);
    lv_obj_set_style_shadow_width(b, primary ? 24 : 0, 0);
    lv_obj_set_style_shadow_color(b, lv_color_hex(COL_ACCENT), 0);
    lv_obj_set_style_shadow_opa(b, LV_OPA_40, 0);
    lv_obj_add_event_cb(b, transport_cb, LV_EVENT_CLICKED, (void *)id);
    lv_obj_t *l = lv_label_create(b);
    lv_label_set_text(l, symbol);
    lv_obj_set_style_text_font(l, primary ? &lv_font_montserrat_32 : &lv_font_montserrat_24, 0);
    lv_obj_set_style_text_color(l, lv_color_hex(primary ? 0x2a1d14 : COL_TEXT), 0);
    lv_obj_center(l);
    if (label_out) {
        *label_out = l;
    }
    return b;
}

static void build_comb(lv_obj_t *scr)
{
    const int x0 = 36, y0 = 128, comb_w = SCR_W - 2 * x0;
    const int pitch = comb_w / COMB_TINES;           /* 13 px */
    const int tine_w = pitch - 4;
    const int max_h = 160, min_h = 60;

    /* comb base plate */
    lv_obj_t *base = lv_obj_create(scr);
    lv_obj_remove_style_all(base);
    lv_obj_set_pos(base, x0 - 12, y0 - 18);
    lv_obj_set_size(base, comb_w + 20, 22);
    lv_obj_set_style_radius(base, 6, 0);
    lv_obj_set_style_bg_opa(base, LV_OPA_COVER, 0);
    lv_obj_set_style_bg_color(base, lv_color_hex(0x9c8c7a), 0);
    lv_obj_set_style_bg_grad_color(base, lv_color_hex(0x4a3f36), 0);
    lv_obj_set_style_bg_grad_dir(base, LV_GRAD_DIR_VER, 0);

    for (int i = 0; i < COMB_TINES; i++) {
        lv_obj_t *t = lv_obj_create(scr);
        lv_obj_remove_style_all(t);
        int h = max_h - (max_h - min_h) * i / (COMB_TINES - 1);
        lv_obj_set_pos(t, x0 + i * pitch, y0);
        lv_obj_set_size(t, tine_w, h);
        lv_obj_set_style_bg_opa(t, LV_OPA_COVER, 0);
        lv_obj_set_style_bg_color(t, lv_color_hex(COL_TINE), 0);
        lv_obj_set_style_radius(t, 3, 0);
        lv_obj_set_style_shadow_width(t, 18, 0);
        lv_obj_set_style_shadow_color(t, lv_color_hex(COL_ACCENT), 0);
        lv_obj_set_style_shadow_opa(t, LV_OPA_TRANSP, 0);
        lv_obj_remove_flag(t, LV_OBJ_FLAG_CLICKABLE);
        s_tines[i] = t;
    }
}

void ui_init(void)
{
    lv_obj_t *scr = lv_screen_active();
    lv_obj_remove_flag(scr, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_style_bg_color(scr, lv_color_hex(COL_BG), 0);
    lv_obj_set_style_text_color(scr, lv_color_hex(COL_TEXT), 0);

    /* header: icon + instrument selector */
    lv_obj_t *hdr = lv_label_create(scr);
    lv_label_set_text(hdr, LV_SYMBOL_AUDIO);
    lv_obj_set_style_text_font(hdr, &lv_font_montserrat_32, 0);
    lv_obj_set_style_text_color(hdr, lv_color_hex(COL_ACCENT), 0);
    lv_obj_set_pos(hdr, 24, 20);

    char options[96] = "";
    for (int i = 0; i < SYNTH_NUM_INSTRUMENTS; i++) {
        if (i) {
            strncat(options, "\n", sizeof(options) - strlen(options) - 1);
        }
        strncat(options, synth_instrument_name((synth_instrument_t)i),
                sizeof(options) - strlen(options) - 1);
    }
    lv_obj_t *inst = lv_dropdown_create(scr);
    lv_dropdown_set_options(inst, options);
    lv_obj_set_size(inst, 250, 40);
    lv_obj_set_pos(inst, 72, 19);
    lv_obj_set_style_bg_color(inst, lv_color_hex(COL_PANEL), 0);
    lv_obj_set_style_bg_opa(inst, LV_OPA_COVER, 0);
    lv_obj_set_style_border_width(inst, 0, 0);
    lv_obj_set_style_radius(inst, 20, 0);
    lv_obj_set_style_pad_hor(inst, 18, 0);
    lv_obj_set_style_pad_ver(inst, 9, 0);
    lv_obj_set_style_text_color(inst, lv_color_hex(COL_TEXT), 0);
    lv_obj_set_style_text_color(inst, lv_color_hex(COL_ACCENT), LV_PART_INDICATOR);

    lv_obj_t *dd_list = lv_dropdown_get_list(inst);
    lv_obj_set_style_bg_color(dd_list, lv_color_hex(COL_PANEL), 0);
    lv_obj_set_style_bg_opa(dd_list, LV_OPA_COVER, 0);
    lv_obj_set_style_border_width(dd_list, 0, 0);
    lv_obj_set_style_radius(dd_list, 16, 0);
    lv_obj_set_style_text_color(dd_list, lv_color_hex(COL_TEXT), 0);
    lv_obj_set_style_text_line_space(dd_list, 24, 0);    /* finger-sized rows */
    lv_obj_set_style_pad_all(dd_list, 14, 0);
    lv_obj_set_style_bg_color(dd_list, lv_color_hex(COL_ACCENT), LV_PART_SELECTED | LV_STATE_CHECKED);
    lv_obj_set_style_text_color(dd_list, lv_color_hex(0x2a1d14), LV_PART_SELECTED | LV_STATE_CHECKED);
    lv_obj_set_style_bg_color(dd_list, lv_color_hex(0x5a4636), LV_PART_SELECTED | LV_STATE_PRESSED);

    int instrument = settings_get_int("instrument", 0);
    if (instrument < 0 || instrument >= SYNTH_NUM_INSTRUMENTS) {
        instrument = 0;
    }
    lv_dropdown_set_selected(inst, (uint32_t)instrument);
    player_set_instrument(instrument);
    lv_obj_add_event_cb(inst, instrument_cb, LV_EVENT_VALUE_CHANGED, NULL);

    /* now playing */
    s_title = lv_label_create(scr);
    lv_obj_set_width(s_title, SCR_W - 48);
    lv_label_set_long_mode(s_title, LV_LABEL_LONG_SCROLL_CIRCULAR);
    lv_obj_set_style_text_font(s_title, &lv_font_montserrat_24, 0);
    lv_obj_set_style_text_align(s_title, LV_TEXT_ALIGN_LEFT, 0);
    lv_obj_set_pos(s_title, 24, 66);
    lv_label_set_text(s_title, "Choose a song");

    build_comb(scr);

    /* progress */
    s_progress = lv_slider_create(scr);
    style_slider(s_progress);
    lv_slider_set_range(s_progress, 0, 1000);
    lv_obj_set_size(s_progress, SCR_W - 64, 10);
    lv_obj_set_pos(s_progress, 32, 312);
    lv_obj_add_event_cb(s_progress, seek_cb, LV_EVENT_RELEASED, NULL);

    s_time = lv_label_create(scr);
    lv_obj_set_style_text_color(s_time, lv_color_hex(COL_MUTED), 0);
    lv_obj_align(s_time, LV_ALIGN_TOP_RIGHT, -32, 334);
    s_status = lv_label_create(scr);
    lv_obj_set_style_text_color(s_status, lv_color_hex(COL_MUTED), 0);
    lv_obj_set_pos(s_status, 32, 334);

    /* transport */
    lv_obj_t *tr = lv_obj_create(scr);
    lv_obj_remove_style_all(tr);
    lv_obj_set_size(tr, SCR_W, 100);
    lv_obj_set_pos(tr, 0, 362);
    lv_obj_set_flex_flow(tr, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(tr, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(tr, 28, 0);
    make_round_button(tr, LV_SYMBOL_PREV, 70, 0, false, NULL);
    make_round_button(tr, LV_SYMBOL_PLAY, 90, 1, true, &s_play_label);
    make_round_button(tr, LV_SYMBOL_STOP, 70, 2, false, NULL);
    make_round_button(tr, LV_SYMBOL_NEXT, 70, 3, false, NULL);

    /* song list */
    const int bottom_y = 474, bottom_h = SCR_H - bottom_y - 16;
    s_list = lv_list_create(scr);
    style_panel(s_list);
    lv_obj_set_style_pad_all(s_list, 6, 0);
    lv_obj_set_size(s_list, 352, bottom_h);
    lv_obj_set_pos(s_list, 16, bottom_y);
    for (int i = 0; i < songs_count(); i++) {
        lv_obj_t *b = lv_list_add_button(s_list, LV_SYMBOL_AUDIO, songs_name(i));
        lv_obj_set_style_bg_opa(b, LV_OPA_TRANSP, 0);
        lv_obj_set_style_text_color(b, lv_color_hex(COL_TEXT), 0);
        lv_obj_set_style_bg_opa(b, LV_OPA_COVER, LV_STATE_CHECKED);
        lv_obj_set_style_bg_color(b, lv_color_hex(COL_ACCENT), LV_STATE_CHECKED);
        lv_obj_set_style_text_color(b, lv_color_hex(0x2a1d14), LV_STATE_CHECKED);
        lv_obj_set_style_radius(b, 10, 0);
        lv_obj_set_style_border_width(b, 0, 0);
        lv_obj_add_event_cb(b, song_cb, LV_EVENT_CLICKED, (void *)(intptr_t)i);
    }

    /* sliders */
    lv_obj_t *panel = lv_obj_create(scr);
    style_panel(panel);
    lv_obj_set_size(panel, 320, bottom_h);
    lv_obj_set_pos(panel, 384, bottom_y);
    lv_obj_remove_flag(panel, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_flex_flow(panel, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(panel, LV_FLEX_ALIGN_SPACE_EVENLY, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_set_style_pad_hor(panel, 8, 0);

    for (size_t i = 0; i < sizeof(s_knobs) / sizeof(s_knobs[0]); i++) {
        knob_t *k = &s_knobs[i];
        lv_obj_t *row = lv_obj_create(panel);
        lv_obj_remove_style_all(row);
        lv_obj_set_size(row, LV_PCT(100), LV_SIZE_CONTENT);
        /* Room for the knob, which extends past the track at 0% and 100%. */
        lv_obj_set_style_pad_hor(row, 14, 0);

        lv_obj_t *name = lv_label_create(row);
        lv_label_set_text(name, k->name);
        lv_obj_set_style_text_font(name, &lv_font_montserrat_14, 0);
        lv_obj_set_style_text_color(name, lv_color_hex(COL_MUTED), 0);
        lv_obj_align(name, LV_ALIGN_TOP_LEFT, 0, 0);

        k->value_label = lv_label_create(row);
        lv_obj_set_style_text_font(k->value_label, &lv_font_montserrat_14, 0);
        lv_obj_set_style_text_color(k->value_label, lv_color_hex(COL_TEXT), 0);
        lv_label_set_text_fmt(k->value_label, k->fmt, k->init);
        lv_obj_align(k->value_label, LV_ALIGN_TOP_RIGHT, 0, 0);

        lv_obj_t *s = lv_slider_create(row);
        style_slider(s);
        lv_slider_set_range(s, k->min, k->max);
        lv_slider_set_value(s, k->init, LV_ANIM_OFF);
        lv_obj_set_size(s, LV_PCT(100), 8);
        lv_obj_align(s, LV_ALIGN_TOP_MID, 0, 26);
        lv_obj_set_ext_click_area(s, 12);
        lv_obj_add_event_cb(s, knob_cb, LV_EVENT_VALUE_CHANGED, k);
        lv_obj_set_height(row, 44);
        k->set(k->init);
    }

    lv_timer_create(refresh_cb, 40, NULL);
}
