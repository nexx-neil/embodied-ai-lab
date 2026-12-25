> waist coupling ON: |roll| + 1.4 |pitch| <= 0.95 (supermimic.deploy.waist_coupling)

> waist roll model ON: {'range': 0.72, 'damping': 1.8, 'friction': None} (supermimic.deploy.waist_roll)

> IMU model ON: gyro clipped at +-500 deg/s per axis, quaternion = gyro-only integration of the clipped gyro (supermimic.deploy.imu_model)

# Policy standby gate (e24_0355000)

Unitree MJCF, 1 kHz PD; gantry until the policy takes over, then NO support: STANDBY_PRE 6 s -> motion -> STANDBY_POST 10 s. Grid per clip and profile: latency [0] ms x mu [1.0] x kp [1.0] x torso +[0.0] kg = 1 runs.
Pass rule: 0 falls, 0 aborts, standby tilt err < 8.0 deg, hand-off jumps STANDBY->POLICY and POLICY->STANDBY_POST <= 0.5 x HOLD->STANDBY_PRE jump of the same run.
R1+X check applied (runner defaults): pressed at 6 s, motion starts at the first step at which STANDBY_PRE >= 3.0 s and over the last 3.0 s tilt err < 8.0 deg and max|dq| < 1.0 rad/s; never within 30.0 s -> no motion (counted as 'never'). 'moving at start': pelvis speed over the last 2 s > 2 cm/s or yaw rate > 2 deg/s when the motion started.

| clip | profile | pass | R1+X never / delayed (max wait) / moving at start | falls (phase) | abort runs | PRE tilt err max | PRE xy drift max | PRE yaw drift max | PRE max abs a | PRE dq/vlim | POST tilt err max | POST xy drift max | POST yaw drift max | POST max abs a | POST dq/vlim | R1+X ok after (max) | jump HOLD->SB | SB->POLICY | POLICY->POST | max ratio |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| shanshen_duosuomao_lean35kfs_pad2 | ground | 1/1 | 0 / 0 (0.00 s) / 0 | 0  | 0 | 1.94 deg | 1.1 cm | 4.9 deg | 4.25 | 0.106 | 1.98 deg | 0.7 cm | 1.9 deg | 3.88 | 0.001 | 3.08 s | 21.5-21.5 | 0.01 | 0.01 | 0.000 |

Jumps: max over joints of |tau(t) - tau(t - 1 ms)| [Nm/ms] in the window [switch - 1 ms, switch + latency + 40 ms]; max over the runs (HOLD->SB: min-max). Steady baselines (max over runs of the per-run p99 / max):

- STANDBY_PRE (after 1 s): p99 0.02, max 0.08; POLICY: p99 13.65, max 45.88; STANDBY_POST (after 1 s): p99 0.01, max 0.01 Nm/ms.
- Settled standby (after the first 5 s): PRE tilt err max 0.90 deg, max|dq| 0.01 rad/s, xy drift over the rest 0.0 cm; POST tilt err max 1.98 deg, max|dq| 0.01 rad/s, xy drift 0.3 cm.
