# Built-in graphics on Windows

**Comparison NOT DONE.** No paired Task Manager readings were supplied. The automated readings below were taken during pytest. They cannot establish idle or 4K playback accuracy.

- Diagnostics: `8 passed, 1 skipped in 8.67s`
- Ran and passed: `test_on_windows_the_reader_never_crashes_and_gives_none_or_a_real_percentage` (3.719 s in the test log).
- Skipped: `test_off_windows_there_is_no_reading_and_no_made_up_number`.
- Prometheus telemetry: `GPUInfo(model='Intel(R) UHD Graphics', percent=8.0, memory_used_mb=836.9, memory_total_mb=None)`
- Win32_VideoController: `Intel(R) UHD Graphics`. This is a separate Windows inventory reading.
- Task Manager adapter name, Overview gauge and redacted Health report: NOT DONE. Awaiting owner observations.

| Condition | Prometheus | Task Manager | Difference |
|---|---|---|---|
| Idle | NOT DONE | NOT DONE | No synchronized reading |
| Edge, 4K full screen | NOT DONE | NOT DONE | Waiting for playback confirmation and 3D / Video Decode percentages |

The five-sample readings are reserved for the owner session. No match verdict is possible yet.
