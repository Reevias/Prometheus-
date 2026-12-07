# Updates

## R-1 Updates run new code with no yes and no signature — **High** · owner's choice (4 Dec 2026)
- **What could happen:** anyone who can push to your GitHub repo (a stolen GitHub token or account) gets their code
  run on your laptop the next night: Prometheus pulls it and restarts on it by itself.
- **Protects you today:** only the exact reviewed commit is fast-forwarded; git hooks are off during the update; a
  change to `pyproject.toml` or a new top-level folder needs your yes; no update while a task runs or STOP ALL is on.
- **Would close it:** a signing key (updates must carry your signature), or asking before every update.
- **Decision:** you chose on 4 Dec 2026 to keep automatic updates. Accepted risk; it stays on this list.
  Threat model TM-8, finding F22, attack test A32.
