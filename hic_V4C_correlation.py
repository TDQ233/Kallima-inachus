# Usage: python hic_V4C_correlation.py file1.bedgraph file2.bedgraph chrom:start:end

#!/usr/bin/env python3

import sys
import numpy as np
import pandas as pd
from scipy.stats import pearsonr

if len(sys.argv) != 4:
    sys.exit(
        f"Usage: python {sys.argv[0]} "
        "file1.bedgraph file2.bedgraph chrom:start:end"
    )

file1, file2, region = sys.argv[1], sys.argv[2], sys.argv[3]

try:
    chrom, start_str, end_str = region.rsplit(":", 2)
    region_start, region_end = int(start_str), int(end_str)
except ValueError:
    sys.exit("Error: region must be in chrom:start:end format.")

if region_start < 0 or region_end <= region_start:
    sys.exit("Error: invalid genomic range.")

cols = ["chrom", "start", "end", "value"]

def read_bedgraph(path):
    df = pd.read_csv(
        path, sep=r"\s+", header=None, names=cols, comment="#"
    )
    df["start"] = pd.to_numeric(df["start"], errors="coerce")
    df["end"] = pd.to_numeric(df["end"], errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["chrom", "start", "end", "value"])

    return df[
        (df["chrom"] == chrom) &
        (df["start"] < region_end) &
        (df["end"] > region_start)
    ].copy()

df1 = read_bedgraph(file1)
df2 = read_bedgraph(file2)

merged = pd.merge(
    df1, df2,
    on=["chrom", "start", "end"],
    how="inner",
    suffixes=("_1", "_2"),
    validate="one_to_one"
)

merged = merged.replace([np.inf, -np.inf], np.nan)
merged = merged.dropna(subset=["value_1", "value_2"])

if len(merged) < 2:
    sys.exit("Error: fewer than 2 matched intervals.")

x_raw = merged["value_1"].to_numpy(dtype=float)
y_raw = merged["value_2"].to_numpy(dtype=float)

if np.any(x_raw < 0) or np.any(y_raw < 0):
    sys.exit("Error: counts must be non-negative for log1p transformation.")

# Pearson correlation on raw counts
if np.std(x_raw) == 0 or np.std(y_raw) == 0:
    r_raw = np.nan
else:
    r_raw = pearsonr(x_raw, y_raw).statistic

# Log1p transformation and Pearson correlation
x_log = np.log1p(x_raw)
y_log = np.log1p(y_raw)

if np.std(x_log) == 0 or np.std(y_log) == 0:
    r_log = np.nan
else:
    r_log = pearsonr(x_log, y_log).statistic

print(f"Region: {region}")
print(f"File 1: {file1}")
print(f"File 2: {file2}")
print(f"Matched intervals: {len(merged)}")
print(f"Pearson r (raw counts): {r_raw:.6f}")
print(f"Pearson r (log1p counts): {r_log:.6f}")

# Save matched raw and transformed values
merged["log_value_1"] = x_log
merged["log_value_2"] = y_log
merged.to_csv(
    "matched_bedgraph_values.tsv", sep="\t", index=False
)

print("Matched values saved to matched_bedgraph_values.tsv")
