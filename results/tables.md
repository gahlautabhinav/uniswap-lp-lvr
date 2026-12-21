# Results

Written by `scripts/make_results.py`. Brackets are 95% intervals.

## Main result: full range, 0.05% pool, 5-minute LVR

| | |
|---|---|
| R_net before | 0.890 (0.814 to 0.970) |
| R_net after | 0.749 (0.655 to 0.867) |
| After ÷ before | 0.842 (0.713 to 0.995) |
| Mechanical part | 0.75 |
| G, everything else | 1.122 (0.951 to 1.327): we cannot tell |

## By position

| Window | Pool, range | R_net | R_gross | Costs ÷ LVR | R_net after costs | Largest share of liquidity |
|---|---|---|---|---|---|---|
| before | 005 full | 0.890 (0.814 to 0.970) | 0.890 (0.814 to 0.970) | 0.00% (0.00% to 0.00%) | 0.890 (0.814 to 0.970) | 0.17% |
| before | 005 20% | 0.870 (0.789 to 0.960) | 0.870 (0.789 to 0.960) | 2.94% (0.50% to 6.84%) | 0.841 (0.731 to 0.951) | 2.52% |
| before | 005 5% | 0.879 (0.807 to 0.958) | 0.879 (0.807 to 0.958) | 4.73% (2.68% to 7.41%) | 0.832 (0.739 to 0.926) | 9.08% (dollar amounts not realistic) |
| before | 005 1% | 0.892 (0.842 to 0.946) | 0.892 (0.842 to 0.946) | 9.63% (8.28% to 11.10%) | 0.796 (0.738 to 0.857) | 42.63% (dollar amounts not realistic) |
| before | 030 full | 1.012 (0.960 to 1.077) | 1.012 (0.960 to 1.077) | 0.00% (0.00% to 0.00%) | 1.012 (0.960 to 1.077) | 0.22% |
| after | 005 full | 0.749 (0.655 to 0.867) | 0.998 (0.874 to 1.156) | 0.00% (0.00% to 0.00%) | 0.749 (0.655 to 0.867) | 0.31% |
| after | 005 20% | 0.750 (0.653 to 0.871) | 0.999 (0.870 to 1.162) | 0.66% (0.31% to 1.01%) | 0.743 (0.647 to 0.863) | 5.12% (dollar amounts not realistic) |
| after | 005 5% | 0.720 (0.634 to 0.832) | 0.960 (0.845 to 1.110) | 2.80% (1.82% to 3.98%) | 0.692 (0.609 to 0.800) | 18.06% (dollar amounts not realistic) |
| after | 005 1% | 0.676 (0.608 to 0.751) | 0.901 (0.811 to 1.001) | 7.25% (6.88% to 7.69%) | 0.603 (0.537 to 0.675) | 84.34% (dollar amounts not realistic) |
| after | 030 full | 1.008 (0.818 to 1.260) | 1.210 (0.981 to 1.512) | 0.00% (0.00% to 0.00%) | 1.008 (0.818 to 1.260) | 0.39% |

## Predictions

| | Prediction | Verdict |
|---|---|---|
| P1 | after the switch the whole 95% interval of R_net is below 1 | hit |
| P2 | R_net before the switch is below 1 | hit |
| P3 | G is between 0.75 and 1.33 | hit |
| P4 | the 0.30% pool has a higher R_gross in both windows | hit |
| P5 | before costs, R_net at each width is within 10% of full range in each window | hit |
| P6 | costs are 5-20% of LVR at 1%, under 5% at 5% and under 2% at 20% | miss |
| P7 | R_net is lower on high-volatility days than on low ones, in both windows | hit |
| P8 | reading the price 2 seconds earlier or later changes LVR by less than 3%, in each window | hit |
