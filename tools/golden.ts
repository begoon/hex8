// Regenerates tests/golden/*.txt from the rk86-js TypeScript decoder (the reference).
// Usage: bun tools/golden.ts ../rk86-js
import { readFileSync, writeFileSync } from "node:fs";

const root = (await import("node:path")).resolve(process.argv[2] ?? "../rk86-js");
const { decode } = await import(`${root}/src/lib/hexview/decode.ts`);
const { operandPreview } = await import(`${root}/src/lib/hexview/listing.ts`);

// Deterministic pseudo-random bytes exercise every opcode and prefix.
let seed = 12345;
const random = Array.from({ length: 8192 }, () => (seed = (seed * 1103515245 + 12345) & 0x7fffffff) >> 16 & 0xff);
const tennis = readFileSync("tests/files/TENNIS.RK").subarray(4, 4 + 0x800);
const data = Uint8Array.from([...tennis, ...random]);
const base = 0x4000;
writeFileSync("tests/golden/input.bin", data);

for (const cpu of ["8080", "Z80", "6502", "6800"]) {
    const file = { cpu, bytes: data, offset: 0, base, encoding: "RK", mode: "Disassembly", regions: [] };
    const lines: string[] = [];
    for (let pos = 0; pos < data.length;) {
        const { length, tokens } = decode(cpu, data, pos, base + pos, data.length);
        const preview = operandPreview(file, data.length, tokens).text;
        lines.push(`${(base + pos).toString(16).toUpperCase().padStart(4, "0")} ${length} ${tokens.map((t: any) => t.text).join("")}${preview ? " " + preview : ""}`);
        pos += length;
    }
    writeFileSync(`tests/golden/${cpu}.txt`, lines.join("\n") + "\n");
}
