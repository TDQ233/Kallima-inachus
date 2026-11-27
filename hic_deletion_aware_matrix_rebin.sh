#!/usr/bin/env bash
set -euo pipefail

INPUT="${1:?Usage: bash $0 input_matrix.txt output_dir}"
OUTDIR="${2:-matrices_25kb_masked}"

# Input matrix resolution
SOURCE_BIN=1000

# Target matrix resolution
BIN_SIZE=25000

# Only generate phase 10000
PHASES=(10000)

# Deletion coordinates (0-based, half-open)
DEL_START=4025640
DEL_END=4031490

mkdir -p "$OUTDIR"

TMPDIR_WORK=$(mktemp -d)
trap 'rm -rf "$TMPDIR_WORK"' EXIT

for OFFSET in "${PHASES[@]}"; do

    TMP="${TMPDIR_WORK}/offset_${OFFSET}.tsv"
    SORTED="${TMPDIR_WORK}/offset_${OFFSET}.sorted.tsv"

    OUTPUT="${OUTDIR}/matrix_25kb_offset_${OFFSET}_masked.txt"

    echo "Processing offset ${OFFSET} bp ..."
    echo "Masking deletion region: ${DEL_START}-${DEL_END}"

    # Step 1: Mask deletion-associated 1 kb contacts
    # Step 2: Reassign remaining contacts to 25 kb bins

    awk \
        -v SB="$SOURCE_BIN" \
        -v B="$BIN_SIZE" \
        -v O="$OFFSET" \
        -v DS="$DEL_START" \
        -v DE="$DEL_END" '

    BEGIN {
        OFS = "\t"
    }

    /^[[:space:]]*$/ || /^[[:space:]]*#/ {
        next
    }

    NF >= 3 && $1 ~ /^[0-9]+$/ && $2 ~ /^[0-9]+$/ {

        x = $1 + 0
        y = $2 + 0
        c = $3 + 0

        # Normalize bin order
        if (x > y) {
            t = x
            x = y
            y = t
        }

        # Check whether either 1 kb bin overlaps
        # the target deletion interval.
        overlap_x = (x < DE && x + SB > DS)
        overlap_y = (y < DE && y + SB > DS)

        # Set contacts involving the deletion region to zero
        if (overlap_x || overlap_y) {
            c = 0
        }

        # Retain the original offset-based filtering
        if (x < O || y < O) {
            next
        }

        # Reassign 1 kb contacts to the shifted 25 kb grid
        bx = O + int((x - O) / B) * B
        by = O + int((y - O) / B) * B

        # Normalize bin order again
        if (bx > by) {
            t = bx
            bx = by
            by = t
        }

        printf "%d\t%d\t%.12g\n", bx, by, c
    }

    ' "$INPUT" > "$TMP"

    # Step 3: Sort contacts by 25 kb bin coordinates
    sort -k1,1n -k2,2n "$TMP" > "$SORTED"

    # Step 4: Aggregate contacts within each 25 kb bin pair
    awk '

    BEGIN {
        FS = OFS = "\t"
    }

    NF >= 3 {

        key = $1 OFS $2

        if (NR > 1 && key != previous_key) {
            printf "%s\t%.12g\n", previous_key, total
            total = 0
        }

        if (NR == 1 || key != previous_key) {
            previous_key = key
        }

        total += $3
    }

    END {
        if (NR > 0) {
            printf "%s\t%.12g\n", previous_key, total
        }
    }

    ' "$SORTED" > "$OUTPUT"

    echo "  Output: $OUTPUT"

done

echo "All masked 25 kb matrices generated in: $OUTDIR"
