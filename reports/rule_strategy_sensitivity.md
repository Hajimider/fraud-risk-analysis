# Fraud Rule Strategy Sensitivity, Stability & Cost-Benefit Analysis

> **Scope & Honest Limitations**
> - **Offline public benchmark**: All metrics are computed deterministically on the IEEE-CIS holdout window (`block_30d >= 4`, 175,998 transactions, 6,063 fraud events, $950,009.79 total fraud exposure proxy).
> - **Exposure proxy, not net chargeback loss**: `TransactionAmt` represents gross transaction amount exposure rather than realized net chargeback loss, dispute recovery, or interchange fees.
> - **Low-precision operational reality**: At 2.0% daily review capacity, Strategy C achieves **13.29% precision** (95% Wilson CI: [12.21%, 14.45%]), meaning **86.71% of manual reviews are false positives** (3,079 of 3,551 alerts). Rule-only queues are therefore highly sensitive to review labor cost and customer friction.

## 1. Multi-Capacity & Multi-Strategy Comparison

| Strategy | Daily Cap | Reviewed | True Frauds | False Positives | Precision (95% Wilson CI) | Recall | Exposure Coverage | Captured Exposure Proxy ($) | Normal Interference |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| Baseline A: Top-Amount Simple Rule | 0.5% | 912 | 29 | 883 | 3.18% [2.22%, 4.53%] | 0.48% | 6.70% | 63,652.13 | 0.52% |
| Baseline A: Top-Amount Simple Rule | 1.0% | 1,791 | 67 | 1,724 | 3.74% [2.96%, 4.72%] | 1.11% | 11.72% | 111,313.47 | 1.01% |
| Baseline A: Top-Amount Simple Rule | 2.0% | 3,551 | 209 | 3,342 | 5.89% [5.16%, 6.71%] | 3.45% | 25.66% | 243,808.00 | 1.97% |
| Baseline A: Top-Amount Simple Rule | 5.0% | 8,827 | 537 | 8,290 | 6.08% [5.60%, 6.60%] | 8.86% | 45.60% | 433,220.28 | 4.88% |
| Strategy B: Raw Un-Deduplicated Rule Triggers | 0.5% | 912 | 165 | 747 | 18.09% [15.73%, 20.72%] | 2.72% | 6.13% | 58,224.34 | 0.44% |
| Strategy B: Raw Un-Deduplicated Rule Triggers | 1.0% | 1,791 | 275 | 1,516 | 15.35% [13.76%, 17.10%] | 4.54% | 8.34% | 79,261.74 | 0.89% |
| Strategy B: Raw Un-Deduplicated Rule Triggers | 2.0% | 3,551 | 502 | 3,049 | 14.14% [13.03%, 15.32%] | 8.28% | 11.67% | 110,842.88 | 1.79% |
| Strategy B: Raw Un-Deduplicated Rule Triggers | 5.0% | 8,827 | 1,198 | 7,629 | 13.57% [12.87%, 14.30%] | 19.76% | 17.46% | 165,906.51 | 4.49% |
| Strategy C: Marginal-Deduplicated Rule Stack | 0.5% | 912 | 155 | 757 | 17.00% [14.70%, 19.57%] | 2.56% | 5.39% | 51,250.00 | 0.45% |
| Strategy C: Marginal-Deduplicated Rule Stack | 1.0% | 1,791 | 225 | 1,566 | 12.56% [11.11%, 14.18%] | 3.71% | 7.00% | 66,515.27 | 0.92% |
| Strategy C: Marginal-Deduplicated Rule Stack | 2.0% | 3,551 | 472 | 3,079 | 13.29% [12.21%, 14.45%] | 7.78% | 11.53% | 109,567.19 | 1.81% |
| Strategy C: Marginal-Deduplicated Rule Stack | 5.0% | 8,827 | 1,136 | 7,691 | 12.87% [12.19%, 13.58%] | 18.74% | 19.18% | 182,191.40 | 4.53% |

## 2. Time-Block Stability Analysis (Strategy C: Marginal-Deduplicated Stack)

Holdout days are partitioned into balanced 15-day windows (with the 2-day tail merged into the final window) to expose period-to-period precision and coverage variance.

| Daily Cap | Period | Rel Days | Period Txs | Reviewed | True Frauds | Precision (95% Wilson CI) | Recall | Exposure Coverage |
| ---: | --- | --- | ---: | ---: | ---: | --- | ---: | ---: |
| 0.5% | P1 | 121-135 (15d) | 44,258 | 230 | 28 | 12.17% [8.56%, 17.03%] | 1.78% | 3.65% |
| 0.5% | P2 | 136-150 (15d) | 39,313 | 204 | 19 | 9.31% [6.04%, 14.09%] | 1.49% | 3.21% |
| 0.5% | P3 | 151-165 (15d) | 45,835 | 237 | 54 | 22.78% [17.90%, 28.53%] | 3.85% | 8.78% |
| 0.5% | P4 | 166-182 (17d) | 46,592 | 241 | 54 | 22.41% [17.60%, 28.08%] | 2.99% | 6.14% |
| 1.0% | P1 | 121-135 (15d) | 44,258 | 452 | 48 | 10.62% [8.10%, 13.80%] | 3.05% | 5.01% |
| 1.0% | P2 | 136-150 (15d) | 39,313 | 400 | 33 | 8.25% [5.93%, 11.36%] | 2.58% | 5.04% |
| 1.0% | P3 | 151-165 (15d) | 45,835 | 465 | 66 | 14.19% [11.31%, 17.66%] | 4.70% | 10.11% |
| 1.0% | P4 | 166-182 (17d) | 46,592 | 474 | 78 | 16.46% [13.39%, 20.06%] | 4.31% | 8.02% |
| 2.0% | P1 | 121-135 (15d) | 44,258 | 894 | 121 | 13.53% [11.45%, 15.93%] | 7.70% | 8.79% |
| 2.0% | P2 | 136-150 (15d) | 39,313 | 793 | 87 | 10.97% [8.98%, 13.34%] | 6.81% | 8.85% |
| 2.0% | P3 | 151-165 (15d) | 45,835 | 924 | 108 | 11.69% [9.77%, 13.92%] | 7.69% | 14.07% |
| 2.0% | P4 | 166-182 (17d) | 46,592 | 940 | 156 | 16.60% [14.35%, 19.11%] | 8.62% | 14.14% |
| 5.0% | P1 | 121-135 (15d) | 44,258 | 2,221 | 367 | 16.52% [15.04%, 18.13%] | 23.35% | 18.74% |
| 5.0% | P2 | 136-150 (15d) | 39,313 | 1,972 | 235 | 11.92% [10.56%, 13.42%] | 18.39% | 16.84% |
| 5.0% | P3 | 151-165 (15d) | 45,835 | 2,298 | 220 | 9.57% [8.44%, 10.84%] | 15.67% | 20.59% |
| 5.0% | P4 | 166-182 (17d) | 46,592 | 2,336 | 314 | 13.44% [12.12%, 14.89%] | 17.36% | 20.22% |

## 3. Cost-Benefit Sensitivity Grid & Negative-Net-Value Failure Regimes

Economic proxy formula: `net_value_proxy = captured_fraud_amount_proxy * loss_recovery_factor - (n_reviewed * manual_review_unit_cost + false_positives * false_positive_friction_cost)`.

### Strategy C (Marginal-Deduplicated Rule Stack) Across Scenarios & Capacities

| Scenario | Unit Review ($) | FP Friction ($) | Recovery Factor | Daily Cap | Gross Recovered Proxy ($) | Total Cost ($) | Net Value Proxy ($) | ROI Proxy | Break-Even Recovery | Regime |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Optimistic / Low Friction | 4.00 | 5.00 | 70% | 0.5% | 35,875.00 | 7,433.00 | 28,442.00 | 382.6% | 14.5% | Positive |
| Moderate / Selective Review | 6.00 | 10.00 | 55% | 0.5% | 28,187.50 | 13,042.00 | 15,145.50 | 116.1% | 25.4% | Positive |
| Base Case (Standard Ops + Friction) | 8.00 | 12.00 | 50% | 0.5% | 25,625.00 | 16,380.00 | 9,245.00 | 56.4% | 32.0% | Positive |
| Conservative / High Friction | 12.00 | 25.00 | 40% | 0.5% | 20,500.00 | 29,869.00 | -9,369.00 | -31.4% | 58.3% | **NEGATIVE NET VALUE** |
| Stress / High FP Friction & Low Recovery | 15.00 | 40.00 | 30% | 0.5% | 15,375.00 | 43,960.00 | -28,585.00 | -65.0% | 85.8% | **NEGATIVE NET VALUE** |
| Optimistic / Low Friction | 4.00 | 5.00 | 70% | 1.0% | 46,560.69 | 14,994.00 | 31,566.69 | 210.5% | 22.5% | Positive |
| Moderate / Selective Review | 6.00 | 10.00 | 55% | 1.0% | 36,583.40 | 26,406.00 | 10,177.40 | 38.5% | 39.7% | Positive |
| Base Case (Standard Ops + Friction) | 8.00 | 12.00 | 50% | 1.0% | 33,257.63 | 33,120.00 | 137.63 | 0.4% | 49.8% | Positive |
| Conservative / High Friction | 12.00 | 25.00 | 40% | 1.0% | 26,606.11 | 60,642.00 | -34,035.89 | -56.1% | 91.2% | **NEGATIVE NET VALUE** |
| Stress / High FP Friction & Low Recovery | 15.00 | 40.00 | 30% | 1.0% | 19,954.58 | 89,505.00 | -69,550.42 | -77.7% | 134.6% | **NEGATIVE NET VALUE** |
| Optimistic / Low Friction | 4.00 | 5.00 | 70% | 2.0% | 76,697.03 | 29,599.00 | 47,098.03 | 159.1% | 27.0% | Positive |
| Moderate / Selective Review | 6.00 | 10.00 | 55% | 2.0% | 60,261.95 | 52,096.00 | 8,165.95 | 15.7% | 47.5% | Positive |
| Base Case (Standard Ops + Friction) | 8.00 | 12.00 | 50% | 2.0% | 54,783.59 | 65,356.00 | -10,572.41 | -16.2% | 59.6% | **NEGATIVE NET VALUE** |
| Conservative / High Friction | 12.00 | 25.00 | 40% | 2.0% | 43,826.88 | 119,587.00 | -75,760.12 | -63.4% | 109.1% | **NEGATIVE NET VALUE** |
| Stress / High FP Friction & Low Recovery | 15.00 | 40.00 | 30% | 2.0% | 32,870.16 | 176,425.00 | -143,554.84 | -81.4% | 161.0% | **NEGATIVE NET VALUE** |
| Optimistic / Low Friction | 4.00 | 5.00 | 70% | 5.0% | 127,533.98 | 73,763.00 | 53,770.98 | 72.9% | 40.5% | Positive |
| Moderate / Selective Review | 6.00 | 10.00 | 55% | 5.0% | 100,205.27 | 129,872.00 | -29,666.73 | -22.8% | 71.3% | **NEGATIVE NET VALUE** |
| Base Case (Standard Ops + Friction) | 8.00 | 12.00 | 50% | 5.0% | 91,095.70 | 162,908.00 | -71,812.30 | -44.1% | 89.4% | **NEGATIVE NET VALUE** |
| Conservative / High Friction | 12.00 | 25.00 | 40% | 5.0% | 72,876.56 | 298,199.00 | -225,322.44 | -75.6% | 163.7% | **NEGATIVE NET VALUE** |
| Stress / High FP Friction & Low Recovery | 15.00 | 40.00 | 30% | 5.0% | 54,657.42 | 440,045.00 | -385,387.58 | -87.6% | 241.5% | **NEGATIVE NET VALUE** |

### Cross-Strategy Net Value Proxy at 2.0% Daily Capacity

| Scenario | Baseline A: Top-Amount ($) | Strategy B: Raw Rules ($) | Strategy C: Marginal-Dedup ($) |
| --- | ---: | ---: | ---: |
| Optimistic / Low Friction | 139,751.60 | 48,141.02 | 47,098.03 |
| Moderate / Selective Review | 79,368.40 | 9,167.58 | 8,165.95 |
| Base Case (Standard Ops + Friction) | 53,392.00 | -9,574.56 | -10,572.41 |
| Conservative / High Friction | -28,638.80 | -74,499.85 | -75,760.12 |
| Stress / High FP Friction & Low Recovery | -113,802.60 | -141,972.14 | -143,554.84 |

## 4. Risk-Ops Review Queue Operational Handoff

- Deliverable: `outputs/risk_ops_review_queue_sample.csv` (80 rows sampled deterministically from the latest holdout days under Strategy C at 2.0% daily capacity).
- Tier distribution in sample: `P1_CRITICAL`=71, `P2_HIGH`=9.
- Includes blank downstream disposition columns (`analyst_verdict`, `confirmed_fraud_flag`, `customer_complaint_flag`, `disposition_notes`) so Risk-Ops analysts can close the feedback loop and calibrate true false-positive friction and chargeback recovery rates in production.
