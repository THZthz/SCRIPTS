/**
 * Compare two dumps as "bags" of groups (order doesn't matter).
 * Group = 6 u32:
 *   u0,u1 kept as u32
 *   u2..u5 interpreted as float32 => (x0,y0,x1,y1)
 *
 * Floats compared with tolerance (abs + relative).
 *
 * Usage:
 *   const aGroups = parseDumpToGroups(rustText);
 *   const bGroups = parseDumpToGroups(cppText);
 *   const res = compareGroupBags(aGroups, bGroups, { absTol: 1e-4, relTol: 1e-6 });
 *   console.log(res.ok, res);
 */

function hexDumpToU32(text) {
  const hexes = text.match(/0x[0-9a-fA-F]{8}/g) ?? [];
  const out = new Uint32Array(hexes.length);
  for (let i = 0; i < hexes.length; i++) out[i] = (parseInt(hexes[i], 16) >>> 0);
  return out;
}

function u32ToF32(u) {
  const buf = new ArrayBuffer(4);
  const dv = new DataView(buf);
  dv.setUint32(0, u >>> 0, true);      // little-endian
  return dv.getFloat32(0, true);
}

function u32ToHex8(u) {
  return "0x" + (u >>> 0).toString(16).padStart(8, "0");
}

function parseU32ToGroups(u32) {
  if (u32.length % 6 !== 0) throw new Error(`Expected multiple of 6 u32, got ${u32.length}`);
  const groups = [];
  for (let i = 0; i < u32.length; i += 6) {
    groups.push({
      a: u32[i + 0] >>> 0,
      b: u32[i + 1] >>> 0,
      f: [
        u32ToF32(u32[i + 2]),
        u32ToF32(u32[i + 3]),
        u32ToF32(u32[i + 4]),
        u32ToF32(u32[i + 5]),
      ],
      raw: [
        u32[i + 0] >>> 0, u32[i + 1] >>> 0, u32[i + 2] >>> 0,
        u32[i + 3] >>> 0, u32[i + 4] >>> 0, u32[i + 5] >>> 0,
      ],
    });
  }
  return groups;
}

function parseDumpToGroups(text) {
  return parseU32ToGroups(hexDumpToU32(text));
}

// --- float comparison ---
function nearlyEqual(a, b, absTol, relTol) {
  if (Object.is(a, b)) return true; // handles +0/-0 and exact equals
  if (!Number.isFinite(a) || !Number.isFinite(b)) return false; // (NaN/Inf) treat strictly unequal
  const diff = Math.abs(a - b);
  if (diff <= absTol) return true;
  return diff <= relTol * Math.max(Math.abs(a), Math.abs(b));
}

function groupsEqual(g1, g2, { absTol, relTol, allowSwapPoints }) {
  if (g1.a !== g2.a || g1.b !== g2.b) return false;

  const f1 = g1.f, f2 = g2.f;

  const direct =
    nearlyEqual(f1[0], f2[0], absTol, relTol) &&
    nearlyEqual(f1[1], f2[1], absTol, relTol) &&
    nearlyEqual(f1[2], f2[2], absTol, relTol) &&
    nearlyEqual(f1[3], f2[3], absTol, relTol);

  if (direct) return true;

  // Optional: treat the two points as an unordered pair: (x0,y0)<->(x1,y1)
  if (allowSwapPoints) {
    const swapped =
      nearlyEqual(f1[0], f2[2], absTol, relTol) &&
      nearlyEqual(f1[1], f2[3], absTol, relTol) &&
      nearlyEqual(f1[2], f2[0], absTol, relTol) &&
      nearlyEqual(f1[3], f2[1], absTol, relTol);
    if (swapped) return true;
  }

  return false;
}

/**
 * Compare as multisets:
 * - order doesn't matter
 * - duplicates matter (bag/multiset)
 *
 * Returns { ok, missingFromB, extraInB }
 */
function compareGroupBags(aGroups, bGroups, opts = {}) {
  const options = {
    absTol: 1e-5,
    relTol: 1e-6,
    allowSwapPoints: false,
    ...opts,
  };

  const used = new Uint8Array(bGroups.length);
  const missingFromB = [];
  const matches = [];

  // Greedy matching is usually fine; if you have many near-identical groups,
  // we can upgrade to a bipartite matching later.
  for (let i = 0; i < aGroups.length; i++) {
    const ga = aGroups[i];
    let found = -1;
    for (let j = 0; j < bGroups.length; j++) {
      if (used[j]) continue;
      if (groupsEqual(ga, bGroups[j], options)) {
        found = j;
        break;
      }
    }
    if (found >= 0) {
      used[found] = 1;
      matches.push([i, found]);
    } else {
      missingFromB.push({ index: i, group: ga });
    }
  }

  const extraInB = [];
  for (let j = 0; j < bGroups.length; j++) {
    if (!used[j]) extraInB.push({ index: j, group: bGroups[j] });
  }

  return {
    ok: missingFromB.length === 0 && extraInB.length === 0,
    options,
    aCount: aGroups.length,
    bCount: bGroups.length,
    matches,
    missingFromB,
    extraInB,
  };
}

// Pretty printer for debugging diffs
function formatGroup(g) {
  const f = (n) => (Number.isFinite(n) ? n.toFixed(6).replace(/\.?0+$/, "") : String(n));
  return `a=${g.a}(${u32ToHex8(g.a)}), b=${g.b}(${u32ToHex8(g.b)}), ` +
         `p0=(${f(g.f[0])},${f(g.f[1])}) p1=(${f(g.f[2])},${f(g.f[3])})`;
}

// Example (with your pasted text blocks):
const rustText = `...`;
const cppText  = `...`;
const res = compareGroupBags(parseDumpToGroups(rustText), parseDumpToGroups(cppText), {
  absTol: 1e-4,
  relTol: 1e-6,
  allowSwapPoints: true, // set true if (p0,p1) order shouldn't matter inside a group
});
if (!res.ok) {
  console.log("Missing from B:", res.missingFromB.map(x => `${x.index}: ${formatGroup(x.group)}`).join("\n"));
  console.log("Extra in B:", res.extraInB.map(x => `${x.index}: ${formatGroup(x.group)}`).join("\n"));
}