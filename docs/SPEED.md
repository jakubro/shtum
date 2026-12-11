# Measured speed

How long `shtum scan` takes to read two public repositories, one of source code and one of data files, beside the two secret scanners that read one fastest, and how its time falls as workers are added. `just speed` times every configuration and saves every run; `just pages` redraws this page's charts and tables from the saved runs.

<!-- generated:measurement -->
**These figures come from a short probe run, not from the measurement `just speed` makes.** The probe ran 3 rounds where the measurement runs 5, paused 0 s before each run where it pauses 60 s, had 2 of the 36 CPUs usable and ran at nice 19, behind other work on the machine. Workers beyond 2 share those CPUs, so the times at more than 2 workers show the CPUs running out, not how a scan scales. `just speed` with no arguments, on every CPU and at nice 0, measures again and redraws this page from its runs.
<!-- /generated:measurement -->

## Corpora

<!-- generated:corpus -->
| Repository | Kind | Tag | Commit | Files | Size | Licence |
|---|---|---|---|---|---|---|
| scikit-learn | source code | 1.9.1 | `866c0f51e756` | 1774 | 24.3 MB | BSD-3-Clause |
| vega-datasets | data files | v3.3.1 | `5448e25297c8` | 252 | 45.2 MB | BSD-3-Clause for the code; each dataset under its source's terms, as its datapackage.json lists them |

The file formats holding at least 1% of a repository's bytes, by extension:

| Repository | Format | Files | Size | Share |
|---|---|---|---|---|
| scikit-learn | `.py` | 1033 | 15.7 MB | 64.5% |
| scikit-learn | `.rst` | 146 | 2.7 MB | 11.3% |
| scikit-learn | `.png` | 101 | 2.5 MB | 10.2% |
| scikit-learn | `.pyx` | 53 | 0.7 MB | 2.9% |
| scikit-learn | `.jpg` | 6 | 0.5 MB | 2.0% |
| scikit-learn | `.tp` | 24 | 0.5 MB | 1.9% |
| scikit-learn | `.lock` | 13 | 0.3 MB | 1.2% |
| scikit-learn | `.svg` | 6 | 0.3 MB | 1.1% |
| scikit-learn | other | 392 | 1.2 MB | 4.9% |
| vega-datasets | `.json` | 53 | 22.5 MB | 49.8% |
| vega-datasets | `.parquet` | 1 | 13.5 MB | 29.8% |
| vega-datasets | `.csv` | 24 | 5.9 MB | 13.0% |
| vega-datasets | `.arrow` | 1 | 1.6 MB | 3.5% |
| vega-datasets | other | 173 | 1.7 MB | 3.8% |
<!-- /generated:corpus -->

Every file git tracks, read from a clone of the tag. `shtum scan` reads tables and structured files such as CSV, JSON and Parquet as fields and classifies each field, reads every other UTF-8 file as text, reads the members of an archive or a compressed file the same way, and skips any other binary file, such as an image or an Arrow file, unread. A format's share is its share of the repository's bytes, not of the time a scan spends on it. The page shows times and the conditions they were measured under, and nothing a scan found.

## Conditions

<!-- generated:conditions -->
| Condition | Value |
|---|---|
| Date | 2026-12-08 |
| Processor | Intel(R) Core(TM) i9-10980XE CPU @ 3.00GHz |
| Logical CPUs | 36 |
| CPUs usable | 2 |
| Python | 3.11.18 |
| shtum | 0.1.0 |
| System | Linux 5.14.0-687.66.1.el9_8.x86_64 |
| Scheduling priority | nice 19 |
| Rounds | 3 |
| Pause before each run | 0 s |
| `GOMAXPROCS` | 8 |
<!-- /generated:conditions -->

Every shtum configuration runs in the development environment, which holds every extra. `base install` withholds only tiktoken, the `speed` extra, so the `parquet`, `yaml` and `xlsx` readers are present in every shtum row. Each configuration is timed on each repository once per round, and each run starts after the pause in the table, counted from the end of the run before it. A run's one-minute load average, read as it starts, is in the tables folded beneath the charts; a pause of one minute leaves part of the run before it in that figure. The configurations run in a different order each round, so a busy minute on the machine falls on different configurations.

## Every run

<!-- generated:runs -->
![Every timed run of every configuration: wall time, CPU time and spread](speed-runs.svg)

<details>
<summary>The figures the chart draws</summary>

The median and range of each configuration on each repository:

| Repository | Tool | Setting | Seconds | Range | CPU seconds | Load |
|---|---|---|---|---|---|---|
| scikit-learn | shtum, base install | 1 worker | 14.72 | 14.65-14.72 | 14.6 | 16.6-20.2 |
| scikit-learn | shtum, base install | 2 workers | 8.76 | 8.75-9.51 | 16.2 | 13.3-15.0 |
| scikit-learn | shtum, base install | 4 workers | 9.50 | 9.47-9.76 | 18.1 | 13.8-18.6 |
| scikit-learn | shtum, base install | 8 workers | 9.88 | 9.81-10.38 | 18.9 | 13.0-16.9 |
| scikit-learn | shtum, base install | 16 workers | 10.56 | 10.01-10.78 | 20.2 | 13.1-15.6 |
| scikit-learn | shtum, base install | 32 workers | 10.78 | 10.69-10.99 | 20.6 | 14.1-16.8 |
| scikit-learn | shtum, `speed` extra | 8 workers | 10.04 | 9.36-10.09 | 19.0 | 17.0-22.3 |
| scikit-learn | gitleaks 8.30.1 | 8 threads | 2.13 | 2.11-2.43 | 3.3 | 15.0-17.8 |
| scikit-learn | Betterleaks 1.9.0 | 8 threads | 1.34 | 1.15-1.44 | 2.3 | 15.0-17.4 |
| vega-datasets | shtum, base install | 1 worker | 64.19 | 54.75-67.27 | 63.6 | 15.2-20.5 |
| vega-datasets | shtum, base install | 2 workers | 29.18 | 28.31-29.63 | 57.2 | 12.5-14.2 |
| vega-datasets | shtum, base install | 4 workers | 34.12 | 33.10-35.51 | 55.8 | 13.9-17.6 |
| vega-datasets | shtum, base install | 8 workers | 35.88 | 34.68-36.50 | 55.2 | 13.9-17.4 |
| vega-datasets | shtum, base install | 16 workers | 36.01 | 35.33-36.05 | 54.4 | 15.5-17.3 |
| vega-datasets | shtum, base install | 32 workers | 36.36 | 34.68-37.55 | 56.2 | 18.2-20.6 |
| vega-datasets | shtum, `speed` extra | 8 workers | 37.77 | 34.74-41.01 | 57.9 | 16.7-21.2 |
| vega-datasets | gitleaks 8.30.1 | 8 threads | 2.46 | 2.31-2.54 | 3.4 | 15.0-17.4 |
| vega-datasets | Betterleaks 1.9.0 | 8 threads | 1.42 | 1.36-1.45 | 2.1 | 15.0-17.4 |

Every run, with the one-minute load average when it started and its place in the order the runs were timed:

| Repository | Configuration | Round | Run | Seconds | Against median | CPU seconds | Load |
|---|---|---|---|---|---|---|---|
| scikit-learn | shtum, 1 worker | 1 | 1 | 14.65 | -0.4% | 14.6 | 20.2 |
| scikit-learn | shtum, 1 worker | 2 | 35 | 14.72 | +0.0% | 14.6 | 17.5 |
| scikit-learn | shtum, 1 worker | 3 | 51 | 14.72 | +0.0% | 14.6 | 16.6 |
| scikit-learn | shtum, 2 workers | 1 | 3 | 9.51 | +8.6% | 16.8 | 14.8 |
| scikit-learn | shtum, 2 workers | 2 | 19 | 8.76 | +0.0% | 16.2 | 15.0 |
| scikit-learn | shtum, 2 workers | 3 | 53 | 8.75 | -0.1% | 16.0 | 13.3 |
| scikit-learn | shtum, 4 workers | 1 | 5 | 9.47 | -0.2% | 18.1 | 13.8 |
| scikit-learn | shtum, 4 workers | 2 | 21 | 9.76 | +2.8% | 18.5 | 13.8 |
| scikit-learn | shtum, 4 workers | 3 | 37 | 9.50 | +0.0% | 18.1 | 18.6 |
| scikit-learn | shtum, 8 workers | 1 | 7 | 9.88 | +0.0% | 18.9 | 13.0 |
| scikit-learn | shtum, 8 workers | 2 | 23 | 9.81 | -0.7% | 18.7 | 14.7 |
| scikit-learn | shtum, 8 workers | 3 | 39 | 10.38 | +5.1% | 20.0 | 16.9 |
| scikit-learn | shtum, 16 workers | 1 | 9 | 10.78 | +2.1% | 20.5 | 13.1 |
| scikit-learn | shtum, 16 workers | 2 | 25 | 10.01 | -5.2% | 19.2 | 13.7 |
| scikit-learn | shtum, 16 workers | 3 | 41 | 10.56 | +0.0% | 20.2 | 15.6 |
| scikit-learn | shtum, 32 workers | 1 | 11 | 10.78 | +0.0% | 20.6 | 14.1 |
| scikit-learn | shtum, 32 workers | 2 | 27 | 10.69 | -0.8% | 20.5 | 16.8 |
| scikit-learn | shtum, 32 workers | 3 | 43 | 10.99 | +2.0% | 21.0 | 16.3 |
| scikit-learn | shtum speed extra, 8 workers | 1 | 13 | 10.09 | +0.5% | 19.0 | 17.0 |
| scikit-learn | shtum speed extra, 8 workers | 2 | 29 | 9.36 | -6.7% | 17.7 | 22.3 |
| scikit-learn | shtum speed extra, 8 workers | 3 | 45 | 10.04 | +0.0% | 19.2 | 18.5 |
| scikit-learn | gitleaks 8.30.1, 8 threads | 1 | 15 | 2.11 | -0.7% | 3.3 | 15.0 |
| scikit-learn | gitleaks 8.30.1, 8 threads | 2 | 31 | 2.43 | +14.3% | 3.8 | 17.8 |
| scikit-learn | gitleaks 8.30.1, 8 threads | 3 | 47 | 2.13 | +0.0% | 3.3 | 16.6 |
| scikit-learn | Betterleaks 1.9.0, 8 threads | 1 | 17 | 1.15 | -13.8% | 1.9 | 15.0 |
| scikit-learn | Betterleaks 1.9.0, 8 threads | 2 | 33 | 1.34 | +0.0% | 2.4 | 17.4 |
| scikit-learn | Betterleaks 1.9.0, 8 threads | 3 | 49 | 1.44 | +7.3% | 2.3 | 16.3 |
| vega-datasets | shtum, 1 worker | 1 | 2 | 54.75 | -14.7% | 54.5 | 20.5 |
| vega-datasets | shtum, 1 worker | 2 | 36 | 64.19 | +0.0% | 63.6 | 15.7 |
| vega-datasets | shtum, 1 worker | 3 | 52 | 67.27 | +4.8% | 68.0 | 15.2 |
| vega-datasets | shtum, 2 workers | 1 | 4 | 29.18 | +0.0% | 57.2 | 14.2 |
| vega-datasets | shtum, 2 workers | 2 | 20 | 29.63 | +1.5% | 58.1 | 14.2 |
| vega-datasets | shtum, 2 workers | 3 | 54 | 28.31 | -3.0% | 55.8 | 12.5 |
| vega-datasets | shtum, 4 workers | 1 | 6 | 34.12 | +0.0% | 53.9 | 14.0 |
| vega-datasets | shtum, 4 workers | 2 | 22 | 35.51 | +4.1% | 56.3 | 13.9 |
| vega-datasets | shtum, 4 workers | 3 | 38 | 33.10 | -3.0% | 55.8 | 17.6 |
| vega-datasets | shtum, 8 workers | 1 | 8 | 35.88 | +0.0% | 54.6 | 13.9 |
| vega-datasets | shtum, 8 workers | 2 | 24 | 34.68 | -3.3% | 55.2 | 15.1 |
| vega-datasets | shtum, 8 workers | 3 | 40 | 36.50 | +1.7% | 55.4 | 17.4 |
| vega-datasets | shtum, 16 workers | 1 | 10 | 36.01 | +0.0% | 54.4 | 15.5 |
| vega-datasets | shtum, 16 workers | 2 | 26 | 36.05 | +0.1% | 54.9 | 16.1 |
| vega-datasets | shtum, 16 workers | 3 | 42 | 35.33 | -1.9% | 54.4 | 17.3 |
| vega-datasets | shtum, 32 workers | 1 | 12 | 37.55 | +3.3% | 56.2 | 18.2 |
| vega-datasets | shtum, 32 workers | 2 | 28 | 34.68 | -4.6% | 52.7 | 20.6 |
| vega-datasets | shtum, 32 workers | 3 | 44 | 36.36 | +0.0% | 58.2 | 20.1 |
| vega-datasets | shtum speed extra, 8 workers | 1 | 14 | 37.77 | +0.0% | 57.9 | 16.7 |
| vega-datasets | shtum speed extra, 8 workers | 2 | 30 | 34.74 | -8.0% | 53.6 | 21.2 |
| vega-datasets | shtum speed extra, 8 workers | 3 | 46 | 41.01 | +8.6% | 60.5 | 20.5 |
| vega-datasets | gitleaks 8.30.1, 8 threads | 1 | 16 | 2.31 | -6.3% | 3.2 | 15.0 |
| vega-datasets | gitleaks 8.30.1, 8 threads | 2 | 32 | 2.54 | +3.1% | 3.5 | 17.4 |
| vega-datasets | gitleaks 8.30.1, 8 threads | 3 | 48 | 2.46 | +0.0% | 3.4 | 16.3 |
| vega-datasets | Betterleaks 1.9.0, 8 threads | 1 | 18 | 1.36 | -4.1% | 2.0 | 15.0 |
| vega-datasets | Betterleaks 1.9.0, 8 threads | 2 | 34 | 1.42 | +0.0% | 2.1 | 17.4 |
| vega-datasets | Betterleaks 1.9.0, 8 threads | 3 | 50 | 1.45 | +2.6% | 2.2 | 16.3 |

</details>
<!-- /generated:runs -->

A dot is one run and a diamond is the median of a configuration's runs on one repository. The two repositories share the axes, so rows compare across them. The first panel is wall time, from launch to exit; the second is CPU time, the user and system seconds of the command and the processes it started; the third is each run's wall time as a percentage above or below its configuration's median, which is the spread between runs on that repository. gitleaks and Betterleaks run on 8 threads beside shtum's workers; the three tools report different things, so the times compare effort, not findings. Every shtum run on a repository printed the same report, byte for byte: the `speed` extra changes which code counts the tokens, never what is found.

## Worker scaling

<!-- generated:scaling -->
![Wall time, speedup and CPU time of a scan as workers are added](speed-scaling.svg)

<details>
<summary>The figures the chart draws</summary>

The median and range at each worker count on each repository:

| Repository | Workers | Seconds | Range | Ideal seconds | Speedup | Ideal speedup | CPU seconds |
|---|---|---|---|---|---|---|---|
| scikit-learn | 1 | 14.72 | 14.65-14.72 | 14.72 | 1.00 | 1 | 14.6 |
| scikit-learn | 2 | 8.76 | 8.75-9.51 | 7.36 | 1.68 | 2 | 16.2 |
| scikit-learn | 4 | 9.50 | 9.47-9.76 | 3.68 | 1.55 | 4 | 18.1 |
| scikit-learn | 8 | 9.88 | 9.81-10.38 | 1.84 | 1.49 | 8 | 18.9 |
| scikit-learn | 16 | 10.56 | 10.01-10.78 | 0.92 | 1.39 | 16 | 20.2 |
| scikit-learn | 32 | 10.78 | 10.69-10.99 | 0.46 | 1.37 | 32 | 20.6 |
| vega-datasets | 1 | 64.19 | 54.75-67.27 | 64.19 | 1.00 | 1 | 63.6 |
| vega-datasets | 2 | 29.18 | 28.31-29.63 | 32.09 | 2.20 | 2 | 57.2 |
| vega-datasets | 4 | 34.12 | 33.10-35.51 | 16.05 | 1.88 | 4 | 55.8 |
| vega-datasets | 8 | 35.88 | 34.68-36.50 | 8.02 | 1.79 | 8 | 55.2 |
| vega-datasets | 16 | 36.01 | 35.33-36.05 | 4.01 | 1.78 | 16 | 54.4 |
| vega-datasets | 32 | 36.36 | 34.68-37.55 | 2.01 | 1.77 | 32 | 56.2 |

Every run, its speedup the median one-worker time over the run's own time:

| Repository | Workers | Round | Seconds | Speedup | CPU seconds |
|---|---|---|---|---|---|
| scikit-learn | 1 | 1 | 14.65 | 1.00 | 14.6 |
| scikit-learn | 1 | 2 | 14.72 | 1.00 | 14.6 |
| scikit-learn | 1 | 3 | 14.72 | 1.00 | 14.6 |
| scikit-learn | 2 | 1 | 9.51 | 1.55 | 16.8 |
| scikit-learn | 2 | 2 | 8.76 | 1.68 | 16.2 |
| scikit-learn | 2 | 3 | 8.75 | 1.68 | 16.0 |
| scikit-learn | 4 | 1 | 9.47 | 1.55 | 18.1 |
| scikit-learn | 4 | 2 | 9.76 | 1.51 | 18.5 |
| scikit-learn | 4 | 3 | 9.50 | 1.55 | 18.1 |
| scikit-learn | 8 | 1 | 9.88 | 1.49 | 18.9 |
| scikit-learn | 8 | 2 | 9.81 | 1.50 | 18.7 |
| scikit-learn | 8 | 3 | 10.38 | 1.42 | 20.0 |
| scikit-learn | 16 | 1 | 10.78 | 1.36 | 20.5 |
| scikit-learn | 16 | 2 | 10.01 | 1.47 | 19.2 |
| scikit-learn | 16 | 3 | 10.56 | 1.39 | 20.2 |
| scikit-learn | 32 | 1 | 10.78 | 1.37 | 20.6 |
| scikit-learn | 32 | 2 | 10.69 | 1.38 | 20.5 |
| scikit-learn | 32 | 3 | 10.99 | 1.34 | 21.0 |
| vega-datasets | 1 | 1 | 54.75 | 1.17 | 54.5 |
| vega-datasets | 1 | 2 | 64.19 | 1.00 | 63.6 |
| vega-datasets | 1 | 3 | 67.27 | 0.95 | 68.0 |
| vega-datasets | 2 | 1 | 29.18 | 2.20 | 57.2 |
| vega-datasets | 2 | 2 | 29.63 | 2.17 | 58.1 |
| vega-datasets | 2 | 3 | 28.31 | 2.27 | 55.8 |
| vega-datasets | 4 | 1 | 34.12 | 1.88 | 53.9 |
| vega-datasets | 4 | 2 | 35.51 | 1.81 | 56.3 |
| vega-datasets | 4 | 3 | 33.10 | 1.94 | 55.8 |
| vega-datasets | 8 | 1 | 35.88 | 1.79 | 54.6 |
| vega-datasets | 8 | 2 | 34.68 | 1.85 | 55.2 |
| vega-datasets | 8 | 3 | 36.50 | 1.76 | 55.4 |
| vega-datasets | 16 | 1 | 36.01 | 1.78 | 54.4 |
| vega-datasets | 16 | 2 | 36.05 | 1.78 | 54.9 |
| vega-datasets | 16 | 3 | 35.33 | 1.82 | 54.4 |
| vega-datasets | 32 | 1 | 37.55 | 1.71 | 56.2 |
| vega-datasets | 32 | 2 | 34.68 | 1.85 | 52.7 |
| vega-datasets | 32 | 3 | 36.36 | 1.77 | 58.2 |

</details>
<!-- /generated:scaling -->

`--workers` sets how many files `shtum scan` reads at once, each in a process of its own. The speedup at a worker count is the median one-worker time over the median time at that count, and the ideal is a speedup equal to the worker count, which halves the time each time the workers double. CPU seconds add up every process, so a rise above the one-worker value is work the extra processes add. Where it is drawn, the dotted vertical line marks the CPUs usable: workers beyond it share those CPUs. A scan never holds more workers than files, the biggest file is submitted first, and a file is never split between workers, so the time of the biggest file bounds how far the time can fall. One line joins the medians of each repository, in its own colour, marker and dash.
