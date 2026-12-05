//! Isolated research runner. Read bounded numeric rows from a private pipe.
use anyhow::{Result, ensure};
use ort::{
    session::Session,
    value::{Tensor, TensorElementType, ValueType},
};
use serde_json::json;
use sha2::{Digest, Sha256};
use std::{
    io::{self, BufRead, Read, Write},
    time::Instant,
};

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    ensure!(
        args.len() == 4,
        "Expected model, model digest, ORT and dimension"
    );
    let meta = std::fs::symlink_metadata(&args[0])?;
    ensure!(
        meta.is_file() && meta.len() <= 2 * 1024 * 1024,
        "Invalid model artifact"
    );
    let raw = std::fs::read(&args[0])?;
    ensure!(
        format!("{:x}", Sha256::digest(&raw)) == args[1],
        "Invalid model digest"
    );
    let dimension: usize = args[3].parse()?;
    ensure!(matches!(dimension, 57 | 100 | 116 | 136), "Unregistered feature width");
    ort::init_from(&args[2])?.with_telemetry(false).commit();
    let mut model = Session::builder()?
        .with_intra_threads(1)
        .map_err(|e| anyhow::anyhow!(e.to_string()))?
        .with_inter_threads(1)
        .map_err(|e| anyhow::anyhow!(e.to_string()))?
        .commit_from_memory(&raw)?;
    ensure!(
        model.inputs().len() == 1
            && model.inputs()[0].name() == "input"
            && matches!(model.inputs()[0].dtype(),ValueType::Tensor{ty:TensorElementType::Float32,shape,..}
            if &shape[..]==[-1, dimension as i64]),
        "Model input ABI mismatch"
    );
    ensure!(
        model.outputs().iter().any(|o| o.name() == "score"
            && matches!(o.dtype(),ValueType::Tensor{ty:TensorElementType::Float32,shape,..}
            if &shape[..]==[-1])),
        "Score ABI mismatch"
    );

    let mut stdin = io::stdin().lock();
    let mut stdout = io::stdout().lock();
    loop {
        let mut frame = Vec::new();
        if stdin.by_ref().take(24577).read_until(b'\n', &mut frame)? == 0 {
            break;
        }
        ensure!(
            frame.len() <= 24576 && frame.ends_with(b"\n"),
            "Invalid numeric frame size"
        );
        let features: Vec<f32> =
            serde_json::from_slice(&frame).map_err(|_| anyhow::anyhow!("Invalid numeric frame"))?;
        ensure!(
            features.len() == dimension && features.iter().all(|x| x.is_finite()),
            "Invalid numeric row"
        );
        let input = Tensor::from_array(([1, dimension], features.into_boxed_slice()))?;
        let started = Instant::now();
        let values = model.run(ort::inputs!["input"=>input])?;
        let (_, scores) = values["score"].try_extract_tensor::<f32>()?;
        let [score] = scores else {
            anyhow::bail!("Invalid model result");
        };
        ensure!(
            (0.0..=1.0).contains(score),
            "Score outside probability bounds"
        );
        writeln!(
            stdout,
            "{}",
            json!({"score":score,"latency_ns":started.elapsed().as_nanos()})
        )?;
        stdout.flush()?;
    }
    Ok(())
}
