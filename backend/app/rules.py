def out_of_range(value, low, high):
    return (low is not None and value < low) or (high is not None and value > high)


def trend(values):
    """Expects values ordered oldest to newest."""
    if len(values) < 3:
        return None
    a, b, c = values[-3:]
    if a < b < c:
        return "rising"
    if a > b > c:
        return "falling"
    return None