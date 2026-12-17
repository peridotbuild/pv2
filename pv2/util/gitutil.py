# -*-:python; coding:utf-8; -*-
# author: Louis Abel <label@resf.org>
"""
Git Utilities and Accessories
"""

import os
import pathlib
import re
import git as rawgit
from git import Repo
from git import exc as gitexc
from pv2.util import error as err
from pv2.util import log as pvlog

__all__ = [
        'add_all',
        'only_changelog_dates_changed',
        'apply',
        'clone',
        'commit',
        'init',
        'lsremote',
        'obj',
        'push',
        'tag',
        'get_current_commit',
        'get_current_tag',
        'ref_check',
        'change_summary',
        'format_commit',
        'format_change_section'
]

def add_all(repo):
    """
    Add all files to repo
    """
    try:
        repo.git.add(all=True)
    except Exception as exc:
        raise err.GitCommitError('Unable to add files') from exc

def apply(repo, patch):
    """
    Applies a given patch file to a repo
    """
    actpatch = patch
    if isinstance(patch, pathlib.PosixPath):
        actpatch = patch.as_posix()
    patch_command = ["git", "apply", actpatch]
    try:
        repo.git.execute(patch_command)
    except Exception as exc:
        raise err.GitApplyError('Unable to apply patch') from exc

def checkout(repo, branch: str, orphan: bool = False):
    """
    Checkout a branch for some reason or another

    Only set orphan to true if this is a brand new branch that never existed
    and you want to avoid tracking from another branch.
    """

    # We are NOT using repo.heads.NAME.checkout() because it does not play
    # very well with branches that have dashes in the name
    try:
        if orphan:
            repo.git.checkout('--orphan', branch)
        else:
            repo.git.checkout(branch)
    except repo.git.exc.CheckoutError as exc:
        raise err.GitCheckoutError('Unable to checkout that branch.') from exc

def clone(
        git_url_path: str,
        repo_name: str,
        to_path: str = None,
        branch: str = None,
        single_branch: bool = False
):
    """
    clone a repo. if branch is None, it will just clone the repo in general and
    you'll be expected to checkout.
    """
    clone_path = to_path
    if not to_path:
        clone_path = f'/var/tmp/{repo_name}'

    try:
        repo = Repo.clone_from(
                url=git_url_path,
                to_path=clone_path,
                branch=branch,
                single_branch=single_branch
        )
    # pylint: disable=no-member
    except gitexc.CommandError as exc:
        raise err.GitInitError(f'Repo could not be cloned: {exc.stderr}') from exc

    return repo

def commit(repo, message: str):
    """
    create a commit message (no tag)
    """
    try:
        repo.index.commit(message=message)
    # pylint: disable=no-member
    except gitexc.CommandError as exc:
        raise err.GitCommitError('Unable to create commit') from exc

def commit_empty(repo, message: str):
    """
    create a commit message (no tag) allowing empty changes
    """
    try:
        cmd = ['git', 'commit', '-m', message, '--allow-empty']
        idx = repo.git
        idx.execute(cmd)
    # pylint: disable=no-member
    except gitexc.CommandError as exc:
        raise err.GitCommitError('Unable to create commit') from exc

def only_changelog_dates_changed(repo: Repo, entries: list[str]) -> bool:
    """Compare the staged tree with HEAD, allowing dates only in entries we just added."""
    if not repo.head.is_valid():
        return False
    changes = repo.head.commit.diff()
    if len(changes) != 1:
        return False
    change = changes[0]
    if (change.change_type != 'M' or change.a_mode != change.b_mode
            or not change.b_path.endswith('.spec')):
        return False

    before = change.a_blob.data_stream.read()
    after = change.b_blob.data_stream.read()
    # Each action prepends its entry. Leave the upstream changelog byte-for-byte intact.
    prefix, marker, rest = after.partition(b'\n%changelog\n')
    if not marker or not before.startswith(prefix + marker):
        return False
    date = re.compile(rb'^\* [A-Za-z]{3} [A-Za-z]{3} [0-9]{2} [0-9]{4} ')
    before = before[len(prefix) + len(marker):]
    for entry in reversed(entries):
        block = entry.encode()
        size = len(block)
        if not rest.startswith(block) or date.sub(b'', before[:size]) != date.sub(b'', block):
            return False
        before, rest = before[size:], rest[size:]
    return before == rest


def change_summary(repo: Repo) -> dict:
    """
    Generates a change summary
    """
    diffs = repo.index.diff(None, staged=True)
    # Orphaned or not
    #head = repo.head.commit if repo.head.is_valid() else None

    #if head is None:
    #    # This is a fallback. Repo states may vary.
    #    # This assumes this is an orphaned repository, so the "valid" state is
    #    # false. As a result, we assume none and everything there is staged.
    #    diffs = repo.index.diff(None, staged=True)
    #else:
    #    diffs = repo.index.diff("HEAD")

    added, deleted, modified, renamed = [], [], [], []

    # a_path is the old path
    # b_path is the new path
    for diff in diffs:
        ct = getattr(diff, "change_type", None)
        # Append
        if ct == "A":
            if diff.b_path:
                added.append(diff.b_path)
        # Deleted
        elif ct == "D":
            if diff.a_path:
                deleted.append(diff.a_path)
        # Modified
        elif ct == "M":
            if diff.b_path:
                modified.append(diff.b_path)
            elif diff.a_path:
                modified.append(diff.a_path)
        # Renamed
        elif ct == "R":
            if diff.a_path and diff.b_path:
                renamed.append(f"{diff.a_path} -> {diff.b_path}")
            else:
                renamed.append(f"{diff.a_path or '?'} -> {diff.b_path or '?'}")
        else:
            modified.append(diff.b_path or diff.a_path)

    return {
            "added": sorted(added),
            "deleted": sorted(deleted),
            "modified": sorted(modified),
            "renamed": sorted(renamed)
    }

def format_change_section(summary: dict, max_lines: int = 20) -> list[str]:
    """
    Generate proper formatting for the change body

    Max lines can be modified
    """
    lines = ["Changes:"]
    for key, title in (("added", "Added"),
                       ("deleted", "Deleted"),
                       ("modified", "Modified"),
                       ("renamed", "Renamed")):

        items = summary.get(key, [])

        if not items:
            continue

        omit_items = len(items) > max_lines
        lines.append(f"- {title} ({len(items)}):")
        if omit_items:
            lines.append("  (List too long, see diff)")
        else:
            lines.extend([f"  - {p}" for p in items])
    return lines

def format_commit(summary: str, body: list[str] = None) -> str:
    """
    Formats a commit message

    Summary is the title. The body is expected to be a list if needed.
    """
    if not body:
        return summary

    return summary + "\n\n" + "\n".join(body)

def init(
        git_url_path: str,
        repo_name: str,
        to_path: str = None,
        branch: str = None
):
    """
    init a git repo
    """
    path_way = to_path
    if not to_path:
        path_way = f'/var/tmp/{repo_name}'

    if os.path.exists(path_way):
        raise err.GenericError(f'File or directory already exists: {path_way}')

    try:
        repo = Repo.init(path_way, initial_branch=branch)
        repo.create_remote(
                name='origin',
                url=git_url_path
        )
    # pylint: disable=no-member
    except gitexc.CommandError as exc:
        raise err.GitInitError('Could not generate git repository') from exc

    return repo

def obj(git_url_path: str):
    """
    Gets a repo object based on the path name
    """
    path_way = git_url_path
    if not os.path.exists(path_way):
        raise err.GenericError('Path does not exist, are you sure this is a git repo?')

    repo = Repo(path_way)
    return repo

def push(repo, ref=None, force=False):
    """Publish branch and tag together, allowing only the tag to be replaced."""
    branch = repo.active_branch.path
    refs = [f'{branch}:{branch}']
    if ref is not None:
        if not ref.path.startswith('refs/tags/'):
            raise err.GitPushError('Expected a tag reference')
        prefix = '+' if force else ''
        refs.append(f'{prefix}{ref.path}:{ref.path}')
    try:
        repo.remote('origin').push(refs, atomic=ref is not None).raise_if_error()
    # pylint: disable=no-member
    except gitexc.CommandError as exc:
        raise err.GitPushError('Unable to push commit to remote') from exc

def tag(repo, tag_name:str, message: str, force=False):
    """
    make a tag with message
    """
    ref = repo.create_tag(tag_name, message=message, force=force)
    return ref

def get_current_commit(repo: Repo):
    """
    Gets the current commit hash given the current state of the repo.
    """
    current_commit = repo.head.commit
    return current_commit

def get_current_tag(repo: Repo):
    """
    Gets the current tag if possible given the current state of the repo
    object. Otherwise it'll be none
    """
    current_commit = repo.head.commit
    current_tag = next((tag for tag in repo.tags if tag.commit == current_commit), None)
    if not current_tag:
        return None

    return current_tag

def ref_check(repo: Repo, branch):
    """
    Checks if a given branch reference exists
    """
    ref = f'refs/heads/{branch}' in repo
    if not ref:
        raise err.GitCheckoutError(f'The defined branch ({branch}) does NOT exist')

    return ref

def lsremote(url):
    """
    Helps check if a repo exists.

    If repo exists: return references
    If repo exists and is completely empty: return empty dict
    If repo does not exist: raise an error
    """
    remote_refs = {}
    # this gets around a forgejo and gitlab thing of asking for creds on repos
    # that are private or don't even exist.
    os.environ['GIT_ASKPASS'] = '/bin/echo'
    git_cmd = rawgit.cmd.Git()
    try:
        git_cmd.ls_remote(url)
    # pylint: disable=no-member
    except (gitexc.CommandError, gitexc.GitCommandError) as e:
        raise err.GitInitError('Repo does not exist or is not accessible') from e

    for ref in git_cmd.ls_remote(url).split('\n'):
        hash_ref_list = ref.split('\t')
        if len(hash_ref_list) > 1:
            remote_refs[hash_ref_list[1]] = hash_ref_list[0]
    return remote_refs
