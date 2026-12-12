/*
 * Additive synthesiser for struck / plucked metal instruments.
 *
 * Each voice is a handful of sine partials with independent exponential
 * decays plus a short noise "tick" for the strike. Instruments differ only in
 * the data below:
 *
 * Music box: a plucked steel tine. Gentle partials, higher notes decay faster.
 *
 * Glockenspiel: a steel bar struck with a hard mallet. Free-free bar modes at
 * 1 : 2.756 : 5.404 : 8.933 give the bell-like clang; the upper modes die in a
 * fraction of a second, leaving a long pure tone. A faintly detuned twin of
 * the fundamental adds the slow shimmer of a real bar. Harder strikes are
 * brighter. Notes are played an octave up and folded into the instrument's
 * real range (F5..C8).
 */
#include "synth.h"

#include <math.h>
#include <string.h>

#define TABLE_BITS   12
#define TABLE_SIZE   (1u << TABLE_BITS)
#define FRAC_BITS    (32 - TABLE_BITS)
#define FRAC_SCALE   (1.0f / (float)(1u << FRAC_BITS))
#define MAX_PARTIALS 6
#define SILENCE      0.00005f
#define MAX_FREQ     18000.0f

typedef struct {
    float ratio;      /* frequency multiple of the fundamental */
    float offset_hz;  /* added to ratio * f0 (for detuned twins) */
    float amp;        /* relative amplitude */
    float decay;      /* T60 relative to the instrument's decay time */
    float vel_bright; /* 0: fixed level, 1: level fully proportional to velocity */
} partial_def_t;

typedef struct {
    const char *name;
    const partial_def_t *partials;
    int nparts;
    /* fundamental T60 = t60 * (t60_freq / f) ^ t60_exp, clamped */
    float t60, t60_freq, t60_exp, t60_min, t60_max;
    float gain;
    float click_gain;     /* relative to the note gain */
    float click_t60;
    int transpose;        /* semitones */
    int lowest, highest;  /* notes outside are folded by octaves */
    float pan_low, pan_span, pan_width;
} instrument_def_t;

static const partial_def_t s_music_box_partials[] = {
    { 1.000f, 0.0f, 1.00f, 1.00f, 0.0f },
    { 2.000f, 0.0f, 0.22f, 0.55f, 0.0f },
    { 4.070f, 0.0f, 0.10f, 0.22f, 0.0f },
    { 6.270f, 0.0f, 0.07f, 0.10f, 0.0f },
};

static const partial_def_t s_glock_partials[] = {
    { 1.000f, 0.00f, 0.72f, 1.00f, 0.0f },
    { 1.000f, 0.35f, 0.28f, 0.90f, 0.0f },   /* detuned twin: slow shimmer */
    { 2.756f, 0.00f, 0.50f, 0.12f, 0.6f },
    { 5.404f, 0.00f, 0.28f, 0.045f, 0.8f },
    { 8.933f, 0.00f, 0.14f, 0.02f, 1.0f },
};

#define COUNT(a) ((int)(sizeof(a) / sizeof((a)[0])))

static const instrument_def_t s_instruments[SYNTH_NUM_INSTRUMENTS] = {
    [SYNTH_MUSIC_BOX] = {
        .name = "Music Box",
        .partials = s_music_box_partials, .nparts = COUNT(s_music_box_partials),
        .t60 = 3.5f, .t60_freq = 440.0f, .t60_exp = 0.6f, .t60_min = 0.6f, .t60_max = 6.0f,
        .gain = 0.22f,
        .click_gain = 0.35f, .click_t60 = 0.012f,
        .transpose = 0, .lowest = 0, .highest = 127,
        .pan_low = 48.0f, .pan_span = 48.0f, .pan_width = 0.3f,
    },
    [SYNTH_GLOCKENSPIEL] = {
        .name = "Glockenspiel",
        .partials = s_glock_partials, .nparts = COUNT(s_glock_partials),
        .t60 = 5.0f, .t60_freq = 1568.0f, .t60_exp = 0.5f, .t60_min = 1.5f, .t60_max = 7.0f,
        .gain = 0.20f,
        .click_gain = 0.6f, .click_t60 = 0.006f,
        .transpose = 12, .lowest = 77, .highest = 108,   /* F5..C8 */
        .pan_low = 77.0f, .pan_span = 31.0f, .pan_width = 0.35f,
    },
};

typedef struct {
    uint32_t phase;
    uint32_t inc;
    float amp;
    float mul;
} partial_t;

typedef struct {
    int active;
    uint8_t instrument;
    uint8_t note;        /* sounding note */
    uint8_t src_note;    /* note as written in the song (for the visualiser) */
    float gain_l, gain_r;
    float vis_scale;
    float click, click_mul, click_prev;
    int nparts;
    partial_t p[MAX_PARTIALS];
} voice_t;

static float s_sine[TABLE_SIZE + 1];
static voice_t s_voices[SYNTH_MAX_VOICES];
static volatile synth_instrument_t s_instrument = SYNTH_MUSIC_BOX;
static uint32_t s_noise = 0x12345678u;

static inline float noise(void)
{
    s_noise ^= s_noise << 13;
    s_noise ^= s_noise >> 17;
    s_noise ^= s_noise << 5;
    return (int32_t)s_noise * (1.0f / 2147483648.0f);
}

static float decay_mul(float seconds_t60)
{
    /* -60 dB (factor 1/1000 = e^-6.9) after seconds_t60 */
    return expf(-6.9078f / (seconds_t60 * (float)SYNTH_SAMPLE_RATE));
}

static inline float clampf(float x, float lo, float hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

void synth_init(void)
{
    for (unsigned i = 0; i <= TABLE_SIZE; i++) {
        s_sine[i] = sinf(2.0f * (float)M_PI * (float)i / (float)TABLE_SIZE);
    }
    synth_reset();
}

void synth_reset(void)
{
    memset(s_voices, 0, sizeof(s_voices));
}

void synth_set_instrument(synth_instrument_t instrument)
{
    if (instrument < SYNTH_NUM_INSTRUMENTS) {
        s_instrument = instrument;
    }
}

synth_instrument_t synth_get_instrument(void)
{
    return s_instrument;
}

const char *synth_instrument_name(synth_instrument_t instrument)
{
    return instrument < SYNTH_NUM_INSTRUMENTS ? s_instruments[instrument].name : "";
}

static voice_t *find_voice(uint8_t note, uint8_t instrument, int *restrike)
{
    /* Re-striking a tine/bar that is still ringing reuses it. */
    for (int i = 0; i < SYNTH_MAX_VOICES; i++) {
        voice_t *v = &s_voices[i];
        if (v->active && v->note == note && v->instrument == instrument) {
            *restrike = 1;
            return v;
        }
    }
    *restrike = 0;
    for (int i = 0; i < SYNTH_MAX_VOICES; i++) {
        if (!s_voices[i].active) {
            return &s_voices[i];
        }
    }
    /* Steal the quietest voice. */
    voice_t *best = &s_voices[0];
    for (int i = 1; i < SYNTH_MAX_VOICES; i++) {
        if (s_voices[i].p[0].amp < best->p[0].amp) {
            best = &s_voices[i];
        }
    }
    return best;
}

void synth_note_on(uint8_t src_note, uint8_t velocity)
{
    if (velocity == 0 || src_note > 127) {
        return;
    }
    const uint8_t inst = (uint8_t)s_instrument;
    const instrument_def_t *d = &s_instruments[inst];

    int note = src_note + d->transpose;
    while (note < d->lowest) {
        note += 12;
    }
    while (note > d->highest) {
        note -= 12;
    }

    int restrike;
    voice_t *v = find_voice((uint8_t)note, inst, &restrike);

    float vel = (float)velocity / 127.0f;
    float gain = d->gain * vel * sqrtf(vel);
    float f0 = 440.0f * powf(2.0f, ((float)note - 69.0f) / 12.0f);
    float t60 = clampf(d->t60 * powf(d->t60_freq / f0, d->t60_exp), d->t60_min, d->t60_max);

    v->instrument = inst;
    v->note = (uint8_t)note;
    v->src_note = src_note;

    float pos = clampf(((float)note - d->pan_low) / d->pan_span, 0.0f, 1.0f);
    float angle = (float)M_PI * (0.25f + (pos - 0.5f) * d->pan_width);
    v->gain_l = cosf(angle) * 1.4142f;
    v->gain_r = sinf(angle) * 1.4142f;

    int np = 0;
    for (int k = 0; k < d->nparts && k < MAX_PARTIALS; k++) {
        const partial_def_t *pd = &d->partials[k];
        float f = f0 * pd->ratio + pd->offset_hz;
        float bright = 1.0f - pd->vel_bright + pd->vel_bright * vel;
        float a = (f < MAX_FREQ) ? gain * pd->amp * bright : 0.0f;
        partial_t *p = &v->p[k];
        if (restrike && k < v->nparts) {
            p->amp = a + 0.3f * p->amp;     /* keep phase: no discontinuity */
        } else {
            p->phase = 0;
            p->amp = a;
        }
        p->inc = (uint32_t)(f / (float)SYNTH_SAMPLE_RATE * 4294967296.0);
        p->mul = decay_mul(t60 * pd->decay);
        np = k + 1;
    }
    v->nparts = np;
    v->vis_scale = vel / (v->p[0].amp + 1e-9f);
    v->click = gain * d->click_gain;
    v->click_mul = decay_mul(d->click_t60);
    v->click_prev = 0.0f;
    v->active = 1;
}

void synth_all_off(void)
{
    float m = decay_mul(0.08f);
    for (int i = 0; i < SYNTH_MAX_VOICES; i++) {
        for (int k = 0; k < s_voices[i].nparts; k++) {
            s_voices[i].p[k].mul *= m;
        }
    }
}

static inline float table_lookup(uint32_t phase)
{
    uint32_t idx = phase >> FRAC_BITS;
    float frac = (float)(phase & ((1u << FRAC_BITS) - 1)) * FRAC_SCALE;
    float a = s_sine[idx];
    return a + (s_sine[idx + 1] - a) * frac;
}

void synth_render(float *left, float *right, int n)
{
    for (int vi = 0; vi < SYNTH_MAX_VOICES; vi++) {
        voice_t *v = &s_voices[vi];
        if (!v->active) {
            continue;
        }
        const float gl = v->gain_l, gr = v->gain_r;
        const int np = v->nparts;
        for (int i = 0; i < n; i++) {
            float s = 0.0f;
            for (int k = 0; k < np; k++) {
                partial_t *p = &v->p[k];
                s += table_lookup(p->phase) * p->amp;
                p->phase += p->inc;
                p->amp *= p->mul;
            }
            if (v->click > SILENCE) {
                /* differentiated noise: bright tick of the pin / mallet */
                float nz = noise();
                s += (nz - v->click_prev) * v->click;
                v->click_prev = nz;
                v->click *= v->click_mul;
            }
            left[i] += s * gl;
            right[i] += s * gr;
        }

        float loudest = 0.0f;
        for (int k = 0; k < np; k++) {
            if (v->p[k].amp < SILENCE) {
                v->p[k].amp = 0.0f;     /* also avoids subnormals */
            } else if (v->p[k].amp > loudest) {
                loudest = v->p[k].amp;
            }
        }
        if (loudest == 0.0f) {
            v->active = 0;
        }
    }
}

float synth_note_level(uint8_t note)
{
    float level = 0.0f;
    for (int i = 0; i < SYNTH_MAX_VOICES; i++) {
        const voice_t *v = &s_voices[i];
        if (v->active && v->src_note == note) {
            level += v->p[0].amp * v->vis_scale;
        }
    }
    return level;
}

int synth_active_voices(void)
{
    int c = 0;
    for (int i = 0; i < SYNTH_MAX_VOICES; i++) {
        c += s_voices[i].active;
    }
    return c;
}
