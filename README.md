# Grok Bot weekly usage study: sanitized raw data and reproducible analysis

This repository holds the sanitized raw usage exports behind the Hold2 Grok Bot weekly usage study, plus a dependency-free Python script that recomputes every weekly cycle from those files. It is published so anyone can check the study's numbers directly against the raw data and against SpaceXAI's published plan multiples.

- Live charts and findings: <https://hold2llc.com/grok-usage/>
- Machine-readable results: [`summary.json`](summary.json)
- Recompute everything: `python3 analyze.py` (Python 3.9+, standard library only)

## What is in the repository

| path | contents |
|---|---|
| `data/*.csv` | One sanitized CSV per source: 9 files, 599,810 usage rows, Oct 9 to Dec 18, 2026 (UTC) |
| `config.sanitized.json` | Plan, Data Sharing setting (with change dates), weekly reset schedule, on-demand setting, meter readings and the study's cycle rules for each source |
| `analyze.py` | Rebuilds the weekly cycles, caps, dollar values, Super vs. Ultra ratios and the Data Sharing ON/OFF split; writes `summary.json` |
| `summary.json` | Output of `analyze.py`: per-source row counts, every weekly cycle, and the comparison results |

### Sources

`hold2llc`, `warrtalon` and `cindergolf` are the study author's own accounts (public on the study page as @Hold2LLC, @warrtalon and @playcinder). Community contributors are anonymized as `community-N`; `community-3` and `community-4` each contributed both a Super and an Ultra export, so their two files share the same number.

| source | plan | data sharing (base) | rows | first event (UTC) | last event (UTC) |
|---|---|---|---:|---|---|
| hold2llc | ultra | off | 145,122 | 2026-11-01 00:22 | 2026-12-18 13:59 |
| warrtalon | ultra | on | 42,463 | 2026-12-06 06:47 | 2026-12-17 16:35 |
| cindergolf | ultra | on | 14,848 | 2026-12-16 14:35 | 2026-12-18 14:00 |
| community-1-ultra | ultra | on | 223,113 | 2026-10-09 23:30 | 2026-12-11 17:42 |
| community-2-team-ultra | team-ultra | unknown | 128,500 | 2026-11-23 14:01 | 2026-12-07 17:20 |
| community-3-super | super | on | 29,297 | 2026-11-15 21:29 | 2026-12-11 20:35 |
| community-3-ultra | ultra | on | 16,412 | 2026-12-11 22:52 | 2026-12-18 16:40 |
| community-4-super | super | unknown | 19 | 2026-12-15 00:00 | 2026-12-15 21:00 |
| community-4-ultra | ultra | unknown | 36 | 2026-12-15 22:00 | 2026-12-18 01:00 |


`community-4-super` and `community-4-ultra` are hourly totals (one row per hour, total tokens only), so they have no token-type split, model or dollar value.

### CSV columns

| column | meaning |
|---|---|
| `row_id` | Where the export had a Billing Item ID: the first 12 hex characters of its SHA-256 (lets you confirm there are no duplicate rows without exposing the original IDs). Otherwise a per-file sequence number. |
| `event_time_utc` | Event time, UTC |
| `product` | xAI product (grok-bot, grok-chat, cursor, ...) |
| `usage_type` | `included` (counts against the weekly allowance), `on_demand`, `credits`, or `free` |
| `model` | Model name as exported |
| `cached_prompt_tokens`, `prompt_tokens`, `cache_write_tokens`, `completion_tokens` | Token counts by type, unpacked from the export's `Usage` JSON |
| `other_units` | Non-token usage units in the `Usage` JSON (audio seconds, generated images/videos); counted in `total_tokens` exactly as the live study counts them |
| `total_tokens` | Sum of all usage values in the row (the live study's token count) |
| `pricing_contracted_usd` | xAI's `Pricing Contracted` column: the amount charged. It is $0 on `included` rows, because included usage is not billed per row; it is non-zero only on `on_demand` rows. |
| `list_value_usd` | Present only for `community-2-team-ultra`, the one export that carried a list-value column |

## Weekly cycles

"Weekly cap" is the included usage of a finished week. For a week still in progress, or a partial week with a meter reading, it is the projection `included tokens / meter %`. A week at 95% meter or more is counted as finished. Dollar values are list values at xAI list rates (see Methodology).

| source | plan | sharing | cycle start (UTC) | status | included tokens | list value | meter | weekly cap tokens | weekly cap $ | $/M tokens | cached share | cap basis |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| hold2llc | ultra | off | 2026-11-13 01:38 | finished | 1.406B | $817 | - | 1.406B | $817 | $0.581 | 96.2% | observed |
| hold2llc | ultra | off | 2026-11-20 01:38 | finished | 1.418B | $820 | - | 1.418B | $820 | $0.579 | 96.2% | observed |
| hold2llc | ultra | off | 2026-11-27 01:38 | finished | 1.574B | $922 | - | 1.574B | $922 | $0.586 | 95.8% | observed |
| hold2llc | ultra | off | 2026-12-04 01:38 | finished | 1.499B | $923 | - | 1.499B | $923 | $0.615 | 94.2% | observed |
| hold2llc | ultra | off | 2026-12-11 01:38 | finished | 1.508B | $933 | 100% | 1.508B | $933 | $0.619 | 93.8% | meter >=95%, finished |
| hold2llc | ultra | on | 2026-12-18 01:38 | live | 0.163B | $104 | 9% | 1.813B | $1,155 | $0.637 | 92.7% | meter projection |
| warrtalon | ultra | on | 2026-12-06 06:47 | finished | 1.785B | $1,064 | - | 1.785B | $1,064 | $0.596 | 95.2% | observed |
| warrtalon | ultra | on | 2026-12-12 04:49 | finished | 1.797B | $1,075 | 100% | 1.797B | $1,075 | $0.598 | 95.0% | meter >=95%, finished |
| cindergolf | ultra | on | 2026-12-16 14:35 | live | 1.157B | $701 | 32% | 3.614B | $2,190 | $0.606 | 94.5% | meter projection |
| community-1-ultra | ultra | on | 2026-10-13 14:45 | finished | 1.844B | $1,227 | - | 1.844B | $1,227 | $0.666 | 90.7% | observed |
| community-1-ultra | ultra | on | 2026-10-20 14:45 | finished | 2.595B | $1,609 | - | 2.595B | $1,609 | $0.620 | 93.8% | observed |
| community-1-ultra | ultra | on | 2026-10-27 14:45 | finished | 2.464B | $1,564 | - | 2.464B | $1,564 | $0.635 | 93.0% | observed |
| community-1-ultra | ultra | on | 2026-11-10 15:45 | finished | 1.602B | $988 | - | 1.602B | $988 | $0.617 | 94.2% | observed |
| community-1-ultra | ultra | on | 2026-11-17 15:45 | finished | 1.650B | $1,037 | - | 1.650B | $1,037 | $0.628 | 93.9% | observed |
| community-1-ultra | ultra | on | 2026-11-24 15:45 | finished | 1.829B | $1,143 | - | 1.829B | $1,143 | $0.625 | 93.7% | observed |
| community-1-ultra | ultra | on | 2026-12-01 15:45 | finished | 2.588B | $1,596 | - | 2.588B | $1,596 | $0.617 | 94.3% | observed |
| community-1-ultra | ultra | on | 2026-12-08 15:45 | finished | 1.913B | $1,115 | - | 1.913B | $1,115 | $0.583 | 95.8% | observed |
| community-2-team-ultra | team-ultra | unknown | 2026-11-29 12:27 | finished | 2.674B | $1,662 | - | 2.674B | $1,662 | $0.621 | 93.6% | observed |
| community-3-super | super | on | 2026-11-15 21:22 | finished | 0.689B | $452 | - | 0.689B | $452 | $0.656 | 91.7% | observed |
| community-3-super | super | on | 2026-11-22 21:22 | finished | 0.585B | $403 | - | 0.585B | $403 | $0.688 | 90.1% | observed |
| community-3-super | super | on | 2026-11-29 21:22 | finished | 0.626B | $423 | - | 0.626B | $423 | $0.676 | 91.0% | observed |
| community-3-super | super | on | 2026-12-06 21:22 | finished | 0.654B | $417 | - | 0.654B | $417 | $0.637 | 92.9% | observed |
| community-3-ultra | ultra | on | 2026-12-11 22:52 | projected | 0.727B | $470 | 57% | 1.275B | $824 | $0.647 | 92.3% | meter projection |
| community-3-ultra | ultra | off | 2026-12-13 21:22 | live | 0.961B | $577 | 70.3% | 1.367B | $821 | $0.600 | 94.7% | meter projection |
| community-4-super | super | unknown | 2026-12-15 00:00 | finished | 0.900B | - | 100% | 0.900B | - | - | - | meter >=95%, finished |
| community-4-ultra | ultra | unknown | 2026-12-15 22:00 | finished | 1.597B | - | 99% | 1.613B | - | - | - | meter >=95%, finished |

Reconciliation: all 26 weekly caps computed by `analyze.py` match the live study data (`latest/usage-study-data.json`, generated 2026-12-18 11:50 AM ET) to the 4-decimal billions the live file stores. Finished-week counts: 16 Ultra, 5 Super, 1 Team Ultra; 4 weeks in progress or projected.

## Three testable claims

### 1. Dollar value tracks the token spread, so "activity mix" does not explain it

xAI support wrote that "the allowance is measured in dollars of usage, so how many tokens fit in a week depends on the kind of work." If that explained the spread, weeks with fewer tokens would show a higher dollar cost per token. They do not:

- Cost per million tokens is $0.579 to $0.688 across every priced week, on Super and Ultra alike.
- Cached prompt tokens are 90.1% to 96.2% of tokens in every priced week.
- hold2llc's five finished Data Sharing OFF weeks: 1.406B to 1.574B tokens, $817 to $933.
- warrtalon's two finished Data Sharing ON weeks: 1.785B and 1.797B tokens, $1,064 and $1,075.
- The ON vs. OFF gap is 18.3% in tokens and 18.3% in dollars.

### 2. Super vs. Ultra: actual ratios against the published 3.33x (Ultra 50x / Super 15x of Plus)

- 5 finished Super weeks (community-3: 4, community-4: 1): median 0.654B tokens ($420), range 0.585B to 0.900B.
- Scaled by 3.33x, that median predicts **2.182B** tokens ($1,400) for Ultra.
- Finished Ultra weeks, Data Sharing ON: n=10, median **1.836B** ($1,129), which is 0.84x the scaled Super median.
- Finished Ultra weeks, Data Sharing OFF: n=5, median **1.499B** ($922), which is 0.69x the scaled Super median.
- Same account, community-3: Super median 0.640B predicts 2.134B on Ultra. Its Ultra weeks project to 1.275B (57% meter, sharing ON, 1.99x its Super median) and 1.367B (70.3% meter, sharing OFF, 2.13x). Both are projections, not finished weeks.
- Same account, community-4: Super 0.900B (finished at 100% meter) predicts 2.998B on Ultra. Its finished Ultra week reached 1.613B (99% meter), **1.79x** its Super week.

No Ultra week in the dataset, ON or OFF, reaches the 3.33x multiple of the Super median.

### 3. Data Sharing ON vs. OFF

- Finished Ultra weeks, Data Sharing ON: n=10, median **1.836B** ($1,129), range 1.602B to 2.595B.
- Finished Ultra weeks, Data Sharing OFF: n=5, median **1.499B** ($922), range 1.406B to 1.574B.
- OFF is **18.3% lower** than ON, in both tokens and dollars. Every ON week is above every OFF week.
- Same-account test on hold2llc: 5 finished OFF weeks averaged 1.481B ($883). Data Sharing was turned ON before the Dec 17 reset (cycle starting 2026-12-18 01:38 UTC). At day 0.52 that week had 0.163B tokens at 9% meter, projecting **1.813B** ($1,155), 1.22x the OFF average and close to warrtalon's ON average of 1.791B ($1,070). This is an early projection from a 9% reading, not a finished week.
- xAI support (Dec 17, 2026) wrote: "Both accounts are on the same Ultra plan with the same weekly allowance size. ... With data sharing turned off, the same Grok Bot work uses more of your weekly allowance than it does with data sharing on."
- Counterpoint in the data: community-3's Ultra weeks, projected, sit near 1.27B to 1.37B both when sharing was ON (short cycle after the plan switch) and OFF. Both are projections from meter readings.

## Methodology

`analyze.py` applies the same rules as the live study (they are stored in `config.sanitized.json` under `rules`):

1. Weekly cycles follow each source's reset schedule. Weeks containing the Nov 9, 2026 global free reset are excluded, and so are weeks where the CSV starts more than 12 hours after the cycle began.
2. Included tokens are the `total_tokens` of rows with `usage_type = included` (community-2-team-ultra counts only `included`).
3. A week ran out when on-demand or credits spillover of at least 1M tokens starts (ignoring the first hour after reset); for seats with on-demand off, when included usage stops at least 12 hours before the week ends; or when the week reaches 97% of its total with at least 1 day left. Included tokens after run-out are not counted.
4. Meter readings project the 100% cap as included tokens divided by meter %. Weeks at 95% meter or more count as finished.
5. Dollar value: each row is priced at xAI list rates of **$0.50/M cached prompt, $2/M new prompt, $2/M cache write, $6/M completion**. These rates reproduce xAI's own `Pricing Contracted` charges on on-demand `grok-bot-default` and `grok-bot-automation` rows, and the `list_value_usd` column of community-2-team-ultra on those models. Some other models (for example grok-bot-cua) are priced differently by xAI, so list value is an apples-to-apples comparison across weeks, not an invoice. Projected weeks scale dollars by the same meter % as tokens.

## Sanitization

- Removed from every file: `User Email`, `Principal ID`, `Principal Type`, `Billing Item ID` (replaced by a 12-character SHA-256 prefix where present), the `seat` label and the duplicate Eastern-time column of the community files.
- Community contributors are anonymized (`community-1` ... `community-4`) in file names, config, README and summary. No handles, emails, names, submission IDs, blob paths, upload notes or IP hashes are included.
- Config keeps only source id, plan, Data Sharing setting and change dates, on-demand setting, reset schedule, exclusion dates, meter readings and the cycle rules.
- Rows are sorted by event time. No rows were dropped or altered otherwise.

## Run it

```bash
git clone https://github.com/Hold2Admin/grok-usage-study-data
cd grok-usage-study-data
python3 analyze.py
```

The script prints Markdown tables and rewrites `summary.json`.
