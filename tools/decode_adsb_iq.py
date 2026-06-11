import argparse
from collections import Counter

import numpy as np


POLY = 0x1FFF409
CHARSET = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ#####_###############0123456789######"
SYNDROMES = {}


def bits_to_int(bits):
    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)
    return value


def crc_modes(bits):
    poly_bits = [int(bit) for bit in f"{POLY:025b}"]
    work = [int(bit) for bit in bits]
    for i in range(len(work) - 24):
        if work[i]:
            for j, poly_bit in enumerate(poly_bits):
                work[i + j] ^= poly_bit
    return bits_to_int(work[-24:])


def hex_from_bits(bits):
    value = bits_to_int(bits)
    return f"{value:0{len(bits) // 4}X}"


def one_bit_syndromes(nbits):
    if nbits not in SYNDROMES:
        table = {}
        for bit_index in range(nbits):
            probe = np.zeros(nbits, dtype=np.uint8)
            probe[bit_index] = 1
            table[crc_modes(probe)] = bit_index
        SYNDROMES[nbits] = table
    return SYNDROMES[nbits]


def correct_single_bit(bits, syndrome):
    bit_index = one_bit_syndromes(len(bits)).get(syndrome)
    if bit_index is None:
        return None
    corrected = bits.copy()
    corrected[bit_index] ^= 1
    return corrected, bit_index


def decode_callsign(me_bits):
    if bits_to_int(me_bits[:5]) not in range(1, 5):
        return None
    chars = []
    for i in range(8):
        code = bits_to_int(me_bits[8 + i * 6 : 14 + i * 6])
        chars.append(CHARSET[code] if code < len(CHARSET) else "#")
    return "".join(chars).replace("_", " ").strip()


def describe_df17(bits):
    icao = f"{bits_to_int(bits[8:32]):06X}"
    me = bits[32:88]
    type_code = bits_to_int(me[:5])
    desc = f"DF17 ADS-B ICAO={icao} TC={type_code}"
    callsign = decode_callsign(me)
    if callsign:
        desc += f" callsign={callsign}"
    return desc


def window_mean(mag, start, width):
    return mag[start : start + width].mean()


def looks_like_preamble(mag, i, spu, threshold):
    # ADS-B preamble pulses at 0.0, 1.0, 3.5, and 4.5 us.
    width = max(1, int(round(0.30 * spu)))
    high_offsets = [0.0, 1.0, 3.5, 4.5]
    low_offsets = [0.5, 1.5, 2.0, 2.5, 3.0, 4.0]
    highs = [window_mean(mag, i + int(round(o * spu)), width) for o in high_offsets]
    lows = [window_mean(mag, i + int(round(o * spu)), width) for o in low_offsets]
    high_floor = max(threshold, np.percentile(mag[i : i + int(8 * spu)], 75) * 1.15)
    return min(highs) > high_floor and min(highs) > max(lows) * 1.35


def decode_at(mag, i, spu, offset=0):
    start = i + int(round(8.0 * spu)) + offset
    half = max(1, int(round(0.45 * spu)))
    bits = []
    confidence = []
    for bit_index in range(112):
        base = start + int(round(bit_index * spu))
        left = window_mean(mag, base, half)
        right = window_mean(mag, base + half, half)
        bits.append(1 if left > right else 0)
        confidence.append(abs(left - right) / max(left, right, 1.0))
    return np.array(bits, dtype=np.uint8), float(np.mean(confidence))


def find_preamble_starts(mag, limit, spu, threshold, chunk_size=2_000_000):
    offsets_high = [int(round(o * spu)) for o in (0.0, 1.0, 3.5, 4.5)]
    offsets_low = [int(round(o * spu)) for o in (0.5, 1.5, 2.0, 2.5, 3.0, 4.0)]
    starts = []
    for chunk_start in range(0, limit, chunk_size):
        chunk_end = min(limit, chunk_start + chunk_size)
        hi = np.minimum.reduce([mag[chunk_start + o : chunk_end + o] for o in offsets_high])
        lo = np.maximum.reduce([mag[chunk_start + o : chunk_end + o] for o in offsets_low])
        candidate = (hi > threshold) & (hi > lo * 1.35)
        found = np.flatnonzero(candidate)
        if found.size:
            starts.append(found + chunk_start)
    if not starts:
        return np.array([], dtype=np.int64)
    return np.concatenate(starts)


def scan_raw(raw, sample_rate, max_frames=50, debug=False):
    if raw.size < 2:
        return []
    iq = raw.reshape((-1, 2)).astype(np.int16)
    mag = (iq[:, 0] * iq[:, 0] + iq[:, 1] * iq[:, 1]).astype(np.float32)
    spu = sample_rate / 1_000_000.0
    noise = np.median(mag)
    threshold = noise + 8.0 * np.median(np.abs(mag - noise))
    span = int(round((8 + 112) * spu)) + 2
    frames = []
    seen = set()
    preambles = 0
    mode_s = Counter()
    limit = mag.size - span
    starts = find_preamble_starts(mag, limit, spu, threshold)
    for i in starts:
        i = int(i)
        if looks_like_preamble(mag, i, spu, threshold):
            preambles += 1
            best_df = None
            for offset in range(-int(spu), int(spu) + 1):
                bits, confidence = decode_at(mag, i, spu, offset)
                df = bits_to_int(bits[:5])
                best_df = df if best_df is None else best_df
                crc = crc_modes(bits)
                corrected_at = None
                if df in (17, 18) and crc != 0:
                    fixed = correct_single_bit(bits, crc)
                    if fixed is not None:
                        bits, corrected_at = fixed
                        crc = 0
                if df in (17, 18) and crc == 0:
                    msg = hex_from_bits(bits)
                    if msg not in seen:
                        seen.add(msg)
                        frames.append((i / sample_rate, confidence, corrected_at, msg, describe_df17(bits)))
                        if len(frames) >= max_frames:
                            break
                    i += int(round(120 * spu))
                    break
            if len(frames) >= max_frames:
                break
            if best_df is not None:
                mode_s[best_df] += 1
    if debug:
        print(f"candidate_starts={len(starts)}")
        print(f"noise={noise:.1f} threshold={threshold:.1f} preamble_candidates={preambles}")
        if mode_s:
            print("candidate_df_counts:", ", ".join(f"DF{df}={count}" for df, count in mode_s.most_common(10)))
    return frames


def scan(path, sample_rate, max_frames, debug=False):
    raw = np.fromfile(path, dtype=np.int8)
    return scan_raw(raw, sample_rate, max_frames, debug)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--sample-rate", type=float, default=10_000_000)
    parser.add_argument("--max-frames", type=int, default=20)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    frames = scan(args.path, args.sample_rate, args.max_frames, args.debug)
    if not frames:
        print("No CRC-valid DF17/DF18 ADS-B frames found.")
        return

    icaos = Counter()
    for timestamp, confidence, corrected_at, msg, desc in frames:
        icaos[desc.split("ICAO=", 1)[1].split(" ", 1)[0]] += 1
        correction = f" corrected_bit={corrected_at}" if corrected_at is not None else ""
        print(f"{timestamp:8.4f}s conf={confidence:.2f}{correction} {msg}  {desc}")
    print()
    print("Aircraft seen:", ", ".join(f"{icao}({count})" for icao, count in icaos.items()))


if __name__ == "__main__":
    main()
