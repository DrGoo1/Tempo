"""
SD3 Default mapping (starter pack).

This is intentionally a *minimal* mapping table that you will expand to your full SD3 articulation set.
We keep semantic event labels stable and evolve the table without touching inference code.
"""

# MIDI channel for drums (0-based): channel 9 == MIDI channel 10
DRUM_CH = 9

# Core GM-ish anchors that SD3 supports (you can adjust to SD3 exact defaults)
SD3_NOTES = {
    "kick": 36,
    "snare_center": 38,
    "snare_rimshot": 40,
    "snare_sidestick": 37,
    "tom_low": 45,
    "tom_mid": 47,
    "tom_high": 50,
    "hihat_closed": 42,
    "hihat_open": 46,
    "hihat_pedal": 44,
    "ride_bow": 51,
    "ride_bell": 53,
    "crash": 49,
    "china": 52,
    "splash": 55,
}

# Hi-hat openness continuous controller
HH_CC = 4  # CC4 is standard for hi-hat
