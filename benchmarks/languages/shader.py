"""The shader of the Rust version, started from Python instead (package wgpu). Shows how much of the speed is Rust's own."""

import os

import numpy as np
import wgpu
from problem import BORROW, CUT, HERE, HIGH, LOW, SIZES, STEPS


class Solver:
    def __init__(self):
        adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
        names = ("max-buffer-size", "max-storage-buffer-binding-size")
        self.device = adapter.request_device_sync(required_limits={n: adapter.limits[n] for n in names})
        with open(os.path.join(HERE, "rust/src/solve.wgsl")) as handle:
            module = self.device.create_shader_module(code=handle.read())
        self.pipeline = self.device.create_compute_pipeline(layout="auto", compute={"module": module, "entry_point": "main"})

    def __call__(self, size, p, spots):
        shape, use = SIZES[size], wgpu.BufferUsage
        points = int(np.prod(shape))
        scale = [(n - 1) / (hi - lo) for n, lo, hi in zip(shape, LOW, HIGH, strict=True)]
        inputs = [self.device.create_buffer_with_data(data=np.ascontiguousarray(a, np.float32), usage=use.STORAGE) for a in (p, spots)]
        risk = self.device.create_buffer(size=len(p) * (STEPS + 1) * points * 4, usage=use.STORAGE | use.COPY_SRC)
        work = self.device.create_command_encoder()
        for k in reversed(range(STEPS)):
            option = {BORROW: 1, CUT: 2}.get(k, 0)
            step = np.array([*shape, k, points, STEPS + 1, option, len(spots), 0, 0, 0], np.uint32).tobytes() + np.array([*LOW, *scale], np.float32).tobytes()
            buffers = [self.device.create_buffer_with_data(data=step, usage=use.UNIFORM), *inputs, risk]
            entries = [{"binding": i, "resource": {"buffer": b, "offset": 0, "size": b.size}} for i, b in enumerate(buffers)]
            run = work.begin_compute_pass()
            run.set_pipeline(self.pipeline)
            run.set_bind_group(0, self.device.create_bind_group(layout=self.pipeline.get_bind_group_layout(0), entries=entries))
            run.dispatch_workgroups(-(-points // 64), len(p))
            run.end()
        self.device.queue.submit([work.finish()])
        return np.frombuffer(self.device.queue.read_buffer(risk), np.float32).reshape(len(p), STEPS + 1, points)
