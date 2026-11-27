# Example: python hic_calculate_TAD_Gini.py --matrix input_matrix.h5 --tad-bed input_TAD_domains.bed --min-tad-size 100000 --window-size 250000 --output output_gini.tsv

#!/usr/bin/env python3

import argparse
import csv

import numpy as np
import hicmatrix.HiCMatrix as hm


def decode_chrom(chrom):
    """Convert chromosome names to strings."""
    if isinstance(chrom, bytes):
        return chrom.decode("utf-8")
    return str(chrom)


def calculate_gini(values):
    """
    Calculate the Gini coefficient for non-negative values.

    All zero values are retained.
    """
    values = np.asarray(values, dtype=float)

    if values.size == 0:
        return np.nan

    if np.any(~np.isfinite(values)):
        raise ValueError("Non-finite values found in contact data.")

    if np.any(values < 0):
        raise ValueError(
            "Negative contact values found. "
            "Gini calculation requires non-negative values."
        )

    total = np.sum(values)

    if total == 0:
        return np.nan

    values = np.sort(values)
    n = values.size

    index = np.arange(1, n + 1)

    gini = (
        2.0 * np.sum(index * values) / (n * total)
        - (n + 1.0) / n
    )

    return float(gini)


def round_to_nearest_5000(position):
    """
    Round a genomic position to the nearest 5,000 bp.
    Uses half-up rounding.
    """
    return int(np.floor(position / 5000.0 + 0.5) * 5000)


def read_tads(bed_file, min_tad_size):
    """
    Read TAD records from BED file and retain TADs
    meeting the minimum length requirement.

    Expected columns:
        1: chromosome
        2: start
        3: end
        4: TAD ID
        5: TAD-separation score (not used)
    """
    tads = []

    with open(bed_file, "r") as f:

        for line_number, line in enumerate(f, start=1):

            line = line.strip()

            if not line or line.startswith("#"):
                continue

            fields = line.split()

            if len(fields) < 3:
                continue

            chrom = decode_chrom(fields[0])

            try:
                start = int(fields[1])
                end = int(fields[2])
            except ValueError:
                continue

            if end <= start:
                continue

            length = end - start

            if length < min_tad_size:
                continue

            tad_id = fields[3] if len(fields) >= 4 else f"TAD_{line_number}"

            tads.append({
                "line_number": line_number,
                "chrom": chrom,
                "start": start,
                "end": end,
                "length": length,
                "tad_id": tad_id,
            })

    if not tads:
        raise ValueError(
            f"No TADs >= {min_tad_size:,} bp were found."
        )

    return tads


def get_matrix_intervals(hic_ma):
    """Extract chromosome, start and end coordinates from HiCMatrix."""
    intervals = []

    for interval in hic_ma.cut_intervals:

        chrom = decode_chrom(interval[0])
        start = int(interval[1])
        end = int(interval[2])

        intervals.append((chrom, start, end))

    return intervals


def calculate_region_gini(
    hic_ma,
    intervals,
    chrom,
    region_start,
    region_end,
    nan_bins
):
    """
    Calculate Gini from all upper-triangle, non-diagonal
    contact values within a genomic region.

    - Include all valid bin pairs (i < j).
    - Retain implicit zero contacts.
    - Exclude lower-triangle and diagonal elements.
    - Exclude masked bins.
    """

    # Identify bins overlapping the genomic window.
    bin_indices = []

    for i, (bin_chrom, bin_start, bin_end) in enumerate(intervals):

        if bin_chrom != chrom:
            continue

        if bin_start < region_end and bin_end > region_start:
            bin_indices.append(i)

    n_total_bins = len(bin_indices)

    if n_total_bins < 2:
        return {
            "gini": np.nan,
            "n_total_bins": n_total_bins,
            "n_valid_bins": 0,
            "n_contact_pairs": 0,
            "sum_contacts": np.nan,
            "mean_contacts": np.nan,
            "median_contacts": np.nan,
            "status": "Insufficient bins",
        }

    # Remove masked bins.
    nan_bin_set = set(nan_bins)

    valid_indices = [
        i for i in bin_indices
        if i not in nan_bin_set
    ]

    n_valid_bins = len(valid_indices)

    if n_valid_bins < 2:
        return {
            "gini": np.nan,
            "n_total_bins": n_total_bins,
            "n_valid_bins": n_valid_bins,
            "n_contact_pairs": 0,
            "sum_contacts": np.nan,
            "mean_contacts": np.nan,
            "median_contacts": np.nan,
            "status": "Insufficient valid bins",
        }

    # Extract the submatrix for selected bins.
    submatrix = hic_ma.matrix[valid_indices, :][:, valid_indices]

    # Convert to dense matrix; implicit zeros are retained.
    dense_matrix = submatrix.toarray()

    # Extract only upper-triangle, non-diagonal elements.
    upper_rows, upper_cols = np.triu_indices(
        n_valid_bins,
        k=1
    )

    contact_values = dense_matrix[upper_rows, upper_cols]

    # Verify the expected number of bin pairs.
    expected_pairs = n_valid_bins * (n_valid_bins - 1) // 2

    if contact_values.size != expected_pairs:
        raise RuntimeError(
            f"Unexpected number of contact pairs: "
            f"{contact_values.size}; expected {expected_pairs}."
        )

    gini = calculate_gini(contact_values)

    return {
        "gini": gini,
        "n_total_bins": n_total_bins,
        "n_valid_bins": n_valid_bins,
        "n_contact_pairs": contact_values.size,
        "sum_contacts": float(np.sum(contact_values)),
        "mean_contacts": float(np.mean(contact_values)),
        "median_contacts": float(np.median(contact_values)),
        "status": "OK",
    }


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Calculate Gini coefficients of KR-normalized Hi-C "
            "contacts in fixed-size windows centered on all "
            "TADs meeting a minimum length requirement."
        )
    )

    parser.add_argument(
        "--matrix",
        required=True,
        help="KR-normalized HiCExplorer .h5 matrix"
    )

    parser.add_argument(
        "--tad-bed",
        required=True,
        help="hicFindTADs BED file"
    )

    parser.add_argument(
        "--output",
        required=True,
        help="Output TSV file"
    )

    parser.add_argument(
        "--min-tad-size",
        type=int,
        default=100000,
        help="Minimum TAD length in bp (default: 100000)"
    )

    parser.add_argument(
        "--window-size",
        type=int,
        default=250000,
        help="Fixed analysis window size in bp (default: 250000)"
    )

    args = parser.parse_args()

    if args.window_size <= 0 or args.window_size % 2 != 0:
        parser.error("--window-size must be a positive even number.")

    if args.min_tad_size <= 0:
        parser.error("--min-tad-size must be positive.")

    # ---------------------------------------------------------
    # 1. Read TADs and filter by length only.
    # ---------------------------------------------------------

    print("Reading TAD BED file...", flush=True)

    tads = read_tads(
        args.tad_bed,
        args.min_tad_size
    )

    print(
        f"TADs >= {args.min_tad_size:,} bp: {len(tads)}",
        flush=True
    )

    # ---------------------------------------------------------
    # 2. Load Hi-C matrix.
    # ---------------------------------------------------------

    print("\nLoading Hi-C matrix...", flush=True)

    hic_ma = hm.hiCMatrix(args.matrix)

    intervals = get_matrix_intervals(hic_ma)

    nan_bins = getattr(hic_ma, "nan_bins", [])

    print(
        f"Total matrix bins: {len(intervals)}",
        flush=True
    )

    print(
        f"Masked matrix bins: {len(nan_bins)}",
        flush=True
    )

    # ---------------------------------------------------------
    # 3. Calculate Gini for every eligible TAD.
    # ---------------------------------------------------------

    print("\nCalculating Gini coefficients...", flush=True)

    for i, tad in enumerate(tads, start=1):

        raw_center = (tad["start"] + tad["end"]) / 2.0

        center = round_to_nearest_5000(raw_center)

        half_window = args.window_size // 2

        region_start = center - half_window
        region_end = center + half_window

        tad["raw_center"] = raw_center
        tad["rounded_center"] = center
        tad["region_start"] = region_start
        tad["region_end"] = region_end

        if region_start < 0:

            result = {
                "gini": np.nan,
                "n_total_bins": 0,
                "n_valid_bins": 0,
                "n_contact_pairs": 0,
                "sum_contacts": np.nan,
                "mean_contacts": np.nan,
                "median_contacts": np.nan,
                "status": "Window extends beyond chromosome start",
            }

        else:

            result = calculate_region_gini(
                hic_ma=hic_ma,
                intervals=intervals,
                chrom=tad["chrom"],
                region_start=region_start,
                region_end=region_end,
                nan_bins=nan_bins
            )

        tad.update(result)

        print(
            f"[{i}/{len(tads)}] "
            f"{tad['tad_id']} "
            f"{tad['chrom']}:{region_start}-{region_end} "
            f"bins={tad['n_valid_bins']} "
            f"pairs={tad['n_contact_pairs']} "
            f"Gini={tad['gini']}",
            flush=True
        )

    # ---------------------------------------------------------
    # 4. Write output.
    # ---------------------------------------------------------

    output_fields = [
        "chrom",
        "tad_id",
        "tad_start",
        "tad_end",
        "tad_length",
        "raw_center",
        "rounded_center",
        "window_start",
        "window_end",
        "n_total_bins",
        "n_valid_bins",
        "n_contact_pairs",
        "sum_contacts",
        "mean_contacts",
        "median_contacts",
        "gini",
        "calculation_status",
    ]

    with open(args.output, "w", newline="") as f:

        writer = csv.DictWriter(
            f,
            fieldnames=output_fields,
            delimiter="\t",
            extrasaction="ignore"
        )

        writer.writeheader()

        for tad in tads:

            row = {
                "chrom": tad["chrom"],
                "tad_id": tad["tad_id"],
                "tad_start": tad["start"],
                "tad_end": tad["end"],
                "tad_length": tad["length"],
                "raw_center": tad["raw_center"],
                "rounded_center": tad["rounded_center"],
                "window_start": tad["region_start"],
                "window_end": tad["region_end"],
                "n_total_bins": tad.get("n_total_bins", np.nan),
                "n_valid_bins": tad.get("n_valid_bins", np.nan),
                "n_contact_pairs": tad.get("n_contact_pairs", np.nan),
                "sum_contacts": tad.get("sum_contacts", np.nan),
                "mean_contacts": tad.get("mean_contacts", np.nan),
                "median_contacts": tad.get("median_contacts", np.nan),
                "gini": tad.get("gini", np.nan),
                "calculation_status": tad.get(
                    "status",
                    "Not calculated"
                ),
            }

            writer.writerow(row)

    print("\nDone.", flush=True)

    print(
        f"Output written to: {args.output}",
        flush=True
    )


if __name__ == "__main__":
    main()
