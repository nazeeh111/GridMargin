# GridMargin

**How much can a feeder take when everyone acts at once?** GridMargin finds a verified lower bound for a portfolio of solar, storage, EV charging and flexible demand. Export an AC certificate, replay it with one standalone Python file and explore the result in an offline feeder twin.

In the synthetic Harbor feeder, each device clears a 42 kW profile scale on its own. One joint command draws **86.63 A** through an 82 A line and drops phase A to **945.22 V** against a 950 V floor. A [separate enclosure](results/violation.json) proves the violation. The [OpenDSS run](results/challenge.json) independently reproduces it.

Research software for radial, grounded-wye, constant-power models. All guarantees depend on the supplied model, bounds, state information and dispatch rules. Grid operation requires separate engineering review and authorization.

## First replay

Python 3.10 or newer suffices, with no runtime dependencies. From the checkout run

```sh
python3 -m gridmargin joint examples/harbor.json
python3 -I -S gridmargin/check.py examples/harbor.json examples/harbor.proof.json
python3 -m unittest discover -s tests -v
```

Expect four individual checks, a joint `network_ok` of false and `VERIFIED independent 28 kW scale scan-001`. The standalone checker imports only the standard library. It reconstructs every power set, energy bound and fixed-point inequality. It never calls the search code or OpenDSS.

## Install and explore

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
gridmargin capacity examples/harbor.json --mode coordinated --kw 120 -o policy.json
gridmargin-check examples/harbor.json policy.json
gridmargin compare examples/harbor.json
gridmargin twin examples/harbor.json -o twin.html
```

Open the generated HTML locally. Move the device sliders, change period, try **Use certified scale**, then select a line upgrade. **Save certificate** exports the prechecked scale for that design and mode. Its proof embeds the complete study snapshot. Compare it against an independently trusted model.

| Harbor design | Independent scale | Coordinated scale | First failed nonlinear check above independent result |
|---|---:|---:|---|
| Existing | 28 kW | 60 kW | Voltage |
| Ampacity × 1.5 | 28 kW | 60 kW | Voltage |
| Impedance × 0.6 | 34 kW | 75 kW | Current |
| Both | 51 kW | 88 kW | Voltage |

The unit is a common multiplier of signed device profiles. At 28 kW, first-period independent commands span 0–28 kW solar production, 0–22.4 kW battery charging, 0–28 kW EV demand and 0–15.4 kW flexible demand. The second period is linked by the same commands. Coordination restricts the choices to a state-dependent line segment, so the two columns sell different flexibility. Failure to certify a larger scale leaves its feasibility unresolved.

## Python API

```python
from gridmargin import capacity, certify, verify, release
from gridmargin.check import read

model = read("examples/harbor.json")
proof = capacity(model, upper=120, mode="independent")
bounds = verify(model, proof)
new = dict(model, epoch="scan-002")
assert release(new, proof, fresh=True)["status"] == "withhold"
renewed = certify(new, 28, prior=proof, strategy="selective")
assert release(new, renewed, fresh=True)["kw"] == 28
```

Treat snapshots as immutable. The caller supplies telemetry freshness and an authoritative current model. Missing freshness, stale revisions or invalid evidence withhold the entire claim. Even base operation needs its own evidence. A monotonic `deadline` on `certify` raises `TimeoutError` on expiry. Discard partial or failed output and recheck the current snapshot before using any result.

Read the [model contract and study protocol](METHODS.md), inspect the [native models](native/README.md) or see the [timing trace](results/bench.json). Contributions should include a minimal model, expected checker result and regression test. Please keep private feeder files and credentials out of issues and patches. [MIT license](LICENSE).

## Paper and evidence

Read [Verifiable operating regions for unbalanced radial feeders under partial observation](paper/operating-regions.pdf) or build the [self-contained LaTeX](paper/main.tex) with two passes of `pdflatex main.tex` inside `paper/`. The [external snapshots and span experiments](results/holdouts.json) distinguish the original IEEE and SMART-DS circuits from the adapted models. Only the adapted models received region certificates. The [mixed perturbations](results/mixed.json) supplement the corner challenges.
