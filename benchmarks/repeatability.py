"""A bounded AD102 check. One matrix launch per isolated process, no persistent changes."""
from __future__ import annotations

import ctypes as ct
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing as mp
import os
import re
from pathlib import Path
import sys
import time
import uuid

SAMPLES, INTERVAL, WATCHDOG, DEADLINE = 13, 10.0, 8.0, 150.0
TEMP_LIMIT, BUSY_LIMIT = 65, 50
BLOCKS, THREADS = 2048, 128
WARPS = BLOCKS * THREADS // 32
HERE = Path(__file__).resolve().parent
U, I, P, Q, S, B = ct.c_uint, ct.c_int, ct.c_void_p, ct.c_uint64, ct.c_size_t, ct.byref


class Pci(ct.Structure):
    # nvmlPciInfo_t, NVIDIA/go-nvml pkg/nvml/nvml.h blob c2a2f56e3cf9f6252f091f908b8b1b33642e0ccb
    _fields_ = [("legacy", ct.c_char * 16), ("domain", U), ("bus", U), ("device", U),
                ("device_id", U), ("subsystem", U), ("bus_id", ct.c_char * 32)]


class Stop(RuntimeError):
    """Only fixed messages and numeric API codes should leave the worker."""


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def require(condition, message):
    if not condition:
        raise Stop(message)


def check_threshold(sample):
    require(0 <= sample["temp_C"] < TEMP_LIMIT, "temperature limit or invalid reading")
    require(0 <= sample["gpu_pct"] < BUSY_LIMIT, "utilization limit or invalid reading")


def normalize_target(value):
    if not isinstance(value, str):
        raise Stop("missing PCI address")
    matched = re.fullmatch(r"(?:0000)?0000:([0-9a-fA-F]{2}):([01][0-9a-fA-F])\.0", value)
    if not matched:
        raise Stop("expected domain zero and function zero, for example 0000:02:00.0")
    return f"0000:{matched[1]}:{matched[2]}.0".upper()


def check_target(target, bus, device, cores, attributes):
    require(normalize_target(bus) == target and device == 0x268910DE, "target PCI identity mismatch")
    require(cores == 8448 and attributes == (8, 9, 66), "baseline CC, SM or core count mismatch")


def verify_arrays(out, cpu, unpack):
    import numpy as np
    require(out.shape == (WARPS, 32, 6) and out.dtype == np.dtype("<u4"), "output format mismatch")
    require(cpu.shape == (WARPS, 16, 8) and cpu.dtype == np.dtype("<i4"), "CPU format mismatch")
    values = unpack(out)
    require(values.shape == cpu.shape and values.dtype == np.dtype("<f4"), "matrix layout mismatch")
    indices = out[:, :, 5].ravel()
    ids = out[:, :, 4].ravel()
    sm, counts = np.unique(ids, return_counts=True)
    cpu_hash = hashlib.sha256(cpu.astype("<f4").tobytes()).hexdigest()
    gpu_hash = hashlib.sha256(values.tobytes()).hexdigest()
    return dict(scalars=int(cpu.size), indices=int(indices.size), sm_ids=sm.tolist(),
                sm_samples=counts.tolist(), sm_count=len(sm),
                errors=int(np.count_nonzero(values != cpu)),
                index_errors=int(np.count_nonzero(indices != np.arange(indices.size, dtype="<u4"))),
                cpu_sha256=cpu_hash, gpu_sha256=gpu_hash)


def check_result(result):
    require(result["errors"] == 0 and result["index_errors"] == 0, "arithmetic or index mismatch")
    require(result["cpu_sha256"] == result["gpu_sha256"], "output word mismatch")
    require(result["scalars"] == WARPS * 128 and result["indices"] == WARPS * 32, "partial result")
    ids, counts = result["sm_ids"], result["sm_samples"]
    require(result["sm_count"] == len(ids) == len(set(ids)) == len(counts) == 66
            and all(0 <= value < 0xffffffff for value in ids)
            and min(counts) > 0 and sum(counts) == WARPS * 32, "SM coverage inconclusive")


def call(fn, *args):
    code = fn(*args)
    require(code == 0, f"{fn.__name__}: {code}")


def sensor(nv, gpu, row, phase):
    t, load = U(), (U * 2)()
    call(nv.nvmlDeviceGetTemperature, gpu, 0, B(t))
    call(nv.nvmlDeviceGetUtilizationRates, gpu, B(load))
    sample = dict(utc=stamp(), phase=phase, temp_C=t.value, gpu_pct=load[0])
    row["samples"].append(sample)
    check_threshold(sample)
    for key, name, args in (("power_mW", "nvmlDeviceGetPowerUsage", ()),
                            ("sm_MHz", "nvmlDeviceGetClockInfo", (1,))):
        fn, value = getattr(nv, name, None), U()
        code = fn(gpu, *args, B(value)) if fn is not None else None
        sample[key] = value.value if code == 0 else None
        sample[key + "_rc"] = code
        require(code in (0, 3, None), f"{name}: {code}")  # 3 = NVML_ERROR_NOT_SUPPORTED


def measure(row, expected_token, target):
    # Imports are intentionally local. Unit tests never call into the device path.
    import numpy as np
    from matrix import PTX, tiles, unpack
    system = Path(os.environ["SystemRoot"]) / "System32"
    nv = ct.WinDLL(str(system / "nvml.dll"))
    gpu, d, ctx, buf, module, kernel = P(), I(), P(), Q(), P(), P()
    token = None
    cleanups = []
    row.update(numpy=np.__version__, ptx_sha256=hashlib.sha256(PTX.encode()).hexdigest())
    call(nv.nvmlInit_v2)
    cleanups.append((nv.nvmlShutdown, ()))
    try:
        call(nv.nvmlDeviceGetHandleByPciBusId_v2, target.encode(), B(gpu))
        sensor(nv, gpu, row, "start")
        info, cores = Pci(), U()
        call(nv.nvmlDeviceGetPciInfo_v3, gpu, B(info))
        call(nv.nvmlDeviceGetNumGpuCores, gpu, B(cores))
        key = ct.create_string_buffer(128)
        call(nv.nvmlDeviceGetUUID, gpu, key, len(key))
        require(key.value.startswith(b"GPU-"), "unexpected NVML identifier")
        token = uuid.UUID(key.value[4:].decode("ascii")).bytes
        require(expected_token is None or token == expected_token, "adapter changed")
        cu = ct.WinDLL(str(system / "nvcuda.dll"))
        call(cu.cuInit, 0)
        call(cu.cuDeviceGetByPCIBusId, B(d), target.encode())
        actual = (ct.c_ubyte * 16)()
        call(cu.cuDeviceGetUuid_v2, actual, d)
        require(bytes(actual) == token, "CUDA and NVML device mismatch")
        attrs = []
        for attr in (75, 76, 16):
            value = I()
            call(cu.cuDeviceGetAttribute, B(value), attr, d)
            attrs.append(value.value)
        check_target(target, info.bus_id.decode("ascii"), info.device_id, cores.value, tuple(attrs))
        row.update(pci=target, device=f"{info.device_id:08X}", cuda_sm=attrs[2],
                   cc=attrs[:2], nvml_cores=cores.value, uuid_match=True)
        call(cu.cuDevicePrimaryCtxRetain, B(ctx), d)
        cleanups.append((cu.cuDevicePrimaryCtxRelease_v2, (d,)))
        call(cu.cuCtxSetCurrent, ctx)
        cleanups.append((cu.cuCtxSetCurrent, (None,)))
        free, total = S(), S()
        call(cu.cuMemGetInfo_v2, B(free), B(total))
        require(free.value >= 512 * 1024**2, "low free GPU memory")
        call(cu.cuModuleLoadData, B(module), PTX.encode())
        cleanups.append((cu.cuModuleUnload, (module,)))
        call(cu.cuModuleGetFunction, B(kernel), module, b"matrix")
        host, cpu = tiles(row["seed"], WARPS)
        size = S(host.nbytes)
        require(host.flags.c_contiguous and host.nbytes == WARPS * 32 * 24, "input layout mismatch")
        call(cu.cuMemAlloc_v2, B(buf), size)
        cleanups.append((cu.cuMemFree_v2, (buf,)))
        args = (P * 1)(ct.addressof(buf))
        sensor(nv, gpu, row, "before_copy")
        begin = time.monotonic()
        call(cu.cuMemcpyHtoD_v2, buf, P(host.ctypes.data), size)
        call(cu.cuLaunchKernel, kernel, BLOCKS, 1, 1, THREADS, 1, 1, 0, None, args, None)
        row["launches"] = 1
        call(cu.cuCtxSynchronize)
        call(cu.cuMemcpyDtoH_v2, P(host.ctypes.data), buf, size)
        row["copy_launch_sync_readback_ms"] = round((time.monotonic() - begin) * 1000, 4)
        row.update(verify_arrays(host, cpu, unpack))
        sensor(nv, gpu, row, "after_readback")
        check_result(row)
    finally:
        failures = []
        for fn, args in reversed(cleanups):
            try:
                call(fn, *args)
            except Exception:
                failures.append(fn.__name__)
        if failures:
            row["cleanup_errors"] = failures
            raise Stop("cleanup error")
    return token


def worker(sender, index, expected_token, target):
    row = dict(index=index, seed=1229 + index * 997, start=stamp(), samples=[], launches=0, ok=False)
    token = None
    try:
        token = measure(row, expected_token, target)
        row["ok"] = True
    except Exception as exc:
        row["error"] = str(exc) if isinstance(exc, Stop) else type(exc).__name__
    row["end"] = stamp()
    sender.send((row, token))  # Keep device identity only in local IPC, never in reports.
    sender.close()


def isolated(index, token, timeout, target):
    ctx = mp.get_context("spawn")
    receiver, sender = ctx.Pipe(duplex=False)
    process = ctx.Process(target=worker, args=(sender, index, token, target))
    cutoff = time.monotonic() + timeout
    process.start()
    sender.close()
    try:
        require(receiver.poll(max(0.0, cutoff - time.monotonic())), "worker timeout")
        packet = receiver.recv()
        process.join(max(0.0, cutoff - time.monotonic()))
        require(process.exitcode == 0, "worker exit failure or timeout")
        return packet
    finally:
        receiver.close()
        if process.is_alive():
            process.kill()  # Only this script's own failed worker. Never resets the device.
            process.join(1)
        if not process.is_alive():
            process.close()


def schedule(probe, record, clock=time.monotonic, sleep=time.sleep):
    first = next_at = clock()
    cutoff = first + DEADLINE
    token = None
    for index in range(SAMPLES):
        wait = next_at - clock()
        if wait > 0:
            sleep(wait)
        started = clock()
        require(started >= next_at, "timer woke early")
        require(started + WATCHDOG <= cutoff, "total deadline")
        row = dict(index=index, start=stamp(), ok=False)
        try:
            data, actual = probe(index, token, WATCHDOG)
            row.update(data)
            require(row["ok"] is True, row.get("error", "probe failed"))
            require(row["index"] == index and row["launches"] == 1, "invalid worker result")
            require(isinstance(actual, bytes) and len(actual) == 16
                    and (token is None or token == actual), "adapter changed")
            token = actual
            require([x["phase"] for x in row["samples"]] == ["start", "before_copy", "after_readback"],
                    "incomplete telemetry")
            for sample in row["samples"]:
                check_threshold(sample)
            check_result(row)
            require(clock() <= started + WATCHDOG and clock() <= cutoff, "deadline exceeded")
        except Exception as exc:
            row.update(ok=False, error=str(exc) if isinstance(exc, Stop) else type(exc).__name__)
        row.update(offset_s=round(started - first, 4), elapsed_s=round(clock() - started, 4))
        record(row)
        require(row["ok"] is True, row.get("error", "sample failed"))
        next_at = started + INTERVAL


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: python benchmarks/repeatability.py <baseline PCI BDF>")
    try:
        target = normalize_target(sys.argv[1])
    except Stop as exc:
        raise SystemExit(str(exc)) from exc
    dest = HERE / "runs" / datetime.now().strftime("repeatability-%Y%m%d-%H%M%S-%f")
    dest.mkdir(parents=True, exist_ok=False)
    print(dest, flush=True)
    sources = {n: hashlib.sha256((HERE / n).read_bytes()).hexdigest()
               for n in ("matrix.py", "verify.py", "kernels.py", "repeatability.py")}
    result = dict(start=stamp(), ok=False, pci=target, interval_s=INTERVAL, count_limit=SAMPLES,
                  worker_timeout_s=WATCHDOG, deadline_s=DEADLINE, temp_stop_C=TEMP_LIMIT,
                  utilization_stop_pct=BUSY_LIMIT, sources=sources, blocks=BLOCKS, threads=THREADS,
                  cases=[], scope="Short intermittent probes only. No long-term stability claim.")

    def record(row):
        result["cases"].append(row)
        with (dest / "samples.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(row) + "\n")
        print(row["index"], row["ok"], row.get("sm_count"), row.get("error", ""), flush=True)

    try:
        schedule(lambda i, token, timeout: isolated(i, token, timeout, target), record)
        result["ok"] = len(result["cases"]) == SAMPLES
    except (Exception, KeyboardInterrupt) as exc:
        result["error"] = str(exc) if isinstance(exc, Stop) else type(exc).__name__
    finally:
        result["end"] = stamp()
        with (dest / "repeatability.json").open("x", encoding="utf-8") as report:
            json.dump(result, report, indent=2)
            report.write("\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
