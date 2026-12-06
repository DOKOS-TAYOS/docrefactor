# Opt-in synthetic scale benchmark (B3)

The existing 1k/10k benchmark remains unchanged and runs in ordinary CI. The new standard-library scale benchmark is a separate offline path. It creates a new synthetic workspace only, never takes an existing source, and refuses insufficient estimated free space before creating anything. Run with an explicit size and new destination:

```sh
python -m docrefactor.scale_benchmark synthetic-100k --files 100000 --modify-every 100
python -m docrefactor.scale_benchmark synthetic-1m --files 1000000 --modify-every 100
```

The free-space estimate is 16 KiB per file plus 128 MiB (approximately 1.65 GiB and 15.38 GiB for these profiles); it is a conservative planning allowance, not a reservation or guarantee. The workspace persists for independent inspection and consumes real filesystem space. Do not execute large profiles on production storage; no automatic deletion is performed. Small uniform generated documents with four sizes and 250 files per directory make validation bounded by fanout (root at most 4,000 groups), without retaining all source bytes in memory. Two complete scans, exact independent file-byte and paginated path/size/mtime/link-count checks, aggregate manifest hashes, report counts/bytes and one metadata delta summary are required. No claim of exact per-row delta verification at million-file scale: repeated dynamic comparison pages and materialization are excluded from this profile (existing 1k/10k tests retain those checks).

Results include elapsed phase times, SQLite main-file bytes, pre-run free space, ancestor-check counters, logical bytes and process lifetime peak RSS/working set (Linux getrusage or Windows GetProcessMemoryInfo). Linux /proc/self/io reports process counters; Windows GetProcessIoCounters reports transfer bytes and operation counts. Counter deltas are process-wide, include SQLite and validation where applicable, and may count cached or non-storage transfers; they are not physical disk I/O or per-file syscalls. Missing measurements are unknown, not zero. Peak memory is cumulative process peak, not an isolated phase peak. Run each profile in a fresh process for comparison. No OS cache control, repeated samples, SLA, live SMB, native journal, incremental speedup or real document workload claims.

A 260-file test exercises the same implementation in ordinary CI, plus validation of large-size admission and insufficient-space rejection. The original large profiles were opt-in. The 100k profile is now measured in the focused acceptance workflow; 1M remains opt-in and unmeasured. Record exact SHA, OS, Python/SQLite, disk/filesystem context, sample counts, resource metrics and failures before accepting scale. Larger execution belongs to G unless evidence requires earlier optimization.

## Package 6 acceptance workflow

The focused Distribution and scale workflow runs the existing 100,000-file profile from an installed wheel on Linux and Windows Python 3.12. The workflow triggers on relevant packaging/scale changes and can be dispatched manually; the ordinary 1k/10k CI remains unchanged. It verifies the complete synthetic run, manifest and source bytes, plus positive peak-memory and available initial-scan process I/O counters. Both Linux and Windows profiles passed at c519d34e612fcae929f341ec71951f637832ec58 (four jobs; see DISTRIBUTION_ACCEPTANCE.md). The 1M profile remains opt-in via the existing CLI and requires adequate dedicated storage/time. No production-scale claim or published artifact.
