"""Reimport the same source through real local Git repositories."""

from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from git import Repo

from pv2.srpmproc import editor
from pv2.srpmproc.rpm import RpmImport


SPEC = """Name: example
Version: 1
Release: 1.el9
Summary: Test
License: MIT
%description
Test
%files
%changelog
* Mon Dec 14 2026 Upstream <upstream@example.org> - 1-1.el9
- Original
"""
PATCH = """patch:
  - spec_changelog:
      - name: Release Engineering
        email: releng@example.org
        line: ["{}"]
"""


def test_reimport_keeps_tag_only_for_generated_dates(tmp_path, monkeypatch):
    monkeypatch.setenv('TMPDIR', str(tmp_path))
    source = Repo.init(tmp_path / 'src', initial_branch='c9')
    patches = Repo.init(tmp_path / 'patch', initial_branch='main')
    dest = Repo.init(tmp_path / 'dist', initial_branch='r9', bare=True)

    def update(repo, name, text):
        path = Path(repo.working_dir) / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
        repo.index.add([name])
        repo.index.commit(name)

    update(source, '.example.metadata', '')
    update(source, 'SPECS/example.spec', SPEC)
    update(patches, 'main.yml', PATCH.format('Common'))
    update(patches, 'r9.yml', PATCH.format('Rocky 9'))

    def run(day):
        importer = RpmImport('example', '9', 'src', 'dist', source_branch='c9',
                             dest_branch='r9', overwrite_tags=True)
        importer.source_git_url = source.git_dir
        importer.dest_patch_git_url = patches.git_dir
        importer.dest_git_url = dest.git_dir
        with patch.object(editor, 'datetime') as clock:
            clock.datetime.today.return_value = datetime(2026, 12, day)
            result = importer.srpmproc_import()
        commit = dest.head.commit
        assert result['branch_commits']['r9'] == commit.hexsha
        assert dest.tags[0].commit == commit
        return commit

    first = run(17)
    spec = (first.tree / 'SPECS/example.spec').data_stream.read()
    assert spec.count(b'* Thu Dec 17 2026 Release Engineering') == 2
    tag = dest.tags[0].object
    assert run(18) == first
    assert dest.tags[0].object == tag

    update(patches, 'r9.yml', PATCH.format('Revised'))
    revised = run(18)
    assert revised != first
    assert b'Revised' in (revised.tree / 'SPECS/example.spec').data_stream.read()

    update(source, 'SPECS/example.spec', SPEC.replace('Mon Dec 14', 'Tue Dec 15'))
    upstream = run(19)
    assert upstream != revised

    (tmp_path / 'src/SPECS/example.spec').chmod(0o755)
    source.index.add(['SPECS/example.spec'])
    source.index.commit('Change file mode')
    executable = run(20)
    assert executable != upstream

    update(source, 'SOURCES/fix.patch', 'New patch')
    assert run(21) != executable
