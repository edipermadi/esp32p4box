#pragma once

#include "midi_file.h"

#ifdef __cplusplus
extern "C" {
#endif

/** Register the built-in songs, then mount the SD card (if present) and add
 *  every *.mid / *.midi file found in /sdcard and /sdcard/midi. */
void songs_init(void);
int songs_count(void);
const char *songs_name(int index);
/** Parse song `index` into `out`. Returns 0 on success. */
int songs_load(int index, midi_song_t *out);

#ifdef __cplusplus
}
#endif
