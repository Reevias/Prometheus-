"""Persistent, asynchronous streaming terminal execution with process-tree cleanup."""
from __future__ import annotations

import asyncio
import codecs
import os
import signal
import subprocess
import threading
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from prometheus.jobs import limits as _limits
from prometheus.safety.paths import PathBlocked, PathPolicy
from prometheus.safety.secrets import PATTERNS, KEY_NAMES, get_secret, known_secret_values

MAX_TERMINAL_OUTPUT_CHARS = 50_000
DEFAULT_TIMEOUT = 30.0
MAX_TIMEOUT = 300.0


@dataclass
class TerminalResult:
    command: list[str]
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    cancelled: bool = False
    duration: float = 0.0


def scrub_secrets(text: str) -> str:
    """Scrub sensitive API keys, tokens, and credentials from terminal output."""
    if not text:
        return ""
    import re
    result = text
    for label, rx_pattern in PATTERNS.items():
        rx = re.compile(rx_pattern)
        result = rx.sub(f"[REDACTED_{label.upper().replace(' ', '_')}]", result)
    try:
        for val in known_secret_values():
            if val and len(val) >= 12:
                result = result.replace(val, "[REDACTED_SAVED_SECRET]")
    except Exception:
        pass
    return result


SAFE_ENV_ALLOWLIST = frozenset({
    # Windows system essentials
    "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATH", "PATHEXT",
    "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE", "HOMEPATH",
    "APPDATA", "LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "PROCESSOR_LEVEL",
    "OS",
    # Unix system essentials
    "HOME", "USER", "SHELL", "LANG", "LC_ALL", "TMPDIR", "TERM",
    # Python environment essentials
    "VIRTUAL_ENV",
})

BLOCKED_SECRET_SUBSTRINGS = (
    "KEY", "TOKEN", "SECRET", "PASSWORD", "AUTH", "CREDENTIAL", "PRIVATE"
)


def build_isolated_environment(env_overrides: dict[str, str] | None = None) -> dict[str, str]:
    """Construct a clean, minimal environment isolated from parent credentials and API keys.

    Only permits explicit system essentials from SAFE_ENV_ALLOWLIST.
    Explicitly filters out all credential and secret variables present in the parent
    environment (e.g. ANTHROPIC_API_KEY, OPENAI_API_KEY, GITHUB_TOKEN).
    Deliberate non-secret overrides can be passed via env_overrides.
    """
    clean_env: dict[str, str] = {}
    for k, v in os.environ.items():
        k_upper = k.upper()
        if k_upper in SAFE_ENV_ALLOWLIST:
            if any(sub in k_upper for sub in BLOCKED_SECRET_SUBSTRINGS):
                continue
            clean_env[k] = v

    if env_overrides:
        for k, v in env_overrides.items():
            if not overrides_allowed(k, v):
                raise ValueError(f"Environment override {k!r} is not allowed (it looks like a secret, or it could "
                                 f"change which program runs)")
            clean_env[str(k)] = str(v)

    return clean_env


# Variables that decide which program or code actually runs. An approved "git status" must stay git status.
HIJACK_NAMES = frozenset({
    "PATH", "PATHEXT", "COMSPEC", "SYSTEMROOT", "WINDIR", "SHELL", "BASH_ENV", "ENV", "ZDOTDIR", "IFS",
    "NODE_OPTIONS", "NODE_PATH", "PERL5OPT", "PERL5LIB", "PERLLIB", "RUBYOPT", "RUBYLIB",
    "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "CLASSPATH", "PSMODULEPATH",
    "PROMPT_COMMAND", "EDITOR", "VISUAL", "PAGER", "LESSOPEN", "BROWSER", "SSH_ASKPASS", "SUDO_ASKPASS",
    "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME",   # where tools read their config
})
HIJACK_PREFIXES = ("LD_", "DYLD_", "GIT_", "PYTHON", "NPM_CONFIG_", "PIP_", "CARGO_", "RUSTC")
HIJACK_OK = frozenset({"PYTHONIOENCODING", "PYTHONUTF8", "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE"})


def overrides_allowed(name: object, value: object) -> bool:
    """True if a caller-supplied environment variable is safe to give a command.

    Refused: names that mention a key, token, password etc.; names that change which program or code runs (PATH,
    LD_PRELOAD, GIT_*, NODE_OPTIONS, ...); values that match a known secret pattern or contain one of the owner's
    saved keys. If the saved keys can't be checked, the value is refused (fail closed).
    """
    import re
    k, v = str(name), str(value)
    if not k or "=" in k or "\0" in k or "\0" in v:
        return False
    ku = k.upper()
    if any(sub in ku for sub in BLOCKED_SECRET_SUBSTRINGS):
        return False
    if ku in HIJACK_NAMES or (ku.startswith(HIJACK_PREFIXES) and ku not in HIJACK_OK):
        return False
    for rx_pattern in PATTERNS.values():
        if re.search(rx_pattern, v):
            return False
    try:
        saved_all = [get_secret(secret_name) for secret_name in KEY_NAMES] + known_secret_values()
        for saved in saved_all:
            if saved and len(saved) >= 12 and saved in v:
                return False
    except Exception:
        return False
    return True


def redact_command(argv: list[str]) -> list[str]:
    """Return a diagnostic copy of argv with sensitive tokens/credentials scrubbed."""
    return [scrub_secrets(arg) for arg in argv]


class WinJobManager:
    """Encapsulates Windows Job Object lifecycle for descendant process cleanup.

    Ensures that when the job object is closed, all spawned child and grandchild
    processes are immediately and unconditionally terminated by the Windows kernel.
    """

    def __init__(self, memory_limit: int | None = None):
        self.job_handle = None
        self.memory_limit = memory_limit            # bytes all its processes may use together (M5 5.3), or None
        self._close_lock = threading.Lock()
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.windll.kernel32
            k32.CreateJobObjectW.restype = wintypes.HANDLE
            k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            job = k32.CreateJobObjectW(None, None)
            if job:
                class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
                    _fields_ = [
                        ("PerProcessUserTimeLimit", ctypes.c_int64),
                        ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD),
                        ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t),
                        ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t),
                        ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD),
                    ]
                class IO_COUNTERS(ctypes.Structure):
                    _fields_ = [("r_op", ctypes.c_uint64), ("w_op", ctypes.c_uint64), ("o_op", ctypes.c_uint64),
                                ("r_xfer", ctypes.c_uint64), ("w_xfer", ctypes.c_uint64), ("o_xfer", ctypes.c_uint64)]
                class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
                    _fields_ = [
                        ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                        ("IoInfo", IO_COUNTERS),
                        ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryLimit", ctypes.c_size_t),
                        ("PeakJobMemoryLimit", ctypes.c_size_t),
                    ]
                info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
                info.BasicLimitInformation.LimitFlags = 0x00002000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                if memory_limit:
                    info.BasicLimitInformation.LimitFlags |= 0x00000200  # JOB_OBJECT_LIMIT_JOB_MEMORY
                    info.JobMemoryLimit = int(memory_limit)
                self._info_type = JOBOBJECT_EXTENDED_LIMIT_INFORMATION
                JobObjectExtendedLimitInformation = 9
                res = k32.SetInformationJobObject(
                    job,
                    JobObjectExtendedLimitInformation,
                    ctypes.byref(info),
                    ctypes.sizeof(info),
                )
                if res:
                    self.job_handle = job
                else:
                    k32.CloseHandle(job)

    def assign_process(self, pid: int) -> bool:
        """Assign target process to Win32 Job Object."""
        if not self.job_handle or sys.platform != "win32":
            return False
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        PROCESS_SET_QUOTA = 0x0100
        PROCESS_TERMINATE = 0x0001
        h_proc = k32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
        if not h_proc:
            return False
        try:
            return bool(k32.AssignProcessToJobObject(self.job_handle, h_proc))
        finally:
            k32.CloseHandle(h_proc)

    def limits_set(self) -> bool:
        """Read the limits back from Windows: kill-on-close, and the memory cap when one was asked for."""
        if not self.job_handle or sys.platform != "win32":
            return False
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        k32.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                                  ctypes.c_void_p]
        info = self._info_type()
        if not k32.QueryInformationJobObject(self.job_handle, 9, ctypes.byref(info), ctypes.sizeof(info), None):
            return False
        flags = info.BasicLimitInformation.LimitFlags
        if not flags & 0x00002000:
            return False
        return not self.memory_limit or (bool(flags & 0x00000200) and info.JobMemoryLimit == self.memory_limit)

    def close(self):
        """Close job object handle, triggering kernel cleanup of all descendant processes. Safe to call twice and
        from two threads at once (Stop all and the command's own clean-up): the handle is closed exactly once."""
        with self._close_lock:
            if self.job_handle and sys.platform == "win32":
                import ctypes
                ctypes.windll.kernel32.CloseHandle(self.job_handle)
            self.job_handle = None


def resume_process_threads(pid: int) -> int:
    """Resume the suspended threads of a process so it starts running inside its Job Object.

    Returns how many threads were resumed. Raises OSError if the threads can't be listed, if any ResumeThread call
    fails, or if no thread of the process was found (it would otherwise stay suspended for ever).
    """
    if sys.platform != "win32":
        return 0
    import ctypes
    k32 = ctypes.windll.kernel32
    TH32CS_SNAPTHREAD = 0x00000004
    THREAD_SUSPEND_RESUME = 0x0002

    class THREADENTRY32(ctypes.Structure):
        _fields_ = [
            ("dwSize", ctypes.c_ulong),
            ("cntUsage", ctypes.c_ulong),
            ("th32ThreadID", ctypes.c_ulong),
            ("th32OwnerProcessID", ctypes.c_ulong),
            ("tpBasePri", ctypes.c_long),
            ("tpDeltaPri", ctypes.c_long),
            ("dwFlags", ctypes.c_ulong),
        ]

    k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    k32.OpenThread.restype = ctypes.c_void_p
    k32.ResumeThread.restype = ctypes.c_ulong
    k32.ResumeThread.argtypes = [ctypes.c_void_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    k32.Thread32First.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k32.Thread32Next.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    INVALID = ctypes.c_void_p(-1).value
    resumed = 0
    h_snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
    if not h_snap or h_snap == INVALID:
        raise OSError("CreateToolhelp32Snapshot failed to inspect process threads")
    try:
        te = THREADENTRY32()
        te.dwSize = ctypes.sizeof(THREADENTRY32)
        if k32.Thread32First(h_snap, ctypes.byref(te)):
            while True:
                if te.th32OwnerProcessID == pid:
                    h_thread = k32.OpenThread(THREAD_SUSPEND_RESUME, False, te.th32ThreadID)
                    if not h_thread:
                        raise OSError(f"OpenThread failed for thread {te.th32ThreadID} of process {pid}")
                    try:
                        if k32.ResumeThread(h_thread) == 0xFFFFFFFF:
                            raise OSError(f"ResumeThread failed for thread {te.th32ThreadID} of process {pid}")
                        resumed += 1
                    finally:
                        k32.CloseHandle(h_thread)
                if not k32.Thread32Next(h_snap, ctypes.byref(te)):
                    break
    finally:
        k32.CloseHandle(h_snap)
    if resumed == 0:
        raise OSError(f"No threads of process {pid} were found to resume")
    return resumed


def kill_process_tree(pid: int) -> None:
    """Reliably terminate a process and all its descendants."""
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
        except Exception:
            pass
    else:
        # Commands start in their own session (start_new_session=True), so their group id is their own pid.
        # Never signal any other group: before this check, killing a command also killed Prometheus itself.
        try:
            pgid = os.getpgid(pid)
        except Exception:
            pgid = None
        if pgid is not None and pgid == pid and pgid != os.getpgrp():
            try:
                os.killpg(pgid, signal.SIGKILL)
                return
            except Exception:
                pass
        try:
            os.kill(pid, signal.SIGKILL)
        except Exception:
            pass


class AsyncTerminal:
    """Asynchronous, streaming terminal execution engine with process tree confinement."""

    def __init__(self, policy: PathPolicy):
        self.policy = policy

    async def execute(
        self,
        argv: list[str],
        cwd: Path | str,
        timeout: float = DEFAULT_TIMEOUT,
        env_overrides: dict[str, str] | None = None,
        on_stdout: Callable[[str], None] | None = None,
        on_stderr: Callable[[str], None] | None = None,
        cancel_event: asyncio.Event | None = None,
        max_output_chars: int = MAX_TERMINAL_OUTPUT_CHARS,
    ) -> TerminalResult:
        """Execute argv with shell=False, streaming output, timeout, and Job Object cleanup."""
        if not argv:
            raise ValueError("argv cannot be empty")
        from prometheus.jobs.runner import raise_if_step_stopped

        raise_if_step_stopped()             # a cancelled or paused graph step starts no program

        # Validate cwd via PathPolicy
        canonical_cwd = self.policy.check_read(cwd)
        if not canonical_cwd.exists() or not canonical_cwd.is_dir():
            raise FileNotFoundError(f"Working directory does not exist or is not a folder: {cwd}")

        timeout = min(max(0.1, timeout), MAX_TIMEOUT)

        env = build_isolated_environment(env_overrides=env_overrides)
        tag = None
        if sys.platform != "win32":
            tag = _limits.new_tag()
            env[_limits.TAG_VAR] = tag          # Linux: everything it starts carries this, even after setsid() (F21)

        creationflags = 0
        if sys.platform == "win32":
            CREATE_SUSPENDED = 0x00000004
            creationflags = subprocess.CREATE_NO_WINDOW | CREATE_SUSPENDED

        start_time = time.time()
        cap = _limits.cap_for_current()
        job = WinJobManager(memory_limit=cap) if cap else WinJobManager()   # capped inside a child agent (M5 5.3)

        spawn_kwargs: dict = {"creationflags": creationflags} if sys.platform == "win32" else {"start_new_session": True}
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                cwd=str(canonical_cwd),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                **spawn_kwargs,
            )
        except BaseException:
            job.close()
            raise

        # POSIX: the command leads its own process group (start_new_session), recorded now so it is never
        # re-derived from a pid that may have been reused after the command exited.
        pgid = proc.pid if sys.platform != "win32" else None
        if sys.platform != "win32":
            _limits.cap_memory_posix(proc.pid, cap)   # Linux has no Job Object: a per-process cap instead (F21)
        created = _limits._created(proc.pid)

        async def stop_all() -> None:
            """Kill the command and everything it started, then reap it."""
            if sys.platform == "win32":
                # Kill the command first (TerminateProcess, exit code 1): processes ended by closing the job
                # report exit code 0, which would look like success. Then close the job to end its children.
                if proc.returncode is None:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                job.close()          # kill-on-close ends the rest of the tree
            else:
                # the group, everything below the command and everything carrying its mark (F21: setsid escapes)
                _limits.end_tree_posix(proc.pid, pgid, tag, created if proc.returncode is None else None)
            if proc.returncode is None:
                try:
                    await asyncio.wait_for(proc.wait(), timeout=2.0)
                except BaseException:
                    pass

        if sys.platform == "win32":
            assigned = job.assign_process(proc.pid)
            if not assigned:
                try:
                    proc.kill()
                except Exception:
                    pass
                job.close()
                raise RuntimeError(
                    f"Security failure: Failed to assign process {proc.pid} to Job Object before execution"
                )
            try:
                resume_process_threads(proc.pid)
            except BaseException as err:
                # fail safe: a half-resumed or still-suspended process is killed, and the job closed
                kill_process_tree(proc.pid)
                try:
                    proc.kill()
                except Exception:
                    pass
                job.close()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=2.0)
                except Exception:
                    pass
                raise RuntimeError(f"Security failure: could not resume process {proc.pid} safely: {err}") from err

        stdout_buf: list[str] = []
        stderr_buf: list[str] = []
        stdout_chars = 0
        stderr_chars = 0
        stdout_truncated = False
        stderr_truncated = False

        STREAM_CHUNK_SIZE = 8192
        MAX_UNBROKEN = 4 * STREAM_CHUNK_SIZE

        async def read_stream(stream: asyncio.StreamReader, is_stdout: bool):
            nonlocal stdout_chars, stderr_chars, stdout_truncated, stderr_truncated
            callback = on_stdout if is_stdout else on_stderr
            line_buffer = ""

            def handle_token(text: str):
                nonlocal stdout_chars, stderr_chars, stdout_truncated, stderr_truncated
                scrubbed = scrub_secrets(text)
                if callback:
                    try:
                        callback(scrubbed)
                    except Exception:
                        pass

                if is_stdout:
                    if stdout_chars < max_output_chars:
                        if stdout_chars + len(scrubbed) > max_output_chars:
                            remaining = max_output_chars - stdout_chars
                            stdout_buf.append(scrubbed[:remaining])
                            stdout_buf.append(f"\n[Output truncated at {max_output_chars} characters]")
                            stdout_chars = max_output_chars
                            stdout_truncated = True
                        else:
                            stdout_buf.append(scrubbed)
                            stdout_chars += len(scrubbed)
                    elif not stdout_truncated:
                        stdout_buf.append(f"\n[Output truncated at {max_output_chars} characters]")
                        stdout_truncated = True
                else:
                    if stderr_chars < max_output_chars:
                        if stderr_chars + len(scrubbed) > max_output_chars:
                            remaining = max_output_chars - stderr_chars
                            stderr_buf.append(scrubbed[:remaining])
                            stderr_buf.append(f"\n[Output truncated at {max_output_chars} characters]")
                            stderr_chars = max_output_chars
                            stderr_truncated = True
                        else:
                            stderr_buf.append(scrubbed)
                            stderr_chars += len(scrubbed)
                    elif not stderr_truncated:
                        stderr_buf.append(f"\n[Output truncated at {max_output_chars} characters]")
                        stderr_truncated = True

            # one decoder per stream, so a character split between two reads is decoded correctly
            decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
            while True:
                # Bounded chunked stream reads (prevents memory exhaustion on newline-free output)
                chunk = await stream.read(STREAM_CHUNK_SIZE)
                if not chunk:
                    line_buffer += decoder.decode(b"", final=True)
                    break
                line_buffer += decoder.decode(chunk)
                while "\n" in line_buffer:
                    line, line_buffer = line_buffer.split("\n", 1)
                    handle_token(line + "\n")
                # A long line without a newline is passed on in pieces, cut at a space so a secret is never split
                # across two pieces (secrets have no spaces). Without any space it is cut at MAX_UNBROKEN.
                while len(line_buffer) >= STREAM_CHUNK_SIZE:
                    cut = max(line_buffer.rfind(" ", 0, STREAM_CHUNK_SIZE), line_buffer.rfind("\t", 0, STREAM_CHUNK_SIZE))
                    if cut > 0:
                        handle_token(line_buffer[:cut + 1])
                        line_buffer = line_buffer[cut + 1:]
                    elif len(line_buffer) >= MAX_UNBROKEN:
                        handle_token(line_buffer[:MAX_UNBROKEN])
                        line_buffer = line_buffer[MAX_UNBROKEN:]
                    else:
                        break

            if line_buffer:
                handle_token(line_buffer)
                line_buffer = ""

        reader_task_out = asyncio.create_task(read_stream(proc.stdout, True))
        reader_task_err = asyncio.create_task(read_stream(proc.stderr, False))

        timed_out = False
        cancelled = False

        async def wait_process():
            # Not proc.wait(): since Python 3.12 it also waits for the output pipes to close, so a background child
            # holding them would look like the command still running. The exit code is set as soon as it exits.
            while proc.returncode is None:
                await asyncio.sleep(0.02)

        async def wait_cancel():
            if cancel_event is not None:
                await cancel_event.wait()

        tasks = [asyncio.create_task(wait_process())]
        if cancel_event is not None:
            tasks.append(asyncio.create_task(wait_cancel()))

        program = _limits.track(proc.pid, pgid, job, tag=tag)   # a child agent's program: Stop all / cancel can end it
        try:
            done, pending = await asyncio.wait(
                tasks,
                timeout=timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )

            for t in pending:
                t.cancel()

            if not done:
                timed_out = True
                await stop_all()
            elif cancel_event is not None and cancel_event.is_set() and proc.returncode is None:
                cancelled = True
                await stop_all()
            else:
                # The command finished. Its output may still be in the pipes; a background child that kept the
                # pipes open must not turn this into a timeout, so wait briefly, then stop whatever is left.
                try:
                    await asyncio.wait_for(
                        asyncio.gather(reader_task_out, reader_task_err, return_exceptions=True), timeout=2.0)
                except asyncio.TimeoutError:
                    await stop_all()
            if timed_out or cancelled:
                try:
                    await asyncio.wait_for(
                        asyncio.gather(reader_task_out, reader_task_err, return_exceptions=True), timeout=1.0)
                except asyncio.TimeoutError:
                    pass

        finally:
            # also runs when the caller cancels this coroutine: never leave the command running
            if proc.returncode is None:
                await stop_all()
            elif sys.platform != "win32":
                _limits.end_tree_posix(proc.pid, pgid, tag)   # leftovers of a finished command, setsid ones too
            job.close()
            _limits.untrack(program)
            reader_task_out.cancel()
            reader_task_err.cancel()

        exit_code = proc.returncode if proc.returncode is not None else -1
        duration = time.time() - start_time

        return TerminalResult(
            command=redact_command(argv),
            exit_code=exit_code,
            stdout="".join(stdout_buf),
            stderr="".join(stderr_buf),
            timed_out=timed_out,
            cancelled=cancelled,
            duration=duration,
        )
