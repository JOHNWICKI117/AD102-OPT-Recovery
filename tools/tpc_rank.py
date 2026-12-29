"""Predict the order of (logical group, local TPC) using active masks alone."""


def enabled(mask):
    if type(mask) is not int or not 0 < mask < (1 << 16):
        raise ValueError('expected a positive 16-bit active mask')
    return [p for p in range(mask.bit_length()) if mask & (1 << p)]


def predict(masks):
    """Assume local rank increases with active bit and groups break equal-bit ties."""
    if not 1 <= len(masks) <= 16:
        raise ValueError('unsupported number of groups')
    rows = [(p % 2, p, g, k) for g,mask in enumerate(masks)
            for k,p in enumerate(enabled(mask))]
    return [[g,k] for parity,p,g,k in sorted(rows)]
