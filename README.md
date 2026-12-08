# VC Audit Tool

I built a backend tool to help auditors estimate the fair value of private portfolio companies. Beyond providing a valuation, I wanted auditors to see exactly how the tool arrived at the number, what assumptions were made, and where the data came from.

## Approach

The tool supports two valuation methodologies through the same workflow and output format:

- **Last Round (Market-Adjusted):** adjusts the company's last post-money valuation by the performance of a public market index since the funding round.
- **Comparable Companies:** applies the median EV/Revenue multiple of a peer group to the company's LTM revenue, subtracts net debt to reach an equity value, then applies an optional illiquidity discount.

```
JSON request → Validation → Data providers → Methodology → ValuationResult
```

I also implemented a cross-check (`/cross-checks`) that values the same company with both methodologies and flags the result as `review_required` if they differ beyond a tolerance. Agreement supports an estimate but does not prove it, since both methods could rely on flawed inputs.

Each result includes the fair value and range, step-by-step calculations, assumptions with their reasoning, data sources (mock data clearly identified), warnings, and a hash of the inputs, method version and data sources used.

## Setup and Usage

Requires Python 3.10 or later.

```bash
pip install -e ".[dev]"
pytest                                               # 36 tests

vc-audit value sample_inputs/last_round.json         # readable report
vc-audit value sample_inputs/comps.json --json       # full JSON result
vc-audit cross-check sample_inputs/cross_check.json  # compare both methods
vc-audit guided                                      # answer questions instead

uvicorn vc_audit.api:app --reload                    # API, docs at /docs
```

Example output (abridged):

```
FAIR VALUE ESTIMATE: Brasswing Robotics
Fair value: $98.88M      Range: $83.20M to $112.32M

Peer-group median EV/Revenue multiple of 8.4x (5 peers), applied to $14.00M LTM revenue
for an enterprise value of $117.60M, plus $6.00M net cash, less a 20% illiquidity
discount, giving an equity value of $98.88M.
```

## Design Decisions and Trade-offs

- **Auditability:** each methodology records its calculations, assumptions and sources in an `AuditTrail` as it runs, rather than writing an explanation after the fact.
- **Extensibility:** each method implements a `ValuationMethod` protocol and is registered in one place, so adding DCF would not touch existing calculation logic.
- **Data providers:** methods depend on `IndexDataProvider` and `CompsDataProvider` protocols, not a specific vendor. The current data is synthetic JSON, which is less realistic but keeps results reproducible.
- **Errors vs. warnings:** problems that prevent a meaningful valuation (unknown index, fewer than three peers) return an error. Things an auditor should know about (an old funding round, no illiquidity discount) become warnings.
- **Simple assumptions:** the last-round method assumes a beta of 1 and a default ±10% range that the auditor can change; comps uses revenue multiples only. These are returned as assumptions with every valuation.
- **Guided mode:** asks what information is available, picks the methodology, then uses the same validation and calculation as the API and CLI.
- **Stateless:** results are returned, not stored; `run_id` and `input_hash` are there to support a persistence layer later.

## What I Would Do With More Time

- Persistent storage, so auditors can review past valuations, compare periods and sign off.
- Real market data providers with caching, retries and timeouts, and a fingerprint of the data in the hash.
- A DCF methodology as a third way to corroborate valuations.
- Company-specific factors (growth, margins, sector beta) and peer selection by size.
- Batch valuation of a whole portfolio, a simple review interface, and authentication.
