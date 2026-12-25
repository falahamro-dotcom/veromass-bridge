import os

import pytest

import jobs
import updater
import watch

JOB_A = "aaaaaaaa-0000-4000-8000-000000000001"
JOB_B = "bbbbbbbb-0000-4000-8000-000000000002"
WB = "cccccccc-0000-4000-8000-000000000003"


class _Stop(Exception):
    pass


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    """Runs the real watch loop for N polls with the API faked."""
    monkeypatch.setattr(jobs, "HINT_PATH", str(tmp_path / "hint.json"))
    monkeypatch.setattr(watch, "HEARTBEAT_PATH", str(tmp_path / "hb" / "watch.heartbeat"))
    monkeypatch.setattr(watch.log_server, "start_in_background", lambda d: None)
    monkeypatch.setattr(updater, "apply_update_if_available", lambda: None)
    monkeypatch.setattr(jobs.api_client, "get_workbench", lambda w, t: {"id": w, "name": "wb"})

    class B:
        dir = tmp_path / "incoming"
        commits = []
        refreshes = []
        waiting = [JOB_A, JOB_B]
        commit_error = None

        def job(self, job_id, token=None):
            return {"id": job_id, "mode": "targeted", "workbench_id": WB,
                    "status": "waiting_for_desktop"}

        def finish_run(self, name):
            d = self.dir / name
            d.mkdir(parents=True)
            (d / "aligned_features.xlsx").write_bytes(b"x")
            (d / ".ready").write_text("")
            return d

        def process_one(self, job_id, mode, xlsx, token, workbench_id=None):
            if self.commit_error:
                raise self.commit_error
            self.commits.append((os.path.basename(os.path.dirname(xlsx)), job_id, workbench_id))

        def token(self, force_refresh=False):
            self.refreshes.append(force_refresh)
            return "t"

        def poll(self, n=1):
            left = [n]

            def sleep(_):
                left[0] -= 1
                if not left[0]:
                    raise _Stop
            monkeypatch.setattr(watch.time, "sleep", sleep)
            with pytest.raises(_Stop):
                watch.run(str(self.dir), self.token, self.process_one)

    b = B()
    b.commits, b.refreshes = [], []
    monkeypatch.setattr(jobs.api_client, "get_job", lambda j, t: b.job(j))
    monkeypatch.setattr(jobs.api_client, "list_workbenches", lambda t: [{"id": WB, "name": "wb"}])
    monkeypatch.setattr(jobs.api_client, "list_jobs_for_workbench",
                        lambda w, t: [b.job(j) for j in b.waiting])
    return b


def test_two_launched_jobs_each_get_their_own_results(bridge):
    jobs.write_pending_hint(WB, JOB_A)
    jobs.write_pending_hint(WB, JOB_B)
    bridge.finish_run(JOB_A)
    bridge.poll()
    assert bridge.commits == [(JOB_A, JOB_A, WB)]
    assert jobs.peek_pending_hint() == (WB, JOB_B)  # B's hint is not A's to clear

    bridge.finish_run(JOB_B)
    bridge.poll()
    assert bridge.commits[1:] == [(JOB_B, JOB_B, WB)]
    assert jobs.peek_pending_hint() is None


def test_unresolvable_job_folder_never_falls_back_to_another_job(bridge, monkeypatch):
    def fail(job_id, token):
        raise RuntimeError("404: Job not found")
    monkeypatch.setattr(jobs.api_client, "get_job", fail)
    bridge.waiting = [JOB_B]  # exactly one other pending job: the old guess
    run_dir = bridge.finish_run(JOB_A)
    bridge.poll(2)
    assert bridge.commits == []
    assert (run_dir / ".ready").exists()  # kept for a later poll


def test_other_folder_names_still_use_the_hint(bridge):
    jobs.write_pending_hint(WB, JOB_A)
    bridge.finish_run("my run")
    bridge.poll()
    assert bridge.commits == [("my run", JOB_A, WB)]
    assert jobs.peek_pending_hint() is None


def test_other_folder_names_still_use_the_single_pending_job(bridge):
    bridge.waiting = [JOB_B]
    bridge.finish_run("my run")
    bridge.poll()
    assert bridge.commits == [("my run", JOB_B, WB)]


def test_other_folder_names_still_refuse_to_guess(bridge):
    run_dir = bridge.finish_run("my run")
    bridge.poll()
    assert bridge.commits == [] and (run_dir / ".ready").exists()
