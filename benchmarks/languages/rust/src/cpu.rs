//! The whole solver in Rust, 64-bit. Versions of the unknowns are independent, so each thread takes one at a time.
use crate::Problem;
use crossroads_bench::{LANES, Table};
use rayon::prelude::*;

pub fn solve(q: &Problem) -> Vec<f64> {
    let mut out = vec![0.0; q.versions.len() * q.moments() * q.points()];
    out.par_chunks_mut(q.moments() * q.points()).zip(&q.versions).for_each(|(risk, p)| one(q, p, risk));
    out
}

fn one(q: &Problem, p: &[f64; 10], risk: &mut [f64]) {
    let points = q.points();
    for k in (0..q.steps).rev() {
        let (before, after) = risk.split_at_mut((k + 1) * points);
        let (now, after) = (&mut before[k * points..], &after[..points]);
        for (i, slot) in now.iter_mut().enumerate() {
            let (mut rest, mut here) = (i, [0.0; 4]);
            for d in (0..4).rev() {
                here[d] = q.low[d] + (rest % q.shape[d]) as f64 / q.scale(d);
                rest /= q.shape[d];
            }
            *slot = ahead(q, p, after, here, 0);
            if q.option(k) > 0 {
                *slot = slot.min(ahead(q, p, after, here, q.option(k)));
            }
        }
    }
}

/// The chance of failure for one option: 0 changes nothing, 1 borrows, 2 cuts costs.
fn ahead(q: &Problem, p: &[f64; 10], after: &[f64], [mut x, b, mut f, mut d]: [f64; 4], option: usize) -> f64 {
    let [usual, keep, income_sd, share, chance, loan, back, saved, price_sd, one_off] = *p;
    match option {
        1 => (x, f) = (x + loan, 1.0),
        2 => (x, d) = (x - one_off, 1.0),
        _ => {}
    }
    let x = x + 3.0 * (0.7 * b + f * back + d * saved);
    let (calm, blow) = (usual + (b - usual) * keep, share * (1.0 + b));
    let table = Table { values: after, shape: &q.shape, low: &q.low, high: &q.high };
    let mut total = 0.0;
    for spots in q.spots.chunks(LANES) {
        // The states after every combination of luck: with the blow, and without it
        let (mut hit, mut spared) = ([[0.0; LANES], [0.0; LANES], [f; LANES], [d; LANES]], [[0.0; LANES], [0.0; LANES], [f; LANES], [d; LANES]]);
        for (i, [income, prices]) in spots.iter().enumerate() {
            hit[0][i] = (x - price_sd * prices).max(-1.0).min(48.0);
            spared[0][i] = hit[0][i];
            let b = calm + income_sd * income;
            hit[1][i] = (b - blow).max(-1.0).min(1.0);
            spared[1][i] = b.max(-1.0).min(1.0);
        }
        let (bad, good) = (table.look(&hit, spots.len()), table.look(&spared, spots.len()));
        for i in 0..spots.len() {
            total += if hit[0][i] <= 0.0 { 1.0 } else { chance * bad[i] + (1.0 - chance) * good[i] };
        }
    }
    total / q.spots.len() as f64
}
