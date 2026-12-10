//! Bit-exact port of CPython's `random.Random` (MT19937 + the seeding, `getrandbits`, `_randbelow`,
//! `random()`, `shuffle` and `choice` algorithms of CPython 3.11+). The parity harness relies on the
//! Rust and Python engines drawing the very same numbers from the same seed.

#[derive(Clone)]
pub struct PyRandom {
    mt: [u32; 624],
    idx: usize,
}

const N: usize = 624;
const M: usize = 397;

impl PyRandom {
    /// `random.Random(seed)` for a non-negative integer seed.
    pub fn new(seed: u64) -> Self {
        let mut key: Vec<u32> = Vec::new();
        let mut s = seed;
        while s > 0 {
            key.push(s as u32);
            s >>= 32;
        }
        if key.is_empty() {
            key.push(0);
        }
        let mut r = PyRandom {
            mt: [0; N],
            idx: N + 1,
        };
        r.init_by_array(&key);
        r
    }

    /// `random.Random(s)` for a str seed (version 2: the int of s's UTF-8 bytes followed by their SHA-512).
    pub fn from_str(s: &str) -> Self {
        use sha2::{Digest, Sha512};
        let mut b = s.as_bytes().to_vec();
        b.extend_from_slice(&Sha512::digest(s.as_bytes()));
        // big-endian int -> little-endian 32-bit words
        let mut key: Vec<u32> = Vec::new();
        let mut end = b.len();
        while end > 0 {
            let start = end.saturating_sub(4);
            let mut w = 0u32;
            for &x in &b[start..end] {
                w = (w << 8) | x as u32;
            }
            key.push(w);
            end = start;
        }
        while key.len() > 1 && *key.last().unwrap() == 0 {
            key.pop();
        }
        let mut r = PyRandom { mt: [0; N], idx: N + 1 };
        r.init_by_array(&key);
        r
    }

    fn init_genrand(&mut self, s: u32) {
        self.mt[0] = s;
        for i in 1..N {
            let prev = self.mt[i - 1];
            self.mt[i] = 1812433253u32
                .wrapping_mul(prev ^ (prev >> 30))
                .wrapping_add(i as u32);
        }
        self.idx = N;
    }

    fn init_by_array(&mut self, key: &[u32]) {
        self.init_genrand(19650218);
        let (mut i, mut j) = (1usize, 0usize);
        let mut k = N.max(key.len());
        while k > 0 {
            let prev = self.mt[i - 1];
            self.mt[i] = (self.mt[i] ^ (prev ^ (prev >> 30)).wrapping_mul(1664525))
                .wrapping_add(key[j])
                .wrapping_add(j as u32);
            i += 1;
            j += 1;
            if i >= N {
                self.mt[0] = self.mt[N - 1];
                i = 1;
            }
            if j >= key.len() {
                j = 0;
            }
            k -= 1;
        }
        k = N - 1;
        while k > 0 {
            let prev = self.mt[i - 1];
            self.mt[i] = (self.mt[i] ^ (prev ^ (prev >> 30)).wrapping_mul(1566083941))
                .wrapping_sub(i as u32);
            i += 1;
            if i >= N {
                self.mt[0] = self.mt[N - 1];
                i = 1;
            }
            k -= 1;
        }
        self.mt[0] = 0x8000_0000;
    }

    #[inline]
    pub fn genrand_u32(&mut self) -> u32 {
        if self.idx >= N {
            let mag01 = [0u32, 0x9908_b0df];
            for kk in 0..N {
                let y = (self.mt[kk] & 0x8000_0000) | (self.mt[(kk + 1) % N] & 0x7fff_ffff);
                self.mt[kk] = self.mt[(kk + M) % N] ^ (y >> 1) ^ mag01[(y & 1) as usize];
            }
            self.idx = 0;
        }
        let mut y = self.mt[self.idx];
        self.idx += 1;
        y ^= y >> 11;
        y ^= (y << 7) & 0x9d2c_5680;
        y ^= (y << 15) & 0xefc6_0000;
        y ^= y >> 18;
        y
    }

    /// `getrandbits(k)` for k <= 64.
    pub fn getrandbits(&mut self, k: u32) -> u64 {
        if k == 0 {
            return 0;
        }
        if k <= 32 {
            return (self.genrand_u32() >> (32 - k)) as u64;
        }
        let lo = self.genrand_u32() as u64;
        let hi = (self.genrand_u32() >> (64 - k)) as u64;
        lo | (hi << 32)
    }

    /// `_randbelow(n)` (also what `randrange(n)` and `choice` use). n must be > 0.
    #[inline]
    pub fn randbelow(&mut self, n: usize) -> usize {
        let n = n as u64;
        let k = 64 - n.leading_zeros();
        let mut r = self.getrandbits(k);
        while r >= n {
            r = self.getrandbits(k);
        }
        r as usize
    }

    /// `random()`: a float in [0, 1) with 53 random bits.
    pub fn random(&mut self) -> f64 {
        let a = (self.genrand_u32() >> 5) as f64;
        let b = (self.genrand_u32() >> 6) as f64;
        (a * 67108864.0 + b) * (1.0 / 9007199254740992.0)
    }

    pub fn shuffle<T>(&mut self, x: &mut [T]) {
        for i in (1..x.len()).rev() {
            let j = self.randbelow(i + 1);
            x.swap(i, j);
        }
    }

    pub fn choice<'a, T>(&mut self, x: &'a [T]) -> &'a T {
        &x[self.randbelow(x.len())]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn matches_cpython() {
        // python -c "import random; r=random.Random(42); print([r.getrandbits(32) for _ in range(3)], r.random(), r.randrange(10**9))"
        let mut r = PyRandom::new(42);
        let v: Vec<u64> = (0..3).map(|_| r.getrandbits(32)).collect();
        assert_eq!(v, vec![2746317213, 478163327, 107420369]);
        assert_eq!(r.random(), 0.7415504997598329);
        assert_eq!(r.randbelow(1_000_000_000), 262950628);
        // python -c "import random; r=random.Random(2**40+7); x=list(range(10)); r.shuffle(x); print(x, r.getrandbits(40))"
        let mut r = PyRandom::new((1u64 << 40) + 7);
        let mut x: Vec<u32> = (0..10).collect();
        r.shuffle(&mut x);
        assert_eq!(x, vec![0, 5, 2, 3, 6, 1, 8, 4, 7, 9]);
        assert_eq!(r.getrandbits(40), 487019997921);
    }
}
