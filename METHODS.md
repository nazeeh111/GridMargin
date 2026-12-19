# Contract and reproducibility

## Reading a gm1 model

Use [Harbor](examples/harbor.json) as the schema example. All numeric fields are integers. Line i ends at bus i. Its parent is an earlier bus or −1 for the slack. Index h = 3i + phase uses A, B, C numbered from zero. The exact phase-to-neutral slack in volts is (1000, −500−866.025j, −500+866.025j). Limits are inclusive millivolts and phase amperes. Each 3×3 complex series matrix stores [R,X] in milliohms with independent relative perturbations up to tolerance/1000 per entry. No shunts, delta loads, tap changes, explicit neutral, protection or transient limits enter the proof.

At the start of the horizon the operator observes the state label. Each state has a base array indexed by time and h, with rows [P,Q,dP,dQ] in W and var. A shared hidden scalar u in [−1,1] gives P + u dP and Q + u dQ everywhere. Independently add a complex disk of radius error_va at each node-phase and period. These additive errors represent extra net load uncertainty. Device tracking is exact. Load factor, error and impedance perturbations are hidden at dispatch. All listed states must pass.

Demand is positive. A device at h takes real power k × profile[t] × command in watts for scale k in kW. Profiles are signed thousandths. Assume unity power factor and enforce the nameplate kVA circle. Independent commands form the entire unit cube with one held fraction per device. Coordinated commands multiply one common held fraction by the observed state's participation/1000 per device. No command can adapt to hidden quantities. The battery tuple gives initial Wh, maximum Wh, terminal minimum Wh, charging and discharging efficiency in thousandths. Minimum energy is zero. Exact duration is minutes/60 hours. No arbitrary rescheduling or repeated-cycle guarantee follows. The solar profile assumes availability and curtailment within the stated range.

## Certificate and renewal

For each state and period, a row [x,y,a,b,r] gives a voltage center in mV, local current center in mA and voltage radius in mV. Verification returns [lower mV, upper mV, peak mA, slope in parts per billion, required radius in mV] at each index. It uses integer square-root bounds and directed division. The nonlinear search recenters on a floating-point load flow. The convex baseline fixes centers to the slack, currents to zero and a common radius inside the voltage band. Both must pass the same exact test. Integer bisection may miss feasible scales. A solver result alone has no authority.

The kernel guarantees existence and uniqueness within the product of discs for each realization. Trust the interpreter, checker and externally sourced snapshot. A JSON proof is neither authentication nor a freshness oracle. Compare mode and scale to the requested service. The checker accepts any valid service described in the proof. Restrict file size before loading untrusted inputs.

Cold builds all cells. Warm starts the sweep from prior voltage centers when lines match. Basic tries all prior rows under the new snapshot and rebuilds on failed replay. Selective renews only changed state-period calculations, invalidating on global changes such as topology. Every path rechecks the entire certificate and energy trajectory. Cache entries are merely candidate numbers. A changed telemetry epoch invalidates the old proof even when all numeric rows can be reused. For the CLI use `gridmargin certify CURRENT --kw 24 --proof PRIOR --strategy selective -o NEW`. Use a distinct output file and check the exit status.

## Reproduce the evidence

Run from the checkout. For the optional challenges set `DSS_LIB` to the absolute path of the platform's [DSS C-API 0.14.5 shared library](https://github.com/dss-extensions/dss_capi/releases/tag/0.14.5) with its sibling solver library. Upstream data and binaries stay outside the published tree. The fetcher requires curl and verifies [pinned byte digests](studies/pins.json) for the [IEEE 13-node distribution case](https://github.com/tshort/OpenDSS/tree/5005c668a72d20775f4c2d060feebb2866ba1d38/Distrib/IEEETestCases/13Bus) and [SMART-DS small](https://github.com/GRIDAPPSD/distopf/tree/83e09102143f19784519583fc1b8b687abf98156/src/distopf/cases/dss/smartds_small). Respect upstream terms.

```sh
python3 -m studies.violation
python3 -m studies.bench
python3 -m studies.dss
python3 -m studies.mixed
python3 -m studies.fetch work/data
python3 -m studies.holdout work/data
node tests/twin.mjs
```

The first two commands require only Python. The DSS study regenerates the synthetic native circuit. The last check needs Node.js. JSON reports include raw trials so timings can be reanalyzed. Clock readings vary and are descriptive. A held-out shift increases real base demand by 20% and doubles relative line uncertainty. The external native studies use snapshot loads, no annual profiles and default DSS controls, with a second solve at 1.2 load. Reported per-unit node voltages and currents relative to DSS normal ratings are diagnostics. Review voltage bases, split-phase service representation and default ratings before interpreting them. Both native cases exceed the study screening bands. We withhold native capacity.

The span tests transplant two consecutive three-phase impedance matrices from each external feeder into Harbor, rounded to milliohms. They preserve Harbor loads, slack, ratings and portfolio. Only those adapted two-line models get certificates. The native feeder populations, laterals, controls and transformer dynamics are outside them. There was no blinded evaluation or field validation.

Each main DSS challenge tests all command corners at both endpoints of u and both common impedance extremes, per state and period, at zero additive error. Mixed trials use symmetric alternating entry perturbations, 15 VA disk-boundary errors in different directions and additional fractional commands. DSS symmetric line matrices cannot test arbitrary asymmetric perturbations. These tests seek counterexamples and never establish a continuous guarantee.

## Independent review and limitations

Two fresh-context AI reviewers examined separate pinned mathematical and engineering packets. This is bounded internal review. Human peer review and utility approval remain outstanding.

The mathematical review checked the contraction, units, command endpoints, mode separation and rejection of malformed and stale evidence. A two-root scalar example illustrated why uniqueness is local. The engineering review reproduced the example and identified four experiment gaps. We added the mixed perturbations, full replay with fallback and a 100 W change, upstream digest checks, and an injected total-failure regression. The native runs used the DSS-Extensions port, separate from the Python solver. The official Windows engine was not run.

In 15 paired trials at 24 kW, a 1,400 W scan change gave selective versus cold median CPU times of 2.53 versus 3.05 ms and wall times of 3.68 versus 4.43 ms. Selective won 10 of 15 wall comparisons. At 100 W, basic replay had the lowest median CPU time. Both full and selective updates reconstructed all cells after a rewire in these runs. Host scheduling was noisy. These observations cannot support a hard latency promise or general speedup.

The generated twin embeds the snapshot. Treat its HTML as sensitive if the input is sensitive. Browser rendering was unverified on the development host. The numerical routine and eight exported example proofs were tested separately. See the [article](paper/operating-regions.pdf) for the exact bounds and economic scenario.
