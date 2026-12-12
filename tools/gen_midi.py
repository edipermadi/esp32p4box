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


def write_midi(path, title, bpm, notes):
    events = []  # (tick, order, bytes)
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


SONGS = [
    ('fur_elise.mid', 'Fur Elise', 66, fur_elise),
    ('twinkle.mid', 'Twinkle Twinkle Little Star', 100, twinkle),
    ('ode_to_joy.mid', 'Ode to Joy', 110, ode_to_joy),
    ('brahms_lullaby.mid', 'Brahms Lullaby', 84, brahms_lullaby),
    ('minuet_in_g.mid', 'Minuet in G', 120, minuet_in_g),
    ('gymnopedie_1.mid', 'Gymnopedie No. 1', 72, gymnopedie),
]

if __name__ == '__main__':
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'main', 'midi')
    os.makedirs(out_dir, exist_ok=True)
    for fname, title, bpm, fn in SONGS:
        path = os.path.join(out_dir, fname)
        write_midi(path, title, bpm, fn().notes)
        print(f'wrote {os.path.relpath(path)}')
