# Before measurements

Windows snapshot at 2026-12-23T06:58:09.7417531+05:30. Counts are processes. No user applications were closed.

- Running matches: msedge (14), brave (27), spotify (7), codex (2)
- No matches: chrome, firefox, opera*, vivaldi, arc, iexplore, ollama*, teams, ms-teams, python
- AC line: Offline. Battery: High.
- Active scheme: Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)
- Browser tab count: NOT DONE. Process counts do not establish tab counts.
- Ollama: no matching process, so the optional run did not apply.

## Standard run

2026-12-23 06:58 local. 366 processes, 0.26 GB available of 7.69 GB. Largest processes in MB: msedgewebview2.exe (273), svchost.exe (239), MsMpEng.exe (212), msedge.exe (164), Zoom.exe (127), msedgewebview2.exe (109).

| Measurement | Median | Run 1 | Run 2 | Run 3 |
|---|---:|---:|---:|---:|
| Startup (s) | 8.96 | 8.96 | 9.35 | 8.65 |
| Idle RAM (MB) | 105.5 | 105.8 | 105.5 | 105.3 |
| RAM under load (MB) | 119.6 | 119.6 | 118.1 | 119.6 |
| Typed answer (ms) | 231 | 363 | 215 | 231 |
| / (ms) | 85 | 77 | 103 | 85 |
| /v3/tasks (ms) | 95 | 68 | 95 | 102 |
| /v3/agents (ms) | 104 | 86 | 104 | 110 |
| /v3/skills (ms) | 246 | 217 | 246 | 259 |
| /v3/memory (ms) | 110 | 104 | 110 | 121 |
| /v3/approvals (ms) | 108 | 112 | 102 | 108 |
| /v3/system (ms) | 169 | 161 | 169 | 181 |
| /settings (ms) | 640 | 686 | 575 | 640 |
| /v3/chats (ms) | 105 | 111 | 103 | 105 |
| Search 2000 notes (ms) | 15.1 | — | — | — |

The script measured memory search once across the benchmark. Worst query: 18.4 ms. The per-run cells are empty because the JSON has no per-run search values.
