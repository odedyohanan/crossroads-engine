//! The whole solver on the GPU, through wgpu (Metal on a Mac). 32-bit, because Apple GPUs have no 64-bit floats.
use crate::Problem;
use wgpu::util::DeviceExt;

#[repr(C)]
#[derive(Clone, Copy, bytemuck::Pod, bytemuck::Zeroable)]
struct Step {
    shape: [u32; 4],
    now: u32,
    points: u32,
    moments: u32,
    option: u32,
    spots: u32,
    pad: [u32; 3],
    low: [f32; 4],
    scale: [f32; 4],
}

pub struct Gpu {
    device: wgpu::Device,
    queue: wgpu::Queue,
    pipeline: wgpu::ComputePipeline,
}

impl Gpu {
    pub fn new() -> Self {
        let instance = wgpu::Instance::new(wgpu::InstanceDescriptor::new_without_display_handle());
        let adapter = pollster::block_on(instance.request_adapter(&wgpu::RequestAdapterOptions {
            power_preference: wgpu::PowerPreference::HighPerformance,
            ..Default::default()
        }))
        .expect("no GPU found");
        let (device, queue) = pollster::block_on(adapter.request_device(&wgpu::DeviceDescriptor {
            required_limits: adapter.limits(), // the default allows only 128 MB per buffer
            ..Default::default()
        }))
        .expect("the GPU refused");
        let source = wgpu::ShaderModuleDescriptor { label: None, source: wgpu::ShaderSource::Wgsl(include_str!("solve.wgsl").into()) };
        let module = device.create_shader_module(source);
        let pipeline = device.create_compute_pipeline(&wgpu::ComputePipelineDescriptor {
            label: None,
            layout: None,
            module: &module,
            entry_point: Some("main"),
            compilation_options: Default::default(),
            cache: None,
        });
        Self { device, queue, pipeline }
    }

    /// Solves all versions, `batch` at a time, and brings every moment back to the processor.
    pub fn solve(&self, q: &Problem, batch: usize) -> Vec<f32> {
        let mut out = Vec::with_capacity(q.versions.len() * q.moments() * q.points());
        for some in q.versions.chunks(batch) {
            self.part(q, some, &mut out);
        }
        out
    }

    fn part(&self, q: &Problem, versions: &[[f64; 10]], out: &mut Vec<f32>) {
        let small = |rows: Vec<f32>| {
            self.device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
                label: None,
                contents: bytemuck::cast_slice(&rows),
                usage: wgpu::BufferUsages::STORAGE,
            })
        };
        let p = small(versions.iter().flatten().map(|v| *v as f32).collect());
        let spots = small(q.spots.iter().flatten().map(|v| *v as f32).collect());
        let bytes = (versions.len() * q.moments() * q.points() * 4) as u64;
        let buffer = |usage| self.device.create_buffer(&wgpu::BufferDescriptor { label: None, size: bytes, usage, mapped_at_creation: false });
        let risk = buffer(wgpu::BufferUsages::STORAGE | wgpu::BufferUsages::COPY_SRC); // starts as zeros
        let back = buffer(wgpu::BufferUsages::MAP_READ | wgpu::BufferUsages::COPY_DST);
        let mut work = self.device.create_command_encoder(&Default::default());
        for k in (0..q.steps).rev() {
            let step = Step {
                shape: q.shape.map(|n| n as u32),
                now: k as u32,
                points: q.points() as u32,
                moments: q.moments() as u32,
                option: q.option(k) as u32,
                spots: q.spots.len() as u32,
                pad: [0; 3],
                low: q.low.map(|v| v as f32),
                scale: std::array::from_fn(|d| q.scale(d) as f32),
            };
            let step = self.device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
                label: None,
                contents: bytemuck::bytes_of(&step),
                usage: wgpu::BufferUsages::UNIFORM,
            });
            let bound = self.device.create_bind_group(&wgpu::BindGroupDescriptor {
                label: None,
                layout: &self.pipeline.get_bind_group_layout(0),
                entries: &std::array::from_fn::<_, 4, _>(|i| wgpu::BindGroupEntry { binding: i as u32, resource: [&step, &p, &spots, &risk][i].as_entire_binding() }),
            });
            let mut pass = work.begin_compute_pass(&Default::default());
            pass.set_pipeline(&self.pipeline);
            pass.set_bind_group(0, &bound, &[]);
            pass.dispatch_workgroups(q.points().div_ceil(64) as u32, versions.len() as u32, 1);
        }
        work.copy_buffer_to_buffer(&risk, 0, &back, 0, bytes);
        self.queue.submit([work.finish()]);
        back.map_async(wgpu::MapMode::Read, .., |r| r.expect("could not read from the GPU"));
        self.device.poll(wgpu::PollType::wait_indefinitely()).expect("the GPU stopped");
        out.extend_from_slice(bytemuck::cast_slice(&back.get_mapped_range(..).expect("not mapped")));
    }
}
