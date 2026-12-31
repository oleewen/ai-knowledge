from pathlib import Path

from evidence import test_stage_cleanup as cleanup
from support.stage_support import DATA


class Interrupt(cleanup.CleanupFixture):

    def test_blocked_interrupt(self):
        for fault in ("short", "partial_exit", "fsync", "replace"):
            with self.subTest(fault=fault):
                first = self.append(data=dict(DATA, result="passed"))
                task = first["task"]
                hook = f"""
    pass
fault = {fault!r}
write = os.write
def partial(fd, data):
    size = write(fd, data[:32])
    if fault == "partial_exit":
        os._exit(77)
    return size
def stop(fd):
    if fault == "replace":
        pending, = target.parent.parent.glob(".pending-*")
        other = target.parent.parent / "other"
        other.write_bytes(b"keep")
        os.replace(other, pending)
    os._exit(77)
if fault in ("short", "partial_exit"):
    os.write = partial
else:
    os.fsync = stop
"""
                self.inject([first], hook, crash=fault != "short", data=DATA)
                inputs = {k: DATA[k] for k in ("stage", "version", "dependencies")}
                args = ("evidence-read", "--task", task, "--current")
                read = self.call(*args, data=inputs)
                self.assertIsNone(read["latest"])
                self.assertTrue(read["incomplete"])
                self.assertEqual([r["result"] for r in read["records"]], ["passed"])
                self.call("evidence-append", "--task", task, data=cleanup.DONE, expected=1)
                if fault == "replace":
                    self.call("evidence-append", "--task", task, expected=1)
                    pending, = Path(first["path"]).parent.parent.glob(".pending-*")
                    self.assertEqual(pending.read_bytes(), b"keep")
                    continue
                self.assertEqual(self.append(task, DATA)["sequence"], 2)
                self.assertEqual(self.call(*args, data=inputs)["latest"]["result"], "blocked")

    def test_exit_after_open(self):
        first = self.append(data=dict(DATA, result="passed"))
        self.inject([first], """
    pass
original = os.open
def stop(path, *args, **kwargs):
    fd = original(path, *args, **kwargs)
    if str(path).startswith(".pending-"):
        os._exit(77)
    return fd
os.open = stop
""", crash=True, data=DATA)
        current = {k: DATA[k] for k in ("stage", "version", "dependencies")}
        read = self.call("evidence-read", "--task", first["task"], "--current", data=current)
        self.assertTrue(read["incomplete"])
        self.assertIsNone(read["latest"])
        self.assertEqual(self.append(first["task"], DATA)["sequence"], 2)

    def test_directory_swap_at_removal(self):
        first = self.append()
        self.inject([first], """
    if event == "os.rmdir" and args[0] == target.parent.name:
        target.parent.rename(target.parent.with_name("saved"))
        target.parent.mkdir()
""")
        self.assertTrue(Path(first["path"]).parent.is_dir())

    def test_public_swap_at_detach(self):
        first = self.append()
        self.inject([first], """
    if event == "os.rename" and args[0] == target.parent.name:
        target.parent.rename(target.parent.with_name("saved"))
        target.parent.mkdir()
""")
        self.assertTrue(Path(first["path"]).parent.is_dir())

    def test_private_directory_errors_report_live_paths(self):
        for event, prefix in (("open", ".retired-"), ("os.rmdir", ".cleanup-")):
            with self.subTest(event=event):
                first = self.append()
                folder = Path(first["path"]).parent
                result = self.inject([first], f"""
    if event == {event!r} and str(args[0]).startswith({prefix!r}):
        raise PermissionError("simulated directory failure")
""")
                parent = folder if prefix == ".cleanup-" else folder.parent
                actual, = parent.glob(prefix + "*")
                self.assertTrue(result["delivered"])
                self.assertEqual(result["remaining"], [str(actual)])
                self.assertTrue(self.clean([first])["delivered"])
                self.assertFalse(actual.exists())

    def test_detached_failure_reports_actual_directory(self):
        first = self.append()
        folder = Path(first["path"]).parent
        for _ in range(2):
            result = self.inject([first], """
    if event == "os.rmdir" and args[0].startswith(".retired-"):
        raise OSError("simulated removal failure")
""")
            self.assertTrue(result["delivered"])
            self.assertFalse(folder.exists())
            detached, = folder.parent.glob(".retired-*")
            self.assertEqual(result["remaining"], [str(detached)])
        self.assertTrue(self.clean([first])["delivered"])
        self.assertFalse(detached.exists())

    def test_detached_crash(self):
        first = self.append()
        self.inject([first], """
    if event == "os.rmdir" and args[0].startswith(".retired-"):
        os._exit(77)
""", crash=True)
        self.assertTrue(self.clean([first])["delivered"])
        self.assertFalse(list(Path(first["path"]).parent.parent.glob(".retired-*")))

    def test_final_rmdir(self):
        for after in (False, True):
            with self.subTest(after=after):
                first = self.append()
                self.inject([first], f"""
    if event == "os.rmdir" and args[0] == target.parent.name and not {after}:
        os._exit(77)
    if event == "sdd.directory_removed" and args[0] == target.parent.name and {after}:
        os._exit(77)
""", crash=True)
                folder = Path(first["path"]).parent
                self.assertEqual(folder.exists(), not after)
                self.assertTrue(self.clean([first])["delivered"])
                self.assertFalse(folder.exists())
                self.clean([first], expected=1)
