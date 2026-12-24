**The level chain can now save.** A run that is given a `SaveSession` enters its section with the saved
equipment, writes the save once when the section's `Finish` is reached (replays too; the furthest mark is never
lowered) and returns instead of going on to the next section; a game over ends it without writing, and the next
entry tops the lives up. Debug options are refused. `play` does not use it yet, so nothing changes for players
until the map flow is wired in.
