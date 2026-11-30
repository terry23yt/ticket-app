"""Порівняння 1 і N потоків: S = T1/Tn. python benchmark.py [N_квитків] [потоків]"""
import sys, time
from concurrent.futures import ThreadPoolExecutor
from repository import Repository


def run(n_tickets, workers):
    repo = Repository(); repo.add_venue("Арена", n_tickets)
    ev = repo.add_event("Concert", "Тест", "Арена", "2099-01-01 19:00", 120, 500)
    t0 = time.perf_counter()
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(lambda s: ev.sell(s, f"b{s}"), range(1, n_tickets + 1)))
    assert len(ev.tickets) == n_tickets
    return time.perf_counter() - t0


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    w = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    t1, tn = run(n, 1), run(n, w)
    print(f"T1={t1:.3f}s  T{w}={tn:.3f}s  S=T1/Tn={t1 / tn:.2f}")
