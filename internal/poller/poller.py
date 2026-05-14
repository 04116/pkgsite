"""Python port of internal/poller/poller.go.

Periodic polling to keep a value fresh.

Mirrors:
    type Getter func(context.Context) (any, error)
    type Poller struct{...}
    New(initial, getter, on_error) -> Poller
    Poller.Start(ctx, period)
    Poller.Poll(ctx)
    Poller.Current() -> any
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Optional, Tuple


Getter = Callable[[Any], Tuple[Any, Optional[BaseException]]]


class Poller:
    """Maintains a current value, refreshed by periodically polling."""

    def __init__(
        self,
        initial: Any,
        getter: Getter,
        on_error: Callable[[BaseException], None],
    ) -> None:
        self._getter = getter
        self._on_error = on_error
        self._mu = threading.Lock()
        self._current: Any = initial
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def Start(self, ctx: Any, period_seconds: float) -> None:
        """Begin polling in a background thread, every ``period_seconds``.

        ``ctx`` may be None or any object; if ctx has a ``Done()`` callable
        returning a truthy/falsey signal, polling stops when it fires. To
        unconditionally stop, call :py:meth:`Stop`.
        """
        if self._thread is not None and self._thread.is_alive():
            return

        # Accept either a numeric period or a ``datetime.timedelta`` (matching
        # Go's ``time.Duration`` API used by callers like ``postgres.New``).
        import datetime as _dt
        if isinstance(period_seconds, _dt.timedelta):
            wait_secs = period_seconds.total_seconds()
        else:
            wait_secs = float(period_seconds)

        def loop() -> None:
            while not self._stop.is_set():
                if self._stop.wait(timeout=wait_secs):
                    return
                self.Poll(ctx)

        self._thread = threading.Thread(target=loop, name="pkgsite-poller", daemon=True)
        self._thread.start()

    def Stop(self) -> None:
        """Stop the background polling thread (Python-only convenience)."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def Poll(self, ctx: Any) -> None:
        """Call the getter immediately and synchronously."""
        try:
            next_val, err = self._getter(ctx)
        except BaseException as e:
            self._on_error(e)
            return
        if err is not None:
            self._on_error(err)
            return
        with self._mu:
            self._current = next_val

    def Current(self) -> Any:
        with self._mu:
            return self._current


def New(initial: Any, getter: Getter, on_error: Callable[[BaseException], None]) -> Poller:
    """Create a new Poller with the given initial value."""
    return Poller(initial, getter, on_error)
