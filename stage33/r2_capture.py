"""Bounded public-feed intake with a dedicated SQLite thread and interval metrics."""
import asyncio
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import time

QUEUE_LIMIT = 8192
BATCH_LIMIT = 256
BATCH_WAIT = .025
INSERT = "INSERT INTO events(received,kind,symbol,body) VALUES (?,?,?,?)"
ROUTES = (("public", "bookTicker"), ("market", "aggTrade"))


class Metrics:
    def __init__(self):
        self.started = time.monotonic()
        self.cpu = time.process_time()
        self.samples = defaultdict(Counter)
        self.counts = Counter()
        self.high = 0

    def sample(self, key, ms):
        self.samples[key][int(ms)] += 1

    def emit(self, mode, queued=0, final=False):
        now = time.monotonic()
        elapsed = now - self.started
        if elapsed < 10 and not final:
            return
        def percentiles(counts):
            bounds = [.5, .95, .99, 1.]
            done = {}
            n = sum(counts.values())
            so_far = 0
            for value, count in sorted(counts.items()):
                so_far += count
                while bounds and so_far >= bounds[0] * n:
                    done[f"p{int(bounds.pop(0)*100)}"] = value
            return dict(n=n, **done)
        cpu = time.process_time()
        row = dict(type="r2_capture_metrics", mode=mode, utc_ms=time.time_ns()//1_000_000,
                   seconds=elapsed, cpu_pct=100*(cpu-self.cpu)/max(.001,elapsed),
                   queue=queued, queue_peak=self.high, final=final,
                   counts=dict(self.counts), ms={k:percentiles(v) for k,v in self.samples.items()})
        print(json.dumps(row), flush=True)
        self.__init__()


async def pipeline(path, producer, *, mode="optimized"):
    from continuous import database, normalize

    loop = asyncio.get_running_loop()
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="r2-sqlite")
    queue = asyncio.Queue(QUEUE_LIMIT)
    stats = Metrics()
    finished = asyncio.Event()
    overflow = None
    overloaded = False
    db = None

    def write(batch):
        rows, lags = [], []
        began = time.perf_counter_ns()
        for at, arrived, raw in batch:
            if isinstance(raw, tuple):
                rows.append((at, *raw))
                continue
            data = json.loads(raw)["data"]
            event = normalize(data, at)
            if event:
                rows.append(event)
                lags.append((event[1], event[2], at-int(data["T"]), at-int(data["E"]),
                             (began-arrived)/1e6))
        decoded = time.perf_counter_ns()
        if rows and db is not None:
            with db:
                db.executemany(INSERT, rows)
        saved = time.perf_counter_ns()
        return len(rows), lags, (decoded-began)/1e6, (saved-decoded)/1e6

    def accept(at, arrived, raw):
        nonlocal overflow, overloaded
        if overloaded:
            stats.counts["queue_overflow"] += 1
            raise RuntimeError("R2 intake already stopped")
        item = at, arrived, raw
        try:
            queue.put_nowait(item)
        except asyncio.QueueFull as error:
            if not overloaded:
                overflow = item
                overloaded = True
            stats.counts["queue_overflow"] += 1
            raise RuntimeError("R2 intake overflow; feed is incomplete") from error
        stats.high = max(stats.high, queue.qsize())

    async def writer():
        while not finished.is_set() or not queue.empty():
            try:
                batch = [await asyncio.wait_for(queue.get(), BATCH_WAIT)]
            except asyncio.TimeoutError:
                stats.emit(mode, queue.qsize())
                continue
            until = loop.time() + BATCH_WAIT
            while len(batch) < BATCH_LIMIT:
                try:
                    if not queue.empty():
                        batch.append(queue.get_nowait())
                    elif not finished.is_set() and (remaining := until-loop.time()) > 0:
                        batch.append(await asyncio.wait_for(queue.get(), remaining))
                    else:
                        break
                except asyncio.TimeoutError:
                    break
            count, lags, decode, commit = await loop.run_in_executor(executor, write, batch)
            stats.counts["rows"] += count
            stats.counts["batches"] += 1
            stats.sample("decode_batch", decode)
            stats.sample("commit_batch", commit)
            for kind,symbol,age,dispatch,wait in lags:
                stats.sample(f"{kind}/{symbol}/transaction_to_receive",age)
                stats.sample(f"{kind}/{symbol}/exchange_to_receive",dispatch)
                stats.sample("queue_wait",wait)
            stats.emit(mode, queue.qsize())

    try:
        if path is not None:
            db = await loop.run_in_executor(executor, database, path)
        async def receive():
            try:
                await producer(accept, stats)
            finally:
                finished.set()
        incoming, outgoing = asyncio.create_task(receive()), asyncio.create_task(writer())
        await asyncio.wait((incoming,outgoing),return_when=asyncio.FIRST_COMPLETED)
        if outgoing.done() and outgoing.exception():
            incoming.cancel()
            await asyncio.gather(incoming,return_exceptions=True)
            raise outgoing.exception()
        await outgoing
        if overflow:
            at, arrived, raw = overflow
            gap = (at, arrived, ("gap",None,json.dumps(dict(reason="capture_queue_overflow",
                                    dropped_or_unread=True))))
            await loop.run_in_executor(executor,write,[overflow,gap])
        await incoming
    finally:
        stats.emit(mode,queue.qsize(),final=True)
        if db is not None:
            await loop.run_in_executor(executor, db.close)
        executor.shutdown()


async def sockets(seconds, accept, stats, *, tap=False, ws_queue=64):
    from continuous import URL, SYMBOLS
    from websockets.asyncio.client import connect
    from websockets.exceptions import WebSocketException
    loop = asyncio.get_running_loop()
    deadline = loop.time()+seconds

    async def receive(route, stream):
        names = "/".join(s.lower()+"@"+stream for s in SYMBOLS)
        while loop.time()<deadline:
            try:
                async with connect(f"{URL}/{route}/stream?streams={names}", open_timeout=8,
                                   close_timeout=1, max_queue=ws_queue) as socket:
                    if not tap:
                        accept(time.time_ns()//1_000_000,time.perf_counter_ns(),
                               ("connected",None,json.dumps({"stream":stream})))
                    while loop.time()<deadline:
                        raw = await asyncio.wait_for(socket.recv(),min(10,max(.01,deadline-loop.time())))
                        at, monotonic = time.time_ns()//1_000_000,time.perf_counter_ns()
                        if tap:
                            x = json.loads(raw)["data"]
                            kind = "quote" if stream == "bookTicker" else "trade"
                            stats.sample(f"{kind}/{x['s']}/transaction_to_receive",at-int(x["T"]))
                            stats.sample(f"{kind}/{x['s']}/exchange_to_receive",at-int(x["E"]))
                            stats.counts["rows"] += 1
                            stats.emit("direct")
                        else:
                            accept(at,monotonic,raw)
            except (OSError, asyncio.TimeoutError, WebSocketException) as error:
                if loop.time()>=deadline:
                    return
                stats.counts["reconnect"] += 1
                if not tap:
                    accept(time.time_ns()//1_000_000,time.perf_counter_ns(),
                           ("gap",None,json.dumps(dict(stream=stream,error=str(error),
                                                       type=type(error).__name__))))
                await asyncio.sleep(1)

    # Keep both consumers under structured cancellation if either fails.
    async with asyncio.TaskGroup() as group:
        for route, stream in ROUTES:
            group.create_task(receive(route,stream))


async def capture(path, seconds):
    async def input_stream(accept, stats):
        await sockets(seconds,accept,stats)
    await pipeline(path,input_stream)
