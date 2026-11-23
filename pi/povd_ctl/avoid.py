"""rpm_avoid bands: parse, format, keep targets out of them."""


def parse(s):
    """'520-580, 900-950' -> [(520.0, 580.0), (900.0, 950.0)], sorted and merged. Raises ValueError."""
    out = []
    for part in str(s or '').replace(';', ',').split(','):
        part = part.strip()
        if not part:
            continue
        lo, hi = (float(x) for x in part.split('-'))
        if hi < lo:
            lo, hi = hi, lo
        out.append((lo, hi))
    out.sort()
    merged = []
    for lo, hi in out:
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(hi, merged[-1][1]))
        else:
            merged.append((lo, hi))
    return merged


def fmt(bands):
    return ','.join('%g-%g' % (round(lo), round(hi)) for lo, hi in bands)


def add(s, lo, hi):
    return fmt(parse('%s,%g-%g' % (s or '', lo, hi)))


def band_at(rpm, bands):
    for lo, hi in bands:
        if lo < rpm < hi:
            return (lo, hi)
    return None


def clear_target(target, bands):
    """A target inside a band moves to the nearer edge."""
    b = band_at(target, bands)
    if b is None:
        return target
    lo, hi = b
    return lo if target - lo <= hi - target else hi
