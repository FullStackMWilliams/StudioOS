#!/usr/bin/env python3
"""Append, validate, and summarize the local task and usage JSONL ledgers."""

import argparse
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
LEDGERS = {
    "task": ("tasks.jsonl", ROOT / "schemas" / "task-ledger.schema.json"),
    "usage": ("usage-events.jsonl", ROOT / "schemas" / "usage-event.schema.json"),
}


class LedgerError(Exception):
    """Safe-to-display ledger failure."""


def _schema(kind):
    try:
        with LEDGERS[kind][1].open(encoding="utf-8") as stream:
            schema = json.load(stream)
        Draft202012Validator.check_schema(schema)
    except Exception:
        raise LedgerError("Could not load the ledger schema.") from None
    return Draft202012Validator(schema, format_checker=FormatChecker())


def _validate_record(record, validator):
    errors = sorted(validator.iter_errors(record), key=lambda error: (list(map(str, error.absolute_path)), error.validator or ""))
    if errors:
        paths = []
        for error in errors[:8]:
            path = "$" + "".join(f"[{part}]" if isinstance(part, int) else f".{part}" for part in error.absolute_path)
            paths.append(f"{path} ({error.validator})")
        raise LedgerError("Record does not match schema: " + "; ".join(paths))


def _load_lines(fd, validator):
    try:
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            records = []
            for line in stream:
                record = json.loads(line)
                _validate_record(record, validator)
                records.append(record)
            return records
    except LedgerError:
        raise
    except Exception:
        raise LedgerError("Ledger contains invalid JSON data or cannot be read.") from None


def _open_context(root):
    nofollow = getattr(os, "O_NOFOLLOW", None)
    if not nofollow:
        raise LedgerError("This platform cannot safely access ledger files without following links.")
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | nofollow
    try:
        root_fd = os.open(root, flags)
    except OSError:
        raise LedgerError("Repository root is unavailable.") from None
    try:
        _verify_storage_policy(root)
        try:
            storage_fd = os.open(".studioos", flags, dir_fd=root_fd)
        except FileNotFoundError:
            os.mkdir(".studioos", 0o700, dir_fd=root_fd)
            storage_fd = os.open(".studioos", flags, dir_fd=root_fd)
        info = os.fstat(storage_fd)
        if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700:
            raise LedgerError("Ledger storage must be a real directory with mode 0700.")
        return root_fd, storage_fd
    except LedgerError:
        os.close(root_fd)
        raise
    except Exception:
        os.close(root_fd)
        raise LedgerError("Could not safely access ledger storage.") from None


def _verify_storage_policy(root):
    try:
        ignored = subprocess.run(
            ["git", "-C", str(root), "check-ignore", "-q", "--no-index", "--", ".studioos/"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
        tracked = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--cached", "--", ".studioos"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False, text=True,
        )
    except Exception:
        raise LedgerError("Could not verify Git storage policy.") from None
    if ignored.returncode != 0:
        raise LedgerError("Ledger storage must be ignored by Git.")
    if tracked.returncode != 0:
        raise LedgerError("Could not verify Git storage policy.")
    if tracked.stdout:
        raise LedgerError("Ledger storage must not contain tracked paths.")


def _read_record(source):
    try:
        if source == "-":
            raw = sys.stdin.read()
        else:
            with open(source, encoding="utf-8") as stream:
                raw = stream.read()
        return json.loads(raw)
    except Exception:
        raise LedgerError("Input must be one readable JSON record.") from None


def _read_existing(storage_fd, filename, validator):
    nofollow = os.O_NOFOLLOW
    try:
        fd = os.open(filename, os.O_RDONLY | nofollow | getattr(os, "O_NONBLOCK", 0), dir_fd=storage_fd)
    except FileNotFoundError:
        return []
    except OSError:
        raise LedgerError("Could not safely access ledger file.") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise LedgerError("Ledger file must be a regular file.")
        if stat.S_IMODE(info.st_mode) != 0o600:
            raise LedgerError("Ledger file must have mode 0600.")
        return _load_lines(fd, validator)
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        raise


def _run(args, root):
    filename, _ = LEDGERS[args.kind]
    validator = _schema(args.kind)
    record = None
    if args.action == "append":
        record = _read_record(args.input_file)
        _validate_record(record, validator)
        if not isinstance(record, dict):
            raise LedgerError("Record must be a JSON object.")
    root_fd, storage_fd = _open_context(root)
    try:
        existing = _read_existing(storage_fd, filename, validator)
        if args.action == "append":
            fd = None
            original_size = None
            try:
                fd = os.open(filename, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600, dir_fd=storage_fd)
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
                    raise LedgerError("Ledger file must be regular with mode 0600.")
                original_size = info.st_size
                payload = (json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
                view = memoryview(payload)
                while view:
                    count = os.write(fd, view)
                    if count <= 0:
                        raise OSError("write failed")
                    view = view[count:]
                os.fsync(fd)
                os.close(fd)
                fd = None
            except LedgerError:
                if fd is not None:
                    os.close(fd)
                raise
            except OSError:
                if fd is not None:
                    try:
                        if original_size is not None:
                            os.ftruncate(fd, original_size)
                            os.fsync(fd)
                    except OSError:
                        pass
                    finally:
                        os.close(fd)
                raise LedgerError("Could not safely append ledger record.") from None
            print("Record appended.")
        elif args.action == "validate":
            print("Ledger is valid.")
        else:
            counts = {}
            for item in existing:
                key = item.get("status", item.get("result", "unknown"))
                counts[key] = counts.get(key, 0) + 1
            print(f"Records: {len(existing)}")
            for key in sorted(counts):
                print(f"{key}: {counts[key]}")
            if args.kind == "usage":
                for field in ("total", "input", "output"):
                    available = [item["token_usage"][field] for item in existing if item["token_usage"][field] is not None]
                    unavailable = sum(item["token_usage"][field] is None for item in existing)
                    print(f"{field.capitalize()} tokens reported: {sum(available)}")
                    print(f"Events with unavailable {field}: {unavailable}")
    finally:
        os.close(storage_fd)
        os.close(root_fd)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="studioos-ledger")
    kinds = parser.add_subparsers(dest="kind", required=True)
    for kind in LEDGERS:
        group = kinds.add_parser(kind)
        actions = group.add_subparsers(dest="action", required=True)
        append = actions.add_parser("append", help="append one schema-validated JSON record")
        append.add_argument("--input", dest="input_file", required=True, metavar="FILE", help="read JSON from FILE, or '-' for stdin")
        actions.add_parser("validate", help="validate every record")
        actions.add_parser("report", help="show record totals by status/result")
    return parser


def main(argv=None, repository_root=ROOT):
    args = build_parser().parse_args(argv)
    try:
        return _run(args, Path(repository_root))
    except LedgerError as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
