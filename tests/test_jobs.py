import pytest
from creator_studio.jobs import folder_for

def test_job_path_guard():
    for job_id in ("../secret","a"*31,"g"*32):
        with pytest.raises(ValueError):
            folder_for(job_id)
