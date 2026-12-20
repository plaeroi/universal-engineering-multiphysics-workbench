# CLI

```text
uemw --version
uemw doctor
uemw physics list
uemw example thermal
uemw models validate examples/thermal/slab.json
uemw mesh generate examples/thermal/slab.json
uemw mesh inspect examples/thermal/slab.json
uemw runs start examples/thermal/slab.json
uemw runs status RUN_UUID
uemw runs cancel RUN_UUID
uemw runs results RUN_UUID
uemw runs export RUN_UUID output.npz
uemw serve
```

Commands emit JSON except server logs/version. Put `--data DIRECTORY` before the subcommand to select a trusted local storage directory. `runs start` waits for completion and exits nonzero on failure; another CLI atomically records cancellation in SQLite and writes a validated UUID cancellation marker. Status/results/export read the live store without taking executor ownership or altering runs. Server binds 127.0.0.1; `--port` selects the port and `--frontend` a trusted built frontend directory.
