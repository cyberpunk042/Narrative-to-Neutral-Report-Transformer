# Threads, processes and Python: what the daemon uses, and why

**The best for most servers: Python 3.14, and one worker process for each core but one.** `scripts/install_platform.sh --python 3.14 --apply` sets this up.

## The rule

Making a report **computes** all the time. Nearly everything else **waits**: for Redis, for a browser, for the next hour. The two need different things.

| Work | Kind | Runs in |
|---|---|---|
| Making reports, on an ordinary Python | computes | one **process** for each worker |
| Making reports, on a free-threaded Python without its lock | computes | one **thread** for each worker |
| Renewing the claim on a job, deleting old reports, answering HTTP | waits | **threads**, always |

An ordinary Python has a lock (the GIL), and only the thread that holds it can compute. Two threads that both compute take turns and get in each other's way. Two processes have a lock each. A free-threaded ("unlocked") Python has none, so there threads are enough, and they share most of their memory.

## Measured

On 26 December 2026 with `scripts/bench_workers.py`: the real daemon with Redis, 38 test narratives of 100 to 400 words, over and over. The computer has 4 cores of an Intel Xeon at 2.1 GHz. All reports were compared with the ones that the Engine makes one at a time: **none differed, in any line of this table.**

| Python | Workers | Reports a minute | Memory |
|---|---|---|---|
| 3.11 | 3 threads (the way of 0.14.0) | 85 | 266 MB |
| 3.11 | 1 process | 151 | 279 MB |
| 3.11 | 4 processes | 559 | 959 MB |
| **3.14** | 1 process | 245 | 280 MB |
| **3.14** | **3 processes** | **692** | 739 MB |
| **3.14** | 4 processes | 878 | 966 MB |
| 3.14 unlocked | 3 threads | 616 | 430 MB |
| 3.14 unlocked | 4 threads | 761 | 492 MB |

- **More workers than cores bring nothing.** Six processes on these four cores made no more than four did.
- **One core is left free** by the installer, for Redis, the web app and everything else on the computer. It writes at most 8 workers. More is your choice.
- **A single report does not get faster with more workers.** It does with Python 3.14.

## Which one to take

| | `--python 3.14` | `--python 3.14t` (unlocked) |
|---|---|---|
| Speed | the fastest | 10 to 15% less |
| Memory for each worker | about 240 MB | about 60 MB, and 250 MB once |
| Installation | seconds | about ten minutes and a C++ compiler: spaCy and its thinc have no ready package for it |
| If a library crashes | one worker is replaced, the others go on | the whole daemon starts again |
| Do the libraries support it? | yes | spaCy and thinc do not say so. Python must be told to leave the lock off (`PYTHON_GIL=0`; the installer does it). Each thread gets a language model of its own, because spaCy's caches rely on the lock |

**Take 3.14 unless memory is short.** The unlocked one passed our comparisons, but the makers of the libraries do not promise it yet.

## Settings

```toml
[queue]
workers = 7
pool = "auto"   # "processes", "threads", or "auto": what suits this Python
```

`fr serve` says at its start what it took: `serving on … with 7 worker(s), as processes`.

**After an update from 0.14.0 or earlier,** the settings still say `workers = 2`, because the installer never changes them. Set it to your cores less one.

## If a worker is killed

If the system runs out of memory, or a library crashes, the daemon starts a new worker after three seconds. The report that was being made goes back to the queue after half a minute. A text that ends its worker three times is given up with the status `failed`, so that it cannot stop all the others.

## Measure your own

It starts daemons of its own. Give it a Redis database that nothing else uses, because it empties the queue in there:

```bash
REDIS_URL=redis://127.0.0.1:6379/9 python scripts/bench_workers.py
```

```bash
REDIS_URL=redis://127.0.0.1:6379/9 python scripts/bench_workers.py processes:7 processes:8
```
