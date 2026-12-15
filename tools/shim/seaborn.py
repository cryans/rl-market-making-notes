"""Stub: the analysed repo's utils/evaluate.py imports seaborn for plotting only.

Anything actually CALLED raises, so this cannot quietly produce a fake result.
"""
def __getattr__(name):
    def _fail(*a, **k):
        raise RuntimeError(f"seaborn.{name}() is not available here (stub)")
    return _fail
