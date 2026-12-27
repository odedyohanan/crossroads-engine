//! Multilinear interpolation, shared by the drop-in for Python and by the Rust solver.

/// States are looked up this many at a time, so that the processor can use its vector instructions.
pub const LANES: usize = 64;
type Lanes = [f64; LANES];

/// A table of values on a regular grid with at most 6 axes of at least 2 points.
pub struct Table<'a> {
    pub values: &'a [f64],
    pub shape: &'a [usize],
    pub low: &'a [f64],
    pub high: &'a [f64],
}

impl Table<'_> {
    /// The values between grid points for the first `n` lanes. A state outside the grid counts as the nearest one on it.
    /// An axis on which every state sits exactly on the grid, such as a yes/no switch, needs no interpolation.
    #[inline(always)]
    pub fn look<const D: usize>(&self, states: &[Lanes; D], n: usize) -> Lanes {
        let (mut at, mut open, mut count, mut stride) = ([0usize; LANES], [(0, [0.0; LANES]); D], 0, self.values.len());
        for (d, state) in states.iter().enumerate().take(self.shape.len()) {
            stride /= self.shape[d];
            let (low, high, scale) = (self.low[d], self.high[d], (self.shape[d] - 1) as f64 / (self.high[d] - self.low[d]));
            let (mut cell, mut share, mut loose) = ([0usize; LANES], [0.0; LANES], false);
            for i in 0..n {
                let x = (state[i].max(low).min(high) - low) * scale;
                cell[i] = x as usize;
                share[i] = x - cell[i] as f64;
                loose |= share[i] != 0.0;
            }
            if loose {
                for i in 0..n {
                    let last = (cell[i] + 1 == self.shape[d]) as usize; // the upper edge belongs to the cell below it
                    cell[i] -= last;
                    share[i] += last as f64;
                }
                open[count] = (stride, share);
                count += 1;
            }
            for i in 0..n {
                at[i] += cell[i] * stride;
            }
        }
        self.mix(&at, n, &open[..count])
    }

    fn mix(&self, at: &[usize; LANES], n: usize, open: &[(usize, Lanes)]) -> Lanes {
        let mut out = [0.0; LANES];
        match open {
            [] => (0..n).for_each(|i| out[i] = self.values[at[i]]),
            [(stride, share)] => (0..n).for_each(|i| {
                let below = self.values[at[i]];
                out[i] = below + share[i] * (self.values[at[i] + stride] - below);
            }),
            [(stride, share), rest @ ..] => {
                let mut up = [0; LANES];
                (0..n).for_each(|i| up[i] = at[i] + stride);
                let (below, above) = (self.mix(at, n, rest), self.mix(&up, n, rest));
                (0..n).for_each(|i| out[i] = below[i] + share[i] * (above[i] - below[i]));
            }
        }
        out
    }
}

/// Replaces `Life.look` in backward.py, called through ctypes. `states` holds one row per axis with `n` entries each.
///
/// # Safety
/// The pointers must refer to arrays of the sizes given, with at most 6 axes of at least 2 points.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn lookup(
    values: *const f64, dims: usize, shape: *const usize, low: *const f64, high: *const f64, states: *const f64, n: usize, out: *mut f64,
) {
    use std::slice::{from_raw_parts, from_raw_parts_mut};
    let (shape, low, high, states, out) = unsafe {
        (from_raw_parts(shape, dims), from_raw_parts(low, dims), from_raw_parts(high, dims), from_raw_parts(states, dims * n), from_raw_parts_mut(out, n))
    };
    let table = Table { values: unsafe { from_raw_parts(values, shape.iter().product()) }, shape, low, high };
    let mut lanes = [[0.0; LANES]; 6];
    for (block, out) in out.chunks_mut(LANES).enumerate() {
        for d in 0..dims {
            lanes[d][..out.len()].copy_from_slice(&states[d * n + block * LANES..][..out.len()]);
        }
        out.copy_from_slice(&table.look(&lanes, out.len())[..out.len()]);
    }
}
