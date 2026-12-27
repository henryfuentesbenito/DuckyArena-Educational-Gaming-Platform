// node --test quiz_games/test_p8_v24.cjs (no npm dependencies)
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const dir = path.join(__dirname, "static/quiz_games/p8");
const source = fs.readFileSync(path.join(dir, "arena.js"), "utf8");

function harness(reduce = true) {
  const elements = {},
    played = [],
    assets = [];
  const noop = () => {};
  const el = (id) =>
    (elements[id] ??= {
      children: [],
      getBoundingClientRect: () => ({ width: 0 }),
      dataset: { audio: "" },
      valueAsNumber: 60,
      classList: { toggle: noop, remove: noop },
      setAttribute: noop,
      addEventListener: noop,
      querySelectorAll: () => [],
      querySelector: () => null,
      replaceChildren: noop,
      append: noop,
    });
  const doc = { getElementById: el, addEventListener: noop, querySelector: () => null };
  const param = { setValueAtTime: noop, setTargetAtTime: noop, exponentialRampToValueAtTime: noop };
  class AudioContext {
    state = "running";
    currentTime = 0;
    createGain() {
      return { connect: () => this.createGain(), gain: param };
    }
    createDynamicsCompressor() {
      return this.createGain();
    }
    createOscillator() {
      const o = {
        frequency: { ...param, setValueAtTime: (hz) => (o.hz = hz) },
        connect: () => this.createGain(),
        start: () => played.push(o.hz),
        stop: noop,
      };
      return o;
    }
  }
  const window = {};
  vm.runInNewContext(source, {
    document: doc,
    window,
    AudioContext,
    innerHeight: 768,
    innerWidth: 1366,
    localStorage: { getItem: () => null, setItem: noop },
    matchMedia: () => ({ matches: reduce, addEventListener: noop }),
    fetch: async (url) => {
      assets.push(url);
      throw Error("Offline");
    },
  });
  const enable = () => {
    el("audioP8").onclick();
    played.length = 0;
  };
  return { arena: window.P8Arena, el, doc, played, assets, enable };
}

test("muted by default, bundled assets exist, system preference wins", () => {
  const { arena, assets, enable, el } = harness();
  assert.equal(assets.length, 0);
  assert.equal(arena.motion(), false);
  assert.equal(el("motionP8").disabled, true);
  enable();
  assert.equal(new Set(assets).size, 12);
  for (const clip of ["open", "right", "wrong", "applause"])
    assert.ok(assets.includes(clip + ".mp3"));
  for (const name of assets) assert.ok(fs.statSync(path.join(dir, "audio", name)).size > 500);
});

test("no double impact on first read, refresh or expired event", () => {
  const { arena, played, enable } = harness();
  enable();
  const open = { state: "OPEN", member: 1, tactics: [], elapsed_ms: 1100 };
  const event = {
    ...open,
    tactics: [{ actor: 2, target: 1, code: "shop_smoke_screen", at_ms: 1000 }],
  };
  const art = { shop_smoke_screen: "smoke" };
  arena.present(event, null, true, art);
  arena.present(event, event, false, art);
  arena.present({ ...event, elapsed_ms: 5000 }, open, false, art);
  assert.equal(played.length, 0);
  arena.present(event, open, false, art);
  assert.ok(played.length > 0);
  played.length = 0;
  arena.present(event, event, false, art);
  assert.equal(played.length, 0);
});

test("timer resync and hidden pages do not repeat sound", () => {
  const { arena, played, enable, doc } = harness();
  enable();
  [5100, 4900, 4890, 5100, 4800].forEach(arena.seconds);
  assert.deepEqual(
    played.filter((v) => v === 790),
    [790],
  );
  doc.hidden = true;
  arena.seconds(3100);
  doc.hidden = false;
  arena.seconds(3090);
  assert.equal(played.length, 2);
  arena.seconds(800);
  assert.ok(played.includes(1040));
});

test("reward cue only on confirmed settlement and never on history load", () => {
  const { arena, played, enable } = harness();
  enable();
  const pending = {
    state: "FINISHED",
    players: [{ id: 1, score: 740 }],
    member: 1,
    hits: 1,
    settlement: "PENDING",
  };
  const paid = { ...pending, settlement: "APPLIED" };
  arena.present(paid, null, true, {});
  arena.present(pending, { state: "OPEN" }, true, {});
  played.length = 0;
  arena.present(pending, pending, false, {});
  assert.equal(played.length, 0);
  arena.present(paid, pending, false, {});
  arena.present(paid, paid, false, {});
  assert.deepEqual(
    played.filter((v) => v === 1080),
    [1080],
  );
});

test("silent history even if the worker completes settlement after opening", () => {
  const { arena, played, enable } = harness();
  enable();
  const first = {
    state: "FINISHED",
    players: [{ id: 2, score: 200 }],
    member: 2,
    hits: 1,
    settlement: "PENDING",
  };
  arena.present(first, null, true, {});
  arena.present({ ...first, settlement: "APPLIED" }, first, false, {});
  assert.deepEqual(played, []);
});

test("victory follows server rank, excludes zero scores and is not replayed", () => {
  for (const [member, score, win] of [
    [1, 500, true],
    [2, 500, false],
    [1, 0, false],
    [undefined, 500, true],
  ]) {
    const { arena, played, enable } = harness();
    enable();
    const end = {
      state: "FINISHED",
      players: [
        { id: 1, score },
        { id: 2, score },
      ],
      member,
    };
    arena.present(end, { state: "OPEN" }, true, {});
    assert.equal(played.includes(410), win);
    assert.equal(played.includes(640), !win);
    played.length = 0;
    arena.present(end, end, false, {});
    assert.deepEqual(played, []);
  }
});
