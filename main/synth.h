#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define SYNTH_SAMPLE_RATE 44100
#define SYNTH_MAX_VOICES  48

typedef enum {
    SYNTH_MUSIC_BOX = 0,
    SYNTH_GLOCKENSPIEL,
    SYNTH_NUM_INSTRUMENTS,
} synth_instrument_t;

/** Initialise wavetables and voices. */
void synth_init(void);

/** Instrument used for notes started from now on. */
void synth_set_instrument(synth_instrument_t instrument);
synth_instrument_t synth_get_instrument(void);
/** Display name, e.g. "Music Box". */
const char *synth_instrument_name(synth_instrument_t instrument);

/**
 * Strike a note (velocity 1..127). Both instruments ring out on their own,
 * so there is no note-off.
 */
void synth_note_on(uint8_t note, uint8_t velocity);

/** Damp every sounding note quickly (stop / seek). */
void synth_all_off(void);

/** Hard reset: silence everything immediately. */
void synth_reset(void);

/**
 * Render and ADD n frames into stereo float buffers (L, R).
 * Output is roughly in [-1, 1].
 */
void synth_render(float *left, float *right, int n);

/**
 * Current level (0..1) of the given MIDI note, summed over voices. Notes the
 * instrument shifted into its own range are reported at the original pitch.
 * Safe to call from another task for visualisation.
 */
float synth_note_level(uint8_t note);

/** Number of voices currently sounding. */
int synth_active_voices(void);

#ifdef __cplusplus
}
#endif
