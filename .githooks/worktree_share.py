"""Superpowers 산출물을 워크트리와 main 사이에서 공유한다.

link             연결된 워크트리에 LINKED 경로를 main 을 가리키는 symlink 로 만들고 COPIED 파일을 복사한다.
                 post-checkout 이 부르며, 매 checkout 마다 멱등이다.
rescue <path>    워크트리 삭제 직전, LINKED 경로가 실제 디렉터리면 파일을 main 으로 구출한다.
"""

from __future__ import annotations

import argparse
import filecmp
import os
import shutil
import subprocess
import sys
from pathlib import Path

LINKED = ("docs/superpowers", ".superpowers")
COPIED = ("backend/.env",)


def _git(cwd: Path, *args: str) -> str:
    # hook 이나 다른 git 명령 안에서 불려도 물려받은 GIT_DIR 등이 아니라 cwd 가 저장소를 정하게 한다.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=True).stdout.strip()


def locate(path: Path) -> tuple[Path, Path] | None:
    """(워크트리 루트, main 루트). main 워크트리 안이면 None."""
    top = Path(_git(path, "rev-parse", "--show-toplevel")).resolve()
    git_dir = Path(_git(path, "rev-parse", "--absolute-git-dir")).resolve()
    common = Path(_git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
    if git_dir == common:
        return None
    return top, common.parent


def _free_name(target: Path, source: Path, tag: str) -> Path | None:
    """target 과 내용이 다르면 겹치지 않는 <이름>.from-<tag>[-n] 을 돌려준다. 같은 내용이 이미 있으면 None."""
    candidate, n = target.with_name(f"{target.name}.from-{tag}"), 2
    while candidate.exists():
        if filecmp.cmp(source, candidate, shallow=False):
            return None
        candidate, n = target.with_name(f"{target.name}.from-{tag}-{n}"), n + 1
    return candidate


def merge_into(source_dir: Path, target_dir: Path, tag: str) -> list[Path]:
    """source_dir 의 파일을 target_dir 로 복사한다. 내용이 다른 같은 경로는 덮어쓰지 않고 옆에 둔다."""
    written: list[Path] = []
    for source in sorted(p for p in source_dir.rglob("*") if p.is_file() and not p.is_symlink()):
        target: Path | None = target_dir / source.relative_to(source_dir)
        if target.exists():
            target = None if filecmp.cmp(source, target, shallow=False) else _free_name(target, source, tag)
        if target is None:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        written.append(target)
    return written


def _warn(message: str) -> None:
    sys.stderr.write(f"worktree_share: {message}\n")


def _link_one(worktree: Path, main: Path, relative: str) -> None:
    target = main / relative
    target.mkdir(parents=True, exist_ok=True)
    here = worktree / relative
    if here.exists() and here.samefile(target):
        return
    if here.is_symlink():
        _warn(f"{relative} 가 다른 곳을 가리킨다: {here.readlink()}")
        return
    if here.is_dir():
        if not here.resolve().is_relative_to(worktree):
            _warn(f"{relative} 가 워크트리 밖({here.resolve()})으로 이어져 건드리지 않았다")
            return
        written = merge_into(here, target, worktree.name)
        _warn(f"{relative} 의 실제 디렉터리를 main 으로 합쳤다 ({len(written)}개 파일)")
        shutil.rmtree(here)
    elif here.exists():
        _warn(f"{relative} 가 파일이라 링크를 만들지 않았다")
        return
    here.parent.mkdir(parents=True, exist_ok=True)
    here.symlink_to(target, target_is_directory=True)


def _copy_one(worktree: Path, main: Path, relative: str) -> None:
    source, here = main / relative, worktree / relative
    if source.is_file() and not here.exists():
        here.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, here)


def link(start: Path) -> int:
    """항목마다 따로 처리하고 실패는 경고만 한다. post-checkout 에서 불리므로 늘 0 을 돌려준다."""
    try:
        located = locate(start)
    except (OSError, subprocess.CalledProcessError) as error:
        _warn(f"link 건너뜀: {error}")
        return 0
    if located is None:
        return 0
    worktree, main = located
    for relative in LINKED:
        try:
            _link_one(worktree, main, relative)
        except OSError as error:
            _warn(f"{relative} 링크 실패: {error}")
    for relative in COPIED:
        try:
            _copy_one(worktree, main, relative)
        except OSError as error:
            _warn(f"{relative} 복사 실패: {error}")
    return 0


def rescue(path: Path) -> int:
    if not path.is_dir():
        return 0
    located = locate(path)
    if located is None:
        return 0
    worktree, main = located
    for relative in LINKED:
        here = worktree / relative
        target = main / relative
        if here.is_symlink() or not here.is_dir() or (target.exists() and here.samefile(target)):
            continue
        for written in merge_into(here, target, worktree.name):
            sys.stdout.write(f"구출: {written}\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="worktree_share")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("link")
    rescue_parser = commands.add_parser("rescue")
    rescue_parser.add_argument("path")
    args = parser.parse_args(argv)
    try:
        if args.command == "link":
            return link(Path.cwd())
        return rescue(Path(args.path))
    except (OSError, subprocess.CalledProcessError) as error:
        _warn(f"{args.command} 실패: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
