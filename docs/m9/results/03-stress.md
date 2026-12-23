# Full Windows stress run

RESULT: all passed

| Workload | Observations | Before MB | After MB |
|---|---|---:|---:|
| Jobs | 50 started, 50 done, 50 ran in 0.48 s. Threads 1 to 1 | 87.1 | 87.2 |
| Chat | 2000 messages. Page 1.44 s (HTTP 200), search 0.036 s, found True. Export 0.1 s (HTTP 200) | 83.3 | 90.5 |
| Folder | 5000 files, 5000 read in 185.3 s, 27.0 files/s, found True | 85.6 | 85.8 |

Highest observed working set across python.exe processes: 102 MB (PID 27684 at 2026-12-23T07:02:07.7696152+05:30). 52 samples on a 10-second schedule. This is a sampled maximum.

The script supplies chat and folder RAM. It omits jobs RAM, so an external Python monitor recorded the process working set at entry and return of stress_jobs.

The workload uses generated content, a stand-in model and an in-process HTTP test client.

| Elapsed s | Python PID | MB |
|---:|---:|---:|
| 0.15 | 21252 | 3 |
| 10.05 | 27684 | 89 |
| 20.02 | 27684 | 95 |
| 30.02 | 27684 | 99 |
| 40.02 | 27684 | 99 |
| 50.02 | 27684 | 102 |
| 60.02 | 27684 | 97 |
| 70.02 | 27684 | 96 |
| 80.02 | 27684 | 97 |
| 90.03 | 27684 | 97 |
| 100.02 | 27684 | 98 |
| 110.02 | 27684 | 101 |
| 120.02 | 27684 | 77 |
| 130.02 | 27684 | 79 |
| 140.02 | 27684 | 80 |
| 150.01 | 27684 | 81 |
| 160.02 | 27684 | 83 |
| 170.02 | 27684 | 78 |
| 180.04 | 27684 | 77 |
| 190.02 | 27684 | 77 |
| 200.02 | 27684 | 77 |
| 210.02 | 27684 | 78 |
| 220.02 | 27684 | 80 |
| 230.03 | 27684 | 78 |
| 240.03 | 27684 | 79 |
| 250.03 | 27684 | 80 |
| 260.03 | 27684 | 83 |
| 270.02 | 27684 | 79 |
| 280.03 | 27684 | 81 |
| 290.03 | 27684 | 80 |
| 300.03 | 27684 | 85 |
| 310.03 | 27684 | 86 |
| 320.02 | 27684 | 86 |
| 330.02 | 27684 | 86 |
| 340.03 | 27684 | 86 |
| 350.02 | 27684 | 86 |
| 360.03 | 27684 | 86 |
| 370.02 | 27684 | 86 |
| 380.02 | 27684 | 86 |
| 390.03 | 27684 | 86 |
| 400.02 | 27684 | 86 |
| 410.02 | 27684 | 86 |
| 420.03 | 27684 | 86 |
| 430.02 | 27684 | 86 |
| 440.02 | 27684 | 86 |
| 450.02 | 27684 | 86 |
| 460.02 | 27684 | 86 |
| 470.03 | 27684 | 86 |
| 480.01 | 27684 | 86 |
| 490.01 | 27684 | 86 |
| 500.02 | 27684 | 86 |
| 510.07 | 27684 | 64 |

The script also printed "NOTE: the soak was too short for a leak verdict." The all command did not request a soak, and the JSON has no soak samples. There is no leak verdict from this run.
