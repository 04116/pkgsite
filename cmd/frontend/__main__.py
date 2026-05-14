"""Module entry point so ``python -m cmd.frontend`` mirrors ``go run ./cmd/frontend``."""
from __future__ import annotations

from cmd.frontend.main import main


if __name__ == "__main__":
    main()
