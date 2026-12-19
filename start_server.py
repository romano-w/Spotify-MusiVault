"""Compatibility launcher; use `musivault serve` for new setups."""
from spotify_musivault.cli import run

if __name__ == "__main__":
    raise SystemExit(run(["serve"]))
