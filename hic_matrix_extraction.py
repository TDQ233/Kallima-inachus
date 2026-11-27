#Usage: python hic_matrix_extraction.py input.hic output resolution

import sys
import os
import hicstraw


def main():
    if len(sys.argv) != 4:
        print(
            "Usage: python hic_matrix_extraction.py input output resolution\n"
            "Example: python hic_matrix_extraction.py /path/to/inter.hic output_5k 5000"
        )
        sys.exit(1)

    hic_file = sys.argv[1]
    out_prefix = sys.argv[2]

    try:
        resolution = int(sys.argv[3])
        if resolution <= 0:
            raise ValueError
    except ValueError:
        sys.exit("Error: resolution must be a positive integer.")

    if not os.path.isfile(hic_file):
        sys.exit(f"Error: input file not found: {hic_file}")

    target = "HiC_scaffold_31"

    out_dir = os.path.dirname(os.path.abspath(out_prefix))
    os.makedirs(out_dir, exist_ok=True)

    hic = hicstraw.HiCFile(hic_file)

    chromosomes = [
        (c.name, c.length)
        for c in hic.getChromosomes()
        if c.name.upper() != "ALL" and c.length > 0
    ]

    names = [chrom for chrom, length in chromosomes]

    if target not in names:
        sys.exit(f"Error: {target} not found in .hic file.")

    chromosomes = chromosomes[:names.index(target) + 1]

    offsets = {}
    total_bins = 0

    bed_file = f"{out_prefix}.bed"
    matrix_file = f"{out_prefix}.matrix"

    with open(bed_file, "w") as bed:
        for chrom, length in chromosomes:
            offsets[chrom] = total_bins

            for start in range(0, length, resolution):
                end = min(start + resolution, length)
                bin_id = total_bins + 1

                bed.write(
                    f"{chrom}\t{start}\t{end}\t{bin_id}\n"
                )

                total_bins += 1

    print(f"Scaffolds: {len(chromosomes)}")
    print(f"Total bins: {total_bins}")
    print(f"Resolution: {resolution}")

    with open(matrix_file, "w") as matrix:
        for chrom, length in chromosomes:
            print(f"Processing {chrom}", flush=True)

            result = hicstraw.straw(
                "observed",
                "NONE",
                hic_file,
                f"{chrom}:0:{length}",
                f"{chrom}:0:{length}",
                "BP",
                resolution
            )

            offset = offsets[chrom]

            for r in result:
                local_x = r.binX // resolution
                local_y = r.binY // resolution

                global_x = offset + local_x + 1
                global_y = offset + local_y + 1

                if global_x > global_y:
                    global_x, global_y = global_y, global_x

                matrix.write(
                    f"{global_x}\t{global_y}\t{r.counts}\n"
                )

    print("Finished.")
    print(f"Matrix: {matrix_file}")
    print(f"BED: {bed_file}")


if __name__ == "__main__":
    main()
