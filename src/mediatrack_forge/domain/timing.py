"""Exact stream clocks. Convert absolute instants only at the destination boundary."""

import re
from dataclasses import dataclass
from fractions import Fraction


def rational(text: str | None) -> Fraction:
    """Parse a positive, bounded ffprobe rational without float conversion."""
    if not text or not re.fullmatch(r"[1-9]\d{0,9}/[1-9]\d{0,9}", text):
        raise ValueError("Invalid media clock.")
    return Fraction(text)


def rescale(units: int, ratio: Fraction) -> int:
    """Nearest tick, with exact positive halfway cases rounded up."""
    if units < 0 or ratio <= 0:
        raise ValueError("Invalid media instant.")
    return (2 * units * ratio.numerator + ratio.denominator) // (2 * ratio.denominator)


@dataclass(frozen=True)
class VideoClock:
    """A constant-rate source where each slot spans whole source ticks."""

    rate: Fraction
    tick: Fraction

    @classmethod
    def parse(cls, rate: str | None, tick: str | None) -> "VideoClock":
        """Create a clock from ffprobe rationals.

        Raises:
            ValueError: If a frame does not last a whole number of ticks.
        """
        clock = cls(rational(rate), rational(tick))
        if (clock.interval / clock.tick).denominator != 1:
            raise ValueError("Video slots do not align with the source clock.")
        return clock

    @property
    def interval(self) -> Fraction:
        """Return the duration of a frame, in seconds."""
        return 1 / self.rate

    @property
    def step(self) -> int:
        """Return the duration of a frame, in clock ticks."""
        return int(self.interval / self.tick)
