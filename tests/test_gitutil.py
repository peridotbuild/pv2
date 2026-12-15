"""Exercise branch and tag updates against a real local remote."""

import pytest
from git import Repo

from pv2.util import gitutil
from pv2.util.error import GitPushError


@pytest.mark.parametrize("with_tag", [True, False])
def test_overwrite_tag_preserves_concurrent_push(tmp_path, with_tag):
    remote = Repo.init(tmp_path / "remote", bare=True, initial_branch="r9")
    local = Repo.init(tmp_path / "import", initial_branch="r9")
    local.create_remote("origin", remote.git_dir)
    local.index.commit("initial")
    gitutil.push(local, local.create_tag("pkg"))
    other = Repo.clone_from(remote.git_dir, tmp_path / "other")

    updated = local.index.commit("reimport")
    gitutil.push(local, local.create_tag("pkg", force=True), force=True)
    assert remote.tags.pkg.commit == remote.head.commit == updated

    other.index.commit("stale import")
    tag = other.create_tag("pkg", force=True) if with_tag else None
    with pytest.raises(GitPushError):
        gitutil.push(other, tag, force=True)
    assert remote.tags.pkg.commit == remote.head.commit == updated


def test_tag_rejection_keeps_branch_unchanged(tmp_path):
    remote = Repo.init(tmp_path / "remote", bare=True, initial_branch="r9")
    local = Repo.init(tmp_path / "local", initial_branch="r9")
    local.create_remote("origin", remote.git_dir)
    original = local.index.commit("initial")
    gitutil.push(local)
    hook = tmp_path / "remote/hooks/update"
    hook.write_text('#!/bin/sh\ncase "$1" in refs/tags/*) exit 1 ;; esac\n')
    hook.chmod(0o700)

    local.index.commit("new version")
    with pytest.raises(GitPushError):
        gitutil.push(local, local.create_tag("pkg"), force=True)
    assert remote.head.commit == original
    assert not remote.tags
