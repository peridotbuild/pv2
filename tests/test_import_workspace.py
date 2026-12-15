"""Concurrent imports must never clean up one another's files."""

from pathlib import Path

import pytest

from pv2.srpmproc.module import ModuleImport
from pv2.srpmproc.rpm import RpmImport


@pytest.mark.parametrize("module", [False, True])
def test_failed_import_cleans_only_its_own_workspace(tmp_path, monkeypatch, module):
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    options = dict(release="9", source_git_host="source", dest_git_host="dest")

    def importer():
        if module:
            return ModuleImport("php", "8.4", **options)
        return RpmImport("php", **options)

    first, second = importer(), importer()
    source = Path(first.source_clone_path)
    other = Path(second.source_clone_path)
    assert source.parent != other.parent
    assert other.parent.parent == tmp_path
    assert other.parent.stat().st_mode & 0o777 == 0o700
    source.mkdir()
    (source / "keep").touch()

    def fail():
        for path in (other, second.dest_clone_path, second.dest_patch_clone_path):
            Path(path).mkdir()
        raise SystemExit(2)

    monkeypatch.setattr(second.git, "clone_source_module" if module else "clone_source", fail)
    with pytest.raises(SystemExit) as exc:
        second.srpmproc_import()
    assert exc.value.code == 2
    assert not other.parent.exists()
    assert (source / "keep").exists()
    first.cleanup_clones()
