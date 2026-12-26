const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const { basename } = require("node:path");
const childProcess = require("node:child_process");

test("checking one CLI never probes the other or accepts a path from the renderer", async (t) => {
  const commands = [];
  t.mock.method(childProcess, "execFile", (binary, args, options, done) => {
    commands.push([basename(binary), ...args]);
    done(null, args[0] === "--version" ? "1.2.3" : '{"loggedIn":true}', "");
  });
  const cli = require("../electron/cli.cjs");
  t.mock.method(fs, "readdirSync", () => []);
  t.mock.method(fs, "accessSync", () => {});
  t.mock.method(fs, "statSync", () => ({ isFile: () => true }));

  await assert.rejects(cli.detect("../codex"), /Unsupported CLI/);
  assert.deepEqual(commands, []);
  assert.equal((await cli.detect("claude")).signedIn, true);
  assert.deepEqual(commands, [["claude", "--version"], ["claude", "auth", "status"]]);
  commands.length = 0;
  assert.equal((await cli.detect("codex")).signedIn, true);
  assert.deepEqual(commands, [["codex", "--version"], ["codex", "login", "status"]]);
});
