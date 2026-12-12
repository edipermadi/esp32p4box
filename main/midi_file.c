/*
 * Minimal Standard MIDI File parser: merges all tracks into a single,
 * time-sorted list of note and sustain-pedal events with absolute times in
 * microseconds.
 */
#include "midi_file.h"

#include <stdlib.h>
#include <string.h>

typedef struct {
    uint32_t tick;
    uint32_t seq;      /* original order, keeps sort stable */
    uint32_t value;    /* tempo (us/quarter) or type | note << 8 | velocity << 16 */
    uint8_t order;     /* 0 tempo, 1 release / pedal, 2 note-on: sort order at equal ticks */
} raw_event_t;

typedef struct {
    raw_event_t *ev;
    size_t count, cap;
} raw_list_t;

static int push(raw_list_t *l, uint32_t tick, uint8_t order, uint32_t value)
{
    if (l->count == l->cap) {
        size_t cap = l->cap ? l->cap * 2 : 256;
        raw_event_t *n = realloc(l->ev, cap * sizeof(raw_event_t));
        if (!n) {
            return -1;
        }
        l->ev = n;
        l->cap = cap;
    }
    l->ev[l->count++] = (raw_event_t) {
        .tick = tick, .seq = (uint32_t)l->count, .value = value, .order = order
    };
    return 0;
}

static uint32_t be32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static uint16_t be16(const uint8_t *p)
{
    return (uint16_t)((p[0] << 8) | p[1]);
}

static int read_vlq(const uint8_t **pp, const uint8_t *end, uint32_t *out)
{
    uint32_t v = 0;
    for (int i = 0; i < 4; i++) {
        if (*pp >= end) {
            return -1;
        }
        uint8_t b = *(*pp)++;
        v = (v << 7) | (b & 0x7F);
        if (!(b & 0x80)) {
            *out = v;
            return 0;
        }
    }
    return -1;
}

static int parse_track(const uint8_t *p, const uint8_t *end, raw_list_t *list,
                       uint32_t *max_tick, char *title, size_t title_len)
{
    uint32_t tick = 0;
    uint8_t status = 0;

    while (p < end) {
        uint32_t delta;
        if (read_vlq(&p, end, &delta)) {
            return -1;
        }
        tick += delta;
        if (p >= end) {
            return -1;
        }

        uint8_t b = *p;
        if (b & 0x80) {
            status = b;
            p++;
        } else if (status == 0 || status >= 0xF0) {
            return -1;   /* running status without a previous status */
        }

        if (status == 0xFF) {           /* meta event */
            if (p >= end) {
                return -1;
            }
            uint8_t type = *p++;
            uint32_t len;
            if (read_vlq(&p, end, &len) || (uint32_t)(end - p) < len) {
                return -1;
            }
            if (type == 0x51 && len == 3) {
                uint32_t tempo = ((uint32_t)p[0] << 16) | ((uint32_t)p[1] << 8) | p[2];
                if (push(list, tick, 0, tempo)) {
                    return -2;
                }
            } else if ((type == 0x03 || type == 0x01) && title[0] == '\0' && len > 0) {
                size_t n = len < title_len - 1 ? len : title_len - 1;
                memcpy(title, p, n);
                title[n] = '\0';
            } else if (type == 0x2F) {
                if (tick > *max_tick) {
                    *max_tick = tick;
                }
                return 0;
            }
            p += len;
            status = 0;      /* meta events cancel running status */
            continue;
        }
        if (status == 0xF0 || status == 0xF7) {  /* sysex */
            uint32_t len;
            if (read_vlq(&p, end, &len) || (uint32_t)(end - p) < len) {
                return -1;
            }
            p += len;
            status = 0;
            continue;
        }

        uint8_t kind = status & 0xF0;
        uint8_t chan = status & 0x0F;
        int nbytes = (kind == 0xC0 || kind == 0xD0) ? 1 : 2;
        if (end - p < nbytes) {
            return -1;
        }
        uint8_t d1 = p[0];
        uint8_t d2 = nbytes == 2 ? p[1] : 0;
        p += nbytes;

        if (chan != 9) {
            int r = 0;
            uint32_t nv = ((uint32_t)(d1 & 0x7F) << 8) | ((uint32_t)(d2 & 0x7F) << 16);
            if (kind == 0x90 && d2 > 0) {
                r = push(list, tick, 2, MIDI_EV_NOTE_ON | nv);
            } else if (kind == 0x80 || kind == 0x90) {
                r = push(list, tick, 1, MIDI_EV_NOTE_OFF | nv);
            } else if (kind == 0xB0 && d1 == 64) {
                r = push(list, tick, 1, MIDI_EV_SUSTAIN | nv);
            }
            if (r) {
                return -2;
            }
        }
        if (tick > *max_tick) {
            *max_tick = tick;
        }
    }
    return 0;
}

static int cmp_event(const void *a, const void *b)
{
    const raw_event_t *x = a, *y = b;
    if (x->tick != y->tick) {
        return x->tick < y->tick ? -1 : 1;
    }
    if (x->order != y->order) {
        return x->order - y->order;   /* tempo, then releases, then note-ons */
    }
    return x->seq < y->seq ? -1 : (x->seq > y->seq);
}

int midi_parse(const uint8_t *data, size_t len, midi_song_t *out)
{
    memset(out, 0, sizeof(*out));
    if (len < 14 || memcmp(data, "MThd", 4) != 0) {
        return -1;
    }
    uint32_t hdr_len = be32(data + 4);
    if (hdr_len < 6 || 8 + (size_t)hdr_len > len) {
        return -1;
    }
    uint16_t ntracks = be16(data + 10);
    uint16_t division = be16(data + 12);

    double us_per_tick_fixed = 0.0;      /* SMPTE timing */
    uint16_t ppq = 0;
    if (division & 0x8000) {
        int fps = -(int8_t)(division >> 8);
        int tpf = division & 0xFF;
        if (fps <= 0 || tpf == 0) {
            return -1;
        }
        us_per_tick_fixed = 1e6 / ((double)fps * tpf);
    } else {
        ppq = division;
        if (ppq == 0) {
            return -1;
        }
    }

    raw_list_t list = { 0 };
    uint32_t max_tick = 0;
    const uint8_t *p = data + 8 + hdr_len;
    const uint8_t *end = data + len;

    for (unsigned t = 0; t < ntracks && end - p >= 8; t++) {
        uint32_t chunk_len = be32(p + 4);
        const uint8_t *body = p + 8;
        if ((size_t)(end - body) < chunk_len) {
            chunk_len = (uint32_t)(end - body);  /* tolerate truncated files */
        }
        if (memcmp(p, "MTrk", 4) == 0) {
            int r = parse_track(body, body + chunk_len, &list, &max_tick,
                                out->title, sizeof(out->title));
            if (r == -2) {
                free(list.ev);
                return -2;
            }
            /* r == -1: malformed tail; keep what was parsed */
        } else {
            t--;   /* unknown chunk, does not count as a track */
        }
        p = body + chunk_len;
    }

    if (list.count) {
        qsort(list.ev, list.count, sizeof(raw_event_t), cmp_event);
    }

    size_t nevents = 0, nnotes = 0;
    for (size_t i = 0; i < list.count; i++) {
        nevents += list.ev[i].order != 0;
        nnotes += list.ev[i].order == 2;
    }
    out->events = nevents ? malloc(nevents * sizeof(midi_event_t)) : NULL;
    if (nevents && !out->events) {
        free(list.ev);
        return -2;
    }

    /* Convert ticks to microseconds following the tempo map. */
    double tempo_us = 500000.0;
    double time_us = 0.0;
    uint32_t last_tick = 0;
    size_t k = 0;
    for (size_t i = 0; i < list.count; i++) {
        raw_event_t *e = &list.ev[i];
        double per_tick = ppq ? tempo_us / ppq : us_per_tick_fixed;
        time_us += (double)(e->tick - last_tick) * per_tick;
        last_tick = e->tick;
        if (e->order != 0) {
            out->events[k++] = (midi_event_t) {
                .time_us = (uint32_t)time_us,
                .type = (uint8_t)(e->value & 0xFF),
                .note = (uint8_t)((e->value >> 8) & 0x7F),
                .velocity = (uint8_t)((e->value >> 16) & 0x7F),
            };
        } else if (e->value > 0) {
            tempo_us = (double)e->value;
        }
    }
    double per_tick = ppq ? tempo_us / ppq : us_per_tick_fixed;
    if (max_tick > last_tick) {
        time_us += (double)(max_tick - last_tick) * per_tick;
    }
    out->count = k;
    out->length_us = (uint32_t)time_us;
    free(list.ev);
    return nnotes ? 0 : -3;
}

void midi_song_free(midi_song_t *song)
{
    free(song->events);
    memset(song, 0, sizeof(*song));
}
