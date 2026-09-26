# Final submission checklist

- [ ] Public HTTPS URL recorded
- [ ] `/v1/healthz` = 200
- [ ] `/v1/metadata` = 200
- [ ] `/v1/context` verified publicly
- [ ] `/v1/tick` verified publicly
- [ ] Repeated public tick suppressed
- [ ] `/v1/reply` verified publicly
- [ ] Public `STOP` / opt-out verified
- [ ] `/v1/teardown` verified publicly
- [ ] Public latency acceptable
- [ ] Official judge protocol run against public URL
- [x] Judge score recorded or scoring-key absence documented
- [x] Groq disabled decision recorded
- [x] 84 tests passing
- [x] `submission.jsonl` regenerated
- [x] 30 JSONL rows verified
- [x] README finalized
- [x] Production and development requirements separated
- [x] Secret scan clean
- [x] No runtime machine-specific paths
- [x] Submission artifacts identified
- [ ] Final team name, members, contact email, and timestamp supplied
- [ ] Public URL ready to paste into submission form

## Deployment selection

Target: Render native Python web service in Singapore. The blueprint deploys deterministic mode with one worker. Render free web-service storage is ephemeral. For persistence, select a paid plan, attach a disk at `/var/data`, and set `VERA_DB_PATH=/var/data/state.sqlite3`.

## Required manual metadata

- `VERA_TEAM_NAME`
- `VERA_TEAM_MEMBERS` as a comma-separated list
- `VERA_CONTACT_EMAIL`
- `VERA_SUBMITTED_AT` as an ISO-8601 UTC timestamp
