**Frame-rate gate.** `scripts/bench_play.py --matrix` runs each level at 320 and 426 px,
with sprite upscaling off and 2x, and gives PASS or FAIL per configuration (mean at most
14 ms, p99 at most 20 ms). A first baseline of the 14 finished levels is in
`docs/research/data/bench-play-baseline.md`.
