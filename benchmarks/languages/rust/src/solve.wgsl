// One backward step for every grid point of every version of the unknowns. The same algorithm as cpu.rs, in 32-bit floats.
struct Step { shape: vec4u, now: u32, points: u32, moments: u32, option: u32, spots: u32, low: vec4f, scale: vec4f }

@group(0) @binding(0) var<uniform> job: Step;
@group(0) @binding(1) var<storage, read> versions: array<array<f32, 10>>;
@group(0) @binding(2) var<storage, read> spots: array<vec2f>;
@group(0) @binding(3) var<storage, read_write> risk: array<f32>;  // version x moment x grid point

// Interpolation along the last axis, the last two, and so on. An axis on which the state sits on a grid point costs nothing.
fn along_w(at: u32, share: vec4f) -> f32 {
    if (share.w > 0) { return mix(risk[at], risk[at + 1], share.w); }
    return risk[at];
}
fn along_z(at: u32, share: vec4f) -> f32 {
    if (share.z > 0) { return mix(along_w(at, share), along_w(at + job.shape.w, share), share.z); }
    return along_w(at, share);
}
fn along_y(at: u32, share: vec4f) -> f32 {
    if (share.y > 0) { return mix(along_z(at, share), along_z(at + job.shape.z * job.shape.w, share), share.y); }
    return along_z(at, share);
}
fn look(start: u32, state: vec4f) -> f32 {
    let at = (state - job.low) * job.scale;
    let cell = min(vec4u(at), job.shape - 1);  // on the upper edge the share is 0
    let share = at - vec4f(cell);
    let s = job.shape;
    let base = start + ((cell.x * s.y + cell.y) * s.z + cell.z) * s.w + cell.w;
    if (share.x > 0) { return mix(along_y(base, share), along_y(base + s.y * s.z * s.w, share), share.x); }
    return along_y(base, share);
}

// The chance of failure for one option: 0 changes nothing, 1 borrows, 2 cuts costs.
fn ahead(start: u32, here: vec4f, option: u32, v: u32) -> f32 {
    let usual = versions[v][0]; let keep = versions[v][1]; let income_sd = versions[v][2]; let share = versions[v][3];
    let chance = versions[v][4]; let price_sd = versions[v][8];
    var s = here;
    if (option == 1) { s.x += versions[v][5]; s.z = 1; }
    if (option == 2) { s.x -= versions[v][9]; s.w = 1; }
    let x = s.x + 3 * (0.7 * s.y + s.z * versions[v][6] + s.w * versions[v][7]);
    let calm = usual + (s.y - usual) * keep;
    let blow = share * (1 + s.y);
    var total = 0.0;
    for (var i = 0u; i < job.spots; i++) {
        let after = clamp(x - price_sd * spots[i].y, -1.0, 48.0);
        if (after <= 0) { total += 1; continue; }
        let b = calm + income_sd * spots[i].x;
        total += chance * look(start, vec4f(after, clamp(b - blow, -1.0, 1.0), s.zw));
        total += (1 - chance) * look(start, vec4f(after, clamp(b, -1.0, 1.0), s.zw));
    }
    return total / f32(job.spots);
}

@compute @workgroup_size(64)
fn main(@builtin(global_invocation_id) id: vec3u) {
    if (id.x >= job.points) { return; }
    var rest = id.x;
    var here: vec4f;
    for (var d = 3; d >= 0; d--) {
        here[d] = job.low[d] + f32(rest % job.shape[d]) / job.scale[d];
        rest /= job.shape[d];
    }
    let mine = id.y * job.moments * job.points;
    var best = ahead(mine + (job.now + 1) * job.points, here, 0, id.y);
    if (job.option > 0) { best = min(best, ahead(mine + (job.now + 1) * job.points, here, job.option, id.y)); }
    risk[mine + job.now * job.points + id.x] = best;
}
