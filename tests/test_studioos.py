import json
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock
import importlib.util


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "studioos.py"
PYTHON = sys.executable


def run_cli(*args, cwd=None):
    return subprocess.run(
        [PYTHON, str(SCRIPT), *map(str, args)],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def load_module():
    spec = importlib.util.spec_from_file_location("studioos_cli", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_main(root, *args):
    return load_module().main(list(map(str, args)), repository_root=root)


def init_git_repo(root, ignore=True):
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    if ignore:
        (root / ".gitignore").write_text(".studioos/\n", encoding="utf-8")


def registry_data(projects=None):
    return {
        "schema_version": 1,
        "projects": projects or [],
    }


def write_private_registry(path, document):
    path.write_text(json.dumps(document), encoding="utf-8")
    path.chmod(0o600)


def fictional_project():
    return {
        "id": "sample-game",
        "name": "Sample Game",
        "repository_url": "https://example.invalid/sample-game",
        "documentation_url": "https://docs.example.invalid/sample-game",
        "local_workspace_path": None,
        "status": "active",
    }


class RegistryValidateTests(unittest.TestCase):
    def test_paths_are_injected_in_python_and_not_public_cli_options(self):
        spec = importlib.util.spec_from_file_location("studioos_cli", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".studioos").mkdir(mode=0o700)
            write_private_registry(root / ".studioos" / "projects.local.json", registry_data())
            result = module.main(["registry", "validate"], repository_root=root)
            public_cli = run_cli("registry", "validate", "--registry", root / "outside.json", cwd=root)
        self.assertEqual(result, 0)
        self.assertNotEqual(public_cli.returncode, 0)
        parser = module.build_parser()
        for option in ("--root", "--registry", "--schema"):
            with self.subTest(option=option):
                with self.assertRaises(SystemExit):
                    parser.parse_args(["registry", "validate", option, "somewhere"])

    def test_valid_empty_registry(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "projects.json"
            write_private_registry(path, registry_data())
            (root := Path(temp))
            (root / ".studioos").mkdir(mode=0o700)
            path.rename(root / ".studioos" / "projects.local.json")
            result = run_main(root, "registry", "validate")
        self.assertEqual(result, 0)

    def test_valid_populated_fictional_registry(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "projects.json"
            write_private_registry(path, registry_data([fictional_project()]))
            root = Path(temp)
            (root / ".studioos").mkdir(mode=0o700)
            path.rename(root / ".studioos" / "projects.local.json")
            result = run_main(root, "registry", "validate")
        self.assertEqual(result, 0)

    def test_invalid_schema_returns_nonzero_without_dumping_data(self):
        private_marker = "FICTIONAL_PRIVATE_MARKER"
        invalid = registry_data([{"id": private_marker}])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "projects.json"
            write_private_registry(path, invalid)
            root = Path(temp)
            (root / ".studioos").mkdir(mode=0o700)
            path.rename(root / ".studioos" / "projects.local.json")
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = run_main(root, "registry", "validate")
        self.assertNotEqual(result, 0)
        self.assertNotIn(private_marker, stdout.getvalue())
        self.assertNotIn(private_marker, stderr.getvalue())

    def test_malformed_projects_values_return_validation_error(self):
        for malformed_projects in (None, 7, "not-a-list", {}, True):
            with self.subTest(projects=type(malformed_projects).__name__):
                with tempfile.TemporaryDirectory() as temp:
                    root = Path(temp)
                    storage = root / ".studioos"
                    storage.mkdir(mode=0o700)
                    write_private_registry(
                        storage / "projects.local.json",
                        {"schema_version": 1, "projects": malformed_projects},
                    )
                    stdout = io.StringIO()
                    stderr = io.StringIO()
                    with redirect_stdout(stdout), redirect_stderr(stderr):
                        result = run_main(root, "registry", "validate")
                self.assertNotEqual(result, 0)
                self.assertNotIn("Traceback", stdout.getvalue() + stderr.getvalue())

    def test_validate_rejects_symlink_replacement_at_open(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            storage = root / ".studioos"
            storage.mkdir(mode=0o700)
            registry = storage / "projects.local.json"
            registry.write_text(json.dumps(registry_data()), encoding="utf-8")
            registry.chmod(0o600)
            outside = Path(temp) / "outside.json"
            outside.write_text(json.dumps(registry_data()), encoding="utf-8")
            real_open = os.open

            def swap_for_symlink(path, flags, *args, **kwargs):
                if path == "projects.local.json" and kwargs.get("dir_fd") is not None:
                    registry.unlink()
                    registry.symlink_to(outside)
                return real_open(path, flags, *args, **kwargs)

            stdout = io.StringIO()
            stderr = io.StringIO()
            with mock.patch.object(module.os, "open", side_effect=swap_for_symlink):
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    result = module.main(["registry", "validate"], repository_root=root)
        self.assertNotEqual(result, 0)
        self.assertNotIn("Registry is valid", stdout.getvalue())
        self.assertNotIn("Traceback", stdout.getvalue() + stderr.getvalue())

    def test_missing_and_malformed_json_return_nonzero(self):
        with tempfile.TemporaryDirectory() as temp:
            missing = Path(temp) / "missing.json"
            malformed = Path(temp) / "malformed.json"
            malformed.write_text("{not json", encoding="utf-8")
            malformed.chmod(0o600)
            root = Path(temp)
            (root / ".studioos").mkdir(mode=0o700)
            missing_result = run_main(root, "registry", "validate")
            malformed.rename(root / ".studioos" / "projects.local.json")
            malformed_result = run_main(root, "registry", "validate")
        self.assertNotEqual(missing_result, 0)
        self.assertNotEqual(malformed_result, 0)

    def test_rejects_url_userinfo(self):
        project = fictional_project()
        project["repository_url"] = "https://user:password@example.invalid/repo"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "projects.json"
            write_private_registry(path, registry_data([project]))
            root = Path(temp)
            (root / ".studioos").mkdir(mode=0o700)
            path.rename(root / ".studioos" / "projects.local.json")
            result = run_main(root, "registry", "validate")
        self.assertNotEqual(result, 0)

    def test_never_accesses_registered_workspace_path(self):
        project = fictional_project()
        with tempfile.TemporaryDirectory() as temp:
            sentinel = Path(temp) / "workspace-must-not-be-touched"
            project["local_workspace_path"] = str(sentinel)
            root = Path(temp)
            registry = root / ".studioos" / "projects.local.json"
            registry.parent.mkdir(mode=0o700)
            write_private_registry(registry, registry_data([project]))
            result = run_main(root, "registry", "validate")
        self.assertEqual(result, 0)
        self.assertFalse(sentinel.exists())

    def test_validation_rejects_fifo_without_hanging(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            storage = root / ".studioos"
            storage.mkdir(mode=0o700)
            os.mkfifo(storage / "projects.local.json")
            child = (
                "import importlib.util, pathlib, sys; "
                "spec=importlib.util.spec_from_file_location('studioos_cli', sys.argv[1]); "
                "module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); "
                "sys.exit(module.main(['registry','validate'], repository_root=pathlib.Path(sys.argv[2])))"
            )
            try:
                result = subprocess.run(
                    [PYTHON, "-c", child, str(SCRIPT), str(root)],
                    text=True, capture_output=True, timeout=3, check=False,
                )
            except subprocess.TimeoutExpired:
                self.fail("validation blocked while opening a FIFO registry")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("regular file", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_validation_rejects_storage_accessible_to_group_or_other(self):
        for mode in (0o750, 0o755):
            with self.subTest(mode=oct(mode)), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                storage = root / ".studioos"
                storage.mkdir(mode=0o700)
                storage.chmod(mode)
                (storage / "projects.local.json").write_text(
                    json.dumps(registry_data()), encoding="utf-8"
                )
                result = run_main(root, "registry", "validate")
            self.assertNotEqual(result, 0)

    def test_validation_rejects_registry_accessible_to_group_or_other(self):
        for mode in (0o640, 0o644):
            with self.subTest(mode=oct(mode)), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                storage = root / ".studioos"
                storage.mkdir(mode=0o700)
                registry = storage / "projects.local.json"
                registry.write_text(json.dumps(registry_data()), encoding="utf-8")
                registry.chmod(mode)
                result = run_main(root, "registry", "validate")
            self.assertNotEqual(result, 0)

    def test_validation_rejects_symlinked_storage_and_registry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "repo"
            root.mkdir()
            outside = Path(temp) / "outside"
            outside.mkdir()
            (root / ".studioos").symlink_to(outside, target_is_directory=True)
            self.assertNotEqual(run_main(root, "registry", "validate"), 0)
            (root / ".studioos").unlink()
            storage = root / ".studioos"
            storage.mkdir(mode=0o700)
            target = outside / "projects.json"
            target.write_text(json.dumps(registry_data()), encoding="utf-8")
            (storage / "projects.local.json").symlink_to(target)
            self.assertNotEqual(run_main(root, "registry", "validate"), 0)

    def test_schema_errors_include_path_keyword_and_redact_values(self):
        marker = "DO_NOT_PRINT_THIS_VALUE"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            storage = root / ".studioos"
            storage.mkdir(mode=0o700)
            write_private_registry(
                storage / "projects.local.json", registry_data([{"id": marker}])
            )
            module = load_module()
            with mock.patch("builtins.print") as output:
                result = module.main(["registry", "validate"], repository_root=root)
            message = " ".join(str(call) for call in output.call_args_list)
        self.assertNotEqual(result, 0)
        self.assertIn(".projects[0]", message)
        self.assertIn("required", message)
        self.assertNotIn(marker, message)


class RegistryInitTests(unittest.TestCase):
    def test_init_creates_valid_empty_registry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init_git_repo(root)
            result = run_main(root, "registry", "init")
            registry = root / ".studioos" / "projects.local.json"
            self.assertEqual(result, 0)
            self.assertTrue(registry.is_file())
            self.assertEqual(json.loads(registry.read_text(encoding="utf-8")), registry_data())
            self.assertEqual(os.stat(root / ".studioos").st_mode & 0o777, 0o700)
            self.assertEqual(os.stat(registry).st_mode & 0o777, 0o600)
            validate = run_main(root, "registry", "validate")
        self.assertEqual(validate, 0)

    def test_init_refuses_existing_storage_without_overwriting(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init_git_repo(root)
            storage = root / ".studioos"
            storage.mkdir(mode=0o700)
            registry = storage / "projects.local.json"
            registry.write_text("preserve me", encoding="utf-8")
            result = run_main(root, "registry", "init")
            self.assertNotEqual(result, 0)
            self.assertEqual(registry.read_text(encoding="utf-8"), "preserve me")

    def test_init_rejects_existing_storage_with_group_or_other_permissions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init_git_repo(root)
            storage = root / ".studioos"
            storage.mkdir(mode=0o700)
            storage.chmod(0o750)
            result = run_main(root, "registry", "init")
        self.assertNotEqual(result, 0)

    def test_init_refuses_when_no_follow_is_unavailable(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init_git_repo(root)
            with mock.patch.object(module.os, "O_NOFOLLOW", 0):
                result = module.main(["registry", "init"], repository_root=root)
            self.assertNotEqual(result, 0)
            self.assertFalse((root / ".studioos").exists())

    def test_init_requires_git_ignore_rule(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init_git_repo(root, ignore=False)
            result = run_main(root, "registry", "init")
            self.assertNotEqual(result, 0)
            self.assertFalse((root / ".studioos").exists())

    def test_init_refuses_tracked_files_under_storage(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init_git_repo(root)
            tracked = root / ".studioos" / "tracked.json"
            tracked.parent.mkdir(mode=0o700)
            tracked.write_text("{}", encoding="utf-8")
            subprocess.run(["git", "add", "-f", ".studioos/tracked.json"], cwd=root, check=True)
            result = run_main(root, "registry", "init")
        self.assertNotEqual(result, 0)

    def test_init_refuses_symlinked_storage_and_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "storage-case"
            root.mkdir()
            init_git_repo(root)
            outside = Path(temp) / "outside"
            outside.mkdir()
            (root / ".studioos").symlink_to(outside, target_is_directory=True)
            storage_result = run_main(root, "registry", "init")
            self.assertNotEqual(storage_result, 0)
            self.assertEqual(list(outside.iterdir()), [])

            root2 = Path(temp) / "target-case"
            root2.mkdir()
            init_git_repo(root2)
            (root2 / ".studioos").mkdir(mode=0o700)
            target = Path(temp) / "target.json"
            target.write_text("preserve target", encoding="utf-8")
            (root2 / ".studioos" / "projects.local.json").symlink_to(target)
            target_result = run_main(root2, "registry", "init")
            self.assertNotEqual(target_result, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), "preserve target")

    def test_init_refuses_to_overwrite_existing_registry(self):
        # Exclusive creation must fail against an existing target and preserve its bytes.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init_git_repo(root)
            (root / ".studioos").mkdir(mode=0o700)
            target = root / ".studioos" / "projects.local.json"
            target.write_bytes(b"original bytes")
            result = run_main(root, "registry", "init")
            self.assertNotEqual(result, 0)
            self.assertEqual(target.read_bytes(), b"original bytes")

    def test_os_write_failure_cleans_up_new_partial_registry(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init_git_repo(root)
            with mock.patch.object(module.os, "write", side_effect=OSError("disk full")):
                result = module.main(["registry", "init"], repository_root=root)
            self.assertNotEqual(result, 0)
            self.assertFalse((root / ".studioos" / "projects.local.json").exists())

    def test_directory_sync_failure_removes_new_registry_and_temporary_file(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init_git_repo(root)
            real_fsync = module.os.fsync
            calls = 0

            def fail_directory_sync(file_descriptor):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("simulated directory sync failure")
                return real_fsync(file_descriptor)

            with mock.patch.object(module.os, "fsync", side_effect=fail_directory_sync):
                result = module.main(["registry", "init"], repository_root=root)
            storage = root / ".studioos"
            self.assertNotEqual(result, 0)
            self.assertGreaterEqual(calls, 3)
            self.assertFalse((storage / "projects.local.json").exists())
            self.assertEqual(list(storage.glob(".projects.local.json.tmp-*")), [])

    def test_atomic_install_failure_cleans_temporary_file(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            init_git_repo(root)
            with mock.patch.object(module.os, "link", side_effect=OSError("install failed")):
                result = module.main(["registry", "init"], repository_root=root)
            storage = root / ".studioos"
            self.assertNotEqual(result, 0)
            self.assertFalse((storage / "projects.local.json").exists())
            self.assertEqual(list(storage.glob(".projects.local.json.tmp-*")), [])


if __name__ == "__main__":
    unittest.main()
