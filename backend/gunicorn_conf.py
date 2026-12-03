"""Gunicorn settings: keeps Prometheus metrics correct across worker processes."""
import glob
import os

bind = "0.0.0.0:8000"
workers = int(os.getenv("WEB_CONCURRENCY", "2"))
timeout = 60
accesslog = "-"
errorlog = "-"


def on_starting(server):
    # Start each container with an empty metrics directory so counters left
    # behind by dead PIDs from a previous run do not leak into this one.
    path = os.getenv("PROMETHEUS_MULTIPROC_DIR")
    if not path:
        return
    os.makedirs(path, exist_ok=True)
    for stale in glob.glob(os.path.join(path, "*.db")):
        try:
            os.unlink(stale)
        except OSError:
            pass


def child_exit(server, worker):
    if os.getenv("PROMETHEUS_MULTIPROC_DIR"):
        from prometheus_client import multiprocess
        multiprocess.mark_process_dead(worker.pid)
