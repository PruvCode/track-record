# Results of the offline evaluation

Made by `uv run python evals/simulate.py --save` on 2026-12-28. **Every agent here is simulated.** 2013 runs. Numbers are percentages, as the mean and a 95% range over seeds.

## All held-out worlds together

| Policy | right choice | first try good | finished well | nobody free | good newcomers hired | inequality | gain on first tries |
|---|---|---|---|---|---|---|---|
| A profile | 30.5 ± 3.1 | 74.9 ± 1.7 | 99.6 ± 0.1 | 0.0 ± 0.0 | 39.7 ± 3.9 | 84.6 ± 1.2 | -15.5 ± 1.7 |
| B original | 63.9 ± 1.8 | 90.4 ± 0.3 | 99.4 ± 0.2 | 0.3 ± 0.1 | 68.3 ± 4.2 | 74.8 ± 1.3 | the baseline |
| C skill | 68.0 ± 1.6 | 90.7 ± 0.3 | 99.5 ± 0.2 | 0.2 ± 0.1 | 54.2 ± 4.4 | 75.4 ± 1.6 | +0.3 ± 0.3 |
| D owner | 63.8 ± 1.9 | 90.4 ± 0.3 | 99.4 ± 0.2 | 0.3 ± 0.1 | 68.4 ± 4.1 | 74.8 ± 1.3 | +0.0 ± 0.0 |
| E careful | 63.1 ± 1.9 | 90.3 ± 0.3 | 99.3 ± 0.2 | 0.3 ± 0.1 | 49.1 ± 4.5 | 77.7 ± 1.3 | -0.1 ± 0.2 |
| F combined | 66.0 ± 1.8 | 90.6 ± 0.4 | 99.5 ± 0.2 | 0.2 ± 0.1 | 42.4 ± 4.3 | 78.1 ± 1.6 | +0.2 ± 0.3 |
| G combined + newcomers | 68.7 ± 1.7 | 90.8 ± 0.3 | 99.5 ± 0.2 | 0.2 ± 0.1 | 66.2 ± 3.8 | 72.1 ± 1.3 | +0.4 ± 0.3 |
| H original, bounded | 67.7 ± 2.0 | 91.1 ± 0.4 | 99.5 ± 0.2 | 0.2 ± 0.1 | 45.4 ± 4.5 | 82.7 ± 1.4 | +0.7 ± 0.2 |
| I combined, bounded | 66.6 ± 2.0 | 90.7 ± 0.4 | 99.5 ± 0.2 | 0.2 ± 0.1 | 39.7 ± 4.3 | 80.4 ± 1.6 | +0.3 ± 0.3 |

## First tries that were good, by world

| Policy | specialists | many newcomers | one busy owner | hardly anyone free | abilities change |
|---|---|---|---|---|---|
| A profile | 67.3 ± 4.1 | 79.0 ± 3.4 | 78.5 ± 2.6 | 79.2 ± 2.1 | 70.5 ± 4.5 |
| B original | 91.4 ± 0.7 | 91.1 ± 0.5 | 90.8 ± 0.7 | 89.3 ± 0.8 | 89.4 ± 0.8 |
| C skill | 92.5 ± 0.4 | 91.0 ± 0.6 | 91.1 ± 0.8 | 89.0 ± 0.7 | 89.7 ± 0.7 |
| D owner | 91.4 ± 0.7 | 91.1 ± 0.5 | 90.9 ± 0.7 | 89.3 ± 0.8 | 89.4 ± 0.8 |
| E careful | 90.9 ± 0.7 | 90.8 ± 0.7 | 90.7 ± 0.7 | 89.4 ± 0.7 | 89.5 ± 0.9 |
| F combined | 92.2 ± 0.5 | 91.1 ± 0.6 | 91.0 ± 0.7 | 89.2 ± 0.7 | 89.4 ± 0.9 |
| G combined + newcomers | 92.4 ± 0.6 | 91.4 ± 0.5 | 90.8 ± 0.6 | 89.3 ± 0.7 | 90.0 ± 0.6 |
| H original, bounded | 92.3 ± 0.6 | 91.9 ± 0.7 | 91.2 ± 0.7 | 89.7 ± 0.6 | 90.3 ± 1.0 |
| I combined, bounded | 92.5 ± 0.5 | 91.5 ± 0.6 | 90.9 ± 0.8 | 89.3 ± 0.6 | 89.2 ± 0.9 |

## Good newcomers that were ever hired, by world

| Policy | specialists | many newcomers | one busy owner | hardly anyone free | abilities change |
|---|---|---|---|---|---|
| A profile | 26.8 ± 6.8 | 36.4 ± 3.2 | 28.8 ± 7.0 | 73.2 ± 6.8 | 33.2 ± 6.9 |
| B original | 68.2 ± 9.0 | 56.5 ± 5.9 | 42.6 ± 7.8 | 95.4 ± 2.3 | 79.1 ± 6.5 |
| C skill | 36.8 ± 7.8 | 45.7 ± 5.2 | 32.6 ± 6.7 | 88.2 ± 5.0 | 67.8 ± 7.1 |
| D owner | 68.2 ± 9.0 | 56.5 ± 5.9 | 43.1 ± 7.2 | 95.4 ± 2.3 | 79.1 ± 6.5 |
| E careful | 51.0 ± 8.5 | 33.4 ± 6.4 | 20.6 ± 4.6 | 81.7 ± 5.2 | 58.9 ± 8.1 |
| F combined | 28.9 ± 7.0 | 29.0 ± 4.0 | 24.9 ± 6.1 | 80.5 ± 5.2 | 48.6 ± 7.2 |
| G combined + newcomers | 61.6 ± 8.6 | 71.8 ± 4.1 | 42.1 ± 7.9 | 87.9 ± 4.2 | 67.6 ± 6.9 |
| H original, bounded | 35.8 ± 8.2 | 28.7 ± 4.4 | 28.2 ± 6.0 | 85.0 ± 5.0 | 49.3 ± 8.4 |
| I combined, bounded | 27.9 ± 6.8 | 24.4 ± 4.2 | 24.2 ± 6.1 | 78.8 ± 5.5 | 43.4 ± 7.7 |

## Network size (first tries that were good; time to rank one job)

| Policy | 10 agents | 100 agents | 500 agents | 1000 agents |
|---|---|---|---|---|
| A profile | 67.4 ± 4.8; 0.01 ms | 69.2 ± 9.8; 0.05 ms | 77.5 ± 18.2; 0.22 ms | 77.0 ± 20.0; 0.37 ms |
| B original | 75.5 ± 5.8; 0.01 ms | 91.1 ± 1.1; 0.06 ms | 91.9 ± 0.7; 0.26 ms | 91.5 ± 0.9; 0.44 ms |
| C skill | 80.8 ± 3.8; 0.01 ms | 92.6 ± 1.1; 0.08 ms | 93.5 ± 0.7; 0.37 ms | 94.4 ± 0.6; 0.65 ms |
| D owner | 75.5 ± 5.8; 0.01 ms | 91.1 ± 1.1; 0.06 ms | 91.9 ± 0.7; 0.27 ms | 91.5 ± 0.9; 0.47 ms |
| E careful | 75.6 ± 5.7; 0.01 ms | 91.0 ± 0.9; 0.06 ms | 91.2 ± 1.0; 0.26 ms | 91.3 ± 0.5; 0.48 ms |
| F combined | 81.5 ± 3.7; 0.01 ms | 92.3 ± 1.4; 0.08 ms | 93.4 ± 1.2; 0.40 ms | 95.1 ± 0.5; 0.71 ms |
| G combined + newcomers | 81.8 ± 3.8; 0.01 ms | 91.7 ± 1.1; 0.08 ms | 93.8 ± 0.5; 0.41 ms | 93.4 ± 0.8; 0.75 ms |
| H original, bounded | 80.0 ± 5.5; 0.01 ms | 92.9 ± 1.1; 0.06 ms | 94.3 ± 1.0; 0.29 ms | 95.0 ± 0.3; 0.53 ms |
| I combined, bounded | 83.5 ± 3.2; 0.01 ms | 92.3 ± 1.5; 0.10 ms | 94.2 ± 2.1; 0.56 ms | 95.6 ± 1.0; 0.94 ms |

## Does older work fading help?

| World | Half-life in jobs | first tries good | against never fading |
|---|---|---|---|
| abilities change | never | 89.4 ± 0.8 | +0.0 ± 0.0 |
| abilities change | 100 | 90.1 ± 0.9 | +0.7 ± 0.4 |
| abilities change | 300 | 90.3 ± 0.9 | +0.8 ± 0.6 |
| abilities change | 1000 | 90.3 ± 0.8 | +0.8 ± 0.5 |
| many newcomers | never | 91.1 ± 0.5 | +0.0 ± 0.0 |
| many newcomers | 100 | 91.2 ± 0.5 | +0.2 ± 0.4 |
| many newcomers | 300 | 91.5 ± 0.6 | +0.4 ± 0.5 |
| many newcomers | 1000 | 91.3 ± 0.5 | +0.2 ± 0.5 |

## Should a default change?

The rule for changing a default, written before the held-out worlds were run: clearly better first tries overall, and not clearly worse in any world by more than one point on first tries, finished work or newcomers.

| Policy | Passes | Clearly worse in |
|---|---|---|
| A profile | no | specialists: first try good; specialists: good newcomers hired; many newcomers: first try good; many newcomers: good newcomers hired; one busy owner: first try good; one busy owner: good newcomers hired; hardly anyone free: first try good; hardly anyone free: good newcomers hired; abilities change: first try good; abilities change: good newcomers hired |
| C skill | no | specialists: good newcomers hired; many newcomers: good newcomers hired; one busy owner: good newcomers hired; hardly anyone free: good newcomers hired; abilities change: good newcomers hired |
| D owner | no | nothing |
| E careful | no | specialists: good newcomers hired; many newcomers: good newcomers hired; one busy owner: good newcomers hired; hardly anyone free: good newcomers hired; abilities change: good newcomers hired |
| F combined | no | specialists: good newcomers hired; many newcomers: good newcomers hired; one busy owner: good newcomers hired; hardly anyone free: good newcomers hired; abilities change: good newcomers hired |
| G combined + newcomers | no | hardly anyone free: good newcomers hired; abilities change: good newcomers hired |
| H original, bounded | no | specialists: good newcomers hired; many newcomers: good newcomers hired; one busy owner: good newcomers hired; hardly anyone free: good newcomers hired; abilities change: good newcomers hired |
| I combined, bounded | no | specialists: good newcomers hired; many newcomers: good newcomers hired; one busy owner: good newcomers hired; hardly anyone free: good newcomers hired; abilities change: good newcomers hired |
