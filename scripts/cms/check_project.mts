// Open Node CMS project files with a Node CMS checkout's own loader and engine, run them, and report.
// Run with that checkout's tsx:
//   <cms>/node_modules/.bin/tsx scripts/cms/check_project.mts <cms> <project.node-cms.json> [...]
// Prints one JSON line per project: load warnings, each node's status / warnings / problems, invalid snippets in
// the library (the CMS's validateSnippet), and the HTML of every Output. Exits 1 if a project fails to load or a
// node ends in error or blocked.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [cms, ...projects] = process.argv.slice(2);
if (!cms || !projects.length) {
  console.error('usage: tsx check_project.mts <cms checkout> <project.json> [...]');
  process.exit(2);
}
const engine = await import(pathToFileURL(resolve(cms, 'src/engine/index.ts')).href);
const store = await import(pathToFileURL(resolve(cms, 'src/store/project.ts')).href);

let failed = false;
for (const path of projects) {
  const report: Record<string, unknown> = { project: path, engineVersion: engine.ENGINE_VERSION };
  try {
    const { project, warnings } = store.parseProject(readFileSync(path, 'utf8'));
    report.loadWarnings = warnings;
    report.invalidSnippets = Object.fromEntries(
      Object.entries(project.library as Record<string, { version: number }[]>)
        .flatMap(([id, versions]) => versions.map((s) => [`${id}@${s.version}`, engine.validateSnippet(s)] as const))
        .filter(([, errs]) => errs.length),
    );
    report.library = Object.keys(project.library);
    const result = await new engine.GraphEvaluator(engine.nodeRegistry).evaluate(project.graph, { files: project.files });
    const nodes: Record<string, unknown> = {};
    const outputs: Record<string, string> = {};
    for (const n of project.graph.nodes) {
      const r = result.results[n.id];
      nodes[n.id] = { type: n.type, status: r?.status, warnings: r?.warnings ?? [], problems: r?.problems ?? [], error: r?.error };
      if (r?.status === 'error' || r?.status === 'blocked' || !r) failed = true;
      if (n.type === 'output' && r?.outputs?.html) outputs[n.id] = r.outputs.html as string;
    }
    report.nodes = nodes;
    report.outputs = outputs;
  } catch (err) {
    report.loadError = (err as Error).message;
    failed = true;
  }
  console.log(JSON.stringify(report));
}
process.exitCode = failed ? 1 : 0; // not process.exit(): it can cut off a long report still being written to a pipe
