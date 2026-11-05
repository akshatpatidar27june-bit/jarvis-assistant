import random

from shilex.ai.supervisor import BackoffPolicy


def test_backoff_bounds_and_growth():
    policy = BackoffPolicy(base_s=1, factor=2, cap_s=30, offline_after=6, offline_retry_s=60)
    rng = random.Random(1)
    for attempt, ceiling in [(1, 1), (2, 2), (3, 4), (4, 8), (5, 16)]:
        for _ in range(50):
            d = policy.delay(attempt, rng)
            assert ceiling / 2 <= d <= ceiling
    for _ in range(50):
        assert 30 <= policy.delay(6, rng) <= 60


def test_backoff_capped():
    policy = BackoffPolicy(base_s=1, cap_s=10, offline_after=100)
    assert all(policy.delay(20, random.Random(i)) <= 10 for i in range(20))
