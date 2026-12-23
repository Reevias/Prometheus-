# M9 tests on Windows

- Tested HEAD at launch: `ce07f6b` on m9-laptop-results. Prometheus source at 0cb22be.
- Windows: Microsoft Windows NT 10.0.26100.0
- Python 3.14.10, pytest 9.2.0
- Command: `..\.venv-m9\Scripts\python -m pytest -q -p no:cacheprovider`
- PROMETHEUS_HOME: C:\Users\<user>\Documents\Codex\2026-12-23\okay-u-will-be-doing-check\tmp-data-tests
- The results branch advanced with documentation and gallery files during the run. No application source changed.
- Windows recorded Modern Standby during this run. The elapsed time is the exact pytest output, including pauses. The suite was not restarted.

## First run

    1 failed, 2521 passed, 70 skipped, 1 xfailed, 2 warnings in 20957.21s (5:49:17)

## Failures and errors

- tests/test_models.py::test_an_ai_that_cant_plan_hands_over_to_the_next
    - First run: subprocess.TimeoutExpired: Command '['git', '-c', 'user.name=Prometheus', '-c', 'user.email=prometheus@localhost', '-c', 'commit.gpgsign=false', 'commit', '-q', '-m', 'Initial prompts', '--allow-empty']' timed out after 30 seconds
    - Only retry: passed

Only the failed IDs ran again, once.

    1 passed in 13.17s

## Offline health in the isolated home

Exit 1.

~~~text
Something is broken and needs fixing.

[FAIL] AI models: No AI can answer right now.
        Fix: Start Ollama, or add a free OpenRouter key in Settings → AI models and keys.
[WARN] Password: No password is set, so anyone who can open the page can use it.
        Fix: Run `prometheus init` to set one.
[WARN] Keys: No AI key is saved. Free local AI still works if Ollama runs.
        Fix: Settings → AI models and keys: add a free OpenRouter key.
[WARN] Local AI (Ollama): Ollama doesn't answer at http://127.0.0.1:11434.
        Fix: Start the Ollama app. Without it, private questions use the cloud AIs or wait.
[WARN] Memory meaning search: Chosen model needs the fastembed package, which isn't installed.
        Fix: Run `pip install fastembed` in the Prometheus folder; until then search uses words only.
[??  ] Background workers: Only checked while Prometheus is running (System → Health in the app).
[OK  ] Python: Python 3.14.10.
[OK  ] Memory database: The database file is healthy.
[OK  ] Activity record: The record of what Prometheus did is intact.
[OK  ] Disk space: 276 GB free.
[OK  ] Background tasks: 1 unfinished, none stuck.
[OK  ] Stop all: Not stopped; Prometheus is free to work.
[OK  ] Cloud copy link: No cloud copy is set up (optional).
[OK  ] Phone link: No phone is linked (optional).
~~~
