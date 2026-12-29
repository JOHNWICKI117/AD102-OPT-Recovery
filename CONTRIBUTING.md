# Contributing a counterexample

The most useful contribution is an existing, redacted observation that could contradict a specific result. A disagreement is useful even if no cores were recovered.

1. For an AD102 2689 pre-state, report the whole-GPC mask and observed TPC positions, including any TPC other than 0. Give the diagnostic version, evidence type and driver version. State whether an array was measured, transcribed or inferred. Use null for a missing field. Keep physical GPC indices 0–11. Do not renumber enabled groups.
2. For paired data, use one anonymous sample label. Verify locally that the two records concern the same GPU. Include separate before and after STATUS, OPT, CTRL, RECONF, OVR, DEFECTIVE and DISABLE_CP if available. Note missing fields, changes in the group mask, restarts and repeat observations. A second decode of a single capture is one observation.
3. For compute results, distinguish a reported SM attribute from the distinct SM IDs that executed an actual workload. Include CPU mismatches, sample count, temperature range and any missing checks. Keep failed runs.

Use only data you may share. Exclude UUIDs, serial numbers, device instance paths, account names, host names, unique device identifiers, credentials, unedited diagnostic logs and firmware. A table with the necessary fields is sufficient. Do not change firmware, device configuration or security settings to submit an observation.
