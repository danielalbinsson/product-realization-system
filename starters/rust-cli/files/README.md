# __PROJECT_NAME_TEXT__

A dependency-free Rust CLI. Requires Rust/Cargo 1.85+, rustfmt and Clippy (edition 2024).

Run `cargo run --locked --offline -- --help`, or `cargo run --locked --offline -- --name Ada`. Verify with `cargo fmt --check`, `cargo clippy --locked --offline -- -D warnings`, and `cargo test --locked --offline`. The frozen recipe performs these checks and actual CLI smoke tests without downloading crates.
