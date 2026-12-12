#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    PLAYER_STOPPED = 0,
    PLAYER_PLAYING,
    PLAYER_PAUSED,
} player_state_t;

typedef void (*player_event_cb_t)(void);

/** Initialise audio codec and synth and start the audio task. */
int player_init(void);

void player_play(int song_index);
void player_toggle_pause(void);
void player_stop(void);
void player_next(void);
void player_prev(void);
/** Seek to a fraction (0..1) of the current song. */
void player_seek(float fraction);

void player_set_volume(int percent);        /* 0..100 */
void player_set_tempo(int percent);         /* 50..150 */
void player_set_transpose(int semitones);   /* -24..24 */
/** See synth_instrument_t: 0 = music box, 1 = glockenspiel. */
void player_set_instrument(int instrument);

player_state_t player_get_state(void);
int player_get_song(void);
uint32_t player_get_position_ms(void);
uint32_t player_get_length_ms(void);
/** Effective (transposed) note level for visualisation. */
float player_note_level(uint8_t note);
/** Audio task CPU load in percent (render time / real time). */
int player_get_load(void);

#ifdef __cplusplus
}
#endif
