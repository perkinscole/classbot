# Classbot

Software for a one-meter-tall classroom robot on a Jetson Orin Nano. It runs fully offline.
`SPEC.md` is the source of truth for what it does and in what order it gets built.

Status: milestone 0 (skeleton). The event bus, config loading and CLI exist. No device modules yet.

## Laptop setup

```
pip install -e ".[sim,dev]"
classbot run --profile sim         # runs until Ctrl-C
classbot run --profile sim --duration 2
pytest
ruff check . && ruff format .
```

No robot hardware is needed. The `sim` profile uses simulated devices.

## Configuration

`config/default.toml` holds every setting. `config/sim.toml` and `config/robot.toml` override only
what differs. An environment variable named `CLASSBOT_<SECTION>__<KEY>` overrides a single value,
for example `CLASSBOT_HEARING__STT_MODEL=small.en`.

The config directory is found in this order: `--config-dir`, the `CLASSBOT_CONFIG_DIR` environment
variable, `./config`, then the `config/` folder of the source checkout.
