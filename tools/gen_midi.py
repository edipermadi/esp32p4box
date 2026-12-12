#!/usr/bin/env python3
"""Generate the built-in public-domain MIDI songs embedded in the firmware.

Usage: python3 tools/gen_midi.py   (writes main/midi/*.mid)

Each song is written as (start, duration, note) triples in units of a
sixteenth note. A single-track, format-0 standard MIDI file is produced.
"""
import os
import struct

PPQ = 480
SIXTEENTH = PPQ // 4
NOTE_NAMES = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def n(name):
    """'C#5' -> MIDI note number (C4 = 60)."""
    pc = NOTE_NAMES[name[0]]
    i = 1
    while name[i] in '#b':
        pc += 1 if name[i] == '#' else -1
        i += 1
    return 12 * (int(name[i:]) + 1) + pc


def vlq(v):
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    return bytes(reversed(out))


def write_midi(path, title, bpm, notes, tempos=()):
    """tempos: optional (start, bpm) changes, start in sixteenths."""
    events = []  # (tick, order, bytes)
    for start, tbpm in tempos:
        events.append((start * SIXTEENTH, -1,
                       b'\xff\x51\x03' + int(60_000_000 / tbpm).to_bytes(3, 'big')))
    for start, dur, note, vel in notes:
        t0 = start * SIXTEENTH
        t1 = (start + dur) * SIXTEENTH
        events.append((t0, 1, bytes([0x90, note, vel])))
        events.append((t1, 0, bytes([0x80, note, 0])))
    events.sort(key=lambda e: (e[0], e[1]))

    trk = bytearray()
    name = title.encode()
    trk += vlq(0) + b'\xff\x03' + vlq(len(name)) + name
    tempo = int(60_000_000 / bpm)
    trk += vlq(0) + b'\xff\x51\x03' + tempo.to_bytes(3, 'big')
    trk += vlq(0) + bytes([0xC0, 10])  # GM program 11: music box
    last = 0
    for tick, _, data in events:
        trk += vlq(tick - last) + data
        last = tick
    trk += vlq(SIXTEENTH * 4) + b'\xff\x2f\x00'

    with open(path, 'wb') as f:
        f.write(b'MThd' + struct.pack('>IHHH', 6, 0, 1, PPQ))
        f.write(b'MTrk' + struct.pack('>I', len(trk)) + trk)


class Song:
    def __init__(self):
        self.t = 0
        self.notes = []
        self.tempos = []

    def mel(self, seq, vel=96):
        """Sequential melody: list of (note-name or None, duration)."""
        for name, dur in seq:
            if name:
                for part in name.split('+'):
                    self.notes.append((self.t, dur, n(part), vel))
            self.t += dur
        return self

    def at(self, t, name, dur, vel=70):
        for part in name.split('+'):
            self.notes.append((t, dur, n(part), vel))
        return self


def fur_elise():
    s = Song()
    s.mel([('E5', 1), ('D#5', 1)])

    def run():
        s.mel([('E5', 1), ('D#5', 1), ('E5', 1), ('B4', 1), ('D5', 1), ('C5', 1)])

    def arp(rh_first, bass, rh):
        t = s.t
        s.at(t, bass[0], 1).at(t + 1, bass[1], 1).at(t + 2, bass[2], 1)
        s.mel([(rh_first, 3)] + [(x, 1) for x in rh])

    for ending in (0, 1):
        run()
        arp('A4', ('A2', 'E3', 'A3'), ('C4', 'E4', 'A4'))
        arp('B4', ('E2', 'E3', 'G#3'), ('E4', 'G#4', 'B4'))
        arp('C5', ('A2', 'E3', 'A3'), ('E4', 'E5', 'D#5'))
        run()
        arp('A4', ('A2', 'E3', 'A3'), ('C4', 'E4', 'A4'))
        arp('B4', ('E2', 'E3', 'G#3'), ('E4', 'C5', 'B4'))
        if ending == 0:
            arp('A4', ('A2', 'E3', 'A3'), ('B4', 'C5', 'D5'))
            # B section
            arp('E5', ('C3', 'G3', 'C4'), ('G4', 'F5', 'E5'))
            arp('D5', ('G2', 'G3', 'B3'), ('F4', 'E5', 'D5'))
            arp('C5', ('A2', 'E3', 'A3'), ('E4', 'D5', 'C5'))
            arp('B4', ('E2', 'E3', 'E4'), ('E4', 'E5', 'E4'))
            s.mel([('E5', 1), ('E6', 1), ('D#5', 1), ('E5', 1), ('D#5', 1), ('E5', 1)])
            s.mel([('D#5', 1), ('E5', 1), ('D#5', 1), ('E5', 1), ('E5', 1), ('D#5', 1)])
        else:
            s.at(s.t, 'A2', 1).at(s.t + 1, 'E3', 1).at(s.t + 2, 'A3', 3)
            s.mel([('A4', 6)])
    return s


def twinkle():
    s = Song()
    q, h = 4, 8
    phrases = [
        ['C4', 'C4', 'G4', 'G4', 'A4', 'A4', 'G4*'],
        ['F4', 'F4', 'E4', 'E4', 'D4', 'D4', 'C4*'],
        ['G4', 'G4', 'F4', 'F4', 'E4', 'E4', 'D4*'],
        ['G4', 'G4', 'F4', 'F4', 'E4', 'E4', 'D4*'],
        ['C4', 'C4', 'G4', 'G4', 'A4', 'A4', 'G4*'],
        ['F4', 'F4', 'E4', 'E4', 'D4', 'D4', 'C4*'],
    ]
    bass = [
        ['C3', 'C3', 'F3', 'C3'], ['F3', 'C3', 'G2', 'C3'],
        ['C3', 'F3', 'C3', 'G2'], ['C3', 'F3', 'C3', 'G2'],
        ['C3', 'C3', 'F3', 'C3'], ['F3', 'C3', 'G2', 'C3'],
    ]
    for ph, b in zip(phrases, bass):
        t = s.t
        for i, note in enumerate(b):
            s.at(t + i * h, note, h, 60)
        for note in ph:
            if note.endswith('*'):
                s.mel([(note[:-1] + '+' + note[:-1].replace('4', '5'), h)])
            else:
                s.mel([(note.replace('4', '5'), q)])
    return s


def ode_to_joy():
    s = Song()
    q = 4
    a = ['E5', 'E5', 'F5', 'G5', 'G5', 'F5', 'E5', 'D5', 'C5', 'C5', 'D5', 'E5']
    bass_a = ['C4+E4', 'G3+B3', 'C4+E4']
    bass_b = ['C4+E4', 'G3+B3', 'G3+B3', 'C4+E4']

    def phrase(end_a, end_b, bass):
        t = s.t
        for i, b in enumerate(bass):
            s.at(t + i * 16, b, 16, 55)
        s.mel([(x, q) for x in a])
        s.mel([(end_a, 6), (end_b, 2), (end_b, 8)])

    phrase('E5', 'D5', bass_b)
    phrase('D5', 'C5', ['C4+E4', 'G3+B3', 'C4+E4', 'G3+C4'])
    t = s.t
    for i, b in enumerate(['G3+B3', 'C4+E4', 'G3+B3', 'G3+D4']):
        s.at(t + i * 16, b, 16, 55)
    s.mel([('D5', q), ('D5', q), ('E5', q), ('C5', q),
           ('D5', q), ('E5', 2), ('F5', 2), ('E5', q), ('C5', q),
           ('D5', q), ('E5', 2), ('F5', 2), ('E5', q), ('D5', q),
           ('C5', q), ('D5', q), ('G4', 8)])
    phrase('D5', 'C5', ['C4+E4', 'G3+B3', 'C4+E4', 'G3+C4'])
    return s


def brahms_lullaby():
    s = Song()
    e, q, h, dh = 2, 4, 8, 12
    s.mel([('E5', e), ('E5', e)])
    mel = [
        ('G5', h), ('E5', e), ('E5', e), ('G5', h), ('E5', e), ('G5', e),
        ('C6', q), ('B5', 6), ('A5', e), ('A5', q), ('G5', q), ('D5', e), ('E5', e),
        ('F5', q), ('D5', q), ('D5', e), ('E5', e), ('F5', h), ('D5', e), ('F5', e),
        ('B5', e), ('A5', e), ('G5', q), ('B5', q), ('C6', h), ('C5', e), ('C5', e),
        ('C6', h), ('A5', e), ('F5', e), ('G5', h), ('E5', e), ('C5', e),
        ('F5', q), ('G5', q), ('A5', q), ('G5', h), ('C5', e), ('C5', e),
        ('C6', h), ('A5', e), ('F5', e), ('G5', h), ('E5', e), ('C5', e),
        ('F5', q), ('E5', q), ('D5', q), ('C5', dh),
    ]
    bass = ['C4+G4', 'C4+G4', 'C4+E4', 'G3+F4', 'G3+F4', 'G3+F4', 'G3+F4', 'C4+E4',
            'F3+C4', 'C4+E4', 'F3+C4', 'C4+E4', 'F3+C4', 'C4+E4', 'G3+F4', 'C3+C4']
    t0 = s.t
    for i, b in enumerate(bass):
        s.at(t0 + i * dh, b, dh, 50)
    s.mel(mel, vel=90)
    return s


def minuet_in_g():
    s = Song()
    q, e, dh = 4, 2, 12

    def bar(first, eighths=None, quarters=None):
        if eighths:
            s.mel([(first, q)] + [(x, e) for x in eighths])
        elif quarters:
            s.mel([(first, q)] + [(x, q) for x in quarters])
        else:
            s.mel([(first, dh)])

    def bass(t, notes):
        for i, (b, d) in enumerate(notes):
            s.at(t, b, d, 60)
            t += d

    def half(ending):
        t = s.t
        bass(t, [('G3+B3', 8), ('A3', 4), ('B3', 12), ('C4', 12), ('B3', 12),
                 ('A3', 12), ('G3', 12)])
        bar('D5', ['G4', 'A4', 'B4', 'C5'])
        bar('D5', quarters=['G4', 'G4'])
        bar('E5', ['C5', 'D5', 'E5', 'F#5'])
        bar('G5', quarters=['G4', 'G4'])
        bar('C5', ['D5', 'C5', 'B4', 'A4'])
        bar('B4', ['C5', 'B4', 'A4', 'G4'])
        t = s.t
        if ending == 0:
            bass(t, [('D4', 4), ('B3', 4), ('G3', 4), ('D4', 12)])
            bar('F#4', ['G4', 'A4', 'B4', 'G4'])
            bar('A4')
        else:
            bass(t, [('B3', 4), ('D4', 4), ('D3', 4), ('G2+G3', 12)])
            bar('A4', ['B4', 'A4', 'G4', 'F#4'])
            bar('G4')

    half(0)
    half(1)
    return s


def gymnopedie():
    """Satie, Gymnopedie No. 1 (opening section). 3/4, Gmaj7 / Dmaj7 rocking bass."""
    s = Song()
    bar = 12

    def lh(i, kind):
        t = i * bar
        if kind == 'G':
            s.at(t, 'G2', bar, 62).at(t + 4, 'B3+D4+F#4', 8, 46)
        else:
            s.at(t, 'D2', bar, 62).at(t + 4, 'A3+C#4+F#4', 8, 46)

    nbars = 28
    for i in range(nbars):
        lh(i, 'G' if i % 2 == 0 else 'D')
    s.at(nbars * bar, 'D2+A2', 2 * bar, 60).at(nbars * bar + 4, 'A3+D4+F#4', 20, 46)

    head = [(None, 4), ('F#5', 4), ('A5', 4),
            ('G5', 4), ('F#5', 4), ('C#5', 4),
            ('B4', 4), ('C#5', 4), ('D5', 4),
            ('A4', 12)]
    s.mel([(None, 4 * bar)])                                 # intro
    s.mel(head, 84).mel([('F#4', 4 * bar)], 84)              # phrase 1
    s.mel(head, 84).mel([('C#5', bar), ('F#5', bar), ('E5', 2 * bar)], 84)  # phrase 2
    s.mel(head, 84).mel([('F#4', 4 * bar)], 80)              # phrase 1 again
    s.mel([('D5', 2 * bar)], 70)                              # final chord
    return s


def scarborough_fair():
    """Traditional English ballad (the folk melody, not later arrangements).
    D Dorian, 3/4, broken-chord accompaniment; played twice."""
    s = Song()
    q, h, dh, e, dq = 4, 8, 12, 2, 6
    bar = 12
    melody = [
        # Are you going to Scarborough Fair?
        ('D5', h), ('D5', q), ('A5', h), ('A5', q), ('E5', dq), ('F5', e), ('E5', q), ('D5', dh),
        # Parsley, sage, rosemary and thyme
        (None, q), ('A5', q), ('C6', q), ('D6', h), ('C6', q), ('A5', q), ('B5', q), ('G5', q),
        ('A5', dh),
        # Remember me to one who lives there
        (None, q), ('D6', q), ('D6', q), ('D6', h), ('C6', q), ('A5', q), ('A5', q), ('G5', q),
        ('F5', q), ('E5', q), ('C5', q),
        # She once was a true love of mine
        ('D5', h), ('A5', q), ('G5', h), ('F5', q), ('E5', q), ('D5', q), ('C5', q), ('D5', dh),
    ]
    chords = {  # root, fifth, third above
        'Dm': ('D3', 'A3', 'F4'), 'C': ('C3', 'G3', 'E4'), 'F': ('F3', 'C4', 'A4'),
        'G': ('G2', 'D3', 'B3'), 'Am': ('A2', 'E3', 'C4'),
    }
    progression = ['Dm', 'Dm', 'C', 'Dm', 'Dm', 'F', 'G', 'Am',
                   'Dm', 'C', 'Am', 'C', 'Dm', 'G', 'C', 'Dm']
    for _ in range(2):
        t0 = s.t
        for i, name in enumerate(progression):
            root, fifth, third = chords[name]
            tb = t0 + i * bar
            s.at(tb, root, bar, 60).at(tb + q, fifth, h, 50).at(tb + h, third, q, 50)
        s.mel(melody, 92)
    t = s.t
    s.at(t, 'D3+A3+D4+F4', 2 * bar, 55)
    s.mel([('D5', 2 * bar)], 80)
    return s


def broken(s, t, notes, step, count, vel=46, root_vel=56):
    """Broken-chord accompaniment: cycle through `notes`, one every `step`."""
    for i in range(count):
        s.at(t + i * step, notes[i % len(notes)], step, root_vel if i % len(notes) == 0 else vel)
    return s


def greensleeves():
    """Traditional English tune, A minor, 6/8: verse and chorus, played twice."""
    s = Song()
    e, de, sx, q, dq, dh = 2, 3, 1, 4, 6, 12
    chords = {'Am': ['A2', 'E3', 'C4'], 'G': ['G2', 'D3', 'B3'],
              'E': ['E2', 'B2', 'G#3'], 'C': ['C3', 'G3', 'E4']}
    run_a = [('C6', q), ('D6', e), ('E6', de), ('F6', sx), ('E6', e)]
    run_b = [('D6', q), ('B5', e), ('G5', de), ('A5', sx), ('B5', e)]
    run_c = [('C6', q), ('A5', e), ('A5', de), ('G#5', sx), ('A5', e)]
    cadence = [('C6', de), ('B5', sx), ('A5', e), ('G#5', de), ('F#5', sx), ('G#5', e)]
    chorus_head = [('G6', dq), ('G6', de), ('F#6', sx), ('E6', e)]
    verse = (run_a + run_b + run_c + [('B5', q), ('G#5', e), ('E5', q), ('A5', e)] +
             run_a + run_b + cadence + [('A5', dh)])
    chorus = (chorus_head + run_b + run_c + [('B5', q), ('G#5', e), ('E5', dq)] +
              chorus_head + run_b + cadence)
    harmony = ['Am', 'G', 'Am', 'E', 'Am', 'G', ('Am', 'E'), 'Am',
               'C', 'G', 'Am', 'E', 'C', 'G', ('Am', 'E'), 'Am']

    s.mel([('A5', e)], 92)                      # pickup
    for rep in range(2):
        t0 = s.t
        for i, h in enumerate(harmony):
            halves = h if isinstance(h, tuple) else (h, h)
            for k, name in enumerate(halves):
                broken(s, t0 + i * dh + k * dq, chords[name], e, 3)
        s.mel(verse + chorus, 92)
        last = [('A5', dh - e), ('A5', e)] if rep == 0 else [('A5', dh)]
        s.mel(last, 92)                         # final bar (+ pickup to the repeat)
    t = s.t
    s.at(t, 'A2+E3+A3+C4+E4', dh, 52)
    s.mel([('A5', dh)], 80)
    return s


def silent_night():
    """Gruber, Stille Nacht (1818), C major, 6/8, one verse."""
    s = Song()
    e, de, sx, q, dq, dh = 2, 3, 1, 4, 6, 12
    chords = {'C': ['C3', 'G3', 'E4'], 'G': ['G2', 'D3', 'B3'], 'F': ['F2', 'C3', 'A3']}
    silent = [('G5', dq), ('A5', e), ('G5', q)]
    holy_infant = [('A5', q), ('A5', e), ('C6', de), ('B5', sx), ('A5', e)]
    melody = (
        silent + [('E5', dh)] + silent + [('E5', dh)] +          # Silent night, holy night
        [('D6', q), ('D6', e), ('B5', dq + dh)] +                  # All is calm
        [('C6', q), ('C6', e), ('G5', dq + dh)] +                  # all is bright
        holy_infant + silent + [('E5', dh)] +                      # Round yon virgin mother and child
        holy_infant + silent + [('E5', dh)] +                      # Holy infant so tender and mild
        [('D6', q), ('D6', e), ('F6', de), ('D6', sx), ('B5', e)] +  # Sleep in heavenly
        [('C6', 2 * dh), ('E6', 2 * dh)] +                         # peace, sleep
        [('C6', e), ('G5', e), ('E5', e), ('G5', de), ('F5', sx), ('D5', e)] +  # in heavenly
        [('C5', 2 * dh)]                                           # peace
    )
    harmony = ['C', 'C', 'C', 'C', 'G', 'G', 'C', 'C', 'F', 'C', 'C', 'F', 'C', 'C',
               'G', 'C', 'C', 'C', 'C', ('C', 'G'), 'C', 'C']
    for i, h in enumerate(harmony):
        halves = h if isinstance(h, tuple) else (h, h)
        for k, name in enumerate(halves):
            broken(s, i * dh + k * dq, chords[name], e, 3)
    s.mel(melody, 90)
    s.at(s.t - 2 * dh, 'C3+G3+C4+E4', 2 * dh, 50)
    return s


def swan_lake():
    """Tchaikovsky, Swan Lake: the oboe "Swan theme", B minor, 4/4.
    Stated twice, the second time an octave higher."""
    s = Song()
    e, q, dq, w = 2, 4, 6, 16
    chords = {'Bm': ['B2', 'F#3', 'D4', 'F#3'], 'G': ['G2', 'D3', 'B3', 'D3']}

    def theme(o):
        n = lambda name, octave: f'{name}{octave + o}'
        return [
            (n('F#', 5), 8), (n('B', 4), e), (n('C#', 5), e), (n('D', 5), e), (n('E', 5), e),
            (n('F#', 5), dq), (n('D', 5), e), (n('F#', 5), dq), (n('D', 5), e),
            (n('F#', 5), dq), (n('B', 4), e), (n('D', 5), e), (n('B', 4), e), (n('G', 4), e),
            (n('D', 5), e),
            (n('B', 4), w),
        ]

    for octave in (0, 1):
        t0 = s.t
        for i, name in enumerate(['Bm', 'Bm', 'G', 'Bm']):
            broken(s, t0 + i * w, chords[name], e, 8)
        s.mel(theme(octave), 90)
    t = s.t
    s.at(t, 'B2+F#3+B3+D4', w, 52)
    s.mel([('B5', w)], 80)
    return s


def shift(name, octaves):
    """'Bb4' -> 'Bb5' for octaves=1."""
    i = len(name.rstrip('0123456789'))
    return name[:i] + str(int(name[i:]) + octaves)


def going_home():
    """Dvorak, Symphony No. 9 "From the New World", Largo theme ("Going Home").
    D-flat major as in the original, 4/4; stated twice, the second time an
    octave higher."""
    s = Song()
    e, q, dq, h, w = 2, 4, 6, 8, 16
    chords = {'Db': ['Db3', 'Ab3', 'F4', 'Ab3'], 'Ab': ['Ab2', 'Eb3', 'C4', 'Eb3']}
    goin_home = [('F5', dq), ('Ab5', e), ('Ab5', h), ('F5', dq), ('Eb5', e), ('Db5', h)]
    theme = (goin_home + [('Eb5', dq), ('F5', e), ('Ab5', dq), ('F5', e), ('Eb5', w)] +
             goin_home + [('Eb5', dq), ('F5', e), ('Eb5', dq), ('Db5', e), ('Db5', w)])
    harmony = ['Db', 'Db', 'Db', 'Ab', 'Db', 'Db', 'Ab', 'Db']
    for octave in (0, 1):
        t0 = s.t
        for i, name in enumerate(harmony):
            broken(s, t0 + i * w, chords[name], e, 8, vel=42, root_vel=52)
        s.mel([(shift(x, octave), d) for x, d in theme], 90)
    t = s.t
    s.at(t, 'Db3+Ab3+Db4+F4', w, 50)
    s.mel([('Db6', w)], 76)
    return s


def joy_to_the_world():
    """Antioch (Mason 1839, after Handel), D major, 2/4; played twice."""
    s = Song()
    sx, e, de, q, dq, h = 1, 2, 3, 4, 6, 8
    chords = {'D': ['D3', 'A3', 'F#4', 'A3'], 'A': ['A2', 'E3', 'C#4', 'E3'],
              'G': ['G2', 'D3', 'B3', 'D3']}
    melody = [
        ('D6', q), ('C#6', de), ('B5', sx), ('A5', dq), ('G5', e),        # Joy to the world,
        ('F#5', q), ('E5', q), ('D5', dq), ('A5', e),                      # the Lord is come! Let
        ('B5', dq), ('B5', e), ('C#6', dq), ('C#6', e), ('D6', dq), ('D6', e),  # earth receive her King; Let
        ('D6', e), ('C#6', e), ('B5', e), ('A5', e), ('A5', de), ('G5', sx), ('F#5', e), ('D6', e),
        ('D6', e), ('C#6', e), ('B5', e), ('A5', e), ('A5', de), ('G5', sx), ('F#5', e), ('F#5', e),
        ('F#5', e), ('F#5', e), ('F#5', e), ('F#5', sx), ('G5', sx), ('A5', dq), ('G5', sx), ('F#5', sx),
        ('E5', e), ('E5', e), ('E5', e), ('E5', sx), ('F#5', sx), ('G5', dq), ('F#5', sx), ('E5', sx),
        ('D5', e), ('D6', q), ('B5', e), ('A5', de), ('G5', sx), ('F#5', e), ('G5', e),
        ('F#5', q), ('E5', q), ('D5', h),
    ]
    harmony = ['D', 'A', ('D', 'A'), 'D', 'G', 'A', 'D', 'D', 'D', 'D', 'D', 'D', 'D',
               'A', 'A', 'G', 'D', 'A', 'D']
    for _ in range(2):
        t0 = s.t
        for i, hm in enumerate(harmony):
            halves = hm if isinstance(hm, tuple) else (hm, hm)
            for k, name in enumerate(halves):
                broken(s, t0 + i * h + k * q, chords[name], e, 2)
        s.mel(melody, 92)
    t = s.t
    s.at(t, 'D3+A3+D4+F#4', 2 * h, 52)
    s.mel([('D6', 2 * h)], 78)
    return s


def frere_jacques():
    """Frere Jacques as a three-voice round, F major, 4/4: each voice sings
    the tune twice, entering two bars apart (middle, low, then high)."""
    s = Song()
    e, q, h = 2, 4, 8
    tune = ([('F5', q), ('G5', q), ('A5', q), ('F5', q)] * 2 +
            [('A5', q), ('Bb5', q), ('C6', h)] * 2 +
            [('C6', e), ('D6', e), ('C6', e), ('Bb5', e), ('A5', q), ('F5', q)] * 2 +
            [('F5', q), ('C5', q), ('F5', h)] * 2)
    for entry, (octave, vel) in enumerate([(0, 84), (-1, 72), (1, 64)]):
        s.t = entry * 2 * 16
        s.mel([(shift(x, octave), d) for x, d in tune * 2], vel)
    return s


# Chord voicings for accompaniment: (bass root, bass fifth, upper notes)
TRIADS = {
    'G': ('G2', 'D3', 'B3+D4'), 'C': ('C3', 'G2', 'G3+E4'), 'D': ('D3', 'A2', 'F#3+C4'),
    'A': ('A2', 'E3', 'C#4+G4'), 'B': ('B2', 'F#3', 'D#4+A3'), 'Em': ('E2', 'B2', 'G3+B3'),
    'F': ('F2', 'C3', 'A3+C4'), 'C7': ('C3', 'G2', 'Bb3+E4'), 'Bb': ('Bb2', 'F3', 'D4+F4'),
    'Dmaj': ('D3', 'A2', 'F#3+A3'), 'A7': ('A2', 'E3', 'G3+C#4'),
}


def oompah(s, t, chord, vel=50):
    """4/4 bar: bass, chord, fifth, chord."""
    root, fifth, upper = TRIADS[chord]
    s.at(t, root, 4, vel + 6).at(t + 4, upper, 4, vel - 8)
    s.at(t + 8, fifth, 4, vel).at(t + 12, upper, 4, vel - 8)


def waltz(s, t, harmony, vel=50):
    """3/4 bar: bass, chord, chord. harmony: chord name or one per beat."""
    beats = (harmony,) * 3 if isinstance(harmony, str) else harmony
    s.at(t, TRIADS[beats[0]][0], 4, vel + 6)
    for i in (1, 2):
        s.at(t + 4 * i, TRIADS[beats[i]][2], 4, vel - 8)


def arpeggio(s, t, chord, count, vel=46):
    """Eighth-note broken chord: root, fifth, top, lower upper note, ..."""
    root, fifth, upper = TRIADS[chord]
    lo, hi = upper.split('+')
    broken(s, t, [root, fifth, hi, lo], 2, count, vel, vel + 8)


def jingle_bells():
    """Pierpont, Jingle Bells (1857), G major, 4/4: verse and chorus."""
    s = Song()
    e, q, dq, h, dh, w = 2, 4, 6, 8, 12, 16
    dash = [('D5', q), ('B5', q), ('A5', q), ('G5', q)]
    verse = (dash + [('D5', dh), ('D5', e), ('D5', e)] + dash + [('E5', w)] +
             [('E5', q), ('C6', q), ('B5', q), ('A5', q), ('F#5', w)] +
             [('D6', q), ('D6', q), ('C6', q), ('A5', q), ('B5', w)] +
             dash + [('D5', dh), ('D5', e), ('D5', e)] + dash + [('E5', dh), ('E5', q)] +
             [('E5', q), ('C6', q), ('B5', q), ('A5', q)] + [('D6', q)] * 4 +
             [('E6', q), ('D6', q), ('C6', q), ('A5', q), ('G5', h), (None, h)])
    jingle = ([('B5', q), ('B5', q), ('B5', h)] * 2 +
              [('B5', q), ('D6', q), ('G5', dq), ('A5', e), ('B5', w)] +
              [('C6', q), ('C6', q), ('C6', dq), ('C6', e)] +
              [('C6', q), ('B5', q), ('B5', q), ('B5', e), ('B5', e)])
    chorus = (jingle + [('B5', q), ('A5', q), ('A5', q), ('B5', q), ('A5', h), ('D6', h)] +
              jingle + [('D6', q), ('D6', q), ('C6', q), ('A5', q), ('G5', w)])
    harmony = (['G', 'G', 'G', 'C', 'C', 'D', 'D', 'G', 'G', 'G', 'G', 'C', 'C', 'D', 'D', 'G'] +
               ['G', 'G', 'G', 'G', 'C', 'G', 'A', 'D', 'G', 'G', 'G', 'G', 'C', 'G', 'D', 'G'])
    for i, c in enumerate(harmony):
        oompah(s, i * w, c)
    s.mel(verse + chorus, 92)
    s.at(s.t, 'G2+D3+G3+B3', w, 52)
    return s


def deck_the_halls():
    """Deck the Halls (traditional Welsh), F major, 4/4; played twice."""
    s = Song()
    e, q, dq, h, w = 2, 4, 6, 8, 16
    deck = [('C6', dq), ('Bb5', e), ('A5', q), ('G5', q), ('F5', q), ('G5', q), ('A5', q), ('F5', q)]
    falala = [('G5', e), ('A5', e), ('Bb5', e), ('G5', e), ('A5', dq), ('G5', e),
              ('F5', q), ('E5', q), ('F5', h)]
    melody = (deck + falala + deck + falala +
              [('G5', dq), ('A5', e), ('Bb5', q), ('G5', q), ('A5', dq), ('Bb5', e), ('C6', q), ('G5', q)] +
              [('A5', e), ('B5', e), ('C6', q), ('D6', e), ('E6', e), ('F6', q), ('E6', q), ('D6', q), ('C6', h)] +
              deck + [('D6', e)] * 4 + [('C6', dq), ('Bb5', e), ('A5', q), ('G5', q), ('F5', h)])
    line = ['F', 'F', ('C7', 'F'), ('C7', 'F')]
    harmony = line + line + ['C7', ('F', 'C'), ('F', 'G'), 'C'] + ['F', 'F', ('Bb', 'C7'), ('C7', 'F')]
    for _ in range(2):
        t0 = s.t
        for i, hm in enumerate(harmony):
            for k, c in enumerate(hm if isinstance(hm, tuple) else (hm, hm)):
                arpeggio(s, t0 + i * w + k * h, c, 4)
        s.mel(melody, 92)
    s.at(s.t, 'F2+C3+F3+A3', w, 52)
    s.mel([('F5+A5+C6', w)], 70)
    return s


def we_wish_you():
    """We Wish You a Merry Christmas (traditional English), G major, 3/4."""
    s = Song()
    e, q, h, dh = 2, 4, 8, 12
    verse = [('G5', q), ('G5', e), ('A5', e), ('G5', e), ('F#5', e), ('E5', q), ('E5', q), ('E5', q),
             ('A5', q), ('A5', e), ('B5', e), ('A5', e), ('G5', e), ('F#5', q), ('D5', q), ('D5', q),
             ('B5', q), ('B5', e), ('C6', e), ('B5', e), ('A5', e), ('G5', q), ('E5', q), ('D5', e), ('D5', e),
             ('E5', q), ('A5', q), ('F#5', q), ('G5', h)]
    refrain = [('G5', q), ('G5', q), ('G5', q), ('F#5', h), ('F#5', q), ('G5', q), ('F#5', q), ('E5', q),
               ('D5', h), ('A5', q), ('B5', q), ('A5', q), ('G5', q), ('D6', q), ('D5', q), ('D5', e), ('D5', e),
               ('E5', q), ('A5', q), ('F#5', q), ('G5', h)]
    v_harm = ['G', 'C', 'A', 'D', 'B', 'Em', ('C', 'D', 'D'), 'G']
    r_harm = ['G', 'D', 'Em', 'D', 'G', 'G', ('C', 'D', 'D'), 'G']
    s.mel([('D5', q)], 92)                                   # pickup
    parts = [(verse, v_harm), (verse, v_harm), (refrain, r_harm), (verse, v_harm)]
    for k, (part, harm) in enumerate(parts):
        t0 = s.t
        for i, c in enumerate(harm):
            waltz(s, t0 + i * dh, c)
        s.mel(part, 92)
        s.mel([('D5', q) if k < len(parts) - 1 else (None, q)], 92)  # pickup into next part
    s.at(s.t, 'G2+D3+G3+B3', dh, 52)
    s.mel([('G5+B5+D6', dh)], 72)
    return s


def happy_birthday():
    """Happy Birthday to You (Hill sisters, 1893), F major, 3/4; twice, the
    second time an octave higher."""
    s = Song()
    sx, de, q, h, dh = 1, 3, 4, 8, 12
    hb = [('C5', de), ('C5', sx)]
    melody = ([('D5', q), ('C5', q), ('F5', q), ('E5', h)] + hb +
              [('D5', q), ('C5', q), ('G5', q), ('F5', h)] + hb +
              [('C6', q), ('A5', q), ('F5', q), ('E5', q), ('D5', q), ('Bb5', de), ('Bb5', sx)] +
              [('A5', q), ('F5', q), ('G5', q), ('F5', h)])
    harmony = ['F', 'C7', 'C7', 'F', 'F', 'Bb', ('F', 'F', 'C7'), 'F']
    for octave in (0, 1):
        s.mel([(shift(x, octave), d) for x, d in hb], 90)   # pickup
        t0 = s.t
        for i, c in enumerate(harmony):
            waltz(s, t0 + i * dh, c)
        s.mel([(shift(x, octave), d) for x, d in melody], 90)
        s.mel([(None, q)])
    s.at(s.t, 'F2+C3+F3+A3', dh, 52)
    s.mel([('F5+A5+C6', dh)], 72)
    return s


def mountain_king():
    """Grieg, Peer Gynt: In the Hall of the Mountain King, B minor, 4/4.
    The theme six times, climbing in register, loudness and speed."""
    s = Song()
    e, q, h, w = 2, 4, 8, 16
    theme = ([('B3', e), ('C#4', e), ('D4', e), ('E4', e), ('F#4', e), ('D4', e), ('F#4', q)] +
             [('E#4', e), ('C#4', e), ('E#4', q), ('E4', e), ('C4', e), ('E4', q)] +
             [('B3', e), ('C#4', e), ('D4', e), ('E4', e), ('F#4', e), ('D4', e), ('F#4', e), ('B4', e)] +
             [('A4', e), ('F#4', e), ('D4', e), ('F#4', e), ('A4', h)])
    passes = [((1,), 64), ((1,), 72), ((2,), 80), ((2,), 88), ((1, 2), 94), ((1, 2), 100)]
    nbars = 4 * len(passes)
    for bar in range(nbars):
        s.tempos.append((bar * w, 100 + 110 * (bar / (nbars - 1)) ** 2))
        for beat in range(4):                                 # pizzicato B / F# pedal
            s.at(bar * w + beat * q, 'B2' if beat % 2 == 0 else 'F#2', e, 54 + 2 * (bar // 4))
    for octaves, vel in passes:
        t0 = s.t
        for o in octaves:
            s.t = t0
            s.mel([(shift(x, o), d) for x, d in theme], vel if o == octaves[0] else vel - 24)
    t = s.t
    s.at(t, 'B2+F#3+D4+B4', q, 88).at(t + h, 'F#2+C#4+A#4', q, 88)
    s.at(t + w, 'B1+B2+F#3+D4+B4', w, 92)
    return s


def polka(s, t, chord, vel=50):
    """2/4 bar: bass, chord."""
    root, _, upper = TRIADS[chord]
    s.at(t, root, 4, vel + 6).at(t + 4, upper, 4, vel - 8)


def blue_danube():
    """J. Strauss II, The Blue Danube (1867), Waltz No. 1 main theme, D major,
    3/4; twice, the second time an octave higher."""
    s = Song()
    q, dh = 4, 12

    def call(a, b, c, top, echo):
        """e.g. D D F# | A-- | (rest) a' a' | (rest) f#' f#'"""
        return [(a, q), (a, q), (b, q), (c, dh),
                (None, q), (top, q), (top, q), (None, q), (echo, q), (echo, q)]

    theme = (call('D4', 'F#4', 'A4', 'A5', 'F#5') + call('D4', 'F#4', 'A4', 'A5', 'G5') +
             call('C#4', 'E4', 'B4', 'B5', 'G5') + call('C#4', 'E4', 'B4', 'B5', 'F#5'))
    harmony = ['Dmaj'] * 6 + ['A7'] * 8 + ['Dmaj'] * 2
    for octave in (1, 2):
        t0 = s.t
        for i, c in enumerate(harmony):
            waltz(s, t0 + i * dh, c, vel=46)
        s.mel([(shift(x, octave - 1) if x else None, d) for x, d in theme], 90)
    s.at(s.t, 'D3+A3+D4+F#4', dh, 50)
    s.mel([('D6', dh)], 76)
    return s


def row_your_boat():
    """Row, Row, Row Your Boat (traditional) as a three-voice round, C major,
    6/8: each voice sings it three times, entering two bars apart."""
    s = Song()
    e, q, dq, dh = 2, 4, 6, 12
    tune = ([('C5', dq), ('C5', dq), ('C5', q), ('D5', e), ('E5', dq),
             ('E5', q), ('D5', e), ('E5', q), ('F5', e), ('G5', dh)] +
            [('C6', e)] * 3 + [('G5', e)] * 3 + [('E5', e)] * 3 + [('C5', e)] * 3 +
            [('G5', q), ('F5', e), ('E5', q), ('D5', e), ('C5', dh)])
    for entry, (octave, vel) in enumerate([(0, 84), (-1, 72), (1, 64)]):
        s.t = entry * 2 * dh
        s.mel([(shift(x, octave), d) for x, d in tune * 3], vel)
    return s


def yankee_doodle():
    """Yankee Doodle (traditional American), C major, 2/4: verse and chorus,
    twice."""
    s = Song()
    sx, e, de, q = 1, 2, 3, 4
    verse = ([('C5', e), ('C5', e), ('D5', e), ('E5', e), ('C5', e), ('E5', e), ('D5', e), ('G4', e)] +
             [('C5', e), ('C5', e), ('D5', e), ('E5', e), ('C5', q), ('B4', q)] +
             [('C5', e), ('C5', e), ('D5', e), ('E5', e), ('F5', e), ('E5', e), ('D5', e), ('C5', e)] +
             [('B4', e), ('G4', e), ('A4', e), ('B4', e), ('C5', q), ('C5', q)])
    chorus = ([('A4', de), ('B4', sx), ('A4', e), ('G4', e), ('A4', e), ('B4', e), ('C5', q)] +
              [('G4', de), ('A4', sx), ('G4', e), ('F4', e), ('E4', q), ('G4', q)] +
              [('A4', de), ('B4', sx), ('A4', e), ('G4', e), ('A4', e), ('B4', e), ('C5', e), ('A4', e)] +
              [('G4', e), ('C5', e), ('B4', e), ('D5', e), ('C5', q), ('C5', q)])
    harmony = (['C', 'G', 'C', 'G', 'C', 'F', 'G', 'C'] +
               ['F', 'C', 'G', 'C', 'F', 'F', 'G', 'C'])
    for _ in range(2):
        t0 = s.t
        for i, c in enumerate(harmony):
            polka(s, t0 + i * 8, c)
        s.mel([(shift(x, 1), d) for x, d in verse + chorus], 92)
    s.at(s.t, 'C3+G3+C4+E4', 8, 52)
    s.mel([('C6', 8)], 76)
    return s


def london_bridge():
    """London Bridge Is Falling Down (traditional), C major, 2/4; four times,
    the third an octave higher."""
    s = Song()
    sx, e, de, q = 1, 2, 3, 4
    falling = [('G5', de), ('A5', sx), ('G5', e), ('F5', e), ('E5', e), ('F5', e), ('G5', q)]
    tune = (falling + [('D5', e), ('E5', e), ('F5', q), ('E5', e), ('F5', e), ('G5', q)] +
            falling + [('D5', q), ('G5', q), ('E5', q), ('C5', q)])
    harmony = ['C', 'C', 'G', 'C', 'C', 'C', 'G', 'C']
    for octave in (0, 0, 1, 0):
        t0 = s.t
        for i, c in enumerate(harmony):
            polka(s, t0 + i * 8, c)
        s.mel([(shift(x, octave), d) for x, d in tune], 90)
    s.at(s.t, 'C3+G3+C4+E4', 8, 50)
    s.mel([('C5+E5+G5', 8)], 70)
    return s


def mary_had_a_little_lamb():
    """Mary Had a Little Lamb (traditional American), C major, 4/4; three
    times, the second an octave higher."""
    s = Song()
    q, h, w = 4, 8, 16
    tune = [('E5', q), ('D5', q), ('C5', q), ('D5', q), ('E5', q), ('E5', q), ('E5', h),
            ('D5', q), ('D5', q), ('D5', h), ('E5', q), ('G5', q), ('G5', h),
            ('E5', q), ('D5', q), ('C5', q), ('D5', q), ('E5', q), ('E5', q), ('E5', q), ('E5', q),
            ('D5', q), ('D5', q), ('E5', q), ('D5', q), ('C5', w)]
    harmony = ['C', 'C', 'G', 'C', 'C', 'C', 'G', 'C']
    for octave in (0, 1, 0):
        t0 = s.t
        for i, c in enumerate(harmony):
            oompah(s, t0 + i * w, c, vel=46)
        s.mel([(shift(x, octave), d) for x, d in tune], 90)
    s.at(s.t, 'C3+G3+C4+E4', w, 50)
    return s


SONGS = [
    ('fur_elise.mid', 'Fur Elise', 66, fur_elise),
    ('twinkle.mid', 'Twinkle Twinkle Little Star', 100, twinkle),
    ('ode_to_joy.mid', 'Ode to Joy', 110, ode_to_joy),
    ('brahms_lullaby.mid', 'Brahms Lullaby', 84, brahms_lullaby),
    ('minuet_in_g.mid', 'Minuet in G', 120, minuet_in_g),
    ('gymnopedie_1.mid', 'Gymnopedie No. 1', 72, gymnopedie),
    ('scarborough_fair.mid', 'Scarborough Fair', 100, scarborough_fair),
    ('greensleeves.mid', 'Greensleeves', 72, greensleeves),
    ('silent_night.mid', 'Silent Night', 66, silent_night),
    ('swan_lake.mid', 'Swan Lake', 54, swan_lake),
    ('going_home.mid', 'Going Home', 50, going_home),
    ('joy_to_the_world.mid', 'Joy to the World', 96, joy_to_the_world),
    ('frere_jacques.mid', 'Frere Jacques (round)', 104, frere_jacques),
    ('jingle_bells.mid', 'Jingle Bells', 150, jingle_bells),
    ('deck_the_halls.mid', 'Deck the Halls', 116, deck_the_halls),
    ('we_wish_you.mid', 'We Wish You a Merry Christmas', 132, we_wish_you),
    ('happy_birthday.mid', 'Happy Birthday', 96, happy_birthday),
    ('mountain_king.mid', 'Hall of the Mountain King', 100, mountain_king),
    ('blue_danube.mid', 'The Blue Danube', 160, blue_danube),
    ('row_your_boat.mid', 'Row Row Row Your Boat (round)', 150, row_your_boat),
    ('yankee_doodle.mid', 'Yankee Doodle', 112, yankee_doodle),
    ('london_bridge.mid', 'London Bridge', 112, london_bridge),
    ('mary_lamb.mid', 'Mary Had a Little Lamb', 112, mary_had_a_little_lamb),
]

if __name__ == '__main__':
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'main', 'midi')
    os.makedirs(out_dir, exist_ok=True)
    for fname, title, bpm, fn in SONGS:
        path = os.path.join(out_dir, fname)
        song = fn()
        write_midi(path, title, bpm, song.notes, song.tempos)
        print(f'wrote {os.path.relpath(path)}')
