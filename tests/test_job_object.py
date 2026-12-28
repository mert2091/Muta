import subprocess
import sys
import time
import pytest

from muta.core.job_object import WindowsJobObject


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_job_object_kills_child_on_close():
    with WindowsJobObject() as job:
        assert job.active
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        assert job.assign_popen(proc)
        assert proc.poll() is None

    # Job closed -> OS must terminate the assigned child process promptly
    proc.wait(timeout=5)
    assert proc.returncode is not None
