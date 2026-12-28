import test from "node:test";
import assert from "node:assert/strict";
import { lifetime } from "../src/server/lifetime.mjs";
import { spawn } from "node:child_process";
import { once } from "node:events";

test("Heartbeat verlängert, Bye lässt Zeit zum Neuladen", () => {
  let t = 0;
  const life = lifetime(() => t);
  t = 119000;
  life.bye();
  t = 121000;
  assert.equal(life.expired(), false);
  life.pulse();
  t += 119999;
  assert.equal(life.expired(), false);
  t++;
  assert.equal(life.expired(), true);
});

test("Tray-Server prüft Herkunft und beendet sich sauber", {timeout: 15000}, async t => {
  const child = spawn(process.execPath, ["server.mjs"], {
    env: {...process.env, HOST:"127.0.0.1", PORT:"0", EXAMTRAINER_TRAY:"1"}
  });
  const exit = once(child, "exit");
  t.after(() => { if (child.exitCode === null) child.kill(); });
  const [chunk] = await once(child.stdout, "data");
  const url = chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+/)[0];
  assert.equal((await (await fetch(url+"/api/heartbeat")).json()).pid, child.pid);
  for (const path of ["/api/heartbeat","/api/bye"]) {
    for (const origin of ["https://example.invalid",url]) {
      const res = await fetch(url+path,{method:"POST",headers:{origin}});
      assert.equal(res.status, origin===url ? 204 : 403);
    }
  }
  child.stdin.end("stop\n");
  assert.equal((await exit)[0],0);
});
