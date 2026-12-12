#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/** Initialise NVS flash (erasing it if its layout is outdated). */
void settings_init(void);
/** Read a saved integer, or `def` if it was never stored. */
int32_t settings_get_int(const char *key, int32_t def);
/** Store an integer persistently. */
void settings_set_int(const char *key, int32_t value);

#ifdef __cplusplus
}
#endif
