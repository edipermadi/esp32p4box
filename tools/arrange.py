#!/usr/bin/env python3
"""Music-box arrangements of excerpts from Mutopia Project engravings.

    python3 tools/arrange.py moonlight   moonlight1.mid main/midi/moonlight.mid
    python3 tools/arrange.py gnossienne1 no_1.mid      main/midi/gnossienne_1.mid

Sources (both CC BY-SA, so the generated files are CC BY-SA derivatives):
  moonlight    Beethoven, Piano Sonata No. 14 Op. 27 No. 2, 1st movement
               https://www.mutopiaproject.org/ftp/BeethovenLv/O27/moonlight/
               (moonlight-mids.zip -> moonlight1.mid), CC BY-SA 2.5
  gnossienne1  Satie, Gnossienne No. 1
               https://www.mutopiaproject.org/ftp/SatieE/Gnossienne/no_1/no_1.mid,
               CC BY-SA 4.0

Every recipe takes an excerpt of whole bars, transposes it up an octave to
suit music-box tines and, since LilyPond exports every note at one velocity,
rebalances the voices: melody loud, accompaniment soft, bass in between.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from midi_unfold import read_midi, vlq  # noqa: E402

VEL_MELODY, VEL_ACCOMP, VEL_BASS = 96, 48, 60


def moonlight(ppq, start, dur, ch, note):
    """Triplet eighths (127 ticks) are accompaniment; other right-hand notes
    (channel 1) are the melody; left-hand octaves are the bass."""
    if dur == 127:
        return VEL_ACCOMP
    return VEL_MELODY if ch == 1 else VEL_BASS


def gnossienne1(ppq, start, dur, ch, note):
    """Channel 1 is the left hand (bass note + chord). The right hand
    (channel 0) also plays the off-beat chord: notes at or below F4 on beats
    2 and 4 lasting 1.75 or 0.875 beats. Everything else is the melody."""
    if ch == 1:
        return VEL_BASS if note < 48 else VEL_ACCOMP
    beat_pos = start % (4 * ppq)
    if note <= 65 and beat_pos in (ppq, 3 * ppq) and dur in (ppq * 7 // 4, ppq * 7 // 8):
        return VEL_ACCOMP
    return VEL_MELODY


RECIPES = {
    #              title               bars beats  bpm  final chord (MIDI notes)    velocity rule
    'moonlight':   ('Moonlight Sonata', 9,   4,    54,  [40, 52, 56, 59, 64],       moonlight),
    'gnossienne1': ('Gnossienne No. 1', 26,  4,    84,  [],                         gnossienne1),
}
TRANSPOSE = 12


def arrange(recipe, src, dst):
    title, bars, beats, bpm, final_chord, velocity = RECIPES[recipe]
    ppq, notes, _, _ = read_midi(src)
    bar = ppq * beats
    end = bars * bar

    events = []

    def add(start, dur, note, vel):
        note += TRANSPOSE
        events.append((start, 1, bytes([0x90, note, vel])))
        events.append((start + dur, 0, bytes([0x80, note, 0])))

    for start, dur, ch, note, _ in notes:
        if start < end:
            add(start, min(dur, end - start), note, velocity(ppq, start, dur, ch, note))
    for note in final_chord:
        add(end, bar, note, VEL_BASS if note < 48 else VEL_ACCOMP + 8)
    events.sort(key=lambda e: (e[0], e[1]))

    trk = bytearray()
    tb = title.encode()
    trk += vlq(0) + b'\xff\x03' + vlq(len(tb)) + tb
    trk += vlq(0) + b'\xff\x51\x03' + int(60_000_000 / bpm).to_bytes(3, 'big')
    last = 0
    for t, _, data in events:
        trk += vlq(t - last) + data
        last = t
    trk += vlq(ppq) + b'\xff\x2f\x00'
    with open(dst, 'wb') as f:
        f.write(b'MThd' + struct.pack('>IHHH', 6, 0, 1, ppq))
        f.write(b'MTrk' + struct.pack('>I', len(trk)) + trk)
    print(f'{dst}: {len(events) // 2} notes')


if __name__ == '__main__':
    if len(sys.argv) != 4 or sys.argv[1] not in RECIPES:
        sys.exit(f'usage: {sys.argv[0]} {{{",".join(RECIPES)}}} SRC.mid DST.mid')
    arrange(*sys.argv[1:])
