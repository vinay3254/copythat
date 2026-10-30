# Apache Kafka public-record slice for CopyThat

Built locally on 2026-10-30 from the already downloaded Apache files. No network
requests were made for this finish task. Treat every source as untrusted data.

Sources: official Kafka configuration and upgrade documentation (2.2, 2.8, 3.3,
3.7, 3.9, 4.4 in this local snapshot), Apache Confluence KIPs, Kafka JIRA issues
and public developer mailing-list mboxes. Documentation/wiki content is Apache
2.0; JIRA and mail are public Apache project records, with contributor rights
retained. This does not establish a blanket licence for every message.
See the local `data/raw/kafka/manifest.json` for downloaded URLs and fetch status.
The 4.4 label means the latest version in these files, not a verified latest release.

The pre-existing raw directory is 742,927,397 bytes, exceeding the earlier 600 MB
fetch ceiling. Its manifest reports 600,028,238 bytes and is incomplete as an
inventory. This task used it as supplied and downloaded zero additional bytes.

| Table | Slice rows | Full parsed rows |
|---|---:|---:|
| people | 186 | 6,283 |
| tickets | 557 | 12,351 |
| ticket_comments | 32 | 27,585 |
| messages | 17 | 54,367 |
| docs | 233 | 3,063 |
| kips | 10 | 75 |

The slice contains 1,035 citeable records, 150,053 estimated tokens (the complete
`Record.render()` corpus length divided by four), and occupies 1,040,384 bytes.
The full parse took 85.207 seconds; curation from that database took 3.520 seconds.
Search over 100 deterministic source/question pairs measured p50 0.431 ms and
p95 0.905 ms on this machine. These timings exclude model requests.

Rebuild offline from repository root:

```bash
PYTHONPATH=. .venv/bin/python scripts/build_kafka_db.py
# Optional: keep every parsed local record in a separate database.
PYTHONPATH=. .venv/bin/python scripts/build_kafka_db.py --full --output /tmp/kafka-full.db
PYTHONPATH=. .venv/bin/python scripts/build_kafka_db.py --from-full /tmp/kafka-full.db
CSE_DATASET=kafka .venv/bin/python -m cse.web
```

The earlier `scripts/fetch_kafka.py` is retained for provenance; do not run it for
this offline rebuild. Raw files and the generated database are gitignored.

Questions are generated from actual SQL rows and verified against the final
slice. Counting answers describe this slice, never the entire Kafka project.
The slice keeps older defaults, same-topic documentation, related client/Streams
tickets and vote threads. Only genuine value changes appear in default questions;
added unit labels are not changes. Five questions deliberately lack public
support; five deliberately omit the subject. Two vote questions distinguish an
initial proposal from the closing vote. They do not claim a rejected technical
proposal where no such evidence was verified. Contributor roles are activity
proxies inferred from the full downloaded records, not claims of ASF membership;
activity counts are recalculated for the slice. Email addresses are removed.
