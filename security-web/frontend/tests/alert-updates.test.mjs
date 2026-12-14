import test from "node:test";
import assert from "node:assert/strict";
import { createAlertTracker } from "../src/alertUpdates.ts";
const report = (watermark, count = 1) => ({
  watermark,
  count,
  severity: 1,
  items: [{ id: watermark, severity: 1 }],
});
test("silent baseline, exactly once, out-of-order responses and missing/error reports", () => {
  const t = createAlertTracker();
  assert.equal(t.accept(report(12)), null);
  assert.equal(t.accept(report(12)), null);
  assert.equal(t.accept(undefined), null);
  assert.equal(t.accept(report(15)).watermark, 15);
  assert.equal(t.accept(report(14)), null);
  assert.equal(t.accept(report(15)), null);
  assert.equal(t.cursor(), 15);
});
test("cursor survives filter/navigation changes; reset makes next login silent", () => {
  const t = createAlertTracker();
  t.accept(report(100));
  assert.equal(t.accept(report(100)), null);
  assert.equal(t.accept(report(130, 30)).count, 30);
  t.reset();
  assert.equal(t.cursor(), null);
  assert.equal(t.accept(report(150)), null);
});

test("auto-block drilldown preserves both exact server instants and accepts the actions alias", async () => {
  const { autoBlockWindow, readView } = await import("../src/activity.ts");
  const bounds = { from: "2026-12-07T15:37:11.000021+00:00", to: "2026-12-14T15:37:11.000021+00:00" };
  const route = readView("#/actions?" + autoBlockWindow(bounds));
  assert.equal(route.view, "audit");
  assert.deepEqual(Object.fromEntries(route.filters), bounds);
});
