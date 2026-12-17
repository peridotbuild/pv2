from pathlib import Path

import pytest

from pv2.importer.operation import Import
from pv2.srpmproc.rpm import RpmImport


@pytest.mark.parametrize('preconvert', [False, True])
def test_rocky_git_paths_preserve_rpm_metadata_name(tmp_path, monkeypatch, preconvert):
    name = 'compat-sap-c++-10'
    importer = RpmImport(
        package=name, release='8', source_git_host='git.rockylinux.org',
        dest_git_host='git.rockylinux.org:22220', source_org='staging/src-rhel/rpms',
        dest_org='staging/rpms', patch_org='staging/patch', preconv_names=preconvert,
    )
    monkeypatch.setattr(RpmImport, 'source_clone_path', str(tmp_path))
    metadata = tmp_path / f'.{name}.metadata'
    metadata.touch()

    assert importer.rpm_name == name
    assert Path(importer.get_metafile()) == metadata
    assert importer.source_git_url.endswith('/staging/src-rhel/rpms/compat-sap-cplusplus-10.git')
    assert importer.dest_git_url.endswith('/staging/rpms/compat-sap-cplusplus-10.git')
    assert importer.dest_patch_git_url.endswith('/staging/patch/compat-sap-cplusplus-10.git')
    assert importer.build_git_url('https', None, 'example.org', 'rpms', name).endswith(f'/{name}.git')


def test_parse_patched_tag():
    assert Import.parse_git_tag('patched/r9-beta/bash-5.1.8-9.el9') == (
        'patched/r9-beta/', 'bash', '5.1.8', '9', '.el9',
    )


def test_parse_import_tags_with_plus_signs():
    assert Import.parse_git_tag('imports/c8/compat-sap-c++-10-10.2.1-1.2.el8') == (
        'imports/c8/', 'compat-sap-c++-10', '10.2.1', '1.2', '.el8',
    )
    assert Import.parse_module_git_tag('imports/c8-stream-10/compat-sap-c++-10-10.2.1-1.2.module+el8+123+abcd') == (
        'imports/c8-stream-10/', 'compat-sap-c++-10', '10.2.1', '1.2', '.module+el8+123+abcd',
    )
