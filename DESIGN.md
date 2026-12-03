# Design Considerations

## 1. Storage at Scale

At 10,000 build jobs per day, the platform would generate approximately 3.65 million job records annually. This volume does not automatically justify introducing a distributed database. I would first measure storage consumption, peak write throughput, query latency, and operational requirements.

I would introduce a tiered retention policy:

| Data | Proposed Retention | Purpose |
|---|---|---|
| Detailed job records in D1 | 30 days | Recent debugging and customer support |
| Compressed older raw records in R2 | Up to 90 days from creation | Historical investigations, where needed |
| Daily account-level aggregates | 12 months | Customer analytics and anomaly detection |
| Monthly platform-level aggregates | Long-term | Reliability trends and historical comparisons |

These retention periods are initial proposals and should be adjusted according to business, privacy, and compliance requirements.

A scheduled Cloudflare Worker could aggregate completed jobs by UTC date, account, status, and failure reason. I would store counts rather than percentages so that weekly and monthly failure rates can be calculated correctly from the aggregated totals.

Aggregation should be idempotent, using unique aggregate keys and recomputation or safe upserts to avoid double-counting. Recent aggregation windows should be refreshed to account for late-arriving events. Raw records should only be deleted after required summaries and archives have been successfully verified.

With 30-day raw retention, the active database would hold approximately 300,000 job records at steady ingestion volume rather than accumulating another 3.65 million records every year. Large build logs should have a separate, generally shorter retention policy, and expired archives should be removed through lifecycle rules.

I would keep compact, non-identifying platform-level summaries long-term, but avoid retaining customer-level raw records indefinitely without a business requirement. Older reports would have reduced time granularity; exact historical job-level queries would not be guaranteed after raw data expires.

## 2. Abuse and Anomaly Detection

A high number of failures alone is insufficient to identify abuse because customers may submit different numbers of deployments.

I would calculate the following metrics per account over rolling time windows:

- Failure rate: account failures / account deployments.
- Failure contribution: account failures / total platform failures.
- Deployment volume and retry frequency.
- Deviation from the account's historical failure rate and the contemporaneous failure rate of other accounts.

An initial rule could flag accounts with at least 20 deployment attempts, a failure rate above 40%, a failure rate at least three times that of other accounts, and a significant contribution to platform failures (for example, at least 30%). These are illustrative thresholds that should be calibrated against historical behaviour. Smaller windows and resource-consumption limits could also detect short bursts.

The supplied dataset demonstrates this approach:

| Metric (20–26 November 2026) | Value |
|---|---:|
| Platform deployments | 166 |
| Platform failures | 42 |
| acct_013 deployments | 48 |
| acct_013 failures | 33 |
| acct_013 failure rate | 68.75% |
| Other accounts' failure rate | 7.63% |
| acct_013 share of platform failures | 78.57% |

The same account previously recorded only one failure across 18 deployments (5.56%) during 27 October–19 November. Its elevated failure rate and disproportionate contribution during the final week make it a strong candidate for investigation.

However, an anomaly is not proof of abuse. I would first check whether the failures correlate with a platform release, infrastructure incident, deployment source, or account-specific configuration issue.

Once detected, I would alert the engineering team with the account ID, time window, deployment volume, failure reasons, and baseline comparison. Depending on the findings, I would fix a platform issue, assist the customer with configuration, or introduce temporary per-account throttling, concurrency limits, or retry backoff if resource exhaustion or abusive behaviour is confirmed.

Restrictions should be proportionate, auditable, and reversible. I would monitor recovery before removing them.

I would begin with transparent statistical rules rather than machine learning, since they are easier to explain, operate, and tune. More advanced detection would only be introduced if simpler rules proved insufficient.