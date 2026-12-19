"""Dynamic Programming piano left/right hand splitter around C4 (MIDI 60)."""
from __future__ import annotations

from collections import defaultdict
from backend.models import TimelineNote


def split_piano_hands(notes: list[TimelineNote]) -> list[TimelineNote]:
    """Assign hand='right'|'left' to each piano note minimizing cross-hand leaps and span > 12 semitones."""
    if not notes:
        return []
    ordered = sorted(notes, key=lambda n: (n.start_beat, n.pitch))
    # Group simultaneous onsets
    groups: dict[float, list[TimelineNote]] = defaultdict(list)
    for n in ordered:
        groups[round(n.start_beat, 3)].append(n)

    right_center = 67.0  # G4
    left_center = 50.0   # D3

    for beat in sorted(groups.keys()):
        chord = sorted(groups[beat], key=lambda x: x.pitch)
        if len(chord) == 1:
            n = chord[0]
            # Favor continuity with previous hand center + natural C4 split
            cost_r = abs(n.pitch - right_center) + (8.0 if n.pitch < 55 else 0.0)
            cost_l = abs(n.pitch - left_center) + (8.0 if n.pitch > 64 else 0.0)
            if cost_r <= cost_l:
                n.hand = "right"
                right_center = 0.65 * right_center + 0.35 * n.pitch
            else:
                n.hand = "left"
                left_center = 0.65 * left_center + 0.35 * n.pitch
        else:
            # Find split index k (0..len(chord)): chord[:k] -> left, chord[k:] -> right
            best_cost = 1e9
            best_k = 0
            for k in range(len(chord) + 1):
                left_part = chord[:k]
                right_part = chord[k:]
                cost = 0.0
                if left_part:
                    l_span = left_part[-1].pitch - left_part[0].pitch
                    cost += max(0, l_span - 12) * 12.0 + sum(abs(x.pitch - left_center) * 0.65 for x in left_part)
                    cost += sum(max(0, x.pitch - 63) * 3.5 for x in left_part)
                if right_part:
                    r_span = right_part[-1].pitch - right_part[0].pitch
                    cost += max(0, r_span - 12) * 12.0 + sum(abs(x.pitch - right_center) * 0.65 for x in right_part)
                    cost += sum(max(0, 57 - x.pitch) * 3.5 for x in right_part)
                if cost < best_cost:
                    best_cost = cost
                    best_k = k
            for x in chord[:best_k]:
                x.hand = "left"
            for x in chord[best_k:]:
                x.hand = "right"
            if chord[:best_k]:
                left_center = 0.65 * left_center + 0.35 * (sum(x.pitch for x in chord[:best_k]) / best_k)
            if chord[best_k:]:
                right_center = 0.65 * right_center + 0.35 * (sum(x.pitch for x in chord[best_k:]) / (len(chord) - best_k))

    return ordered
