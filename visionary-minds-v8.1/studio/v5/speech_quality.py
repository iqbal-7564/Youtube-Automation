"""Conservative, dependency-free checks for continuous narration transcript matches.

ASR is imperfect: these metrics detect substantial omissions or extra speech, not
pronunciation quality or factual correctness. Keep preview timing separate.
"""
from math import isfinite

MIN_SHOT_COVERAGE = 0.70
MIN_TRANSCRIPT_PRECISION = 0.80


def verify_match(matched_indices, ranges, asr_words, expected_words, coverage_floor=0.88):
    if not isinstance(asr_words, int) or not isinstance(expected_words, int) or min(asr_words, expected_words) <= 0:
        raise RuntimeError("No ASR words or expected narration available for quality review")
    if not isfinite(coverage_floor) or not 0 < coverage_floor <= 1:
        raise ValueError("Invalid ASR coverage floor")
    matched = set(matched_indices)
    if any(type(i) is not int or not 0 <= i < expected_words for i in matched) or len(matched) > asr_words:
        raise ValueError("Invalid transcript match indices")
    coverage = len(matched) / expected_words
    precision = len(matched) / asr_words
    if coverage < coverage_floor:
        raise RuntimeError(f"Spoken-word match too low: {coverage:.1%}; review script/audio, transcription and pronunciation")
    if precision < MIN_TRANSCRIPT_PRECISION:
        raise RuntimeError(f"ASR transcript contains too much unmatched speech: {precision:.1%} matched; review narration")
    per_shot = []
    end = 0
    for index, (a, b) in enumerate(ranges, 1):
        if a != end or not a < b <= expected_words:
            raise ValueError("Invalid storyboard word ranges")
        ratio = sum(i in matched for i in range(a, b)) / (b - a)
        if ratio < MIN_SHOT_COVERAGE:
            raise RuntimeError(f"Shot {index} spoken-word match too low: {ratio:.1%}; review narration before publishing")
        per_shot.append(ratio)
        end = b
    if not per_shot or end != expected_words:
        raise ValueError("Storyboard word ranges do not cover the narration")
    return {"coverage": coverage, "transcript_precision": precision, "min_shot_coverage": min(per_shot), "asr_words": asr_words}
