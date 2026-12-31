use numpy::{PyArray1, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;

#[pyfunction]
fn microphone<'py>(py: Python<'py>, raw: &[u8]) -> PyResult<Bound<'py, PyArray1<f32>>> {
    if raw.len() != 1024 {
        return Err(PyValueError::new_err("Expected 512 PCM16 samples"));
    }
    let (frames, _) = raw.as_chunks::<2>();
    let samples = frames
        .iter()
        .map(|&s| i16::from_le_bytes(s) as f32 * (1.0 / 32768.0))
        .collect();
    Ok(PyArray1::from_vec(py, samples))
}

#[pyfunction]
fn pcm16<'py>(
    py: Python<'py>,
    samples: PyReadonlyArray1<'py, f32>,
    trim: bool,
) -> PyResult<Bound<'py, PyBytes>> {
    let mut audio = samples.as_slice()?;
    // An integer maximum lets the compiler vectorize the finite check. Once
    // the sign is cleared, infinity and NaN sort above every finite value.
    let peak = audio.iter().map(|x| x.abs().to_bits()).max();
    if peak.is_none() || peak >= Some(f32::INFINITY.to_bits()) {
        return Err(PyValueError::new_err("No playable audio"));
    }
    if trim {
        // Preserve Supertonic's 30 ms lead and 80 ms tail at 24 kHz.
        let audible = |x: &f32| x.abs() >= 0.003;
        let first = audio
            .iter()
            .position(audible)
            .ok_or_else(|| PyValueError::new_err("Silent audio"))?;
        let last = audio.iter().rposition(audible).unwrap_or(first);
        audio = &audio[first.saturating_sub(720)..(last + 1920).min(audio.len())];
    }
    PyBytes::new_with(py, audio.len() * 2, |dst| {
        let (out, _) = dst.as_chunks_mut::<2>();
        for (x, bytes) in audio.iter().zip(out) {
            let sample = (x.clamp(-1.0, 1.0) * 32767.0) as i16;
            *bytes = sample.to_le_bytes();
        }
        Ok(())
    })
}

#[pymodule]
fn _vela_audio(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(microphone, m)?)?;
    m.add_function(wrap_pyfunction!(pcm16, m)?)?;
    Ok(())
}
