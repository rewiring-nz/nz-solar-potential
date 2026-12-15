"use strict";
const N = typeof require === "function" ? require("../map_navigation.js") : globalThis.MapNavigation;
function assert(value, message) { if (!value) throw new Error(message); }
const stored = {};
const storage = { setItem: (key, value) => { stored[key] = value; } };
let replaced;
const fakeHistory = { replaceState: (_state, _title, url) => { replaced = url; } };
const fakeLocation = { hostname: "127.0.0.1", pathname: "/rooftop-solar.html",
  search: "?mapbbox=1,2,3,4", hash: "#token=test-token_abc" };
assert(N.capturePipelineToken(fakeLocation, storage, fakeHistory), "local token not captured");
assert(stored.pipelineToken === "test-token_abc" && replaced === "/rooftop-solar.html?mapbbox=1,2,3,4",
  "token not stored or fragment not removed");
assert(N.capturePipelineToken({ ...fakeLocation, pathname: "/build-maps.html", hash: "#token=new-token" },
  storage, fakeHistory), "Build data token not captured");
assert(stored.pipelineToken === "new-token" && replaced === "/build-maps.html?mapbbox=1,2,3,4",
  "new server token did not replace the shared session");
for (const other of [
  { ...fakeLocation, hostname: "example.org" },
  { ...fakeLocation, pathname: "/local-releases/x/rooftop-solar.html" },
  { ...fakeLocation, hash: "#status" },
  { ...fakeLocation, hash: "#token=bad&other=x" },
]) {
  stored.pipelineToken = "unchanged";
  replaced = null;
  assert(!N.capturePipelineToken(other, storage, fakeHistory), "unexpected token captured");
  assert(stored.pipelineToken === "unchanged" && replaced === null, "unrelated page or fragment modified");
}
replaced = null;
try {
  N.capturePipelineToken(fakeLocation, { setItem() { throw new Error("blocked"); } }, fakeHistory);
  throw new Error("storage failure not surfaced");
} catch (error) {
  assert(error.message === "blocked", "unexpected storage error");
  assert(replaced === "/rooftop-solar.html?mapbbox=1,2,3,4", "token left in address after storage failure");
}
const map = {
  getBounds: () => ({ getWest: () => 172.68, getSouth: () => -43.52,
    getEast: () => 172.71, getNorth: () => -43.50 }),
  getBearing: () => 0, getPitch: () => 0,
  getCenter: () => ({ lng: 172.695, lat: -43.51 }), getZoom: () => 14,
};
const href = N.linkFor("http://localhost:8765/rooftop-solar.html?location=queenstown", map, "local");
const view = N.viewFromURL(href);
assert(JSON.stringify(view.bounds) === "[[172.68,-43.52],[172.71,-43.5]]", "extent lost");
assert(view.fitBoundsOptions.padding === 0, "unexpected map padding");
assert(new URL(href).searchParams.get("data") === "local", "local source lost");
assert(new URL(href).searchParams.get("location") === "queenstown", "existing query lost");
assert(!href.includes("token"), "authentication leaked into navigation");
const back = N.linkFor("http://localhost:8765/build-maps.html", map);
assert(JSON.stringify(N.viewFromURL(back)) === JSON.stringify(view), "return navigation changed extent");
assert(N.viewFromURL("https://example.org/rooftop-solar.html?lat=-43&lng=172") === null,
  "existing coordinate links overridden");
for (const value of ["1,2,3", "1,2,0,3", "1,-100,2,3", "no,2,3,4"]) {
  assert(N.viewFromURL("https://example.org/?mapbbox=" + value) === null, "bad bounds accepted");
}
const site = { dataBase: "https://storage.googleapis.com/tiles/v85/", dataVersion: "85" };
const local = N.dataSettings(site, href, 12345);
assert(local.local && local.base === "http://localhost:8765/" && local.version === "12345",
  "local map still uses published data or stale version");
for (const url of ["https://example.org/rooftop-solar.html?data=local",
  "http://localhost:8765/local-releases/release/site/rooftop-solar.html",
  "http://localhost:8765/rooftop-solar.html?data=published"]) {
  const settings = N.dataSettings(site, url);
  assert(!settings.local && settings.base === site.dataBase && settings.version === "85",
    "configured deployment changed");
}
let callback;
const link = { href: "http://localhost:8765/rooftop-solar.html", addEventListener() {} };
N.bindLinks({ ...map, on: (event, fn) => { assert(event === "moveend", "wrong event"); callback = fn; } },
  [link], () => "local");
callback();
assert(new URL(link.href).searchParams.get("mapbbox") === "172.68,-43.52,172.71,-43.5",
  "link did not update");
const unchanged = { href: "http://localhost:8765/build-maps.html", addEventListener() {} };
let zoom = 14;
const update = N.bindLinks({ ...map, getZoom: () => zoom, on() {} }, [unchanged], null,
  "http://localhost:8765/rooftop-solar.html?mapbbox=172.69,-43.515,172.70,-43.505");
assert(new URL(unchanged.href).searchParams.get("mapbbox") === "172.69,-43.515,172.7,-43.505",
  "unchanged map accumulated viewport margins");
zoom = 15;
update();
assert(new URL(unchanged.href).searchParams.get("mapbbox") === "172.68,-43.52,172.71,-43.5",
  "moved map retained stale incoming bounds");
// Drawing resolution: capped on tablets and phones, untouched on laptops.
const page = "https://example.org/rooftop-solar.html";
for (const [device, want, what] of [
  [{ dpr: 2, coarse: true, shortSide: 924 }, 1.5, "13-inch tablet"],
  [{ dpr: 2, coarse: true, shortSide: 820 }, 1.5, "11-inch tablet"],
  [{ dpr: 3, coarse: true, shortSide: 390 }, 2, "phone"],
  [{ dpr: 2.625, coarse: true, shortSide: 412 }, 2, "Android phone"],
  [{ dpr: 2, coarse: false, shortSide: 900 }, 2, "retina laptop"],
  [{ dpr: 1, coarse: false, shortSide: 1080 }, 1, "desktop monitor"],
  [{ dpr: 1.25, coarse: true, shortSide: 800 }, 1.25, "low-density touch screen"],
  [{ dpr: 3, coarse: false, shortSide: 1200 }, 2, "dense desktop screen"],
  [{ dpr: undefined, coarse: false, shortSide: 800 }, 1, "no reported ratio"],
]) {
  assert(N.pixelRatio(device, page) === want, `wrong drawing resolution for a ${what}`);
}
assert(N.pixelRatio({ dpr: 3, coarse: true, shortSide: 900 }, page + "?quality=full") === 3,
  "?quality=full did not draw every device pixel");
assert(N.pixelRatio({ dpr: 3, coarse: true, shortSide: 900 }, page + "?quality=fast") === 1.5,
  "an unknown quality value lifted the cap");
console.log("map navigation tests passed");
globalThis.mapNavigationTestPassed = true;
