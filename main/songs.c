#include "songs.h"

#include <ctype.h>
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "esp_log.h"
#include "bsp/esp-bsp.h"

static const char *TAG = "songs";

#define MAX_SONGS 128
#define MAX_FILE_SIZE (512 * 1024)

typedef struct {
    char name[64];
    const uint8_t *data;   /* built-in song */
    size_t len;
    char *path;            /* SD card song */
} song_entry_t;

static song_entry_t s_songs[MAX_SONGS];
static int s_count;

#define BUILTIN(sym, title)                                                         \
    do {                                                                            \
        extern const uint8_t _binary_##sym##_mid_start[];                           \
        extern const uint8_t _binary_##sym##_mid_end[];                             \
        add_builtin(title, _binary_##sym##_mid_start,                               \
                    (size_t)(_binary_##sym##_mid_end - _binary_##sym##_mid_start)); \
    } while (0)

static void add_builtin(const char *name, const uint8_t *data, size_t len)
{
    if (s_count >= MAX_SONGS) {
        return;
    }
    song_entry_t *e = &s_songs[s_count++];
    snprintf(e->name, sizeof(e->name), "%s", name);
    e->data = data;
    e->len = len;
}

static int has_midi_ext(const char *name)
{
    const char *dot = strrchr(name, '.');
    if (!dot) {
        return 0;
    }
    char ext[8] = { 0 };
    for (int i = 0; i < 7 && dot[i + 1]; i++) {
        ext[i] = (char)tolower((unsigned char)dot[i + 1]);
    }
    return strcmp(ext, "mid") == 0 || strcmp(ext, "midi") == 0;
}

static void scan_dir(const char *dir)
{
    DIR *d = opendir(dir);
    if (!d) {
        return;
    }
    struct dirent *de;
    while ((de = readdir(d)) != NULL && s_count < MAX_SONGS) {
        if (de->d_type == DT_DIR || !has_midi_ext(de->d_name)) {
            continue;
        }
        song_entry_t *e = &s_songs[s_count];
        size_t plen = strlen(dir) + strlen(de->d_name) + 2;
        e->path = malloc(plen);
        if (!e->path) {
            break;
        }
        snprintf(e->path, plen, "%s/%s", dir, de->d_name);
        snprintf(e->name, sizeof(e->name), "%s", de->d_name);
        char *dot = strrchr(e->name, '.');
        if (dot) {
            *dot = '\0';
        }
        for (char *c = e->name; *c; c++) {
            if (*c == '_') {
                *c = ' ';
            }
        }
        s_count++;
        ESP_LOGI(TAG, "found %s", e->path);
    }
    closedir(d);
}

void songs_init(void)
{
    BUILTIN(fur_elise, "Fur Elise");
    BUILTIN(twinkle, "Twinkle Twinkle Little Star");
    BUILTIN(ode_to_joy, "Ode to Joy");
    BUILTIN(brahms_lullaby, "Brahms Lullaby");
    BUILTIN(minuet_in_g, "Minuet in G");
    BUILTIN(gymnopedie_1, "Gymnopedie No. 1");
    BUILTIN(scarborough_fair, "Scarborough Fair");
    BUILTIN(greensleeves, "Greensleeves");
    BUILTIN(silent_night, "Silent Night");
    BUILTIN(swan_lake, "Swan Lake");
    BUILTIN(going_home, "Going Home");
    BUILTIN(joy_to_the_world, "Joy to the World");
    BUILTIN(frere_jacques, "Frere Jacques (round)");
    BUILTIN(jingle_bells, "Jingle Bells");
    BUILTIN(deck_the_halls, "Deck the Halls");
    BUILTIN(we_wish_you, "We Wish You a Merry Christmas");
    BUILTIN(happy_birthday, "Happy Birthday");
    BUILTIN(mountain_king, "Hall of the Mountain King");
    BUILTIN(blue_danube, "The Blue Danube");
    BUILTIN(row_your_boat, "Row Row Row Your Boat (round)");
    BUILTIN(yankee_doodle, "Yankee Doodle");
    BUILTIN(london_bridge, "London Bridge");
    BUILTIN(mary_lamb, "Mary Had a Little Lamb");

    if (bsp_sdcard_mount() == ESP_OK) {
        scan_dir(BSP_SD_MOUNT_POINT);
        scan_dir(BSP_SD_MOUNT_POINT "/midi");
    } else {
        ESP_LOGW(TAG, "no SD card, using built-in songs only");
    }
    ESP_LOGI(TAG, "%d songs", s_count);
}

int songs_count(void)
{
    return s_count;
}

const char *songs_name(int index)
{
    return (index >= 0 && index < s_count) ? s_songs[index].name : "";
}

int songs_load(int index, midi_song_t *out)
{
    if (index < 0 || index >= s_count) {
        return -1;
    }
    song_entry_t *e = &s_songs[index];
    if (e->data) {
        return midi_parse(e->data, e->len, out);
    }

    FILE *f = fopen(e->path, "rb");
    if (!f) {
        ESP_LOGE(TAG, "cannot open %s", e->path);
        return -1;
    }
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (size <= 0 || size > MAX_FILE_SIZE) {
        fclose(f);
        ESP_LOGE(TAG, "bad size %ld for %s", size, e->path);
        return -1;
    }
    uint8_t *buf = malloc((size_t)size);
    if (!buf) {
        fclose(f);
        return -2;
    }
    size_t rd = fread(buf, 1, (size_t)size, f);
    fclose(f);
    int r = midi_parse(buf, rd, out);
    free(buf);
    if (r) {
        ESP_LOGE(TAG, "parse error %d in %s", r, e->path);
    }
    return r;
}
