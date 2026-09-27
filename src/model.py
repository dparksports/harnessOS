"""The model seam. CannedModel is a deterministic offline model for Milestone 0.
A real (API-backed) model replaces this class behind the same turn() interface —
that swap is the one-line change run.py makes in v0.2.
"""


class CannedModel:
    def __init__(self, steps):
        self.steps = steps

    def turn(self, index, context):
        """Return the step for turn `index`; context carries goal + journal tail."""
        if index >= len(self.steps):
            return {"kind": "final", "answer": "script exhausted"}
        return self.steps[index]
