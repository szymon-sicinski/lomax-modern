**The `--sprite-scale 2` play tests no longer depend on the machine's speed.** They run the frame pacer on a
fake clock, so a loaded CI runner cannot drop draws (118 instead of 120); a slow-frame case now checks that all
120 ticks still run. No change to the game.
