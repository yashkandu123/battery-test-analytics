# Battery test analytics for eVTOL duty cycles

Python pipeline that turns lithium-ion cell cycling files into per-cycle metrics,
capacity-test trends and data-quality flags.

**Status: tested only on small synthetic data. It has not yet been run on the real
dataset, so there are no results or findings here.** Developed with AI assistance
(Claude).

## What it calculates

| Output | Method |
|---|---|
| Cycle blocks | A new block whenever the recorded cycle number changes |
| Mission or capacity test | Discharge current and duration |
| Capacity and energy | Trapezoidal integration of current and power |
| State of health | Capacity relative to the first capacity test |
| Temperature | Start, peak and rise during discharge |
| Apparent resistance | Voltage rise over current drop at the largest in-flight current step |
| Quality flags | Time reversals, sample gaps and out-of-range voltage |

## Data

Written for the **eVTOL Battery Dataset** by Bills et al., Carnegie Mellon University
(Sony-Murata VTC-6 cells):

- Dataset: [10.1184/R1/14226830](https://doi.org/10.1184/R1/14226830), licence CC BY 4.0
- Article: [10.1038/s41597-023-02180-5](https://doi.org/10.1038/s41597-023-02180-5),
  *Scientific Data*, 2023

No dataset files are included. Download the cycling CSV files into `data/`.

## Run it

Python 3.11 or newer.

```
pip install -r requirements.txt
python -m evtol_analytics data/VAH01.csv data/VAH17.csv --out results
python -m pytest
```

For each cell this writes a table of cycles, a table of capacity tests and a trend
plot, plus `overview.md`.

## Known limitations

- The article does not define the cycle segment codes (`Ns`), so capacity tests are
  identified from current and duration. The thresholds need checking on real data.
- If a block contains a capacity test and a mission, only the test is reported.
- A capacity test interrupted by zero current would be split and undercounted.
- Apparent resistance depends on sampling interval and includes some relaxation.
- The impedance files supplied with the dataset are not read yet.
- Cell-specific data issues listed in the article are not yet cross-checked.
