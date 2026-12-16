# Evaluation results

Model **gemma3-270m**, backend **llama.cpp**. Measured on Darwin arm64 with Python 3.12.6.
39 synthetic cases across 46 intake events.

| Prompt | Score accuracy | Hot recall | Field accuracy | Populated fields | Routing | Duplicates | Median / p95 per lead | API USD / lead |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 1.21 s / 2.33 s | $0.000000 |
| v2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 1.59 s / 3.01 s | $0.000000 |

Latency sums all intake calls in a case, including replies and replays. Local API charges exclude hardware and electricity.

## v1

| Actual / predicted | Hot | Warm | Cold | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hot | 11 | 0 | 0 | 100.0% | 100.0% |
| Warm | 0 | 15 | 0 | 100.0% | 100.0% |
| Cold | 0 | 0 | 13 | 100.0% | 100.0% |

Precision is calculated per predicted class. Recall is calculated per actual class.

Field accuracy by field. budget 100.0%, company 100.0%, decision maker 100.0%, location 100.0%, need 100.0%, timeline 100.0%.

False company or location candidates before contextual checks: 21. Unexpected booking offers: 0.

Model attempts. validated 33.

No score, routing, or field mismatches on this set.

## v2

| Actual / predicted | Hot | Warm | Cold | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hot | 11 | 0 | 0 | 100.0% | 100.0% |
| Warm | 0 | 15 | 0 | 100.0% | 100.0% |
| Cold | 0 | 0 | 13 | 100.0% | 100.0% |

Precision is calculated per predicted class. Recall is calculated per actual class.

Field accuracy by field. budget 100.0%, company 100.0%, decision maker 100.0%, location 100.0%, need 100.0%, timeline 100.0%.

False company or location candidates before contextual checks: 6. Unexpected booking offers: 0.

Model attempts. validated 33.

No score, routing, or field mismatches on this set.
