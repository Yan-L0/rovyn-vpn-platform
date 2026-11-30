#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
# PostgreSQL writes directly to the panel's private tmpfs, never to host logs.
# Only publish a complete, valid result. Expire it in the reader on timer failure.
docker exec -i vpn-platform-api-1 python -c '
import asyncio, os, sys
import asyncpg
from sqlalchemy.engine import make_url

async def export():
    url = make_url(os.environ["DATABASE_URL"]).set(drivername="postgresql")
    conn = await asyncpg.connect(url.render_as_string(hide_password=False), timeout=5)
    try:
        async with conn.transaction(readonly=True):
            result = await conn.fetchval(sys.stdin.read(), timeout=5)
        sys.stdout.write(result)
    finally:
        await conn.close()

asyncio.run(export())' < directory.sql |
docker exec -i remnawave node -e '
  let input = "";
  process.stdin.setEncoding("utf8").on("data", part => input += part).on("end", () => {
    try {
      JSON.parse(input);
      const fs = require("node:fs");
      const path = "/dev/shm/rovyn-owners.json";
      const tmp = path + "." + process.pid;
      fs.writeFileSync(tmp, input, {mode: 0o600, flag: "wx"});
      fs.renameSync(tmp, path);
    } catch { process.exitCode = 1; }
  });'
