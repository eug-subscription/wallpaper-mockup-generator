"""Settings' read-only facts (api/about.py): the live commit read from a mounted .git, and disk space."""

from api.about import commit, disk

SHA = "289edd3" + "0" * 33
OTHER = "5ffd5a3" + "1" * 33


def test_commit_from_a_loose_branch_ref(tmp_path):
    (tmp_path / "refs/heads").mkdir(parents=True)
    (tmp_path / "HEAD").write_text("ref: refs/heads/production\n")
    (tmp_path / "refs/heads/production").write_text(SHA + "\n")
    assert commit(tmp_path) == SHA


def test_commit_from_packed_refs(tmp_path):
    (tmp_path / "HEAD").write_text("ref: refs/heads/production\n")
    packed = f"# pack-refs with: peeled fully-peeled sorted\n{OTHER} refs/heads/main\n{SHA} refs/heads/production\n"
    (tmp_path / "packed-refs").write_text(packed)
    assert commit(tmp_path) == SHA


def test_commit_detached_missing_or_garbled(tmp_path):
    (tmp_path / "HEAD").write_text(SHA + "\n")
    assert commit(tmp_path) == SHA
    (tmp_path / "HEAD").write_text("ref: refs/heads/gone\n")
    assert commit(tmp_path) is None
    (tmp_path / "HEAD").write_text("not a sha\n")
    assert commit(tmp_path) is None
    assert commit(tmp_path / "nowhere") is None


def test_disk_counts_each_top_level_folder(tmp_path):
    (tmp_path / "renders/1").mkdir(parents=True)
    (tmp_path / "renders/1/a.jpg").write_bytes(b"x" * 300)
    (tmp_path / "renders/b.jpg").write_bytes(b"x" * 200)
    (tmp_path / "exports").mkdir()
    (tmp_path / "loose.txt").write_bytes(b"x")
    d = disk(tmp_path)
    assert d["folders"] == {"exports": 0, "renders": 500}
    assert d["total"] >= d["free"] > 0
