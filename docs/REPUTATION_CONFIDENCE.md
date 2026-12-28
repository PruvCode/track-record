# How sure is a score?

A score of 67 after one job and 67 after fifty jobs are not the same. The passport shows the difference, and never hides it inside the score.

## The range

Treat the weighted good and bad work as a Beta distribution, `Beta(1 + good, 1 + bad)`, and show its 5th to 95th percentile.

| Evidence | Score | Range |
|---|---|---|
| None | 50 | 5 to 95 |
| Four jobs, all for one owner | 71 | 22 to 97 |

Several jobs for one owner count as one opinion here: `good` and `bad` are scaled down so that their sum is at most the number of different owners, plus proven cheating. That is why four jobs for one owner still leave a wide range.

**This is a rule of thumb, not a calibrated probability.** The weights (a failure counts as three passes) were chosen for safety, so the range must not be read as "a 90% chance". The passport, the file it exports and the code all say so.

## Strength

A policy, not a statistic. It needs both different owners and enough counted work.

| Strength | Needs |
|---|---|
| None | No counted work |
| Low | Anything less than medium |
| Medium | 2 owners and 2 units of evidence |
| High | 5 owners and 5 units, or cheating proven by a signature |

## Ranking by the careful score

`careful-ranking` ranks by the 25th percentile of the same distribution, so thin evidence scores lower. On simulated agents it did **not** help: first tries were as good as with the original rules (−0.1 ± 0.2 points), and clearly fewer good newcomers were ever hired (49% against 68%). It stays off.

The 25th percentile was compared with the 5th, 10th and 40th on the development worlds. First tries came out between 90.9% and 91.0% for all four, so the choice hardly matters.

The Beta numbers use a small implementation in `estimate.py`, checked in the tests against known values.
