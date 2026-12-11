"""Measured cut rhythm of the two reference channels (1.7).

Numbers come from screen captures of the real videos, not from memory:
  * Pinicore - "3 Animals That Hurt Themselves To Survive" (52.4 s): 28 cuts, mean frame-to-frame motion 4.15,
    a burst of ten 0.5 s punch cuts between 5.0 s and 11.2 s, then holds of 4 s and two long holds of 7.6 s.
  * Mack Space - "He Flew a Lawn Chair 3 Miles Up" (67.6 s): 9 cuts, median shot 2.6 s, mean motion 2.48,
    one continuous animated take of 30 s and another of 16 s where the camera moves instead of cutting.

The edit uses this to check that the assembled timeline actually has the rhythm of the channel it imitates.
"""

PROFILES = {
    'pinicore': {'cuts_per_min': (24, 40), 'median_shot': 1.9, 'punch_min': 0.5, 'motion': 4.15,
                 'label_fa': 'پینیکور: کات تند، پانچ‌کات‌های نیم‌ثانیه‌ای در بخش فهرست'},
    'mack': {'cuts_per_min': (6, 14), 'median_shot': 2.6, 'punch_min': 0.6, 'motion': 2.48,
             'label_fa': 'مک‌اسپیس: تیکه‌های بلند و متحرک، دوربین به‌جای کات حرکت می‌کند'},
}
DEFAULT = 'pinicore'


def get(name):
    return PROFILES.get(str(name or DEFAULT).strip().lower(), PROFILES[DEFAULT])


def split_seconds(name):
    """longest piece the edit may leave between two cuts, in seconds"""
    return 2.0 if str(name or DEFAULT).strip().lower() != 'mack' else 4.5


def check(name, cuts, seconds):
    """(ok, warn, text) for a timeline with `cuts` cuts over `seconds`"""
    p = get(name)
    try:
        seconds = float(seconds or 0)
    except (TypeError, ValueError):
        seconds = 0
    if seconds <= 0:
        return False, False, 'مدت تدوین معلوم نیست'
    per_min = cuts * 60.0 / seconds
    lo, hi = p['cuts_per_min']
    text = '%d کات در %.0f ثانیه (%.0f در دقیقه؛ هدف %d–%d)' % (cuts, seconds, per_min, lo, hi)
    if lo <= per_min <= hi:
        return True, False, text
    if per_min >= lo * 0.75 and per_min <= hi * 1.25:
        return False, True, text
    return False, False, text
