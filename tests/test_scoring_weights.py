from __future__ import annotations

import math

import pytest

from jobhunter.core.domain.scoring import DEFAULT_WEIGHTS, InvalidWeights, score_job, validate_weights


@pytest.mark.parametrize("bad", [
    {"skills": -1}, {"skills": math.nan}, {"skills": math.inf}, {"skills": "tinggi"}, {"skills": True},
    {"skils": 1.0}, {k: 0 for k in DEFAULT_WEIGHTS},
])
def test_invalid_weights_rejected_with_actionable_message(job, profile, bad):
    with pytest.raises(InvalidWeights) as e:
        score_job(job, profile, bad)
    assert "scoring_weights" in str(e.value)


def test_unknown_key_message_lists_valid_keys():
    with pytest.raises(InvalidWeights, match="skills"):
        validate_weights({"typo": 1})


def test_valid_weights_work_and_total_stays_in_range(job, profile):
    for w in ({"skills": 100.0}, {"skills": 0.0, "title": 1.0}, {"location": 0.001}):
        assert 0 <= score_job(job, profile, w).total <= 100


def test_none_and_empty_use_defaults(job, profile):
    assert score_job(job, profile, None).total == score_job(job, profile, {}).total
