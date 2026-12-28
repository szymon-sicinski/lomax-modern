**Controller vibration in `play`.** `play --rumble off|low|medium|high` (default medium) vibrates the
pad used last in levels and bonus levels, follows unplug and replug without a restart, and stops on
focus loss, music pause, dialogs and quit. The launcher has a "Vibration" row, saved in
`config.json`, and a "Test vibration" button. `--authentic` has vibration off and refuses any other
value. A controller that reports no vibration plays without it and says so once. How it feels on real
hardware has not been checked.
