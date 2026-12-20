"""Decision log, autonomy levels and the daily decided-for-you and health summaries (ticket #48).

- extract: a Claude Code transcript -> decision-log entries (asks, Sid's answers, corrections, blocks, status pings)
- log: the append-only store, the end-of-turn ingest, the agent's own decisions and their undo
- autonomy: per decision type ask / report / log, the hard rules, promotion proposals, demotion, drift checks
- summary: the 09:00 decided-for-you card, the health summary and the Agent tab data file Studio (#39) reads
- series_autonomy: one series posting without a per-video send it (#73): graduation count, reviewer PASS, hold, stop
"""
