# Measured speed

How long `shtum scan` takes to read two public repositories, one of source code and one of data files, beside the two secret scanners that read one fastest, and how its time falls as workers are added. `just speed` times every configuration and saves every run; `just pages` redraws this page's charts and tables from the saved runs.

<!-- generated:measurement -->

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
| Date | 2026-12-15 |
| Processor | Intel(R) Core(TM) i9-10980XE CPU @ 3.00GHz |
| Logical CPUs | 36 |
| CPUs usable | 36 |
| Python | 3.11.13 |
| shtum | 0.3.0 |
| System | Linux 5.14.0-687.66.1.el9_8.x86_64 |
| Scheduling priority | nice 0 |
| Rounds | 5 |
| Pause before each run | 60 s |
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
| scikit-learn | shtum, base install | 1 worker | 12.53 | 11.99-18.29 | 12.5 | 2.9-37.5 |
| scikit-learn | shtum, base install | 2 workers | 6.45 | 6.36-6.90 | 12.7 | 3.5-6.0 |
| scikit-learn | shtum, base install | 4 workers | 3.80 | 3.64-4.59 | 14.0 | 3.1-11.4 |
| scikit-learn | shtum, base install | 8 workers | 2.32 | 2.25-2.76 | 15.0 | 3.3-14.2 |
| scikit-learn | shtum, base install | 16 workers | 1.53 | 1.48-1.76 | 17.0 | 2.9-12.1 |
| scikit-learn | shtum, base install | 32 workers | 1.50 | 1.42-1.61 | 28.2 | 3.2-34.0 |
| scikit-learn | shtum, `speed` extra | 8 workers | 2.30 | 2.21-3.20 | 14.3 | 3.0-42.7 |
| scikit-learn | gitleaks 8.30.1 | 8 threads | 0.90 | 0.89-0.91 | 3.5 | 3.4-9.1 |
| scikit-learn | Betterleaks 1.9.0 | 8 threads | 0.34 | 0.31-0.40 | 1.8 | 3.0-7.3 |
| vega-datasets | shtum, base install | 1 worker | 45.93 | 43.14-46.57 | 48.9 | 2.9-15.4 |
| vega-datasets | shtum, base install | 2 workers | 21.85 | 21.73-22.94 | 51.6 | 3.1-6.0 |
| vega-datasets | shtum, base install | 4 workers | 19.99 | 19.53-24.13 | 53.7 | 2.7-14.0 |
| vega-datasets | shtum, base install | 8 workers | 19.55 | 19.54-22.61 | 55.0 | 3.4-14.0 |
| vega-datasets | shtum, base install | 16 workers | 20.01 | 19.33-20.97 | 52.5 | 3.1-26.5 |
| vega-datasets | shtum, base install | 32 workers | 19.98 | 19.31-22.07 | 58.1 | 2.8-38.4 |
| vega-datasets | shtum, `speed` extra | 8 workers | 19.72 | 19.42-20.55 | 51.2 | 3.1-24.8 |
| vega-datasets | gitleaks 8.30.1 | 8 threads | 1.36 | 1.32-1.45 | 2.7 | 3.3-8.8 |
| vega-datasets | Betterleaks 1.9.0 | 8 threads | 0.79 | 0.74-0.82 | 2.1 | 3.1-6.4 |

Every run, with the one-minute load average when it started and its place in the order the runs were timed:

| Repository | Configuration | Round | Run | Seconds | Against median | CPU seconds | Load |
|---|---|---|---|---|---|---|---|
| scikit-learn | shtum, 1 worker | 1 | 1 | 18.29 | +46.0% | 17.4 | 37.5 |
| scikit-learn | shtum, 1 worker | 2 | 35 | 12.53 | +0.0% | 12.5 | 5.6 |
| scikit-learn | shtum, 1 worker | 3 | 51 | 12.21 | -2.5% | 12.2 | 2.9 |
| scikit-learn | shtum, 1 worker | 4 | 67 | 11.99 | -4.3% | 11.9 | 3.4 |
| scikit-learn | shtum, 1 worker | 5 | 83 | 12.94 | +3.3% | 12.9 | 7.4 |
| scikit-learn | shtum, 2 workers | 1 | 3 | 6.44 | -0.3% | 12.7 | 5.1 |
| scikit-learn | shtum, 2 workers | 2 | 19 | 6.45 | +0.0% | 12.7 | 3.6 |
| scikit-learn | shtum, 2 workers | 3 | 53 | 6.79 | +5.2% | 13.4 | 3.5 |
| scikit-learn | shtum, 2 workers | 4 | 69 | 6.36 | -1.5% | 12.5 | 3.7 |
| scikit-learn | shtum, 2 workers | 5 | 85 | 6.90 | +7.0% | 13.6 | 6.0 |
| scikit-learn | shtum, 4 workers | 1 | 5 | 3.65 | -3.7% | 13.4 | 3.3 |
| scikit-learn | shtum, 4 workers | 2 | 21 | 3.64 | -4.0% | 13.5 | 3.1 |
| scikit-learn | shtum, 4 workers | 3 | 37 | 4.59 | +20.8% | 16.9 | 9.5 |
| scikit-learn | shtum, 4 workers | 4 | 71 | 3.80 | +0.0% | 14.0 | 3.5 |
| scikit-learn | shtum, 4 workers | 5 | 87 | 4.20 | +10.6% | 15.6 | 11.4 |
| scikit-learn | shtum, 8 workers | 1 | 7 | 2.32 | +0.0% | 15.0 | 3.4 |
| scikit-learn | shtum, 8 workers | 2 | 23 | 2.25 | -3.3% | 14.8 | 3.3 |
| scikit-learn | shtum, 8 workers | 3 | 39 | 2.62 | +12.7% | 17.2 | 13.4 |
| scikit-learn | shtum, 8 workers | 4 | 55 | 2.26 | -2.9% | 14.5 | 4.6 |
| scikit-learn | shtum, 8 workers | 5 | 89 | 2.76 | +18.8% | 18.6 | 14.2 |
| scikit-learn | shtum, 16 workers | 1 | 9 | 1.53 | +0.0% | 17.0 | 4.7 |
| scikit-learn | shtum, 16 workers | 2 | 25 | 1.56 | +1.5% | 17.2 | 3.2 |
| scikit-learn | shtum, 16 workers | 3 | 41 | 1.76 | +14.8% | 20.2 | 12.1 |
| scikit-learn | shtum, 16 workers | 4 | 57 | 1.50 | -2.3% | 16.1 | 3.7 |
| scikit-learn | shtum, 16 workers | 5 | 73 | 1.48 | -3.5% | 16.2 | 2.9 |
| scikit-learn | shtum, 32 workers | 1 | 11 | 1.42 | -5.3% | 27.9 | 3.7 |
| scikit-learn | shtum, 32 workers | 2 | 27 | 1.50 | +0.0% | 28.2 | 3.2 |
| scikit-learn | shtum, 32 workers | 3 | 43 | 1.61 | +7.0% | 29.3 | 34.0 |
| scikit-learn | shtum, 32 workers | 4 | 59 | 1.53 | +1.9% | 28.6 | 4.1 |
| scikit-learn | shtum, 32 workers | 5 | 75 | 1.46 | -2.5% | 28.2 | 4.8 |
| scikit-learn | shtum speed extra, 8 workers | 1 | 13 | 2.31 | +0.4% | 14.3 | 4.6 |
| scikit-learn | shtum speed extra, 8 workers | 2 | 29 | 2.27 | -1.5% | 14.1 | 3.0 |
| scikit-learn | shtum speed extra, 8 workers | 3 | 45 | 3.20 | +38.7% | 20.3 | 42.7 |
| scikit-learn | shtum speed extra, 8 workers | 4 | 61 | 2.21 | -4.1% | 14.1 | 3.0 |
| scikit-learn | shtum speed extra, 8 workers | 5 | 77 | 2.30 | +0.0% | 14.5 | 4.7 |
| scikit-learn | gitleaks 8.30.1, 8 threads | 1 | 15 | 0.91 | +0.4% | 3.5 | 4.3 |
| scikit-learn | gitleaks 8.30.1, 8 threads | 2 | 31 | 0.91 | +0.6% | 3.6 | 4.5 |
| scikit-learn | gitleaks 8.30.1, 8 threads | 3 | 47 | 0.89 | -1.8% | 3.5 | 9.1 |
| scikit-learn | gitleaks 8.30.1, 8 threads | 4 | 63 | 0.89 | -1.5% | 3.5 | 3.6 |
| scikit-learn | gitleaks 8.30.1, 8 threads | 5 | 79 | 0.90 | +0.0% | 3.5 | 3.4 |
| scikit-learn | Betterleaks 1.9.0, 8 threads | 1 | 17 | 0.34 | +0.0% | 1.7 | 3.2 |
| scikit-learn | Betterleaks 1.9.0, 8 threads | 2 | 33 | 0.36 | +5.6% | 1.8 | 7.3 |
| scikit-learn | Betterleaks 1.9.0, 8 threads | 3 | 49 | 0.33 | -1.9% | 2.0 | 4.0 |
| scikit-learn | Betterleaks 1.9.0, 8 threads | 4 | 65 | 0.40 | +20.1% | 2.4 | 3.0 |
| scikit-learn | Betterleaks 1.9.0, 8 threads | 5 | 81 | 0.31 | -7.9% | 1.7 | 3.1 |
| vega-datasets | shtum, 1 worker | 1 | 2 | 45.93 | +0.0% | 50.1 | 15.4 |
| vega-datasets | shtum, 1 worker | 2 | 36 | 46.30 | +0.8% | 48.9 | 6.4 |
| vega-datasets | shtum, 1 worker | 3 | 52 | 43.14 | -6.1% | 46.2 | 2.9 |
| vega-datasets | shtum, 1 worker | 4 | 68 | 43.52 | -5.3% | 48.5 | 3.8 |
| vega-datasets | shtum, 1 worker | 5 | 84 | 46.57 | +1.4% | 57.1 | 6.4 |
| vega-datasets | shtum, 2 workers | 1 | 4 | 21.73 | -0.6% | 48.6 | 3.4 |
| vega-datasets | shtum, 2 workers | 2 | 20 | 21.88 | +0.1% | 51.6 | 3.2 |
| vega-datasets | shtum, 2 workers | 3 | 54 | 21.85 | +0.0% | 47.4 | 3.1 |
| vega-datasets | shtum, 2 workers | 4 | 70 | 21.79 | -0.3% | 53.1 | 3.6 |
| vega-datasets | shtum, 2 workers | 5 | 86 | 22.94 | +5.0% | 57.3 | 6.0 |
| vega-datasets | shtum, 4 workers | 1 | 6 | 19.53 | -2.3% | 49.3 | 3.2 |
| vega-datasets | shtum, 4 workers | 2 | 22 | 19.99 | +0.0% | 53.7 | 3.5 |
| vega-datasets | shtum, 4 workers | 3 | 38 | 24.13 | +20.7% | 76.5 | 14.0 |
| vega-datasets | shtum, 4 workers | 4 | 72 | 19.62 | -1.9% | 52.7 | 2.7 |
| vega-datasets | shtum, 4 workers | 5 | 88 | 22.83 | +14.2% | 67.8 | 11.1 |
| vega-datasets | shtum, 8 workers | 1 | 8 | 19.54 | -0.0% | 49.8 | 3.7 |
| vega-datasets | shtum, 8 workers | 2 | 24 | 19.55 | +0.0% | 55.0 | 3.4 |
| vega-datasets | shtum, 8 workers | 3 | 40 | 21.72 | +11.1% | 62.5 | 14.0 |
| vega-datasets | shtum, 8 workers | 4 | 56 | 19.54 | -0.0% | 48.7 | 4.3 |
| vega-datasets | shtum, 8 workers | 5 | 90 | 22.61 | +15.6% | 73.8 | 13.6 |
| vega-datasets | shtum, 16 workers | 1 | 10 | 19.62 | -1.9% | 51.6 | 3.8 |
| vega-datasets | shtum, 16 workers | 2 | 26 | 20.11 | +0.5% | 53.2 | 3.1 |
| vega-datasets | shtum, 16 workers | 3 | 42 | 20.97 | +4.8% | 63.0 | 26.5 |
| vega-datasets | shtum, 16 workers | 4 | 58 | 19.33 | -3.4% | 49.1 | 3.5 |
| vega-datasets | shtum, 16 workers | 5 | 74 | 20.01 | +0.0% | 52.5 | 3.9 |
| vega-datasets | shtum, 32 workers | 1 | 12 | 19.88 | -0.5% | 57.4 | 6.2 |
| vega-datasets | shtum, 32 workers | 2 | 28 | 19.31 | -3.4% | 57.1 | 2.8 |
| vega-datasets | shtum, 32 workers | 3 | 44 | 22.07 | +10.5% | 65.4 | 38.4 |
| vega-datasets | shtum, 32 workers | 4 | 60 | 20.01 | +0.2% | 58.4 | 3.6 |
| vega-datasets | shtum, 32 workers | 5 | 76 | 19.98 | +0.0% | 58.1 | 4.7 |
| vega-datasets | shtum speed extra, 8 workers | 1 | 14 | 19.84 | +0.6% | 53.8 | 4.1 |
| vega-datasets | shtum speed extra, 8 workers | 2 | 30 | 19.72 | +0.0% | 51.2 | 3.1 |
| vega-datasets | shtum speed extra, 8 workers | 3 | 46 | 19.62 | -0.5% | 47.9 | 24.8 |
| vega-datasets | shtum speed extra, 8 workers | 4 | 62 | 20.55 | +4.2% | 52.0 | 4.4 |
| vega-datasets | shtum speed extra, 8 workers | 5 | 78 | 19.42 | -1.5% | 50.8 | 4.4 |
| vega-datasets | gitleaks 8.30.1, 8 threads | 1 | 16 | 1.34 | -1.6% | 2.7 | 3.7 |
| vega-datasets | gitleaks 8.30.1, 8 threads | 2 | 32 | 1.45 | +6.9% | 2.9 | 8.8 |
| vega-datasets | gitleaks 8.30.1, 8 threads | 3 | 48 | 1.39 | +2.3% | 2.8 | 4.8 |
| vega-datasets | gitleaks 8.30.1, 8 threads | 4 | 64 | 1.32 | -3.1% | 2.7 | 3.9 |
| vega-datasets | gitleaks 8.30.1, 8 threads | 5 | 80 | 1.36 | +0.0% | 2.7 | 3.3 |
| vega-datasets | Betterleaks 1.9.0, 8 threads | 1 | 18 | 0.74 | -6.4% | 1.9 | 3.1 |
| vega-datasets | Betterleaks 1.9.0, 8 threads | 2 | 34 | 0.81 | +2.3% | 2.1 | 6.4 |
| vega-datasets | Betterleaks 1.9.0, 8 threads | 3 | 50 | 0.79 | -0.1% | 2.4 | 3.5 |
| vega-datasets | Betterleaks 1.9.0, 8 threads | 4 | 66 | 0.82 | +4.1% | 2.2 | 3.7 |
| vega-datasets | Betterleaks 1.9.0, 8 threads | 5 | 82 | 0.79 | +0.0% | 2.1 | 3.6 |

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
| scikit-learn | 1 | 12.53 | 11.99-18.29 | 12.53 | 1.00 | 1 | 12.5 |
| scikit-learn | 2 | 6.45 | 6.36-6.90 | 6.27 | 1.94 | 2 | 12.7 |
| scikit-learn | 4 | 3.80 | 3.64-4.59 | 3.13 | 3.30 | 4 | 14.0 |
| scikit-learn | 8 | 2.32 | 2.25-2.76 | 1.57 | 5.39 | 8 | 15.0 |
| scikit-learn | 16 | 1.53 | 1.48-1.76 | 0.78 | 8.17 | 16 | 17.0 |
| scikit-learn | 32 | 1.50 | 1.42-1.61 | 0.39 | 8.35 | 32 | 28.2 |
| vega-datasets | 1 | 45.93 | 43.14-46.57 | 45.93 | 1.00 | 1 | 48.9 |
| vega-datasets | 2 | 21.85 | 21.73-22.94 | 22.97 | 2.10 | 2 | 51.6 |
| vega-datasets | 4 | 19.99 | 19.53-24.13 | 11.48 | 2.30 | 4 | 53.7 |
| vega-datasets | 8 | 19.55 | 19.54-22.61 | 5.74 | 2.35 | 8 | 55.0 |
| vega-datasets | 16 | 20.01 | 19.33-20.97 | 2.87 | 2.30 | 16 | 52.5 |
| vega-datasets | 32 | 19.98 | 19.31-22.07 | 1.44 | 2.30 | 32 | 58.1 |

Every run, its speedup the median one-worker time over the run's own time:

| Repository | Workers | Round | Seconds | Speedup | CPU seconds |
|---|---|---|---|---|---|
| scikit-learn | 1 | 1 | 18.29 | 0.69 | 17.4 |
| scikit-learn | 1 | 2 | 12.53 | 1.00 | 12.5 |
| scikit-learn | 1 | 3 | 12.21 | 1.03 | 12.2 |
| scikit-learn | 1 | 4 | 11.99 | 1.05 | 11.9 |
| scikit-learn | 1 | 5 | 12.94 | 0.97 | 12.9 |
| scikit-learn | 2 | 1 | 6.44 | 1.95 | 12.7 |
| scikit-learn | 2 | 2 | 6.45 | 1.94 | 12.7 |
| scikit-learn | 2 | 3 | 6.79 | 1.85 | 13.4 |
| scikit-learn | 2 | 4 | 6.36 | 1.97 | 12.5 |
| scikit-learn | 2 | 5 | 6.90 | 1.82 | 13.6 |
| scikit-learn | 4 | 1 | 3.65 | 3.43 | 13.4 |
| scikit-learn | 4 | 2 | 3.64 | 3.44 | 13.5 |
| scikit-learn | 4 | 3 | 4.59 | 2.73 | 16.9 |
| scikit-learn | 4 | 4 | 3.80 | 3.30 | 14.0 |
| scikit-learn | 4 | 5 | 4.20 | 2.98 | 15.6 |
| scikit-learn | 8 | 1 | 2.32 | 5.39 | 15.0 |
| scikit-learn | 8 | 2 | 2.25 | 5.57 | 14.8 |
| scikit-learn | 8 | 3 | 2.62 | 4.78 | 17.2 |
| scikit-learn | 8 | 4 | 2.26 | 5.55 | 14.5 |
| scikit-learn | 8 | 5 | 2.76 | 4.54 | 18.6 |
| scikit-learn | 16 | 1 | 1.53 | 8.17 | 17.0 |
| scikit-learn | 16 | 2 | 1.56 | 8.05 | 17.2 |
| scikit-learn | 16 | 3 | 1.76 | 7.12 | 20.2 |
| scikit-learn | 16 | 4 | 1.50 | 8.36 | 16.1 |
| scikit-learn | 16 | 5 | 1.48 | 8.47 | 16.2 |
| scikit-learn | 32 | 1 | 1.42 | 8.81 | 27.9 |
| scikit-learn | 32 | 2 | 1.50 | 8.35 | 28.2 |
| scikit-learn | 32 | 3 | 1.61 | 7.80 | 29.3 |
| scikit-learn | 32 | 4 | 1.53 | 8.19 | 28.6 |
| scikit-learn | 32 | 5 | 1.46 | 8.56 | 28.2 |
| vega-datasets | 1 | 1 | 45.93 | 1.00 | 50.1 |
| vega-datasets | 1 | 2 | 46.30 | 0.99 | 48.9 |
| vega-datasets | 1 | 3 | 43.14 | 1.06 | 46.2 |
| vega-datasets | 1 | 4 | 43.52 | 1.06 | 48.5 |
| vega-datasets | 1 | 5 | 46.57 | 0.99 | 57.1 |
| vega-datasets | 2 | 1 | 21.73 | 2.11 | 48.6 |
| vega-datasets | 2 | 2 | 21.88 | 2.10 | 51.6 |
| vega-datasets | 2 | 3 | 21.85 | 2.10 | 47.4 |
| vega-datasets | 2 | 4 | 21.79 | 2.11 | 53.1 |
| vega-datasets | 2 | 5 | 22.94 | 2.00 | 57.3 |
| vega-datasets | 4 | 1 | 19.53 | 2.35 | 49.3 |
| vega-datasets | 4 | 2 | 19.99 | 2.30 | 53.7 |
| vega-datasets | 4 | 3 | 24.13 | 1.90 | 76.5 |
| vega-datasets | 4 | 4 | 19.62 | 2.34 | 52.7 |
| vega-datasets | 4 | 5 | 22.83 | 2.01 | 67.8 |
| vega-datasets | 8 | 1 | 19.54 | 2.35 | 49.8 |
| vega-datasets | 8 | 2 | 19.55 | 2.35 | 55.0 |
| vega-datasets | 8 | 3 | 21.72 | 2.11 | 62.5 |
| vega-datasets | 8 | 4 | 19.54 | 2.35 | 48.7 |
| vega-datasets | 8 | 5 | 22.61 | 2.03 | 73.8 |
| vega-datasets | 16 | 1 | 19.62 | 2.34 | 51.6 |
| vega-datasets | 16 | 2 | 20.11 | 2.28 | 53.2 |
| vega-datasets | 16 | 3 | 20.97 | 2.19 | 63.0 |
| vega-datasets | 16 | 4 | 19.33 | 2.38 | 49.1 |
| vega-datasets | 16 | 5 | 20.01 | 2.30 | 52.5 |
| vega-datasets | 32 | 1 | 19.88 | 2.31 | 57.4 |
| vega-datasets | 32 | 2 | 19.31 | 2.38 | 57.1 |
| vega-datasets | 32 | 3 | 22.07 | 2.08 | 65.4 |
| vega-datasets | 32 | 4 | 20.01 | 2.29 | 58.4 |
| vega-datasets | 32 | 5 | 19.98 | 2.30 | 58.1 |

</details>
<!-- /generated:scaling -->

`--workers` sets how many files `shtum scan` reads at once, each in a process of its own. The speedup at a worker count is the median one-worker time over the median time at that count, and the ideal is a speedup equal to the worker count, which halves the time each time the workers double. CPU seconds add up every process, so a rise above the one-worker value is work the extra processes add. Where it is drawn, the dotted vertical line marks the CPUs usable: workers beyond it share those CPUs. A scan never holds more workers than files, the biggest file is submitted first, and a file is never split between workers, so the time of the biggest file bounds how far the time can fall. One line joins the medians of each repository, in its own colour, marker and dash.
