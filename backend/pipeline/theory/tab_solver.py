"""Viterbi Dynamic Programming fretboard solver for 6-string Guitar and 4-string Bass TAB."""
from __future__ import annotations

from collections import defaultdict
from itertools import product

from backend.models import TimelineNote

# Standard tunings ordered from String 1 (highest) to String N (lowest)
GUITAR_STD_TUNING: tuple[int, ...] = (64, 59, 55, 50, 45, 40)  # E4, B3, G3, D3, A2, E2
BASS_STD_TUNING: tuple[int, ...] = (43, 38, 33, 28)            # G2, D2, A1, E1


def _candidate_positions(pitch: int, tuning_midi: tuple[int, ...], max_fret: int) -> list[tuple[int, int]]:
    """Return all feasible (string_1_based, fret) pairs for a MIDI pitch."""
    out: list[tuple[int, int]] = []
    for idx, open_midi in enumerate(tuning_midi, start=1):
        fret = pitch - open_midi
        if 0 <= fret <= max_fret:
            out.append((idx, fret))
    if not out:
        # Clamp pitch into instrument range by octave shift if slightly outside
        lo, hi = min(tuning_midi), max(tuning_midi) + max_fret
        p = pitch
        while p < lo:
            p += 12
        while p > hi:
            p -= 12
        for idx, open_midi in enumerate(tuning_midi, start=1):
            fret = p - open_midi
            if 0 <= fret <= max_fret:
                out.append((idx, fret))
    if not out:
        out.append((len(tuning_midi), 0))
    return out


def _chord_candidates(chord: list[TimelineNote], tuning_midi: tuple[int, ...], max_fret: int) -> list[tuple[tuple[int, int], ...]]:
    """Enumerate valid non-colliding string/fret assignments for simultaneous notes (capped for speed)."""
    n_strings = len(tuning_midi)
    # Keep at most n_strings highest-velocity notes if dense
    per_note = [_candidate_positions(n.pitch, tuning_midi, max_fret) for n in chord[:n_strings]]
    valid: list[tuple[tuple[int, int], ...]] = []
    for combo in product(*per_note):
        strings = [s for s, _ in combo]
        if len(set(strings)) == len(strings):
            valid.append(combo)
            if len(valid) >= 48:
                break
    if not valid:
        # Relax collision constraint only if impossible
        used: set[int] = set()
        fallback: list[tuple[int, int]] = []
        for cands in per_note:
            pick = next((c for c in cands if c[0] not in used), cands[0])
            used.add(pick[0])
            fallback.append(pick)
        valid.append(tuple(fallback))
    return valid


def _state_cost(combo: tuple[tuple[int, int], ...]) -> tuple[float, float]:
    """Return (intrinsic_cost, hand_center_fret)."""
    non_open = [f for _, f in combo if f > 0]
    if not non_open:
        return 0.0, 0.0
    span = max(non_open) - min(non_open)
    mean_f = sum(non_open) / len(non_open)
    cost = 2.8 * max(0, span - 4) + 0.18 * mean_f + 0.05 * span
    return cost, mean_f


def solve_frets(notes: list[TimelineNote], tuning_midi: tuple[int, ...], max_fret: int = 20) -> list[TimelineNote]:
    """Assign optimal (string, fret) to every note via Viterbi DP minimizing fret span and position jumps."""
    if not notes:
        return []
    ordered = sorted(notes, key=lambda n: (n.start_beat, n.pitch))
    groups: dict[float, list[TimelineNote]] = defaultdict(list)
    for n in ordered:
        groups[round(n.start_beat, 3)].append(n)
    beats = sorted(groups.keys())

    # Build candidate states per beat
    all_states: list[list[tuple[tuple[int, int], ...]]] = []
    state_meta: list[list[tuple[float, float]]] = []
    for b in beats:
        chord = groups[b]
        cands = _chord_candidates(chord, tuning_midi, max_fret)
        all_states.append(cands)
        state_meta.append([_state_cost(c) for c in cands])

    # Viterbi forward pass
    dp: list[list[float]] = []
    back: list[list[int]] = []
    dp.append([m[0] for m in state_meta[0]])
    back.append([-1] * len(state_meta[0]))

    for t in range(1, len(beats)):
        cur_dp: list[float] = []
        cur_back: list[int] = []
        for s_idx, (base_c, center) in enumerate(state_meta[t]):
            best_val = 1e12
            best_prev = 0
            for p_idx, (_, prev_center) in enumerate(state_meta[t - 1]):
                jump = 0.0 if (center == 0.0 or prev_center == 0.0) else abs(center - prev_center)
                val = dp[t - 1][p_idx] + base_c + 1.15 * jump
                if val < best_val:
                    best_val = val
                    best_prev = p_idx
            cur_dp.append(best_val)
            cur_back.append(best_prev)
        dp.append(cur_dp)
        back.append(cur_back)

    # Backtrack best path
    best_last = min(range(len(dp[-1])), key=lambda i: dp[-1][i])
    path = [0] * len(beats)
    cur = best_last
    for t in range(len(beats) - 1, -1, -1):
        path[t] = cur
        cur = back[t][cur] if t > 0 else 0

    n_strings = len(tuning_midi)
    for t, b in enumerate(beats):
        chord = groups[b]
        chosen = all_states[t][path[t]]
        for idx, note in enumerate(chord):
            if idx < len(chosen):
                note.string, note.fret = chosen[idx]
            else:
                # Extra dense note fallback
                cands = _candidate_positions(note.pitch, tuning_midi, max_fret)
                note.string, note.fret = cands[0]

    return ordered
