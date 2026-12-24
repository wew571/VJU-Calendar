from contextlib import nullcontext
from copy import deepcopy
import pytest

from state import STATE, isolated_state


def test_solver_copy_never_leaks():
    before = deepcopy(STATE)
    for fail in (True, False):
        with pytest.raises(ValueError) if fail else nullcontext():
            with isolated_state() as work:
                STATE["data"] = {"sections": {}}
                STATE["bo_ghim"].add(999)
                assert work["bo_ghim"] == STATE["bo_ghim"]
                if fail:
                    raise ValueError
        assert STATE == before
