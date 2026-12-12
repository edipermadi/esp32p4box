#pragma once

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    MIDI_EV_NOTE_ON = 0,
    MIDI_EV_NOTE_OFF,
    MIDI_EV_SUSTAIN,      /* velocity holds the CC 64 value */
} midi_event_type_t;

typedef struct {
    uint32_t time_us;     /* absolute time from song start */
    uint8_t type;         /* midi_event_type_t */
    uint8_t note;
    uint8_t velocity;
} midi_event_t;

typedef struct {
    midi_event_t *events; /* sorted by time; at equal times releases come first */
    size_t count;
    uint32_t length_us;   /* time of last event (incl. end-of-track) */
    char title[48];       /* from the first track-name meta event, may be empty */
} midi_song_t;

/**
 * Parse a Standard MIDI File (format 0 or 1) from memory.
 * Keeps note-on, note-off and sustain-pedal events; channel 10 (percussion)
 * is skipped. Tempo changes are honoured.
 * Returns 0 on success, negative on error. Free with midi_song_free().
 */
int midi_parse(const uint8_t *data, size_t len, midi_song_t *out);
void midi_song_free(midi_song_t *song);

#ifdef __cplusplus
}
#endif
