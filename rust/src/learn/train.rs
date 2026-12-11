//! The v5 policy network's forward and backward passes (plain f32, hand-written), Adam, and the training loop
//! (data-parallel over threads: each thread backprops a slice of the batch into its own gradient buffer).
//!
//! Parameters live in one flat Vec<f32>; `Dims` gives the layout.

use serde::{Deserialize, Serialize};

use super::policy::EncMove;

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq)]
pub struct Dims {
    /// position dense inputs (observation + context)
    pub nd: usize,
    /// zones of pooled card embeddings
    pub z: usize,
    /// card embedding size
    pub d: usize,
    /// vocabulary (0 = none, 1 = unknown card)
    pub v: usize,
    /// move features
    pub np: usize,
    /// move kinds
    pub k: usize,
    pub h1: usize,
    pub h2: usize,
}

/// Offsets of each parameter block.
#[derive(Clone, Copy, Debug)]
pub struct Off {
    pub e: usize,
    pub w1: usize,
    pub b1: usize,
    pub w2h: usize,
    pub w2m: usize,
    pub b2: usize,
    pub w3: usize,
    pub wl: usize,
    pub bk: usize,
    pub end: usize,
}

impl Dims {
    /// position input width
    pub fn p(&self) -> usize {
        self.nd + self.z * self.d
    }
    /// move input width
    pub fn m(&self) -> usize {
        self.np + self.k + 2 * self.d
    }
    pub fn off(&self) -> Off {
        let e = 0;
        let w1 = e + self.v * self.d;
        let b1 = w1 + self.h1 * self.p();
        let w2h = b1 + self.h1;
        let w2m = w2h + self.h2 * self.h1;
        let b2 = w2m + self.h2 * self.m();
        let w3 = b2 + self.h2;
        let wl = w3 + self.h2;
        let bk = wl + self.m();
        let end = bk + self.k * self.v;
        Off { e, w1, b1, w2h, w2m, b2, w3, wl, bk, end }
    }
    pub fn n_params(&self) -> usize {
        self.off().end
    }
}

/// Activations kept for the backward pass.
#[derive(Default)]
pub struct Cache {
    pub pin: Vec<f32>,
    pub h: Vec<f32>,
    pub hw: Vec<f32>,
    pub min: Vec<f32>,
    pub u: Vec<f32>,
}

fn dot(a: &[f32], b: &[f32]) -> f32 {
    let mut s = 0f32;
    for i in 0..a.len() {
        s += a[i] * b[i];
    }
    s
}

/// The move input row for move j: [phi, kind one-hot, E[card], E[tgt]].
fn move_in(w: &[f32], dm: &Dims, o: &Off, mv: &EncMove, phi: &[f32], out: &mut [f32]) {
    let (np, k, d) = (dm.np, dm.k, dm.d);
    out[..np].copy_from_slice(phi);
    for x in out[np..np + k].iter_mut() {
        *x = 0.0;
    }
    out[np + mv.kind as usize] = 1.0;
    let ec = o.e + mv.card as usize * d;
    let et = o.e + mv.tgt as usize * d;
    out[np + k..np + k + d].copy_from_slice(&w[ec..ec + d]);
    out[np + k + d..np + k + 2 * d].copy_from_slice(&w[et..et + d]);
}

/// One score per move.
pub fn forward(w: &[f32], dm: &Dims, dense: &[f32], cards: &[(u8, u32)], moves: &[EncMove], phi: &[f32], c: &mut Cache) -> Vec<f32> {
    let o = dm.off();
    let (p, m, d) = (dm.p(), dm.m(), dm.d);
    c.pin.clear();
    c.pin.extend_from_slice(dense);
    c.pin.resize(p, 0.0);
    for &(z, card) in cards {
        let at = dm.nd + z as usize * d;
        let e = o.e + card as usize * d;
        for i in 0..d {
            c.pin[at + i] += w[e + i];
        }
    }
    c.h.resize(dm.h1, 0.0);
    for i in 0..dm.h1 {
        let r = o.w1 + i * p;
        c.h[i] = (dot(&w[r..r + p], &c.pin) + w[o.b1 + i]).max(0.0);
    }
    c.hw.resize(dm.h2, 0.0);
    for i in 0..dm.h2 {
        let r = o.w2h + i * dm.h1;
        c.hw[i] = dot(&w[r..r + dm.h1], &c.h) + w[o.b2 + i];
    }
    let n = moves.len();
    c.min.resize(n * m, 0.0);
    c.u.resize(n * dm.h2, 0.0);
    let mut s = vec![0f32; n];
    for j in 0..n {
        let (mi, ui) = (&mut c.min[j * m..(j + 1) * m], &mut c.u[j * dm.h2..(j + 1) * dm.h2]);
        move_in(w, dm, &o, &moves[j], &phi[j * dm.np..(j + 1) * dm.np], mi);
        let mut sj = 0f32;
        for i in 0..dm.h2 {
            let r = o.w2m + i * m;
            let a = (dot(&w[r..r + m], mi) + c.hw[i]).max(0.0);
            ui[i] = a;
            sj += w[o.w3 + i] * a;
        }
        sj += dot(&w[o.wl..o.wl + m], mi);
        sj += w[o.bk + moves[j].kind as usize * dm.v + moves[j].card as usize];
        s[j] = sj;
    }
    s
}

/// The hidden layers' weights transposed (input-major), for `forward_t`: W1 as [p][h1], W2h as [h1][h2], W2m as
/// [m][h2].
pub fn transpose_hidden(w: &[f32], dm: &Dims) -> Vec<f32> {
    let o = dm.off();
    let (p, m, h1, h2) = (dm.p(), dm.m(), dm.h1, dm.h2);
    let mut t = vec![0f32; p * h1 + h1 * h2 + m * h2];
    for i in 0..h1 {
        for k in 0..p {
            t[k * h1 + i] = w[o.w1 + i * p + k];
        }
    }
    let b = p * h1;
    for i in 0..h2 {
        for k in 0..h1 {
            t[b + k * h2 + i] = w[o.w2h + i * h1 + k];
        }
    }
    let b = b + h1 * h2;
    for i in 0..h2 {
        for k in 0..m {
            t[b + k * h2 + i] = w[o.w2m + i * m + k];
        }
    }
    t
}

/// out[i] += x[k] * wt[k][i] for k in order, skipping the zero inputs. Every output keeps `dot`'s summation order
/// (input 0 first, no fused multiply-add), so the sums are bit-for-bit those of `dot`; the outputs are independent,
/// so this loop vectorises across them. (A skipped zero input adds +-0, which changes no sum.)
#[inline]
fn acc_cols(out: &mut [f32], wt: &[f32], x: &[f32]) {
    #[cfg(target_arch = "x86_64")]
    {
        use std::sync::atomic::{AtomicU8, Ordering::Relaxed};
        static AVX2: AtomicU8 = AtomicU8::new(0);
        let mut f = AVX2.load(Relaxed);
        if f == 0 {
            f = if std::is_x86_feature_detected!("avx2") { 1 } else { 2 };
            AVX2.store(f, Relaxed);
        }
        if f == 1 {
            // SAFETY: the CPU has AVX2 (checked above)
            return unsafe { acc_cols_avx2(out, wt, x) };
        }
    }
    acc_cols_plain(out, wt, x)
}

/// acc_cols compiled for AVX2 (8 lanes): the same additions in the same order, so the same bits.
#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn acc_cols_avx2(out: &mut [f32], wt: &[f32], x: &[f32]) {
    acc_cols_plain(out, wt, x)
}

#[inline(always)]
fn acc_cols_plain(out: &mut [f32], wt: &[f32], x: &[f32]) {
    let n = out.len();
    for (k, &xk) in x.iter().enumerate() {
        if xk == 0.0 {
            continue;
        }
        let row = &wt[k * n..(k + 1) * n];
        for (o, &wv) in out.iter_mut().zip(row) {
            *o += wv * xk;
        }
    }
}

/// `forward` for inference, with `wt` = transpose_hidden(w): the same scores, bit for bit, several times faster.
pub fn forward_t(w: &[f32], wt: &[f32], dm: &Dims, dense: &[f32], cards: &[(u8, u32)], moves: &[EncMove], phi: &[f32]) -> Vec<f32> {
    let o = dm.off();
    let (p, m, d, h1, h2) = (dm.p(), dm.m(), dm.d, dm.h1, dm.h2);
    let (w1t, rest) = wt.split_at(p * h1);
    let (w2ht, w2mt) = rest.split_at(h1 * h2);
    let mut pin = vec![0f32; p];
    pin[..dense.len()].copy_from_slice(dense);
    for &(z, card) in cards {
        let at = dm.nd + z as usize * d;
        let e = o.e + card as usize * d;
        for i in 0..d {
            pin[at + i] += w[e + i];
        }
    }
    let mut h = vec![0f32; h1];
    acc_cols(&mut h, w1t, &pin);
    for i in 0..h1 {
        h[i] = (h[i] + w[o.b1 + i]).max(0.0);
    }
    let mut hw = vec![0f32; h2];
    acc_cols(&mut hw, w2ht, &h);
    for i in 0..h2 {
        hw[i] += w[o.b2 + i];
    }
    let n = moves.len();
    let mut s = vec![0f32; n];
    let mut mi = vec![0f32; m];
    let mut u = vec![0f32; h2];
    for j in 0..n {
        move_in(w, dm, &o, &moves[j], &phi[j * dm.np..(j + 1) * dm.np], &mut mi);
        for x in u.iter_mut() {
            *x = 0.0;
        }
        acc_cols(&mut u, w2mt, &mi);
        let mut sj = 0f32;
        for i in 0..h2 {
            let a = (u[i] + hw[i]).max(0.0);
            sj += w[o.w3 + i] * a;
        }
        sj += dot(&w[o.wl..o.wl + m], &mi);
        sj += w[o.bk + moves[j].kind as usize * dm.v + moves[j].card as usize];
        s[j] = sj;
    }
    s
}

/// Adds d(loss)/d(params) to `gr`, given d(loss)/d(score) for every move and the forward's cache.
pub fn backward(w: &[f32], dm: &Dims, cards: &[(u8, u32)], moves: &[EncMove], ds: &[f32], c: &Cache, gr: &mut [f32], scratch: &mut Vec<f32>) {
    let o = dm.off();
    let (p, m, d, h1, h2) = (dm.p(), dm.m(), dm.d, dm.h1, dm.h2);
    // dh accumulates over moves: [h1] ; dmi: [m]
    scratch.clear();
    scratch.resize(h1 + m + h2 + p, 0.0);
    let (dh, rest) = scratch.split_at_mut(h1);
    let (dmi, rest) = rest.split_at_mut(m);
    let (du, dpin) = rest.split_at_mut(h2);
    for j in 0..moves.len() {
        let g = ds[j];
        if g == 0.0 {
            continue;
        }
        let mi = &c.min[j * m..(j + 1) * m];
        let ui = &c.u[j * h2..(j + 1) * h2];
        // linear skip and per-card bias
        for t in 0..m {
            gr[o.wl + t] += g * mi[t];
            dmi[t] = g * w[o.wl + t];
        }
        gr[o.bk + moves[j].kind as usize * dm.v + moves[j].card as usize] += g;
        for i in 0..h2 {
            gr[o.w3 + i] += g * ui[i];
            du[i] = if ui[i] > 0.0 { g * w[o.w3 + i] } else { 0.0 };
        }
        for i in 0..h2 {
            let dui = du[i];
            if dui == 0.0 {
                continue;
            }
            gr[o.b2 + i] += dui;
            let r = o.w2m + i * m;
            for t in 0..m {
                gr[r + t] += dui * mi[t];
                dmi[t] += dui * w[r + t];
            }
            let r = o.w2h + i * h1;
            for t in 0..h1 {
                gr[r + t] += dui * c.h[t];
                dh[t] += dui * w[r + t];
            }
        }
        // embeddings of the move's card and target (index 0 = none stays zero)
        let mv = moves[j];
        let base = dm.np + dm.k;
        if mv.card != 0 {
            let e = o.e + mv.card as usize * d;
            for t in 0..d {
                gr[e + t] += dmi[base + t];
            }
        }
        if mv.tgt != 0 {
            let e = o.e + mv.tgt as usize * d;
            for t in 0..d {
                gr[e + t] += dmi[base + d + t];
            }
        }
    }
    for x in dpin.iter_mut() {
        *x = 0.0;
    }
    for i in 0..h1 {
        if c.h[i] <= 0.0 || dh[i] == 0.0 {
            continue;
        }
        let g = dh[i];
        gr[o.b1 + i] += g;
        let r = o.w1 + i * p;
        for t in 0..p {
            gr[r + t] += g * c.pin[t];
            dpin[t] += g * w[r + t];
        }
    }
    for &(z, card) in cards {
        if card == 0 {
            continue;
        }
        let at = dm.nd + z as usize * d;
        let e = o.e + card as usize * d;
        for t in 0..d {
            gr[e + t] += dpin[at + t];
        }
    }
}

/// Softmax cross-entropy against a set of equally right moves (the human's move, and any move that does the
/// same thing): loss = -log sum_{j in target} p_j. Returns (loss, d loss / d scores).
pub fn set_xent(s: &[f32], target: &[bool]) -> (f32, Vec<f32>) {
    // in log space, so a target far below the best move (huge score gaps in distillation) can't underflow
    let lse = |it: &mut dyn Iterator<Item = f32>| -> f32 {
        let v: Vec<f32> = it.collect();
        let m = v.iter().copied().fold(f32::NEG_INFINITY, f32::max);
        m + v.iter().map(|x| (x - m).exp()).sum::<f32>().ln()
    };
    let la = lse(&mut s.iter().copied());
    let lt = lse(&mut s.iter().zip(target).filter(|(_, &t)| t).map(|(x, _)| *x));
    let loss = la - lt;
    let ds = s.iter().zip(target).map(|(&x, &t)| (x - la).exp() - if t { (x - lt).exp() } else { 0.0 }).collect();
    (loss, ds)
}

/// Random initial parameters (He-style scaling).
pub fn init(dm: &Dims, seed: u64) -> Vec<f32> {
    let o = dm.off();
    let mut w = vec![0f32; o.end];
    let mut rng = Lcg(seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407));
    let mut fill = |w: &mut [f32], scale: f32| {
        for x in w.iter_mut() {
            *x = rng.normal() * scale;
        }
    };
    fill(&mut w[o.e + 2 * dm.d..o.w1], 0.1);
    fill(&mut w[o.e + dm.d..o.e + 2 * dm.d], 0.1);
    fill(&mut w[o.w1..o.b1], (2.0 / dm.p() as f32).sqrt());
    fill(&mut w[o.w2h..o.w2m], (1.0 / dm.h1 as f32).sqrt());
    fill(&mut w[o.w2m..o.b2], (1.0 / dm.m() as f32).sqrt());
    fill(&mut w[o.w3..o.wl], (1.0 / dm.h2 as f32).sqrt());
    w
}

/// Small deterministic RNG for init and shuffling.
#[derive(Clone, Copy, Debug, Serialize, Deserialize)]
pub struct Lcg(pub u64);

impl Lcg {
    pub fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let mut x = self.0;
        x ^= x >> 33;
        x = x.wrapping_mul(0xff51afd7ed558ccd);
        x ^= x >> 33;
        x
    }
    pub fn unif(&mut self) -> f32 {
        ((self.next() >> 40) as f32 + 0.5) / (1u64 << 24) as f32
    }
    pub fn normal(&mut self) -> f32 {
        let (a, b) = (self.unif(), self.unif());
        (-2.0 * a.ln()).sqrt() * (std::f32::consts::TAU * b).cos()
    }
    pub fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }
}

/// AdamW over the flat parameter vector.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Adam {
    pub m: Vec<f32>,
    pub v: Vec<f32>,
    pub t: u64,
}

impl Adam {
    pub fn new(n: usize) -> Self {
        Adam { m: vec![0.0; n], v: vec![0.0; n], t: 0 }
    }
    pub fn step(&mut self, w: &mut [f32], g: &[f32], lr: f32, wd: f32) {
        let (b1, b2, eps) = (0.9f32, 0.999f32, 1e-8f32);
        self.t += 1;
        let c1 = 1.0 - b1.powi(self.t as i32);
        let c2 = 1.0 - b2.powi(self.t as i32);
        for i in 0..w.len() {
            let gi = g[i];
            self.m[i] = b1 * self.m[i] + (1.0 - b1) * gi;
            self.v[i] = b2 * self.v[i] + (1.0 - b2) * gi * gi;
            let mh = self.m[i] / c1;
            let vh = self.v[i] / c2;
            w[i] -= lr * (mh / (vh.sqrt() + eps) + wd * w[i]);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tiny() -> Dims {
        Dims { nd: 3, z: 2, d: 2, v: 5, np: 2, k: 3, h1: 4, h2: 3 }
    }

    /// The hand-written gradients match finite differences.
    #[test]
    fn gradients_match_finite_differences() {
        let dm = tiny();
        let mut w = init(&dm, 7);
        let mut rng = Lcg(3);
        for x in w.iter_mut() {
            *x += rng.normal() * 0.3;
        }
        let dense = [0.5f32, -1.0, 0.3];
        let cards = [(0u8, 2u32), (1, 3), (1, 2), (0, 4)];
        let moves = [EncMove { kind: 0, card: 2, tgt: 0 }, EncMove { kind: 1, card: 3, tgt: 4 }, EncMove { kind: 2, card: 4, tgt: 2 }];
        let phi = [0.2f32, -0.4, 1.0, 0.1, -0.5, 0.7];
        let target = [false, true, false];
        let loss = |w: &[f32]| {
            let mut c = Cache::default();
            let s = forward(w, &dm, &dense, &cards, &moves, &phi, &mut c);
            set_xent(&s, &target).0 as f64
        };
        let mut c = Cache::default();
        let s = forward(&w, &dm, &dense, &cards, &moves, &phi, &mut c);
        let (_, ds) = set_xent(&s, &target);
        let mut gr = vec![0f32; w.len()];
        backward(&w, &dm, &cards, &moves, &ds, &c, &mut gr, &mut vec![]);
        let o = dm.off();
        let mut worst = 0f64;
        for i in 0..w.len() {
            if i < o.e + dm.d {
                continue; // the "none" embedding is never used through a gradient
            }
            let h = 1e-3f32;
            let mut wp = w.clone();
            wp[i] += h;
            let mut wn = w.clone();
            wn[i] -= h;
            let num = (loss(&wp) - loss(&wn)) / (2.0 * h as f64);
            worst = worst.max((num - gr[i] as f64).abs());
        }
        assert!(worst < 2e-3, "worst gradient error {worst}");
    }
}
