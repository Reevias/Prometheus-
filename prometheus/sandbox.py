"""Run a Python script safely, for sums, data and charts.

Two ways, picked automatically:
- Windows Sandbox (Windows Pro, when its feature is on): a throwaway Windows that disappears afterwards, with no
  network unless allowed. Slower to start (about 30 seconds) and uses about 1 GB of memory.
- Otherwise, a locked-down Python: a separate Python process in its own scratch folder with an audit hook that
  blocks the internet (unless allowed), starting programs, loading DLLs, and touching files outside the scratch
  folder. It gets no keys or settings (an empty environment), a 60-second limit and a memory limit.

The locked-down Python is strong against mistakes and ordinary scripts, not a wall against deliberately hostile
code, which is why every new script is shown to the owner and asked about first.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig
import time
from dataclasses import dataclass, field
from pathlib import Path

TIME_LIMIT = 60
MEMORY_MB = 1024
OUTPUT_CHARS = 20_000
NEEDS_NET = "PROMETHEUS-SANDBOX-NEEDS-NETWORK"
GUARD_NAME = "_prometheus_guard.py"
SCRIPT_NAME = "script.py"

GUARD = r'''
import os, re, sys
SCRATCH = os.path.realpath(sys.argv[1])
NET = sys.argv[2] == "1"
SCRIPT = os.path.join(SCRATCH, "script.py")
PACKAGES = sys.argv[4:]          # a venv's package folders (Windows); their .pth files are read below
sys.path.extend(PACKAGES)
READ_ROOTS = tuple({os.path.realpath(p) for p in (sys.prefix, sys.base_prefix, sys.exec_prefix, *sys.path) if p}
                   | {SCRATCH})
# private places: the owner's user folder (and other users'), and Prometheus's own data (keys, memory)
PRIVATE = tuple(os.path.realpath(p) for p in sys.argv[3].split(os.pathsep) if p)
NEEDS_NET = "PROMETHEUS-SANDBOX-NEEDS-NETWORK"
NET_EVENTS = {"socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr",
              "socket.sendto", "socket.sendmsg", "urllib.Request", "http.client.connect", "ftplib.connect",
              "smtplib.connect", "imaplib.open", "poplib.connect", "telnetlib.Telnet.open", "webbrowser.open"}
PROC_PREFIXES = ("subprocess.", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.fork", "os.forkpty",
                 "os.startfile", "os.kill", "os.killpg", "_winapi.", "pty.spawn")
# looking up a function that starts programs or loads code (ctypes.pythonapi.system, getattr(libc, "popen")...) is
# refused: it would run a command with no subprocess or os.system event for the other rules to see
DANGEROUS_SYMBOLS = re.compile(r"^_?(system|popen|exec\w*|fexecve|fork|vfork|clone\w*|posix_spawn\w*|spawn\w*|dlopen|dlmopen|"
                               r"syscall|ptrace|kill|killpg|WinExec|CreateProcess\w*|ShellExecute\w*|LoadLibrary\w*|"
                               r"NtCreate\w*|NtOpen\w*|WriteProcessMemory|VirtualAlloc\w*|CreateRemoteThread)$", re.I)
CTYPES_OK = [False]           # one dlopen(None) is allowed: the one `import ctypes` itself makes
CHANGE_EVENTS = {"os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.link", "os.symlink",
                 "os.truncate", "os.utime", "shutil.rmtree", "shutil.copyfile", "shutil.copymode", "shutil.copystat",
                 "shutil.move", "shutil.chown", "os.removexattr", "os.setxattr"}
LIST_EVENTS = {"os.listdir", "os.scandir", "glob.glob", "os.walk"}
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC

def _inside(path, roots):
    try:
        p = os.path.realpath(os.fsdecode(path))
    except Exception:
        return False
    return any(p == r or p.startswith(r.rstrip(os.sep) + os.sep) for r in roots)

def _no(why):
    raise PermissionError("Prometheus sandbox: " + why)

def hook(event, args):
    if event in NET_EVENTS:
        if not NET:
            sys.__stderr__.write("\n" + NEEDS_NET + "\n")
            _no("this script has no internet. Ask Prometheus to run it with the internet if it needs it.")
        return
    if event.startswith(PROC_PREFIXES):
        _no("starting other programs isn't allowed.")
    if event == "import" and args and args[0] == "ctypes":
        CTYPES_OK[0] = True
        return
    if event == "ctypes.dlopen":
        name = args[0] if args else None
        if name is None:
            if CTYPES_OK[0]:
                CTYPES_OK[0] = False          # ctypes' own start-up; any later dlopen(None) is a script's
                return
            _no("loading the system's own libraries isn't allowed.")
        if not os.path.isabs(os.fsdecode(name)) or not _inside(name, READ_ROOTS):
            _no("loading DLLs isn't allowed.")   # "kernel32" or "libc.so.6" would bypass every other rule
        return
    if event in ("ctypes.dlsym", "ctypes.dlsym/handle"):
        name = args[1] if len(args) > 1 else ""
        name = name.decode("latin-1") if isinstance(name, bytes) else str(name)
        if DANGEROUS_SYMBOLS.match(name):
            _no("starting other programs isn't allowed.")
        return
    if event == "os.add_dll_directory":
        if not args or not _inside(args[0], READ_ROOTS):
            _no("loading DLLs isn't allowed.")
        return
    if event == "open":
        path, mode, flags = (list(args) + [None, None, None])[:3]
        if isinstance(path, int) or path is None:
            return
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or \
                  (mode is None and isinstance(flags, int) and flags & WRITE_FLAGS)
        if writing and not _inside(path, (SCRATCH,)):
            _no("it can only save files in its own folder.")
        if not writing and _inside(path, PRIVATE) and not _inside(path, READ_ROOTS):
            _no("it can only read files in its own folder.")
        return
    if event in CHANGE_EVENTS:
        for a in args:
            if isinstance(a, (str, bytes, os.PathLike)) and not _inside(a, (SCRATCH,)):
                _no("it can only change files in its own folder.")
        return
    if event in LIST_EVENTS:
        path = args[0] if args else "."
        if isinstance(path, (str, bytes, os.PathLike)) and _inside(path or ".", PRIVATE) \
                and not _inside(path or ".", READ_ROOTS):
            _no("it can only look inside its own folder.")

def _no_new_programs():
    """Linux: a kernel filter (seccomp) refuses execve/execveat for this process and anything it forks, so no route
    (not even _posixsubprocess.fork_exec, which raises no audit event) can start another program. Threads still work.
    Installed before the script runs; it can't be removed afterwards (M6 audit, open item 4)."""
    if not sys.platform.startswith("linux"):
        return
    import ctypes, platform, struct
    table = {"x86_64": (0xC000003E, (59, 322), True), "aarch64": (0xC00000B7, (221, 281), False)}
    arch, nrs, x32 = table.get(platform.machine(), (None, (), False))
    if arch is None:
        return
    ALLOW, DENY = 0x7FFF0000, 0x00050000 | 1                    # SECCOMP_RET_ALLOW, SECCOMP_RET_ERRNO | EPERM
    prog = [(0x20, 0, 0, 4),                                     # load the architecture
            (0x15, 0, 4, arch),                                  # another architecture: allow (it can't exec ours)
            (0x20, 0, 0, 0),                                     # load the system call number
            (0x35, 3, 0, 0x40000000) if x32 else (0x15, 0, 0, 0xFFFFFFFF),   # x32 calls: refuse
            (0x15, 2, 0, nrs[0]), (0x15, 1, 0, nrs[1]),          # execve / execveat: refuse
            (0x06, 0, 0, ALLOW), (0x06, 0, 0, DENY)]
    raw = b"".join(struct.pack("HBBI", *i) for i in prog)
    buf = ctypes.create_string_buffer(raw, len(raw))
    class FProg(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
    fprog = FProg(len(prog), ctypes.cast(buf, ctypes.c_void_p))
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(38, 1, 0, 0, 0) == 0:                          # PR_SET_NO_NEW_PRIVS
        libc.prctl(22, 2, ctypes.byref(fprog), 0, 0)             # PR_SET_SECCOMP, SECCOMP_MODE_FILTER
    for name in [m for m in sys.modules if m == "ctypes" or m.startswith("ctypes.")]:
        del sys.modules[name]                                    # the script imports ctypes afresh, under the guard

try:
    _no_new_programs()
except Exception:
    pass                                                         # the other limits still apply

sys.argv = [SCRIPT]
sys.path.insert(0, SCRATCH)
os.chdir(SCRATCH)
sys.addaudithook(hook)
if PACKAGES:
    import site                  # after the hook: a .pth line runs under the same rules as the script
    for _p in PACKAGES:
        site.addsitedir(_p)
import runpy
runpy.run_path(SCRIPT, run_name="__main__")
'''


@dataclass
class RunResult:
    ok: bool
    output: str
    files: list[Path] = field(default_factory=list)
    needs_network: bool = False
    how: str = "locked-down Python"
    timed_out: bool = False

    def describe(self) -> str:
        head = ("It worked" if self.ok else "It stopped with an error") + f" (in the {self.how})."
        if self.timed_out:
            head = f"It took longer than {TIME_LIMIT} seconds, so I stopped it."
        files = ("\nFiles made: " + ", ".join(f.name for f in self.files)) if self.files else ""
        out = self.output.strip() or "(it printed nothing)"
        return f"{head}\n```\n{out}\n```{files}"


def windows_sandbox_available() -> bool:
    if os.name != "nt":
        return False
    return (Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsSandbox.exe").exists()


def new_folder(base: Path) -> Path:
    folder = Path(base) / time.strftime("run-%Y%m%d-%H%M%S")
    n = 1
    while folder.exists():
        n += 1
        folder = Path(base) / time.strftime(f"run-%Y%m%d-%H%M%S-{n}")
    folder.mkdir(parents=True)
    return folder


def _env(folder: Path) -> dict:
    """An almost empty environment: no API keys, tokens or settings reach the script."""
    env = {"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "MPLBACKEND": "Agg",
           "HOME": str(folder), "USERPROFILE": str(folder), "TEMP": str(folder), "TMP": str(folder),
           "TMPDIR": str(folder), "MPLCONFIGDIR": str(folder)}
    for k in ("SYSTEMROOT", "SystemRoot", "WINDIR", "PATH", "LANG"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def _posix_limits(memory_mb: int, seconds: int = TIME_LIMIT, processes: int | None = None):
    """Limits for the script's process. CPU time follows its own time limit (M6 audit A6). With processes=0 the kernel
    refuses any new process or thread from it, by any route (M6 audit A1: `_posixsubprocess.fork_exec` raises no audit
    event, so the guard alone can't stop it); root ignores this limit, so Cloudroom never runs as root."""
    def apply():
        import resource

        limit = memory_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        resource.setrlimit(resource.RLIMIT_CPU, (int(seconds) + 5, int(seconds) + 5))
        resource.setrlimit(resource.RLIMIT_FSIZE, (200 * 1024 * 1024, 200 * 1024 * 1024))
        if processes is not None:
            resource.setrlimit(resource.RLIMIT_NPROC, (processes, processes))
    return apply


def _windows_job(proc: subprocess.Popen, memory_mb: int):
    """Put the process in a Job Object with a memory limit; it dies with the job. Best effort."""
    try:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class EXTENDED(ctypes.Structure):
            _fields_ = [("Basic", BASIC), ("Io", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        job = k32.CreateJobObjectW(None, None)
        info = EXTENDED()
        # PROCESS_MEMORY | KILL_ON_JOB_CLOSE | ACTIVE_PROCESS (no child processes)
        info.Basic.LimitFlags = 0x100 | 0x2000 | 0x8
        info.Basic.ActiveProcessLimit = 1
        info.ProcessMemoryLimit = memory_mb * 1024 * 1024
        k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        k32.AssignProcessToJobObject(job, wintypes.HANDLE(int(proc._handle)))
        return job
    except Exception:
        return None


def _private_places(folder: Path) -> list[str]:
    from prometheus.config import data_dir

    home = Path.home().resolve()
    places = [str(home), str(data_dir().resolve())]
    users = home.parent
    if users != Path(users.anchor) and users.name.lower() in ("users", "home"):
        places.append(str(users))                       # other people's folders on this laptop too
    for root in ("/root", os.environ.get("PUBLIC", "")):
        if root and Path(root).exists():
            places.append(root)
    return places


def _new_files(folder: Path) -> list[Path]:
    skip = {GUARD_NAME, SCRIPT_NAME, "stdout.txt", "done.txt", "run.wsb", "run.cmd"}
    return sorted(p for p in folder.rglob("*") if p.is_file() and p.name not in skip
                  and "__pycache__" not in p.parts and not p.name.startswith((".", "fontlist-"))
                  and p.parent.name not in ("matplotlib", ".cache"))


def run_locked(code: str, folder: Path, network: bool = False, timeout: int = TIME_LIMIT,
               memory_mb: int = MEMORY_MB, python: str = "", no_new_processes: bool = False,
               should_stop=None) -> RunResult:
    from prometheus.jobs.runner import raise_if_step_stopped

    raise_if_step_stopped()                 # a cancelled or paused graph step starts no program
    folder = Path(folder).resolve()
    (folder / SCRIPT_NAME).write_text(code, encoding="utf-8")
    (folder / GUARD_NAME).write_text(GUARD, encoding="utf-8")
    executable = python or sys.executable
    packages = []
    if not python and os.name == "nt" and sys.prefix != sys.base_prefix:
        executable = sys._base_executable
        packages = list(dict.fromkeys(sysconfig.get_path(k) for k in ("purelib", "platlib")))
    # A base installation may also contain packages. Load only the venv packages after the standard library.
    flags = ["-I", "-S"] if packages else ["-I"]
    cmd = [executable, *flags, str(folder / GUARD_NAME), str(folder), "1" if network else "0",
           os.pathsep.join(_private_places(folder)), *packages]
    kw = {"cwd": str(folder), "env": _env(folder), "stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE,
          "stderr": subprocess.STDOUT}
    from prometheus.jobs import limits

    tag = None
    if os.name == "nt":
        kw["creationflags"] = 0x08000000          # CREATE_NO_WINDOW
    else:
        kw["preexec_fn"] = _posix_limits(memory_mb, timeout, 0 if no_new_processes else None)
        kw["start_new_session"] = True            # its own process group, so Stop all ends its children too (M7 F12)
        tag = limits.new_tag()                    # and a mark that a setsid() child still carries (review Q18)
        kw["env"] = {**kw["env"], limits.TAG_VAR: tag}
    proc = subprocess.Popen(cmd, **kw)
    job = _windows_job(proc, memory_mb) if os.name == "nt" else None

    # every run is written down, inside a task graph or not: cancel, pause and Stop all end it (M5 F4, M7 F12)
    program = limits.track(proc.pid, pgid=None if os.name == "nt" else proc.pid, tag=tag)
    timed_out = stopped = False
    try:
        end = time.monotonic() + timeout
        while True:                                  # checks `should_stop` while it runs (Cloudroom's cancel)
            try:
                out, _ = proc.communicate(timeout=0.5 if should_stop else max(0.1, end - time.monotonic()))
                break
            except subprocess.TimeoutExpired:
                if should_stop is not None and should_stop():
                    stopped = True
                elif time.monotonic() < end:
                    continue
                else:
                    timed_out = True
                proc.kill()
                out, _ = proc.communicate()
                break
    finally:
        limits.untrack(program)
        _close_job(job)
        if tag:                                      # leftovers of a finished run, setsid() ones too (Q18)
            limits.end_tree_posix(proc.pid, proc.pid, tag)
    text = out.decode("utf-8", "replace")
    if stopped:
        text += "\n(Stopped before it finished.)"
    needs = NEEDS_NET in text
    text = text.replace(NEEDS_NET, "").replace(str(folder / GUARD_NAME), "sandbox")
    text = _tidy_traceback(text)
    if len(text) > OUTPUT_CHARS:
        text = text[:OUTPUT_CHARS] + "\n... (cut short)"
    return RunResult(proc.returncode == 0 and not timed_out and not stopped, text, _new_files(folder),
                     needs and not network, timed_out=timed_out)


def _close_job(job) -> None:
    """Close the Windows Job Object handle (it used to be left open for as long as Prometheus ran; M7 F30)."""
    if job is None or os.name != "nt":
        return
    try:
        import ctypes

        ctypes.WinDLL("kernel32").CloseHandle(job)
    except Exception:                                  # noqa: BLE001 - best effort, like making it
        pass


def _tidy_traceback(text: str) -> str:
    """Hide the sandbox's own lines from error messages so the owner sees only their script."""
    lines = text.splitlines()
    out, skip = [], False
    for line in lines:
        if line.startswith('  File "') and ("runpy" in line or "sandbox" in line or "<frozen runpy>" in line):
            skip = True
            continue
        if skip and line.startswith("    "):
            continue
        skip = False
        out.append(line)
    return "\n".join(out)


# The processes of a running Windows Sandbox. WindowsSandbox.exe only starts it; the sandbox itself lives on in the
# others, so ending the first one alone leaves the script running (M7 review Q54). Only one Windows Sandbox can run
# at a time, so while Prometheus's run is on, these are Prometheus's.
SANDBOX_PROCESSES = ("WindowsSandbox.exe", "WindowsSandboxClient.exe", "WindowsSandboxRemoteSession.exe")


def _close_windows_sandbox(proc) -> None:
    """End a Windows Sandbox run completely: the launcher, then the sandbox window and session (NOT VERIFIED on a
    real Windows Sandbox; GitHub's Windows runners have none)."""
    try:
        proc.kill()
    except Exception:                                  # noqa: BLE001 - it may have ended already
        pass
    taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
    args = [str(taskkill), "/F", "/T"]
    for name in SANDBOX_PROCESSES:
        args += ["/IM", name]
    try:
        subprocess.run(args, capture_output=True, timeout=30)
    except Exception:                                  # noqa: BLE001 - nothing to close, or taskkill missing
        pass


def run_windows_sandbox(code: str, folder: Path, network: bool = False, timeout: int = 240) -> RunResult:
    """Run in Windows Sandbox: this Python's folder is shared read-only, the run folder read-write. The sandbox
    shuts itself down when the script ends. Raises OSError if Windows Sandbox can't start (the caller falls back)."""
    folder = Path(folder).resolve()
    (folder / SCRIPT_NAME).write_text(code, encoding="utf-8")
    py_home = Path(sys.base_prefix)
    cmd = (f'cd /d C:\\work && C:\\py\\python.exe -I script.py > stdout.txt 2>&1 & '
           f'echo %errorlevel% > done.txt & shutdown /s /t 0')
    (folder / "run.cmd").write_text(cmd, encoding="utf-8")
    wsb = f"""<Configuration>
  <Networking>{'Enable' if network else 'Disable'}</Networking>
  <VGpu>Disable</VGpu><AudioInput>Disable</AudioInput><VideoInput>Disable</VideoInput>
  <ClipboardRedirection>Disable</ClipboardRedirection><PrinterRedirection>Disable</PrinterRedirection>
  <MemoryInMB>2048</MemoryInMB>
  <MappedFolders>
    <MappedFolder><HostFolder>{py_home}</HostFolder><SandboxFolder>C:\\py</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>{folder}</HostFolder><SandboxFolder>C:\\work</SandboxFolder><ReadOnly>false</ReadOnly></MappedFolder>
  </MappedFolders>
  <LogonCommand><Command>cmd /c C:\\work\\run.cmd</Command></LogonCommand>
</Configuration>"""
    (folder / "run.wsb").write_text(wsb, encoding="utf-8")
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsSandbox.exe"
    from prometheus.jobs import limits
    from prometheus.jobs.runner import raise_if_step_stopped

    raise_if_step_stopped()
    if limits.stop_requested():
        raise OSError("Everything is stopped, so Windows Sandbox wasn't started.")
    proc = subprocess.Popen([str(exe), str(folder / "run.wsb")])
    program = limits.track(proc.pid)                   # Stop all ends it (M7 F12)
    try:
        end = time.time() + timeout
        while time.time() < end and not (folder / "done.txt").exists():
            if limits.stop_requested():
                _close_windows_sandbox(proc)
                raise OSError("Stopped before Windows Sandbox finished.")
            time.sleep(0.25)
    finally:
        limits.untrack(program)
    if not (folder / "done.txt").exists():
        _close_windows_sandbox(proc)                   # a run that took too long doesn't carry on unseen (Q54)
        raise OSError("Windows Sandbox didn't finish in time.")
    text = (folder / "stdout.txt").read_text("utf-8", "replace") if (folder / "stdout.txt").exists() else ""
    code_ = (folder / "done.txt").read_text().strip()
    needs = not network and any(w in text for w in ("getaddrinfo failed", "NameResolutionError",
                                                    "Failed to establish a new connection", "urlopen error"))
    return RunResult(code_ == "0", text[:OUTPUT_CHARS], _new_files(folder), needs, how="Windows Sandbox")


def run(code: str, base: Path, network: bool = False, use_windows_sandbox: bool = True,
        files: list[Path] | None = None, extra: dict[str, str] | None = None) -> tuple[RunResult, Path]:
    """extra: small text files to put next to the script (a tool's inputs.json)."""
    folder = new_folder(base)
    for f in files or []:
        shutil.copy2(f, folder / Path(f).name)
    for name, text in (extra or {}).items():
        (folder / Path(name).name).write_text(text, encoding="utf-8")
    given = {Path(f).name for f in files or []} | {Path(n).name for n in extra or {}}
    result = None
    if use_windows_sandbox and windows_sandbox_available():
        try:
            result = run_windows_sandbox(code, folder, network)
        except OSError:
            result = None                          # fall back to the locked-down Python
    result = result or run_locked(code, folder, network)
    result.files = [f for f in result.files if f.name not in given]
    return result, folder
