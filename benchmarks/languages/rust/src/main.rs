//! crossroads-bench cpu|gpu PROBLEM ANSWER REPEATS [BATCH]. Prints the setup time and the time of every repeat, in seconds.
mod cpu;
mod gpu;

use std::time::Instant;

pub struct Problem {
    steps: usize,
    borrow: usize,
    cut: usize,
    shape: [usize; 4],
    low: [f64; 4],
    high: [f64; 4],
    versions: Vec<[f64; 10]>,
    spots: Vec<[f64; 2]>,
}

impl Problem {
    fn read(path: &str) -> Self {
        let bytes = std::fs::read(path).expect("cannot read the problem");
        let v: Vec<f64> = bytes.chunks_exact(8).map(|b| f64::from_le_bytes(b.try_into().unwrap())).collect();
        let (count, spots) = (v[0] as usize, v[16] as usize);
        let (p, z) = v[17..].split_at(count * 10);
        assert_eq!(z.len(), spots * 2);
        Self {
            steps: v[1] as usize,
            borrow: v[2] as usize,
            cut: v[3] as usize,
            shape: std::array::from_fn(|d| v[4 + d] as usize),
            low: std::array::from_fn(|d| v[8 + d]),
            high: std::array::from_fn(|d| v[12 + d]),
            versions: p.as_chunks().0.to_vec(),
            spots: z.as_chunks().0.to_vec(),
        }
    }
    fn points(&self) -> usize {
        self.shape.iter().product()
    }
    fn moments(&self) -> usize {
        self.steps + 1
    }
    fn scale(&self, d: usize) -> f64 {
        (self.shape[d] - 1) as f64 / (self.high[d] - self.low[d])
    }
    fn option(&self, k: usize) -> usize {
        if k == self.borrow { 1 } else if k == self.cut { 2 } else { 0 }
    }
}

fn repeat<T>(times: usize, mut work: impl FnMut() -> T) -> (Vec<f64>, T) {
    let mut took = vec![];
    loop {
        let start = Instant::now();
        let out = std::hint::black_box(work());
        took.push(start.elapsed().as_secs_f64());
        if took.len() == times {
            return (took, out);
        }
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let (q, repeats) = (Problem::read(&args[2]), args[4].parse().unwrap());
    let start = Instant::now();
    let (setup, took, answer) = match args[1].as_str() {
        "cpu" => {
            let (took, out) = repeat(repeats, || cpu::solve(&q));
            (0.0, took, out)
        }
        "gpu" => {
            let gpu = gpu::Gpu::new();
            let setup = start.elapsed().as_secs_f64();
            let batch = args[5].parse().unwrap();
            let (took, out) = repeat(repeats, || gpu.solve(&q, batch));
            (setup, took, out.into_iter().map(f64::from).collect())
        }
        other => panic!("{other}?"),
    };
    // The first two versions are enough to compare
    let keep = answer.len().min(2 * q.moments() * q.points());
    std::fs::write(&args[3], bytemuck::cast_slice(&answer[..keep])).unwrap();
    println!("{{\"setup\": {setup}, \"took\": {took:?}}}");
}
