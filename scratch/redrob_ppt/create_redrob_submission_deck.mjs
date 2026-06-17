import fs from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const artifactToolPath =
  "C:/Users/rentk/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs";
const { FileBlob, PresentationFile } = await import(pathToFileURL(artifactToolPath).href);

const sourcePptx = "C:/Users/rentk/Downloads/Idea Submission Template _ Redrob.pptx";
const projectRoot = "C:/Users/rentk/Downloads/semantic-job-tracker";
const outputDir = path.join(projectRoot, "outputs");
const finalPptx = path.join(outputDir, "redrob_hackathon_submission_team_antigravity_v2.pptx");
const previewDir = path.join(outputDir, "redrob_hackathon_submission_preview_v2");

async function writeBlob(filePath, blob) {
  await fs.mkdir(path.dirname(filePath), { recursive: true });
  await fs.writeFile(filePath, new Uint8Array(await blob.arrayBuffer()));
}

function setText(presentation, id, text) {
  const shape = presentation.resolve(id);
  if (!shape) throw new Error(`Could not resolve shape ${id}`);
  shape.text = text;
}

function addTextBox(slide, name, text, position, style = {}) {
  const box = slide.shapes.add({
    geometry: "textbox",
    name,
    position,
    fill: "none",
    line: { style: "solid", fill: "none", width: 0 },
  });
  box.text = text;
  box.text.style = {
    fontFace: "Arial",
    fontSize: 17,
    color: "#202124",
    ...style,
  };
  return box;
}

function addPanel(slide, name, position, options = {}) {
  return slide.shapes.add({
    geometry: "roundRect",
    name,
    position,
    fill: options.fill || "#ffffff",
    line: { style: "solid", fill: options.lineFill || "#d9dce3", width: options.lineWidth ?? 1.2 },
    borderRadius: options.borderRadius || "rounded-md",
  });
}

function addCard(slide, name, { left, top, width, height, title, body, accent, fill, bodySize = 14.5, titleSize = 16.5 }) {
  addPanel(slide, `${name}-panel`, { left, top, width, height }, { fill: fill || "#ffffff", lineFill: accent });
  slide.shapes.add({
    geometry: "roundRect",
    name: `${name}-accent`,
    position: { left: left + 16, top: top + 14, width: 48, height: 6 },
    fill: accent,
    line: { style: "solid", fill: accent, width: 0 },
    borderRadius: "rounded-full",
  });
  addTextBox(
    slide,
    `${name}-title`,
    title,
    { left: left + 16, top: top + 28, width: width - 32, height: 28 },
    { fontFace: "Arial", fontSize: titleSize, bold: true, color: "#202124" },
  );
  addTextBox(
    slide,
    `${name}-body`,
    body,
    { left: left + 16, top: top + 62, width: width - 32, height: height - 76 },
    { fontFace: "Arial", fontSize: bodySize, color: "#4b5563" },
  );
}

function addMetricCard(slide, name, { left, top, width, height, label, value, note, accent, fill }) {
  addPanel(slide, `${name}-panel`, { left, top, width, height }, { fill: fill || "#ffffff", lineFill: accent });
  addTextBox(
    slide,
    `${name}-label`,
    label,
    { left: left + 14, top: top + 12, width: width - 28, height: 18 },
    { fontFace: "Arial", fontSize: 12.5, bold: true, color: "#5f6368" },
  );
  addTextBox(
    slide,
    `${name}-value`,
    value,
    { left: left + 14, top: top + 30, width: width - 28, height: 38 },
    { fontFace: "Arial", fontSize: 25, bold: true, color: "#202124" },
  );
  addTextBox(
    slide,
    `${name}-note`,
    note,
    { left: left + 14, top: top + 68, width: width - 28, height: height - 78 },
    { fontFace: "Arial", fontSize: 11.5, color: "#5f6368" },
  );
}

function addFlowBox(slide, index, title, body, left, top, width, accent) {
  const box = slide.shapes.add({
    geometry: "roundRect",
    name: `architecture-step-${index}`,
    position: { left, top, width, height: 86 },
    fill: "#ffffff",
    line: { style: "solid", fill: accent, width: 1.3 },
    borderRadius: "rounded-md",
  });
  box.text = `${title}\n${body}`;
  box.text.style = {
    fontFace: "Arial",
    fontSize: 13.5,
    color: "#202124",
    bold: false,
  };
  return box;
}

function addBar(slide, name, { left, top, width, label, value, max, color, note }) {
  addTextBox(
    slide,
    `${name}-label`,
    `${label}  ${value.toLocaleString()}`,
    { left, top, width, height: 18 },
    { fontFace: "Arial", fontSize: 13.5, bold: true, color: "#202124" },
  );
  addPanel(slide, `${name}-track`, { left, top: top + 24, width, height: 14 }, { fill: "#eef0f5", lineFill: "#eef0f5", lineWidth: 0 });
  addPanel(
    slide,
    `${name}-fill`,
    { left, top: top + 24, width: Math.max(12, (width * value) / max), height: 14 },
    { fill: color, lineFill: color, lineWidth: 0, borderRadius: "rounded-full" },
  );
  if (note) {
    addTextBox(
      slide,
      `${name}-note`,
      note,
      { left, top: top + 42, width, height: 18 },
      { fontFace: "Arial", fontSize: 11.5, color: "#5f6368" },
    );
  }
}

async function main() {
  await fs.mkdir(outputDir, { recursive: true });
  await fs.mkdir(previewDir, { recursive: true });

  const presentation = await PresentationFile.importPptx(await FileBlob.load(sourcePptx));

  const replacements = {
    "sh/idonyd0z": "Team Name : Team Antigravity",
    "sh/0je9cvix": "Team Leader Name : Michael GTA",
    "sh/t47y1kre":
      "Problem Statement : Redrob Candidate Discovery Ranker for Senior AI Engineer (Founding Team)",

    "sh/dg7adsji":
      "Recruiter-grade candidate ranking built for reproducibility, speed, and trap resistance.",

    "sh/cfa9w3m9":
      "We score beyond keywords by turning the JD into evidence, constraints, and risk filters.",

    "sh/fyxobm58":
      "The methodology keeps recall high up front and precision high at the final rank stage.",

    "sh/1cfa9w3m":
      "Every ranked output is explainable, auditable, and hostile to fabricated profiles.",

    "sh/bi9s36hc":
      "From JD to CSV, the system is designed to be easy for both recruiters and organizers to verify.",

    "sh/gr2p8nqx":
      "",

    "sh/qxs72x4n":
      "",

    "sh/8nqxs72x":
      "",
  };

  for (const [id, text] of Object.entries(replacements)) {
    setText(presentation, id, text);
  }

  const purple = "#6d5dfc";
  const purpleSoft = "#f4f1ff";
  const orange = "#ff6b35";
  const orangeSoft = "#fff1eb";
  const green = "#0f9d58";
  const greenSoft = "#ecfdf3";
  const blue = "#1a73e8";
  const blueSoft = "#eef5ff";

  const slide2 = presentation.slides.items[1];
  addCard(slide2, "s2-card1", {
    left: 54,
    top: 186,
    width: 260,
    height: 168,
    title: "Offline & deterministic",
    body: "No network calls during ranking. CPU-only execution and candidate_id tie-breaks make reruns stable.",
    accent: purple,
    fill: purpleSoft,
  });
  addCard(slide2, "s2-card2", {
    left: 350,
    top: 186,
    width: 260,
    height: 168,
    title: "Two-stage ranker",
    body: "Stage 1 protects speed with a top-2,000 heap. Stage 2 protects quality with deeper validation and scoring.",
    accent: orange,
    fill: orangeSoft,
  });
  addCard(slide2, "s2-card3", {
    left: 646,
    top: 186,
    width: 260,
    height: 168,
    title: "Submission-ready proof",
    body: "CSV export, validator, top-100 audit, Docker path, and Arena demo support organizer review.",
    accent: green,
    fill: greenSoft,
  });

  const slide3 = presentation.slides.items[2];
  addCard(slide3, "s3-card1", {
    left: 54,
    top: 188,
    width: 410,
    height: 120,
    title: "Must-have evidence",
    body: "Vector search, embeddings, RAG, ranking evals, production ML, Python/FastAPI.",
    accent: purple,
    fill: purpleSoft,
    bodySize: 13.8,
  });
  addCard(slide3, "s3-card2", {
    left: 496,
    top: 188,
    width: 410,
    height: 120,
    title: "Behavioral fit",
    body: "Notice period, recruiter response rate, profile activity, verification, and relocation readiness.",
    accent: blue,
    fill: blueSoft,
    bodySize: 13.8,
  });
  addCard(slide3, "s3-card3", {
    left: 54,
    top: 328,
    width: 410,
    height: 120,
    title: "Profile proof over keywords",
    body: "Career history, skill duration, job descriptions, and product-company evidence matter more than buzzwords.",
    accent: green,
    fill: greenSoft,
    bodySize: 13.6,
  });
  addCard(slide3, "s3-card4", {
    left: 496,
    top: 328,
    width: 410,
    height: 120,
    title: "Hard exclusions",
    body: "Consulting-only templates, research-only drift, LangChain-only profiles, and impossible resume claims.",
    accent: orange,
    fill: orangeSoft,
    bodySize: 13.6,
  });

  const slide4 = presentation.slides.items[3];
  addCard(slide4, "s4-stage1", {
    left: 56,
    top: 192,
    width: 402,
    height: 184,
    title: "Stage 1: High-recall pruning",
    body: "Streams 100k JSONL without loading the full pool into RAM.\nWeighted search / AI keywords keep the strongest 2,000 candidates for deeper review.",
    accent: purple,
    fill: purpleSoft,
    bodySize: 15,
  });
  addCard(slide4, "s4-stage2", {
    left: 500,
    top: 192,
    width: 402,
    height: 184,
    title: "Stage 2: Precision ranking",
    body: "Removes honeypots and consulting-only profiles, then scores technical fit, production evidence, and behavioral readiness.",
    accent: orange,
    fill: orangeSoft,
    bodySize: 15,
  });
  addPanel(slide4, "s4-stage3-panel", { left: 198, top: 392, width: 560, height: 92 }, { fill: greenSoft, lineFill: green });
  slide4.shapes.add({
    geometry: "roundRect",
    name: "s4-stage3-accent",
    position: { left: 214, top: 406, width: 48, height: 6 },
    fill: green,
    line: { style: "solid", fill: green, width: 0 },
    borderRadius: "rounded-full",
  });
  addTextBox(
    slide4,
    "s4-stage3-title",
    "Final ordering",
    { left: 222, top: 420, width: 500, height: 22 },
    { fontFace: "Arial", fontSize: 15.5, bold: true, color: "#202124" },
  );
  addTextBox(
    slide4,
    "s4-stage3-body",
    "Sort by final score descending, then candidate_id ascending for deterministic submission output.",
    { left: 222, top: 448, width: 500, height: 28 },
    { fontFace: "Arial", fontSize: 13.2, color: "#4b5563" },
  );

  const slide5 = presentation.slides.items[4];
  addCard(slide5, "s5-card1", {
    left: 54,
    top: 192,
    width: 270,
    height: 176,
    title: "Explainable reasoning",
    body: "Top-10 reasoning cites real profile fields such as title, years, skills, company history, and location.",
    accent: purple,
    fill: purpleSoft,
  });
  addCard(slide5, "s5-card2", {
    left: 345,
    top: 192,
    width: 270,
    height: 176,
    title: "Validation rules",
    body: "Flags experience-title mismatch, invalid notice/salary, impossible skill duration, keyword stuffing, and time travel anomalies.",
    accent: orange,
    fill: orangeSoft,
  });
  addCard(slide5, "s5-card3", {
    left: 636,
    top: 192,
    width: 270,
    height: 176,
    title: "Audit proof",
    body: "verify_submission_full.py rechecks top-100 IDs against source profiles and supports repeat-run determinism checks.",
    accent: green,
    fill: greenSoft,
  });
  addTextBox(
    slide5,
    "s5-footer",
    "Result: the deck can claim both ranking quality and ranking trustworthiness.",
    { left: 58, top: 404, width: 848, height: 24 },
    { fontFace: "Arial", fontSize: 14, bold: true, color: "#202124" },
  );

  const slide6 = presentation.slides.items[5];
  const workflowSteps = [
    ["1. Parse JD", "Extract target skills, evidence, geography, and exclusion rules."],
    ["2. Scan pool", "Stream candidates.jsonl and retain the top 2,000 by weighted keywords."],
    ["3. Validate", "Remove honeypots and consulting-only resumes before final scoring."],
    ["4. Score", "Blend technical fit, product evidence, and behavioral readiness."],
    ["5. Verify", "Validate CSV shape, top-100 quality, and repeat-run determinism."],
    ["6. Demo", "Surface run logs, metrics, and ranked outputs inside Hackathon Arena."],
  ];
  workflowSteps.forEach(([title, body], idx) => {
    const col = idx % 3;
    const row = Math.floor(idx / 3);
    addCard(slide6, `s6-step${idx + 1}`, {
      left: 54 + col * 290,
      top: 182 + row * 120,
      width: 262,
      height: 108,
      title,
      body,
      accent: [purple, orange, green, blue, purple, orange][idx],
      fill: ["#ffffff", "#ffffff", "#ffffff", "#ffffff", "#ffffff", "#ffffff"][idx],
      bodySize: 12.2,
      titleSize: 15,
    });
  });

  const slide7 = presentation.slides.items[6];
  addTextBox(
    slide7,
    "architecture-summary",
    "Offline, streaming-first architecture: the ranker never needs network access or GPU inference during scoring.",
    { left: 50, top: 136, width: 840, height: 40 },
    { fontSize: 17, bold: true },
  );
  addFlowBox(slide7, 1, "Input", "candidates.jsonl + JD", 58, 206, 150, "#6d5dfc");
  addFlowBox(slide7, 2, "Stage 1", "keyword heap -> top 2,000", 236, 206, 160, "#6d5dfc");
  addFlowBox(slide7, 3, "Stage 2", "trap filters + scoring", 424, 206, 160, "#6d5dfc");
  addFlowBox(slide7, 4, "Output", "top-100 CSV + reasons", 612, 206, 160, "#6d5dfc");
  addFlowBox(slide7, 5, "Verification", "validator + audit + rerun diff", 330, 332, 300, "#ff6b35");
  addTextBox(
    slide7,
    "architecture-footer",
    "Core files: run_challenge.py, src/ranker.py, verify_submission_full.py, src/submission_audit.py, app/page.js",
    { left: 60, top: 462, width: 810, height: 36 },
    { fontSize: 14, color: "#4b5563" },
  );

  const slide8 = presentation.slides.items[7];
  addMetricCard(slide8, "s8-m1", {
    left: 54,
    top: 146,
    width: 200,
    height: 86,
    label: "Scanned",
    value: "100,000",
    note: "Full challenge pool",
    accent: purple,
    fill: purpleSoft,
  });
  addMetricCard(slide8, "s8-m2", {
    left: 270,
    top: 146,
    width: 200,
    height: 86,
    label: "Verified pool",
    value: "58,735",
    note: "Persisted for graph/demo",
    accent: green,
    fill: greenSoft,
  });
  addMetricCard(slide8, "s8-m3", {
    left: 486,
    top: 146,
    width: 200,
    height: 86,
    label: "Honeypots removed",
    value: "780",
    note: "Latest saved Stage 2 run",
    accent: orange,
    fill: orangeSoft,
  });
  addMetricCard(slide8, "s8-m4", {
    left: 702,
    top: 146,
    width: 200,
    height: 86,
    label: "Consulting removed",
    value: "50",
    note: "Latest saved Stage 2 run",
    accent: blue,
    fill: blueSoft,
  });
  addTextBox(
    slide8,
    "s8-section1",
    "Pool quality view",
    { left: 58, top: 258, width: 180, height: 20 },
    { fontFace: "Arial", fontSize: 14.5, bold: true, color: "#202124" },
  );
  addBar(slide8, "s8-bar1", {
    left: 58,
    top: 286,
    width: 392,
    label: "Verified candidates",
    value: 58735,
    max: 100000,
    color: green,
    note: "Graph/search-ready candidates after broad pool filtering",
  });
  addBar(slide8, "s8-bar2", {
    left: 58,
    top: 356,
    width: 392,
    label: "Filtered out",
    value: 41271,
    max: 100000,
    color: purple,
    note: "Honeypots + consulting + invalid/noisy profiles removed before demo pool",
  });
  addTextBox(
    slide8,
    "s8-section2",
    "Submission confidence view",
    { left: 520, top: 258, width: 240, height: 20 },
    { fontFace: "Arial", fontSize: 14.5, bold: true, color: "#202124" },
  );
  addBar(slide8, "s8-bar3", {
    left: 520,
    top: 286,
    width: 332,
    label: "Honeypots excluded",
    value: 780,
    max: 2000,
    color: orange,
    note: "Inside the top-2,000 shortlist pass",
  });
  addBar(slide8, "s8-bar4", {
    left: 520,
    top: 356,
    width: 332,
    label: "Consulting excluded",
    value: 50,
    max: 2000,
    color: blue,
    note: "Verifier target remains 0 honeypots in top-100",
  });
  addTextBox(
    slide8,
    "s8-foot",
    "Latest saved local stats show 9.32s runtime on CPU-only / offline execution, comfortably inside the 5-minute sandbox.",
    { left: 58, top: 448, width: 844, height: 28 },
    { fontFace: "Arial", fontSize: 13.2, bold: true, color: "#202124" },
  );

  const slide9 = presentation.slides.items[8];
  addCard(slide9, "s9-card1", {
    left: 54,
    top: 170,
    width: 410,
    height: 124,
    title: "Ranking core",
    body: "Python, heapq, JSONL streaming, rule-based scoring, deterministic CSV export.",
    accent: purple,
    fill: purpleSoft,
    bodySize: 13.7,
  });
  addCard(slide9, "s9-card2", {
    left: 496,
    top: 170,
    width: 410,
    height: 124,
    title: "Backend orchestration",
    body: "FastAPI for challenge run APIs, live logs, model controls, candidate search, and audit stats.",
    accent: blue,
    fill: blueSoft,
    bodySize: 13.7,
  });
  addCard(slide9, "s9-card3", {
    left: 54,
    top: 318,
    width: 410,
    height: 124,
    title: "Data + graph layer",
    body: "SQLite stores candidates/nodes/edges; NetworkX powers small-pool graph traversal and recruiter sandbox views.",
    accent: green,
    fill: greenSoft,
    bodySize: 13.4,
  });
  addCard(slide9, "s9-card4", {
    left: 496,
    top: 318,
    width: 410,
    height: 124,
    title: "Demo + reproducibility",
    body: "Next.js + D3 for Arena/graph UI, Docker for organizer replay, verifier scripts for submission confidence.",
    accent: orange,
    fill: orangeSoft,
    bodySize: 13.4,
  });

  const slide10 = presentation.slides.items[9];
  addCard(slide10, "s10-card1", {
    left: 54,
    top: 176,
    width: 408,
    height: 118,
    title: "Repository",
    body: "github.com/rentk/semantic-job-tracker\nSingle repo for ranker, verifier, API, frontend, and challenge artifacts.",
    accent: purple,
    fill: purpleSoft,
    bodySize: 13.5,
  });
  addCard(slide10, "s10-card2", {
    left: 496,
    top: 176,
    width: 408,
    height: 118,
    title: "One-command verification",
    body: "python verify_submission_full.py --candidates ./data/candidates.jsonl --check-determinism",
    accent: orange,
    fill: orangeSoft,
    bodySize: 13.2,
  });
  addCard(slide10, "s10-card3", {
    left: 54,
    top: 312,
    width: 408,
    height: 118,
    title: "Validation pack",
    body: "challenge_submission.csv, validate_submission.py, src/submission_audit.py, challenge_stats.json, challenge_run.log",
    accent: green,
    fill: greenSoft,
    bodySize: 13.2,
  });
  addCard(slide10, "s10-card4", {
    left: 496,
    top: 312,
    width: 408,
    height: 118,
    title: "Demo story",
    body: "FastAPI + Next.js Arena shows metrics, logs, ranked outputs, and the recruiter narrative judges can follow live.",
    accent: blue,
    fill: blueSoft,
    bodySize: 13.2,
  });

  for (const [index, slide] of presentation.slides.items.entries()) {
    const stem = `slide-${String(index + 1).padStart(2, "0")}`;
    await writeBlob(path.join(previewDir, `${stem}.png`), await presentation.export({ slide, format: "png", scale: 1 }));
    const layout = await slide.export({ format: "layout" });
    await fs.writeFile(path.join(previewDir, `${stem}.layout.json`), await layout.text(), "utf8");
  }
  await writeBlob(path.join(previewDir, "montage.webp"), await presentation.export({ format: "webp", montage: true, scale: 1 }));

  const inspect = await presentation.inspect({
    kind: "slide,textbox,shape,image,table,chart,notes,layout",
    maxChars: 60000,
  });
  await fs.writeFile(path.join(previewDir, "final-inspect.ndjson"), inspect.ndjson || String(inspect), "utf8");

  const pptx = await PresentationFile.exportPptx(presentation);
  await pptx.save(finalPptx);
  console.log(finalPptx);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
