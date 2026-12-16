#!/usr/bin/env python3
"""Local Studio OS registry initialization and validation."""

import argparse
import json
import os
import secrets
import stat
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCHEMA = REPOSITORY_ROOT / "registry" / "projects.schema.json"
REGISTRY_RELATIVE_PATH = Path(".studioos") / "projects.local.json"
EMPTY_REGISTRY = {"schema_version": 1, "projects": []}
URL_FIELDS = ("repository_url", "documentation_url")


class RegistryError(Exception):
    """Expected input or filesystem error safe to report to the user."""


def _load_json(path):
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise RegistryError("Could not read valid JSON input.") from None


def _load_json_fd(file_descriptor):
    try:
        with os.fdopen(file_descriptor, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise RegistryError("Could not read valid JSON input.") from None


def _validator(schema_path):
    schema = _load_json(schema_path)
    try:
        Draft202012Validator.check_schema(schema)
    except Exception:
        raise RegistryError("The local registry schema is invalid.") from None
    return Draft202012Validator(schema, format_checker=FormatChecker())


def _validate_document(document, validator):
    projects = document.get("projects") if isinstance(document, dict) else None
    if isinstance(projects, list):
        for project in projects:
            if not isinstance(project, dict):
                continue
            for field in URL_FIELDS:
                value = project.get(field)
                if isinstance(value, str):
                    try:
                        parsed = urlsplit(value)
                        if parsed.username is not None or parsed.password is not None:
                            raise RegistryError("Registry contains a URL with user information.")
                    except ValueError:
                        # FormatChecker reports malformed URI values without echoing them.
                        pass
    errors = sorted(validator.iter_errors(document), key=lambda error: (list(map(str, error.absolute_path)), error.validator or ""))
    if errors:
        details = []
        for error in errors[:8]:
            path = "$" + "".join(f"[{part}]" if isinstance(part, int) else f".{part}" for part in error.absolute_path)
            details.append(f"{path} ({error.validator})")
        raise RegistryError("Registry does not match the project schema: " + "; ".join(details))


def _validate_command(args):
    validator = _validator(DEFAULT_SCHEMA)
    root = Path(args.repository_root)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if not nofollow:
        raise RegistryError("This platform cannot safely open the registry without following links.")
    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | nofollow
    root_fd = None
    storage_fd = None
    registry_fd = None
    try:
        root_fd = os.open(root, directory_flags)
        storage_fd = os.open(".studioos", directory_flags, dir_fd=root_fd)
        if stat.S_IMODE(os.fstat(storage_fd).st_mode) & 0o077:
            raise RegistryError("Registry storage permissions must exclude group and other access.")
        registry_fd = os.open(
            "projects.local.json",
            os.O_RDONLY | nofollow | getattr(os, "O_NONBLOCK", 0),
            dir_fd=storage_fd,
        )
        registry_stat = os.fstat(registry_fd)
        if not stat.S_ISREG(registry_stat.st_mode):
            raise RegistryError("Registry file must be a regular file.")
        if stat.S_IMODE(registry_stat.st_mode) & 0o077:
            raise RegistryError("Registry file permissions must exclude group and other access.")
        file_descriptor = registry_fd
        registry_fd = None
        document = _load_json_fd(file_descriptor)
    except FileNotFoundError:
        raise RegistryError("Could not read valid JSON input.") from None
    except OSError:
        raise RegistryError("Could not safely access registry storage.") from None
    finally:
        if registry_fd is not None:
            os.close(registry_fd)
        if storage_fd is not None:
            os.close(storage_fd)
        if root_fd is not None:
            os.close(root_fd)
    _validate_document(document, validator)
    print("Registry is valid.")
    return 0


def _git_check(root, args, expected):
    try:
        result = subprocess.run(
            ["git", *args], cwd=root, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, check=False,
        )
    except OSError:
        raise RegistryError("Could not verify repository registry safety.") from None
    if result.returncode != expected:
        raise RegistryError("Registry initialization safety checks failed.")
    return result.stdout


def _init_command(args):
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if not nofollow:
        raise RegistryError("This platform cannot safely initialize registry storage without following links.")
    root = Path(args.repository_root)
    try:
        root_stat = root.stat()
    except OSError:
        raise RegistryError("Repository root is unavailable.") from None
    if not stat.S_ISDIR(root_stat.st_mode):
        raise RegistryError("Repository root is unavailable.")

    validator = _validator(DEFAULT_SCHEMA)
    _validate_document(EMPTY_REGISTRY, validator)

    # Git commands are scoped to the selected repository and reveal no file contents.
    _git_check(root, ["check-ignore", "-q", "--", ".studioos/"], 0)
    tracked = _git_check(root, ["ls-files", "--", ".studioos"], 0)
    if tracked.strip():
        raise RegistryError("Tracked files exist under local registry storage.")

    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | nofollow
    try:
        root_fd = os.open(root, flags)
    except OSError:
        raise RegistryError("Repository root is unavailable.") from None

    storage_fd = None
    temp_fd = None
    temp_name = None
    temp_stat = None
    temp_created = False
    installed = False
    completed = False
    try:
        try:
            os.mkdir(".studioos", mode=0o700, dir_fd=root_fd)
        except FileExistsError:
            storage_info = os.stat(".studioos", dir_fd=root_fd, follow_symlinks=False)
            if not stat.S_ISDIR(storage_info.st_mode):
                raise RegistryError("Registry storage must be a real directory.")
            if stat.S_IMODE(storage_info.st_mode) & 0o077:
                raise RegistryError("Existing registry storage permissions must exclude group and other access.")

        storage_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | nofollow
        try:
            storage_fd = os.open(".studioos", storage_flags, dir_fd=root_fd)
        except OSError:
            raise RegistryError("Registry storage must be a real directory.") from None

        try:
            target_info = os.stat("projects.local.json", dir_fd=storage_fd, follow_symlinks=False)
        except FileNotFoundError:
            target_info = None
        if target_info is not None:
            if stat.S_ISLNK(target_info.st_mode):
                raise RegistryError("Registry target must not be a symbolic link.")
            raise RegistryError("Registry already exists; initialization will not overwrite it.")

        temp_name = f".projects.local.json.tmp-{os.getpid()}-{secrets.token_hex(8)}"
        temp_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | nofollow
        try:
            temp_fd = os.open(temp_name, temp_flags, 0o600, dir_fd=storage_fd)
            temp_created = True
            temp_stat = os.fstat(temp_fd)
            payload = (json.dumps(EMPTY_REGISTRY, indent=2) + "\n").encode("utf-8")
            view = memoryview(payload)
            while view:
                written = os.write(temp_fd, view)
                if written <= 0:
                    raise OSError("write made no progress")
                view = view[written:]
            os.fsync(temp_fd)
            os.close(temp_fd)
            temp_fd = None
            try:
                os.link(
                    temp_name,
                    "projects.local.json",
                    src_dir_fd=storage_fd,
                    dst_dir_fd=storage_fd,
                    follow_symlinks=False,
                )
            except FileExistsError:
                raise RegistryError("Registry already exists; initialization will not overwrite it.") from None
            installed = True
            os.fsync(storage_fd)
            os.unlink(temp_name, dir_fd=storage_fd)
            temp_created = False
        except FileExistsError:
            raise RegistryError("Could not safely create the registry temporary file.") from None
        except OSError:
            raise RegistryError("Could not safely write the registry.") from None

        print("Empty registry initialized.")
        completed = True
        return 0
    except OSError:
        raise RegistryError("Could not safely initialize registry storage.") from None
    finally:
        cleanup_changed = False
        if installed and not completed and temp_stat is not None and storage_fd is not None:
            try:
                installed_stat = os.stat(
                    "projects.local.json", dir_fd=storage_fd, follow_symlinks=False
                )
                if (installed_stat.st_dev, installed_stat.st_ino) == (temp_stat.st_dev, temp_stat.st_ino):
                    os.unlink("projects.local.json", dir_fd=storage_fd)
                    cleanup_changed = True
            except OSError:
                pass
        if temp_fd is not None:
            os.close(temp_fd)
        if temp_created and temp_name is not None and temp_stat is not None and storage_fd is not None:
            try:
                current = os.stat(temp_name, dir_fd=storage_fd, follow_symlinks=False)
                if (current.st_dev, current.st_ino) == (temp_stat.st_dev, temp_stat.st_ino):
                    os.unlink(temp_name, dir_fd=storage_fd)
                    cleanup_changed = True
            except OSError:
                pass
        if cleanup_changed and storage_fd is not None:
            try:
                os.fsync(storage_fd)
            except OSError:
                pass
        if storage_fd is not None:
            os.close(storage_fd)
        os.close(root_fd)


def build_parser(repository_root=REPOSITORY_ROOT):
    parser = argparse.ArgumentParser(prog="studioos")
    commands = parser.add_subparsers(dest="command", required=True)
    registry = commands.add_parser("registry", help="manage the local project registry")
    registry_commands = registry.add_subparsers(dest="registry_command", required=True)

    init = registry_commands.add_parser("init", help="create an empty local project registry")
    init.set_defaults(repository_root=Path(repository_root))
    init.set_defaults(handler=_init_command)

    validate = registry_commands.add_parser("validate", help="validate a local project registry")
    validate.set_defaults(repository_root=Path(repository_root))
    validate.set_defaults(handler=_validate_command)
    return parser


def main(argv=None, repository_root=REPOSITORY_ROOT):
    args = build_parser(repository_root).parse_args(argv)
    try:
        return args.handler(args)
    except RegistryError as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
