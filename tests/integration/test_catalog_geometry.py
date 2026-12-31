"""Exercise the catalog benchmark's independent shape check without inference."""

import pytest

from tests.evaluation.run_catalog import CHECK, execute, score
from tests.integration.auth_support import integration_proxy


@pytest.mark.integration
def test_null_shape_fails_without_stopping_next_trial() -> None:
    """A failed construction must not prevent scoring a later valid solid."""
    with integration_proxy() as proxy:
        failures = [
            score(
                "part",
                ["create_box"],
                "DONE",
                "DONE",
                execute(proxy, CHECK + f"\n_result_=matches({shape},16,12,3)"),
            )
            for shape in ("Part.Shape()", "Part.makeBox(16,12,3)")
        ]
    assert failures == ["incorrect artifact or document state", ""]
