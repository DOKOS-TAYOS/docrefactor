"""Narrow Linux x86-64 kernel isolation for preloaded text parsing.

This is an experimental internal profile, not a general Office/PDF sandbox.
The trusted parent supplies only stdin/stdout pipes and no extra descriptors.
No fallback if the kernel or the system libseccomp cannot enforce the profile.
"""
from __future__ import annotations

import ctypes
import errno
import os
import platform
import stat
import sys

from .core import AuditError

PROFILE = "linux_x86_64_text_v1"
# x86-64 Linux UAPI syscall numbers. Do not reuse on an unreviewed ABI.
LANDLOCK_CREATE_RULESET = 444
LANDLOCK_RESTRICT_SELF = 446
LANDLOCK_CREATE_RULESET_VERSION = 1
PR_SET_NO_NEW_PRIVS = 38
SCMP_ACT_ALLOW = 0x7FFF0000
SCMP_ACT_ERRNO_EPERM = 0x00050000 | errno.EPERM

# Default deny, not a syscall denylist. The parser needs memory allocation,
# pipe I/O, signal runtime bookkeeping, clocks and normal termination.
# In particular no filesystem open/stat/list, socket, IPC, process creation,
# exec, ptrace, signal delivery to other processes, namespace or mount calls.
ALLOWED = (
    "read", "write", "close", "exit", "exit_group",
    "brk", "mmap", "mprotect", "munmap", "mremap", "madvise",
    "futex", "rt_sigaction", "rt_sigprocmask", "rt_sigreturn", "sigaltstack",
    "clock_gettime", "gettimeofday", "getpid", "gettid",
    "sched_yield", "restart_syscall", "getrandom",
)


class Ruleset(ctypes.Structure):
    _fields_ = [("handled_access_fs", ctypes.c_uint64)]


def platform_supported() -> bool:
    return (sys.platform == "linux" and platform.machine() == "x86_64"
            and ctypes.sizeof(ctypes.c_void_p) == 8)


def confine() -> int:
    """Apply irreversible restrictions to this single-threaded child only."""
    if not platform_supported():
        raise AuditError("text_isolation_platform_unsupported")
    if os.getuid() == 0 or os.geteuid() == 0:
        raise AuditError("text_isolation_nonroot_required")
    if not all(stat.S_ISFIFO(os.fstat(fd).st_mode) for fd in (0, 1)):
        raise AuditError("text_isolation_pipes_required")

    try:
        # Load the trusted system libraries before denying all file opens.
        libc = ctypes.CDLL(None, use_errno=True)
        seccomp = ctypes.CDLL("libseccomp.so.2", use_errno=True)
    except OSError as exc:
        raise AuditError("text_isolation_library_unavailable") from exc

    libc.syscall.restype = ctypes.c_long
    libc.prctl.restype = ctypes.c_int
    seccomp.seccomp_init.argtypes = [ctypes.c_uint32]
    seccomp.seccomp_init.restype = ctypes.c_void_p
    seccomp.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    seccomp.seccomp_syscall_resolve_name.restype = ctypes.c_int
    seccomp.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    seccomp.seccomp_rule_add.restype = ctypes.c_int
    seccomp.seccomp_load.argtypes = [ctypes.c_void_p]
    seccomp.seccomp_load.restype = ctypes.c_int
    seccomp.seccomp_release.argtypes = [ctypes.c_void_p]
    seccomp.seccomp_release.restype = None

    abi = libc.syscall(ctypes.c_long(LANDLOCK_CREATE_RULESET), ctypes.c_void_p(),
                       ctypes.c_size_t(0), ctypes.c_uint(LANDLOCK_CREATE_RULESET_VERSION))
    if abi < 3:
        raise AuditError("text_isolation_landlock_unavailable")

    context = seccomp.seccomp_init(SCMP_ACT_ERRNO_EPERM)
    if not context:
        raise AuditError("text_isolation_seccomp_unavailable")
    try:
        for name in ALLOWED:
            number = seccomp.seccomp_syscall_resolve_name(name.encode("ascii"))
            if number < 0 or seccomp.seccomp_rule_add(context, SCMP_ACT_ALLOW, number, 0) != 0:
                raise AuditError("text_isolation_seccomp_rule_failed")
        if libc.prctl(PR_SET_NO_NEW_PRIVS, ctypes.c_ulong(1), ctypes.c_ulong(0),
                      ctypes.c_ulong(0), ctypes.c_ulong(0)) != 0:
            raise AuditError("text_isolation_no_new_privileges_failed")

        # ABI 3 covers FS access bits 0..14 (including REFER and TRUNCATE).
        # ABI 5 additionally supports IOCTL_DEV, bit 15. Empty ruleset denies
        # all handled rights. Seccomp separately denies open/stat/ioctl.
        attrs = Ruleset((1 << (16 if abi >= 5 else 15)) - 1)
        fd = libc.syscall(ctypes.c_long(LANDLOCK_CREATE_RULESET), ctypes.byref(attrs),
                          ctypes.c_size_t(ctypes.sizeof(attrs)), ctypes.c_uint(0))
        if fd < 0:
            raise AuditError("text_isolation_landlock_setup_failed")
        try:
            if libc.syscall(ctypes.c_long(LANDLOCK_RESTRICT_SELF), ctypes.c_int(fd),
                            ctypes.c_uint(0)) != 0:
                raise AuditError("text_isolation_landlock_setup_failed")
        finally:
            os.close(fd)
        # Last privileged setup syscall. After this point default-denied
        # syscalls cannot be re-enabled by the worker.
        if seccomp.seccomp_load(context) != 0:
            raise AuditError("text_isolation_seccomp_load_failed")
    finally:
        seccomp.seccomp_release(context)
    return int(abi)
