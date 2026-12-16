# Evaluation results

Model **gemma3-270m**, backend **llama.cpp**. Measured on Darwin arm64 with Python 3.12.6.
32 synthetic cases across 39 intake events.

| Prompt | Score accuracy | Hot recall | Field accuracy | Populated fields | Routing | Duplicates | Median / p95 per lead | API USD / lead |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v1 | 100.0% | 100.0% | 90.6% | 100.0% | 100.0% | 100.0% | 2.15 s / 4.73 s | $0.000000 |
| v2 | 100.0% | 100.0% | 97.4% | 100.0% | 100.0% | 100.0% | 1.65 s / 3.33 s | $0.000000 |

Latency sums all intake calls in a case, including replies and replays. Local API charges exclude hardware and electricity.

## v1

| Actual / predicted | Hot | Warm | Cold | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hot | 8 | 0 | 0 | 100.0% | 100.0% |
| Warm | 0 | 13 | 0 | 100.0% | 100.0% |
| Cold | 0 | 0 | 11 | 100.0% | 100.0% |

Precision is calculated per predicted class. Recall is calculated per actual class.

Field accuracy by field. budget 100.0%, company 62.5%, decision maker 100.0%, location 81.2%, need 100.0%, timeline 100.0%.

Model attempts. validated 31.

| Case | Score expected / actual | Route mismatches | Field mismatches |
| --- | --- | --- | --- |
| hot-03 | Hot / Hot | None | company, location |
| hot-05 | Hot / Hot | None | company |
| warm-03 | Warm / Warm | None | company |
| warm-04 | Warm / Warm | None | company |
| cold-02 | Cold / Cold | None | company |
| cold-03 | Cold / Cold | None | company |
| cold-04 | Cold / Cold | None | company, location |
| cold-05 | Cold / Cold | None | company, location |
| dup-01 | Hot / Hot | None | company |
| noisy-01 | Hot / Hot | None | company, location |
| noisy-02 | Warm / Warm | None | company, location |
| noisy-04 | Hot / Hot | None | company, location |

## v2

| Actual / predicted | Hot | Warm | Cold | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hot | 8 | 0 | 0 | 100.0% | 100.0% |
| Warm | 0 | 13 | 0 | 100.0% | 100.0% |
| Cold | 0 | 0 | 11 | 100.0% | 100.0% |

Precision is calculated per predicted class. Recall is calculated per actual class.

Field accuracy by field. budget 100.0%, company 87.5%, decision maker 100.0%, location 96.9%, need 100.0%, timeline 100.0%.

Model attempts. validated 31.

| Case | Score expected / actual | Route mismatches | Field mismatches |
| --- | --- | --- | --- |
| hot-03 | Hot / Hot | None | company |
| cold-02 | Cold / Cold | None | company |
| cold-03 | Cold / Cold | None | location |
| noisy-01 | Hot / Hot | None | company |
| noisy-04 | Hot / Hot | None | company |
