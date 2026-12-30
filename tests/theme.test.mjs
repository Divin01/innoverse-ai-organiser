import assert from "node:assert/strict";
import test from "node:test";
import { isDark, switchTheme, themeKey, themeScript } from "../lib/theme.ts";

test("automatic is dark from 18:00 to 08:00 and follows a dark device", () => {
  const dark = Array.from({ length: 24 }, (_, hour) => hour).filter(hour => isDark("auto", hour, false));
  assert.deepEqual(dark, [0, 1, 2, 3, 4, 5, 6, 7, 18, 19, 20, 21, 22, 23]);
  assert.ok(isDark("auto", 12, true));
  // A choice in the app wins over the time and the device.
  assert.ok(isDark("dark", 12, false) && !isDark("light", 23, true));
});

test("switching back returns to automatic", () => {
  assert.equal(switchTheme("auto", 12, false), "dark");
  assert.equal(switchTheme("dark", 12, false), "auto");
  assert.equal(switchTheme("auto", 20, false), "light");
  assert.equal(switchTheme("light", 20, false), "auto");
  assert.equal(switchTheme("light", 12, true), "auto");
});

test("the page opens in the same theme", () => {
  for (const [saved, hour, device] of [[null, 12, false], [null, 7, false], [null, 18, false], ["auto", 12, true], ["light", 23, true], ["dark", 12, false]]) {
    const dataset = {};
    new Function("localStorage", "Date", "matchMedia", "document", themeScript)(
      { getItem: key => key === themeKey ? saved : null }, class { getHours() { return hour; } }, () => ({ matches: device }), { documentElement: { dataset } });
    assert.equal(dataset.theme, isDark(saved ?? "auto", hour, device) ? "dark" : "light");
  }
});
