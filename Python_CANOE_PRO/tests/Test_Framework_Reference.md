# Test framework quick reference

Everything a test can call, with a short example each. `t` is the `Context` passed into every test function.

```python
uds = t.ecu.uds     # UdsClient: raw UDS
ecu = t.ecu         # Ecu helper: signals, setpoint, relays, DTCs, override
```

## 1. Outcome of a test

| Status | Meaning |
|---|---|
| PASS | at least one check ran, all passed |
| FAIL | at least one check failed (the test ran to the end) |
| ERROR | an exception ended the test (timeout, unexpected NRC, typo) |
| SKIP | the test contained no check at all |

A failed check is recorded and the test continues. Only `t.require` stops it.

## 2. Report text

| Call | Effect |
|---|---|
| `t.step("text")` | section header (arrow line in the report) |
| `t.info("text")` | note, not a check |

## 3. Checks (each one adds a PASS or FAIL line)

All return `True` / `False`.

| Call | Passes when |
|---|---|
| `t.check(cond, "what", detail="")` | `cond` is true |
| `t.require(cond, "what", detail="")` | like `check`, but **stops the test** on failure |
| `t.expect_eq(actual, expected, "what", detail="")` | `actual == expected` |
| `t.expect_near(actual, expected, tol, "what")` | `abs(actual - expected) <= tol` |
| `t.expect_range(actual, lo, hi, "what")` | `lo <= actual <= hi` |
| `t.expect_nrc(fn, nrc, "what")` | `fn()` raises a negative response with this NRC |

```python
t.check(len(dtcs) == 0, "Fault memory empty", detail=str(dtcs))
t.require(data is not None, "DID readable")                    # test ends here if not
t.expect_eq(uds.read_session(), 0x01, "Session is DEFAULT")
t.expect_near(vout, 12.0, 0.5, "Vout at 12 V setpoint")
t.expect_range(temp, 15, 45, "Temperature plausible")
t.expect_nrc(lambda: uds.session(0x02), 0x12, "10 02 -> sub-function not supported")
```

## 4. Waiting for a signal

`t.wait(name, predicate, timeout, "what")` polls a cyclic signal until `predicate(value)` is true.
It records PASS or FAIL and returns the value (`None` on timeout). A timeout is a FAIL, not an ERROR.

```python
t.wait("SG_actInfo_1_Kl15State_", lambda v: v == 1, 2.0, "KL15 ON")
t.wait("Vout_V", lambda v: 11.5 <= v <= 12.5, 5.0, "Vout settles at 12 V")
```

Signal name: the full name from the YAML (`SG_cnvData_1_Vout_V_`), or the short form without prefix and
trailing underscores (`Vout_V`). A short name used by several frames (`AliveCt`) is ambiguous: use the full name.

`ecu.wait_for(name, predicate, timeout)` does the same polling but **raises** `WaitTimeout` (the test ends as ERROR).
Use it when you only need the value and a timeout should abort.

`ecu.sig(name)` reads the latest value once (raises `UdsTimeout` if the frame is older than 1 s).

## 5. Reading a DID with the response in the report

```python
data = t.read_did(0xF187, 7, "PartNumber")     # records: Request: 22 F1 87 (PartNumber) -> Pos.Resp [62 F1 87 ...]
if data is not None:
    t.expect_eq(data.decode("ascii"), "DCDC001", "Part number")
```
Returns the data bytes only (`None` after a negative response, which is recorded as FAIL).
Multi-byte values are little-endian: `int.from_bytes(data, "little")`.

## 6. Limits that can be overridden at the start

```python
vin_ov = t.limit("vin_ov", 16)          # default 16, changed with --limit vin_ov=17 or the Limits field in the Tests tab
```

## 7. UDS client (`t.ecu.uds`)

| Call | Does |
|---|---|
| `request(bytes, match=...)` | send a raw request, returns the response packet |
| `read_did(did, size)` | 22, returns the data bytes (nothing is written to the report) |
| `write_did(did, [bytes])` | 2E |
| `read_session()` | F186 |
| `extended_session()` / `default_session()` | 10 03 / 10 01 |
| `session(sub)` | 10 <sub> (use it for negative tests) |
| `ecu_reset(0x01 / 0x02)`, `wait_after_reset()` | 11 01 hard reset / 11 02 key off-on, wait for A4 |
| `ensure_kl15_ON(timeout)` / `ensure_kl15_OFF(timeout)` | switch KL15 and verify A4 (raises if the state is not reached) |
| `read_dtcs()` | 19 02 FF, returns `{code: status}` |
| `routine_start/stop/result(rid)` | 31 01 / 02 / 03 |

## 8. ECU helper (`t.ecu`)

| Call | Does |
|---|---|
| `sig(name)`, `wait_for(...)`, `collect([names], seconds)` | cyclic signals |
| `set_setpoint(v)` | setpoint in volts (default session allowed) |
| `pid(True/False)` | PID on/off (enters the extended session if needed) |
| `relay("in"/"out", True/False)` | relays |
| `safety_reset()`, `recover()` | reset a safety shutdown |
| `dtcs()`, `clear_dtcs()` | read / clear fault memory |
| `override(vin=..., iin=..., temp=...)`, `release_override()` | sensor override |
| `ext_session()`, `default_session()`, `write(did, value)` | session / control DID helpers |
| `keep_kl15_off = True` | set at the end of a test: `cleanup()` must not switch KL15 on again |

## 9. Test layout

```python
@testcase("DcDc_SwTest_XXX_001", "[DcDc][SW][Xxx][001]Title", tags=["tag"], req="SW-XXX-001")
def my_test(t):
    uds, ecu = t.ecu.uds, t.ecu
    # PreCond:  KL15 on, fault memory clear, session / setpoint / relays as the test needs them
    # Steps:    t.step(...) followed by the checks
    # PostCond: clear faults, KL15 off (+ ecu.keep_kl15_off = True)
```

There is no automatic `prepare()` (it is commented out): the test sets its own start conditions.
`cleanup()` still runs after every test (override off, PID on, default session, safety recovery).
Tag `"slow"` is special (hidden by "hide slow tests" and `--skip-slow`).

## 10. Typical mistakes

- `t.uds` does not exist: use `t.ecu.uds`.
- `wait_for` inside `expect_eq` raises on a stale frame (ERROR), use `t.wait` for a normal FAIL.
- `ensure_kl15_OFF` leaves the ECU in PRE_SLEEP, afterwards only UDS reads and the A4 frame can be relied on.
- Relays are OFF after every reset: switch them on again if the test needs them.
- Values read with `uds.read_did(did, size)` need the right `size`.
