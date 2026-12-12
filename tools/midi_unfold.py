#!/usr/bin/env python3
"""Unfold repeats in MIDI files exported by LilyPond without \\unfoldRepeats.

Volta with two endings (written out as body + ending1 + ending2); plays
body, ending1, body, ending2:

    python3 tools/midi_unfold.py IN.mid OUT.mid --body-bars 31 --ending-bars 8 \
        --beats-per-bar 3 --title "Gymnopedie No. 1"

Plain repeat of the whole piece (e.g. a strophic song, one pass per verse);
--overlap-ticks is the pickup length: the pass length is rounded up to whole
bars after the pickup, so the next pass's pickup overlaps the last bar's rest:

    python3 tools/midi_unfold.py IN.mid OUT.mid --repeat-whole 2 \
        --overlap-ticks 192 --beats-per-bar 3 --channel-velocity 1=0.75,4=0.45,5=0.45 \
        --title "Brahms Lullaby"

Output is a single-track format-0 file.
"""
import argparse
import struct


def vlq_read(d, i):
    v = 0
    while True:
        b = d[i]
        i += 1
        v = (v << 7) | (b & 0x7F)
        if not b & 0x80:
            return v, i


def vlq(v):
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    return bytes(reversed(out))


def read_midi(path):
    d = open(path, 'rb').read()
    assert d[:4] == b'MThd'
    hlen = struct.unpack('>I', d[4:8])[0]
    _, ntrk, ppq = struct.unpack('>HHH', d[8:14])
    assert not ppq & 0x8000, 'SMPTE timing not supported'
    i = 8 + hlen
    notes, metas, others = [], [], []   # notes: (start, dur, chan, note, vel)
    for _ in range(ntrk):
        assert d[i:i + 4] == b'MTrk'
        ln = struct.unpack('>I', d[i + 4:i + 8])[0]
        j, end, t, status = i + 8, i + 8 + ln, 0, 0
        pending = {}
        while j < end:
            dt, j = vlq_read(d, j)
            t += dt
            if d[j] & 0x80:
                status = d[j]
                j += 1
            if status == 0xFF:
                typ = d[j]
                ln2, j = vlq_read(d, j + 1)
                if typ == 0x51:
                    metas.append((t, bytes([0xFF, 0x51]) + vlq(ln2) + d[j:j + ln2]))
                j += ln2
                status = 0
                continue
            if status in (0xF0, 0xF7):
                ln2, j = vlq_read(d, j)
                j += ln2
                status = 0
                continue
            kind, ch = status & 0xF0, status & 0x0F
            n = 1 if kind in (0xC0, 0xD0) else 2
            a, b = d[j], d[j + 1] if n == 2 else 0
            j += n
            if kind == 0x90 and b > 0:
                pending.setdefault((ch, a), []).append((t, b))
            elif kind == 0x80 or (kind == 0x90 and b == 0):
                if pending.get((ch, a)):
                    s, v = pending[(ch, a)].pop(0)
                    notes.append((s, t - s, ch, a, v))
            elif kind in (0xC0, 0xB0) and t == 0:
                others.append((0, bytes([status, a]) + (bytes([b]) if n == 2 else b'')))
        i = end
    return ppq, notes, metas, others


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('dst')
    ap.add_argument('--body-bars', type=int)
    ap.add_argument('--ending-bars', type=int)
    ap.add_argument('--repeat-whole', type=int, help='play the whole piece N times')
    ap.add_argument('--overlap-ticks', type=int, default=0)
    ap.add_argument('--velocity-scale', type=float, default=1.0)
    ap.add_argument('--channel-velocity', default='',
                    help='per-channel scale overriding --velocity-scale, e.g. "1=0.75,4=0.45"')
    ap.add_argument('--beats-per-bar', type=int, default=4)
    ap.add_argument('--title', default='')
    a = ap.parse_args()

    ppq, notes, metas, others = read_midi(a.src)

    def placements(s):
        if a.repeat_whole:
            return [s + i * period for i in range(a.repeat_whole)]
        if s < B:                       # body: played twice
            return [s, s + second]
        if s < B + E:                   # first ending
            return [s]
        return [s + B]                  # second ending, after the repeated body

    if a.repeat_whole:
        # Pieces with a pickup end with a bar shortened by the pickup length:
        # round the music after the pickup up to whole bars.
        bar = ppq * a.beats_per_bar
        end = max(s + d for s, d, *_ in notes)
        period = -(-(end - a.overlap_ticks) // bar) * bar
    else:
        if a.body_bars is None or a.ending_bars is None:
            ap.error('give --body-bars and --ending-bars, or --repeat-whole')
        bar = ppq * a.beats_per_bar
        B, E = a.body_bars * bar, a.ending_bars * bar
        second = B + E           # where the second pass starts

    ch_scale = {}
    for item in filter(None, a.channel_velocity.split(',')):
        c, sc = item.split('=')
        ch_scale[int(c)] = float(sc)

    out = []
    for s, dur, ch, nt, v in notes:
        v = max(1, min(127, round(v * ch_scale.get(ch, a.velocity_scale))))
        for st in placements(s):
            out.append((st, 1, bytes([0x90 | ch, nt, v])))
            out.append((st + dur, 0, bytes([0x80 | ch, nt, 0])))
    for t, data in metas:
        out.append((t, -1, data))
    for t, data in others:
        out.append((t, -1, data))
    out.sort(key=lambda e: (e[0], e[1]))

    trk = bytearray()
    if a.title:
        tb = a.title.encode()
        trk += vlq(0) + b'\xff\x03' + vlq(len(tb)) + tb
    last = 0
    for t, _, data in out:
        trk += vlq(t - last) + data
        last = t
    trk += vlq(ppq) + b'\xff\x2f\x00'
    with open(a.dst, 'wb') as f:
        f.write(b'MThd' + struct.pack('>IHHH', 6, 0, 1, ppq))
        f.write(b'MTrk' + struct.pack('>I', len(trk)) + trk)
    print(f'{a.dst}: {len(notes)} notes in, {sum(1 for e in out if e[1] == 1)} notes out')


if __name__ == '__main__':
    main()
