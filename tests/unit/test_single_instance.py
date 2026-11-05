import os

import pytest

from shilex.app import single_instance


def test_second_copy_is_refused_and_told_who_runs(tmp_path):
    first = single_instance.acquire(tmp_path)
    with pytest.raises(single_instance.AlreadyRunning) as info:
        single_instance.acquire(tmp_path)
    assert info.value.pid == os.getpid()
    first.close()  # the first copy exits
    single_instance.acquire(tmp_path).close()  # now a new copy may start
