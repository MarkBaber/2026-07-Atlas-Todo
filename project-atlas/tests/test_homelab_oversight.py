import httpx
import pytest
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app
from backend.services import homelab
from backend.services.homelab import SimGitLab, app_work, parse_task_id


@pytest.fixture(autouse=True)
def _fresh_cache():
    homelab.clear_work_cache()
    yield
    homelab.clear_work_cache()


MANIFEST = """
[[task]]
id = "A-1"
title = "One"
status = "done"
[[task]]
id = "A-2"
title = "Two"
status = "review"
depends = ["A-1"]
[[task]]
id = "A-3"
title = "Three"
status = "todo"
depends = ["A-1"]
[[task]]
id = "A-4"
title = "Four"
status = "todo"
depends = ["A-2"]
[[task]]
id = "A-5"
title = "Five"
status = "todo"
[[task]]
id = "A-6"
title = "Six"
status = "blocked"
"""


def mr(iid, title, branch, pipeline="success"):
    return {"iid": iid, "title": title, "web_url": f"http://gl/{iid}",
            "source_branch": branch, "head_pipeline": {"status": pipeline} if pipeline else None}


def test_open_mrs_with_pipeline_and_task_ids():
    gl = SimGitLab(mrs=[
        mr(1, "Whatever", "task/HLN-05-06-batch", "running"),
        mr(2, "[HLN][HL-09] Title id", "feature/x", "failed"),
        mr(3, "No id", "docs/x", None),
    ], manifest=MANIFEST)
    work = app_work(gl, "grp/a")
    got = [(m["iid"], m["task_id"], m["pipeline_status"]) for m in work["open_mrs"]]
    assert got == [(1, "HLN-05", "running"), (2, "HL-09", "failed"), (3, None, None)]
    assert parse_task_id("task/HL-05-x", "[A][B-1] t") == "HL-05"


class DirGitLab(SimGitLab):
    def __init__(self, files):
        super().__init__(mrs=[], manifest=None)
        self.files = files

    def raw_file(self, project, path, ref="main"):
        return self.files.get(path)

    def tree_files(self, project, path, ref="main"):
        names = [("_meta.toml", "blob"), ("archive", "tree"), ("a.toml", "blob"), ("b.toml", "blob")]
        return [{"name": n, "type": t} for n, t in names]


def check_counts(work):
    assert work["tasks"] == {"todo": 3, "doing": 0, "review": 1, "blocked": 1, "done": 1}
    assert [n["id"] for n in work["next"]] == ["A-3", "A-5"]


def test_counts_and_next_from_tasks_toml():
    check_counts(app_work(SimGitLab(mrs=[], manifest=MANIFEST), "p"))


def test_counts_and_next_from_tasks_directory():
    head, tail = MANIFEST.split('[[task]]\nid = "A-3"')
    files = {
        "tasks/_meta.toml": '[[task]]\nid = "BAD"\nstatus = "todo"\n',
        "tasks/a.toml": head,
        "tasks/b.toml": '[[task]]\nid = "A-3"' + tail,
    }
    check_counts(app_work(DirGitLab(files), "p"))


def test_next_is_capped_at_three():
    body = "".join(f'[[task]]\nid = "T{i}"\ntitle = "t"\nstatus = "todo"\n' for i in range(6))
    work = app_work(SimGitLab(mrs=[], manifest=body), "p")
    assert len(work["next"]) == 3


class BoomGitLab(SimGitLab):
    def open_merge_requests(self, project):
        raise httpx.ConnectError("down")


def test_gitlab_error_gives_null_work_and_api_200(tmp_path):
    toml = tmp_path / "apps.toml"
    toml.write_text('[host]\ndomain = "x"\n[apps.a]\ngitlab = "g/a"\nport = 1\n')
    settings = Settings(HOMELAB_APPS_TOML=str(toml), HOMELAB_STATE_DIR=str(tmp_path),
                        GITLAB_TOKEN="", _env_file=None)
    app = create_app(settings)
    app.state.gitlab = BoomGitLab()
    r = TestClient(app).get("/api/apps")
    assert r.status_code == 200
    assert r.json()[0]["work"] is None


def test_work_is_cached_for_60s(monkeypatch):
    gl = SimGitLab(mrs=[], manifest=MANIFEST)
    calls = []
    orig = gl.open_merge_requests
    gl.open_merge_requests = lambda p: calls.append(p) or orig(p)
    now = [100.0]
    monkeypatch.setattr(homelab.time, "monotonic", lambda: now[0])
    app_work(gl, "p")
    now[0] += 59
    app_work(gl, "p")
    assert len(calls) == 1
    now[0] += 2
    app_work(gl, "p")
    assert len(calls) == 2
