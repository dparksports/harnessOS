"""M23-4: the watch loop — one long-running process that makes the OS
always-on. Each tick: fire due schedules, check triggers (files and
journal records), drain fired runs, and periodically run the maintenance
cycle. All state is the ledger: the loop is restart-safe, and stop()
shuts it down cleanly.

Review fix — isolation: a phase that raises is journaled (`watch.error`)
and the tick goes on. One bad schedule used to end the tick for
everything behind it, and in run_forever it ended the loop itself — the
daemon thread died without a record and the always-on OS quietly stopped
being always-on. A retention failure was swallowed with no record at all.
"""

import os
import sys
import threading
import time

from protocol import WATCH_ERROR


class WatchLoop:
    def __init__(self, runs_dir, manager=None, quiet_hours=None,
                 maintenance_every=0, gossip_dir=None, node_name=None,
                 socket_path=None, socket_groups=None, require_seat=False,
                 seat_checker=None):
        """maintenance_every: run the auto-maintenance cycle every N
        ticks (0 disables). gossip_dir: when set, the maintenance phase
        also runs the M31-3 learning loop — publish verified learning,
        re-verify and import arrivals. socket_path: optional POSIX
        AF_UNIX decision socket (issue #2), disabled when None."""
        from scheduler import RunManager
        from schedules import ScheduleRunner
        from triggers import TriggerRegistry
        self.runs_dir = runs_dir
        self.manager = manager or RunManager(runs_dir, max_workers=2)
        self.schedules = ScheduleRunner(runs_dir, self.manager,
                                        quiet_hours=quiet_hours)
        self.triggers = TriggerRegistry(runs_dir, self.manager)
        self.maintenance_every = maintenance_every
        self.gossip_dir = gossip_dir
        self.node_name = node_name
        self.socket_path = socket_path
        self.socket_groups = socket_groups
        self.require_seat = require_seat
        self.seat_checker = seat_checker
        self._broker_socket = None
        self.last_gossip = None
        self.last_retention = None
        self.errors = []  # the last few phase failures, for operators
        self._ticks = 0
        self._stop = threading.Event()

    def _phase(self, name, fn):
        """Run one phase of the tick. Whatever it raises is journaled as
        `watch.error` in the system journal (and kept in self.errors);
        the phases behind it still run."""
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 — isolation is the point
            error = f"{type(e).__name__}: {e}"[:300]
            self.errors.append({"tick": self._ticks, "phase": name,
                                "error": error})
            del self.errors[:-50]
            try:
                self.manager.sysj.open()
                self.manager.sysj.append(WATCH_ERROR, {
                    "phase": name, "tick": self._ticks, "error": error})
            except Exception:  # noqa: BLE001 — say it somewhere
                print(f"[watch] phase {name!r} failed, and it could not "
                      f"be journaled: {error}", file=sys.stderr)
            return None

    def tick(self, now_ms=None):
        """One pass of the always-on OS. now_ms defaults to wall time —
        tests and demos pass a logical clock instead. Returns the phases
        that failed on this tick ([] when it ran clean)."""
        if now_ms is None:
            now_ms = int(time.time() * 1000)
        failed_before = len(self.errors)
        self._phase("schedules", lambda: self.schedules.tick(now_ms))
        self._phase("triggers:files", self.triggers.check_files)
        # journal triggers see the system journal since the last tick
        self._phase("triggers:journal", lambda: self.triggers.check_journal(
            self.manager.sysj.records))
        self._phase("drain", self.manager.run_all)
        self._ticks += 1
        if self.maintenance_every and \
                self._ticks % self.maintenance_every == 0:
            from auto import maintenance_cycle
            self._phase("maintenance", lambda: maintenance_cycle(
                self.manager.runs_dir, self.manager.registry))
            from retention import apply_retention
            self.last_retention = self._phase(
                "retention", lambda: apply_retention(
                    self.manager.runs_dir, self.manager.registry))
            if self.gossip_dir:
                from fleet import _gossip_cycle
                self.last_gossip = self._phase("gossip", lambda: _gossip_cycle(
                    self.manager.runs_dir, self.manager.registry,
                    self.gossip_dir,
                    self.node_name or os.path.basename(
                        self.manager.runs_dir.rstrip("/"))))
        return self.errors[failed_before:]

    def _start_socket(self):
        if self.socket_path and self._broker_socket is None:
            from broker_socket import BrokerSocketServer
            self._broker_socket = BrokerSocketServer(
                self.runs_dir, self.socket_path,
                allowed_groups=self.socket_groups,
                require_seat=self.require_seat,
                seat_checker=self.seat_checker,
            ).start()

    def _stop_socket(self):
        if self._broker_socket is not None:
            self._broker_socket.stop()
            self._broker_socket = None

    def run_forever(self, interval_s: float = 1.0):
        self._start_socket()
        try:
            while not self._stop.is_set():
                self.tick()
                self._stop.wait(interval_s)
        finally:
            self._stop_socket()

    def start(self):
        """Run the loop in a daemon thread."""
        thread = threading.Thread(target=self.run_forever, daemon=True)
        thread.start()
        return thread

    def stop(self, timeout: float = 5.0):
        self._stop.set()
        self._stop_socket()
        return self._stop.wait(timeout)
