# Battery test analytics for eVTOL duty cycles

Python pipeline that turns lithium-ion cell cycling files into per-cycle metrics,
capacity-test trends, resistance estimates and data-quality flags. Developed with AI
assistance (Claude).

![State of health and resistance for two cells](results_summary/comparison.png)

## Results for the two cells analysed (VAH01 and VAH17)

| | VAH01 | VAH17 |
|---|---|---|
| Missions / capacity tests | 829 / 18 | 981 / 21 |
| Capacity, first to last test | 3.09 to 2.52 Ah | 3.11 to 2.44 Ah |
| State of health at last test | 81.5 % | 78.3 % |
| Peak mission temperature, median of first 50 to last 50 | 44 to 65 degC | 44 to 64 degC |
| Highest cell temperature | 67.9 degC | 65.9 degC |

Observations:

- **Peak temperature rises with ageing** and falls back for a few missions after each
  capacity test.
- **Sampling changes the resistance estimate.** In VAH01 the interval around the
  take-off to cruise step changes from 1 s to 10 s at block 343, and the estimate jumps
  from about 0.022 to 0.027 ohm. The pipeline records the interval and keeps the two
  series separate. A trend drawn across the change would overstate ageing.
- **Comparison with the supplied resistance values** (20 % DOD, 1 s column), using the
  median of the missions in the five blocks after each test (done outside the pipeline):
  correlation 0.98 to 0.99
  within each series. The 10 s series differ by less than 0.001 ohm on average; the
  VAH01 1 s series is about 0.005 ohm lower. I have not established why.
- Three missions reached the 2.5 V limit: one in each cell's final blocks ended after
  about 933 s instead of 980 s, and VAH01 block 842 touched the limit at full length.

Full tables and plots are in [`results_summary/`](results_summary/).

## Checks against independent information

| Check | Result |
|---|---|
| Integrated capacity against the cycler's own counter | within 0.005 % for capacity tests, 0.31 % for missions |
| Median phase duration against the article (75, 800, 105 s) | 74.95, 800, 105 s |
| Median phase power against the article (54, 16, 54 W) | 53.8, 16.2, 53.2 W |
| Rows dropped / blocks flagged by quality checks | 0 / 0 |

The phase check was done separately using the segment codes 4, 5 and 6; the pipeline
itself does not rely on them.

## What it calculates

| Output | Method |
|---|---|
| Cycle blocks | A new block whenever the recorded cycle number changes |
| Mission or capacity test | Discharge current and duration |
| Capacity and energy | Trapezoidal integration of current and power |
| State of health | Capacity relative to the first capacity test |
| Temperature | Start, peak and rise during discharge |
| Apparent resistance | Voltage rise over current drop, about 1 s or one sample apart |
| Cross-check | Difference from the discharge counter, if the file has one |
| Quality flags | Time reversals, sample gaps and out-of-range voltage |

## Data

Written for the **eVTOL Battery Dataset** by Bills et al., Carnegie Mellon University
(Sony-Murata VTC-6 cells):

- Dataset: [10.1184/R1/14226830](https://doi.org/10.1184/R1/14226830), licence CC BY 4.0
- Article: [10.1038/s41597-023-02180-5](https://doi.org/10.1038/s41597-023-02180-5),
  *Scientific Data*, 2023

No raw dataset files are included. Download the cycling CSV files and, optionally, the
matching `_impedance.csv` files into `data/`.

## Run it

Python 3.10 or newer.

```
pip install -r requirements.txt
python -m evtol_analytics data/VAH01.csv data/VAH17.csv --out results
python -m pytest
```

For each cell this writes a table of cycles, a table of capacity tests and a trend
plot, plus `overview.md` and `comparison.png`. The tests use small synthetic data.

## Known limitations

- Only two baseline cells have been analysed. Thresholds for telling missions from
  capacity tests may need changes for cells with other test conditions.
- A capacity test interrupted by zero current would be split and undercounted.
- Apparent resistance includes relaxation within the sampling interval.
- The dataset's notes list issues for some other cells (none for VAH01 or VAH17);
  the pipeline does not handle them specifically.
