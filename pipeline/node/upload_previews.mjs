#!/usr/bin/env node
// Upload the MP3 previews to Vercel Blob - one request per file, a few in parallel.
//
//   BLOB_READ_WRITE_TOKEN=... node pipeline/node/upload_previews.mjs data/library/previews
//
// Resumable: finished files are listed in <dir>/.uploaded and skipped next time.
import { put } from "@vercel/blob";
import { readFile, readdir, appendFile } from "node:fs/promises";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

const dir = process.argv[2];
if (!dir) { console.error("usage: upload_previews.mjs <previews-dir>"); process.exit(2); }
const token = process.env.BLOB_READ_WRITE_TOKEN;
if (!token) { console.error("BLOB_READ_WRITE_TOKEN is not set"); process.exit(2); }

const manifest = path.join(dir, ".uploaded");
const done = new Set(existsSync(manifest) ? readFileSync(manifest, "utf8").split("\n").filter(Boolean) : []);
const files = (await readdir(dir)).filter((f) => f.endsWith(".mp3")).sort();
const todo = files.filter((f) => !done.has(f));
console.log(`${files.length} previews, ${done.size} already uploaded, ${todo.length} to go`);

const JOBS = Number(process.env.JOBS ?? 6);
let finished = 0, failed = 0, bytes = 0, baseUrl = null;
const t0 = Date.now();

async function uploadOne(name) {
  const body = await readFile(path.join(dir, name));
  for (let attempt = 1; attempt <= 5; attempt++) {
    try {
      const res = await put(`previews/${name}`, body, {
        access: "public", token, contentType: "audio/mpeg", addRandomSuffix: false,
        allowOverwrite: true, cacheControlMaxAge: 31536000, multipart: false,
      });
      baseUrl ??= res.url.slice(0, res.url.lastIndexOf("/"));
      await appendFile(manifest, name + "\n");
      bytes += body.length;
      return true;
    } catch (err) {
      if (attempt === 5) { console.error(`FAILED ${name}: ${err?.message ?? err}`); return false; }
      await new Promise((r) => setTimeout(r, attempt * 2000));
    }
  }
}

let next = 0;
await Promise.all(Array.from({ length: JOBS }, async () => {
  while (next < todo.length) {
    const name = todo[next++];
    (await uploadOne(name)) ? finished++ : failed++;
    if ((finished + failed) % 25 === 0 || finished + failed === todo.length) {
      const s = (Date.now() - t0) / 1000;
      console.log(`  ${finished + failed}/${todo.length}  ${(bytes / 1e6).toFixed(1)} MB  ${(bytes / 1e3 / s).toFixed(0)} KB/s`);
    }
  }
}));
console.log(`uploaded ${finished}, failed ${failed}${baseUrl ? `, base URL ${baseUrl}` : ""}`);
process.exit(failed ? 1 : 0);
