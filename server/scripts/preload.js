// Puts the two public-domain manuals into the app, so visitors can ask questions without
// uploading anything first. Run it once:  npm run preload
//
// It uploads through the normal /api/documents route, exactly like the website does. Running it
// again changes nothing, because the same PDF is recognised. SERVER_URL picks another server.
import { readFile } from "node:fs/promises";

const SERVER_URL = (process.env.SERVER_URL || "http://localhost:5000").replace(/\/+$/, "");
const FOLDER = new URL("../../retrieval/data/manuals/", import.meta.url);
const MANUALS = [
  { filename: "nist_cybersecurity_framework_2.0.pdf", title: "NIST Cybersecurity Framework 2.0" },
  { filename: "nasa_systems_engineering_handbook.pdf", title: "NASA Systems Engineering Handbook" },
];

for (const { filename, title } of MANUALS) {
  console.log(`${title}: uploading (a big manual takes a minute or two)…`);
  try {
    const form = new FormData();
    form.append("file", new Blob([await readFile(new URL(filename, FOLDER))]), filename);
    form.append("title", title);
    const res = await fetch(`${SERVER_URL}/api/documents`, { method: "POST", body: form });
    const doc = await res.json();
    if (!res.ok) throw new Error(doc.error);
    console.log(doc.duplicate ? "  already there" : `  ready: ${doc.pageCount} pages, ${doc.chunkCount} chunks`);
  } catch (err) {
    // A missing file or a stopped server: say which manual failed and carry on with the next.
    console.error(`  failed: ${err.message}`);
    process.exitCode = 1;
  }
}
