"""Runs the shaders that a sandboxed backward.py wrote down, and saves V for it to read.

This runs outside the sandbox, so it never runs the model: it only reads numbers and shader text. Shaders cannot reach files,
the network or memory that is not theirs; that is what WebGPU was made for, and its checks stay on.
"""

import importlib.util
import json
import math
from pathlib import Path

import numpy as np

DISK = 8 * 10**9  # bytes of V that may lie on disk for a moment
BATCH = 256 * 2**20  # bytes of V held on the GPU at once


def ready() -> bool:
    return importlib.util.find_spec("wgpu") is not None


class Gpu:
    def __init__(self):
        import wgpu

        self.use = wgpu.BufferUsage
        adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
        limits = ("max-buffer-size", "max-storage-buffer-binding-size")
        self.device = adapter.request_device_sync(required_limits={n: adapter.limits[n] for n in limits})
        kinds = ["uniform", *["read-only-storage"] * 4, "storage"]
        self.layout = self.device.create_bind_group_layout(
            entries=[{"binding": i, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": kind}} for i, kind in enumerate(kinds)]
        )

    def pipeline(self, shader):
        layout = self.device.create_pipeline_layout(bind_group_layouts=[self.layout])
        module = self.device.create_shader_module(code=shader)
        return self.device.create_compute_pipeline(layout=layout, compute={"module": module, "entry_point": "main"})

    def buffer(self, values, kind, usage):
        values = np.ascontiguousarray(values, kind)
        return self.device.create_buffer_with_data(data=values if values.size else np.zeros(4, kind), usage=usage)

    def solve(self, folder: Path) -> None:
        """Turn plan.json and plan.npz into one file of V per view and failure."""
        plan, numbers = json.loads((folder / "plan.json").read_text()), np.load(folder / "plan.npz", allow_pickle=False)
        shape, storage = plan["shape"], self.use.STORAGE  # moment x every axis
        size = 4 * math.prod(shape)
        if plan["solves"] * size * plan["versions"] > DISK:
            raise ValueError("V would take too much space")
        pipelines = [self.pipeline(s) for s in plan["shaders"]]
        spots = [self.buffer(numbers[f"spots-{n}"], np.float32, storage) for n in plan["normals"]]
        fixed = [self.buffer(numbers["grid"], np.float32, storage), self.buffer(numbers["constants"], np.float32, storage)]
        some = max(1, BATCH // size)
        for i in range(plan["solves"]):
            work = numbers[f"work-{i}"]  # rows: moment, number of the option, version, shader, where its constants start
            count, path = plan["versions"], folder / f"solved-{i}.npy"
            path.unlink(missing_ok=True)  # never write through a link that the sandboxed process may have left
            out = np.lib.format.open_memmap(path, "w+", np.float32, (count, *shape))
            for first in range(0, count, some):
                mine = work[(work[:, 2] >= first) & (work[:, 2] < first + some)]
                out[first : first + some] = self.part(mine, first, min(some, count - first), size, pipelines, spots, fixed, plan).reshape(-1, *shape)
            out.flush()

    def part(self, work, first, count, size, pipelines, spots, fixed, plan):
        use = self.use
        order = np.lexsort((work[:, 3], work[:, 1], -work[:, 0].astype(int)))  # from the last moment to the first
        work = work[order]
        edges = np.flatnonzero(np.any(np.diff(work[:, [0, 1, 3]].astype(int), axis=0), axis=1)) + 1
        jobs = self.buffer(np.stack([work[:, 2] - first, work[:, 4]], axis=1), np.uint32, use.STORAGE)
        risk = self.device.create_buffer(size=count * size, usage=use.STORAGE | use.COPY_SRC)  # starts as zeros
        for start, end in zip([0, *edges], [*edges, len(work)], strict=True):
            moment, option, _, shader, _ = (int(v) for v in work[start])
            step = self.buffer([moment, option == 0, start, 0], np.uint32, use.UNIFORM)
            buffers = [step, *fixed, jobs, spots[shader], risk]
            entries = [{"binding": i, "resource": {"buffer": b, "offset": 0, "size": b.size}} for i, b in enumerate(buffers)]
            commands = self.device.create_command_encoder()
            run = commands.begin_compute_pass()
            run.set_pipeline(pipelines[shader])
            run.set_bind_group(0, self.device.create_bind_group(layout=self.layout, entries=entries))
            run.dispatch_workgroups(plan["groups"], int(end - start))
            run.end()
            self.device.queue.submit([commands.finish()])
        got = np.frombuffer(self.device.queue.read_buffer(risk), np.float32)
        if not np.isfinite(got).all():
            raise ValueError("the GPU found NaN or infinity")
        return got
