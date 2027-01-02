"""The comparison behind the test overlap review (scripts/lang/test_overlap.py)."""


def overlaps(ran, new):
    """For each new test: the other tests that run everything it runs.

    Args:
        ran: By test, as (class or file, name), what of the production code it ran.
        new: The tests added by the change.

    Returns:
        By new test, a sorted list of the tests covering it; None for a test that ran nothing.
    """
    result = {}
    for test in sorted(new):
        mine = ran.get(test)
        if not mine:
            result[test] = None
            continue
        result[test] = sorted(other for other, theirs in ran.items() if other != test and mine <= theirs)
    return result


def describe(result, unit):
    """One line per new test; `unit` names what was measured, for example line or branch."""
    lines = []
    for test, others in result.items():
        name = ".".join(test)
        if others is None:
            lines.append(f"{name}: runs no production code (or is not measured per test)")
        elif others:
            covering = ", ".join(".".join(other) for other in others[:5])
            lines.append(f"{name}: every {unit} it runs is also covered by {covering}")
        else:
            lines.append(f"{name}: runs code no single other test runs")
    return lines
