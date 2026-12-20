import { readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import type { ExtensionAPI } from '@earendil-works/pi-coding-agent';

const skillDir = fileURLToPath(new URL('../../plugins/content-studio/skills/using-content-studio/', import.meta.url));
const BOOTSTRAP_MARKER = '<content-studio-bootstrap host="pi">';
let bootstrap: string | null | undefined;

function piMapping(): string {
  try {
    return readFileSync(join(skillDir, 'references', 'pi-tools.md'), 'utf8').trim();
  } catch {
    return '## Pi tool mapping\nUse read for SKILL.md, write and edit for files, and bash for commands. Subagents require an extension.';
  }
}

function getBootstrap(): string | null {
  if (bootstrap !== undefined) return bootstrap;
  try {
    const source = readFileSync(join(skillDir, 'SKILL.md'), 'utf8');
    const body = source.replace(/^---\r?\n[\s\S]*?\r?\n---(?:\r?\n|$)/, '').trim();
    bootstrap = `${BOOTSTRAP_MARKER}
Follow the loaded using-content-studio skill now. Do not reload it.

${body}

${piMapping()}
</content-studio-bootstrap>`;
  } catch {
    bootstrap = null;
  }
  return bootstrap;
}

function isWorkspace(directory: unknown): boolean {
  if (typeof directory !== 'string' || !directory) return false;
  try {
    return statSync(join(directory, 'creator.json')).isFile();
  } catch {
    return false;
  }
}

function hasBootstrap(message: unknown): boolean {
  if (!message || typeof message !== 'object' || !('content' in message)) return false;
  const { content } = message;
  if (typeof content === 'string') return content.startsWith(BOOTSTRAP_MARKER);
  return Array.isArray(content) && content.some(part =>
    part?.type === 'text' && typeof part.text === 'string' && part.text.startsWith(BOOTSTRAP_MARKER)
  );
}

export default function contentStudio(pi: ExtensionAPI) {
  let timestamp = Date.now();
  let sessionDir: unknown;

  pi.on('session_start', async (event, ctx) => {
    sessionDir = (event && 'cwd' in event && typeof event.cwd === 'string' && event.cwd.trim())
      ? event.cwd
      : ctx?.cwd;
    timestamp = Date.now();
  });
  pi.on('session_compact', async () => {
    timestamp = Date.now();
  });

  // Pi sends these messages to the model without persisting them in history.
  pi.on('context', async (event, ctx) => {
    const explicitDir = [
      event && 'cwd' in event ? event.cwd : undefined,
      ctx?.cwd,
      sessionDir,
    ].find(dir => typeof dir === 'string' && dir.trim().length > 0);
    const candidates = explicitDir
      ? [explicitDir, process.env.CONTENT_STUDIO_WORKSPACE]
      : [process.env.CONTENT_STUDIO_WORKSPACE, process.cwd()];
    if (!candidates.some(isWorkspace)) return;
    const { messages } = event;
    if (messages.some(hasBootstrap)) return;
    const text = getBootstrap();
    if (!text) return;

    let index = 0;
    while (messages[index]?.role === 'compactionSummary') index++;
    const result = messages.slice();
    result.splice(index, 0, { role: 'user', content: [{ type: 'text', text }], timestamp });
    return { messages: result };
  });
}
