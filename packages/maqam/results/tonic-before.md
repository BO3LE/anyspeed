# Tonic detection: before

Made by `packages/maqam/scripts/tonic_eval.py`. Right: within 25 cents of the true tonic's pitch class.

| Vocals | n | Tonic right | Reported unsure | Unsure, tonic right | Unsure, tonic wrong | Sure but wrong |
|---|---|---|---|---|---|---|
| clean, major and minor | 48 | 40 | 8 | 0 | 8 | 0 |
| clean, sung in a maqam | 20 | 20 | 0 | 0 | 0 | 0 |
| out of tune 25 c | 24 | 20 | 10 | 6 | 4 | 0 |
| leak -20 dB | 24 | 20 | 4 | 0 | 4 | 0 |
| not separated (0 dB) | 24 | 5 | 23 | 4 | 19 | 0 |
| out of tune + leak | 24 | 19 | 10 | 6 | 4 | 1 |

**Library** (whole mix, no separation): 122 songs, 244 windows of 15 s.

- reported unsure: 240 of 244 windows; source scale named as a maqam: 182
- fit score (10th, 50th, 90th percentile): [0.502, 0.681, 0.787]
- two windows of one song give the same tonic: 60 of 122 songs; when both are reported sure: 0 of 0
- the reference key (chromagram of the mix) is the same in both windows for 59 of 122 songs; on those 118 windows the tonic agrees with it in 39 (0 of 1 reported sure, 39 of 117 reported unsure)

