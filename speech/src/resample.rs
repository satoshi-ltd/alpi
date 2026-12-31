use std::f64::consts::PI;

const OUT: u32 = 16_000;
const LOBES: f64 = 16.0;

pub struct Resampler {
    step: usize,
    phases: usize,
    taps: usize,
    kernel: Vec<f32>,
    held: Vec<f32>,
    pos: usize,
    phase: usize,
    direct: bool,
}

fn gcd(a: u32, b: u32) -> u32 {
    if b == 0 { a } else { gcd(b, a % b) }
}

impl Resampler {
    pub fn new(rate: u32) -> Resampler {
        let g = gcd(rate, OUT);
        let (step, phases) = ((rate / g) as usize, (OUT / g) as usize);
        let ratio = rate as f64 / OUT as f64;
        let cut = (1.0 / ratio).min(1.0) * 0.94;
        let half = (LOBES / cut).ceil();
        let taps = half as usize * 2;
        let mut kernel = Vec::with_capacity(phases * taps);
        for p in 0..phases {
            let frac = p as f64 / phases as f64;
            let row: Vec<f64> = (0..taps)
                .map(|i| {
                    let x = i as f64 - (half - 1.0) - frac;
                    let sinc = if x.abs() < 1e-9 { cut } else { (PI * x * cut).sin() / (PI * x) };
                    let w = (x / half).clamp(-1.0, 1.0);
                    sinc * (0.42 + 0.5 * (PI * w).cos() + 0.08 * (2.0 * PI * w).cos())
                })
                .collect();
            let sum: f64 = row.iter().sum();
            kernel.extend(row.iter().map(|v| (v / sum) as f32));
        }
        Resampler { step, phases, taps, kernel, held: vec![0.0; half as usize - 1], pos: 0, phase: 0, direct: rate == OUT }
    }

    pub fn push(&mut self, x: &[f32]) -> Vec<f32> {
        if self.direct {
            return x.to_vec();
        }
        self.held.extend_from_slice(x);
        let mut out = Vec::with_capacity(x.len() * self.phases / self.step + 1);
        while self.pos + self.taps <= self.held.len() {
            let k = &self.kernel[self.phase * self.taps..(self.phase + 1) * self.taps];
            out.push(self.held[self.pos..self.pos + self.taps].iter().zip(k).map(|(a, b)| a * b).sum());
            self.phase += self.step;
            self.pos += self.phase / self.phases;
            self.phase %= self.phases;
        }
        let used = self.pos.min(self.held.len());
        self.held.drain(..used);
        self.pos -= used;
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tone(rate: u32, hz: f64, secs: f64) -> Vec<f32> {
        (0..(rate as f64 * secs) as usize).map(|i| (2.0 * PI * hz * i as f64 / rate as f64).sin() as f32).collect()
    }

    fn rms(x: &[f32]) -> f32 {
        (x.iter().map(|v| v * v).sum::<f32>() / x.len() as f32).sqrt()
    }

    #[test]
    fn keeps_speech_and_drops_what_would_alias() {
        for rate in [44_100, 48_000, 24_000, 96_000] {
            let kept = Resampler::new(rate).push(&tone(rate, 1000.0, 1.0));
            assert!((kept.len() as i64 - 16_000).abs() < 40, "{rate}: {}", kept.len());
            let want = tone(16_000, 1000.0, 1.0);
            let err: Vec<f32> = kept[100..15_000].iter().zip(&want[100..15_000]).map(|(a, b)| a - b).collect();
            assert!(rms(&err) < 0.01, "{rate}: {}", rms(&err));
            if rate > 24_000 {
                assert!(rms(&Resampler::new(rate).push(&tone(rate, 11_000.0, 1.0))[200..15_000]) < 0.01, "{rate}");
            }
        }
    }

    #[test]
    fn chunk_sizes_never_change_the_result() {
        let x = tone(44_100, 440.0, 0.5);
        let whole = Resampler::new(44_100).push(&x);
        let mut r = Resampler::new(44_100);
        let parts: Vec<f32> = x.chunks(333).flat_map(|c| r.push(c)).collect();
        assert_eq!(whole, parts);
    }
}
