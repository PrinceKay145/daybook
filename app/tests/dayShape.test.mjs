// From app/ with Node 22: node --experimental-strip-types --test tests/dayShape.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { dayShapeProblem } from "../src/lib/dayShape.ts";

test("touching blocks can cover the day across midnight", () => {
  assert.equal(dayShapeProblem([
    { block: "Night", start: "23:00", end: "07:00" },
    { block: "Morning", start: "07:00", end: "12:00" },
    { block: "Afternoon", start: "12:00", end: "23:00" },
  ]), null);
});

test("overlap messages name the first pair in input order, even across midnight", () => {
  const blocks = [
    { block: "Night", start: "23:00", end: "07:00" },
    { block: "Day", start: "08:00", end: "12:00" },
    { block: "Tea", start: "09:00", end: "09:15" },
    { block: "Run", start: "06:30", end: "07:30" },
    { block: "Read", start: "00:00", end: "00:30" },
  ];
  assert.equal(dayShapeProblem([blocks[0], blocks[3]]), "“Night” and “Run” overlap.");
  assert.equal(dayShapeProblem(blocks), "“Night” and “Run” overlap.");
  assert.equal(dayShapeProblem([...blocks, { block: "", start: "", end: "" }]), "Every block needs a name.");
});
