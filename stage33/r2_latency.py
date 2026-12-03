"""PAPER-only load test and independent public WebSocket receive tap."""
import argparse
import asyncio
import json
from pathlib import Path
import sqlite3
import time

from r2_capture import Metrics, pipeline, sockets


async def direct(seconds):
    stats = Metrics()
    try:
        await sockets(seconds,None,stats,tap=True)
    finally:
        stats.emit("direct",final=True)


async def load(path,rate,seconds):
    if path.exists():
        raise FileExistsError(path)
    total=rate*seconds
    async def inject(accept,stats):
        begin=time.monotonic()
        for i in range(total):
            if i%10==0:
                await asyncio.sleep(max(0,begin+i/rate-time.monotonic()))
            at=time.time_ns()//1_000_000
            s=("BTCUSDT","ETHUSDT")[i%2]
            row=dict(e="bookTicker",s=s,T=at,E=at,u=i,b="100",a="101",B="20",A="20")
            accept(at,time.perf_counter_ns(),json.dumps(dict(data=row)))
    begin=time.monotonic()
    await pipeline(path,inject,mode="synthetic")
    elapsed=time.monotonic()-begin
    with sqlite3.connect(path) as db:
        count,min_id,max_id=db.execute("select count(*),min(id),max(id) from events").fetchone()
        assert (count,min_id,max_id)==(total,1,total)
        assert db.execute("pragma integrity_check").fetchone()==("ok",)
        assert not db.execute("select 1 from events a join events b on b.id=a.id+1 where b.received<a.received limit 1").fetchone()
    result=dict(type="r2_load_result",expected=total,written=count,offered_per_second=rate,
                sustained_per_second=count/elapsed,elapsed_seconds=elapsed,integrity="ok")
    print(json.dumps(result),flush=True)
    if count/elapsed<2500:
        raise SystemExit("Sustained rate below 2500 events/s")


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("mode",choices=("direct","load"))
    cli.add_argument("--seconds",type=int,required=True)
    cli.add_argument("--feed",type=Path)
    cli.add_argument("--rate",type=int,default=2750)
    a=cli.parse_args()
    if a.seconds<=0 or (a.mode=="load" and (a.feed is None or a.rate<2500)):
        cli.error("positive duration; load requires --feed and at least 2500 events/s")
    asyncio.run(direct(a.seconds) if a.mode=="direct" else load(a.feed,a.rate,a.seconds))
