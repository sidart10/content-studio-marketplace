import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const plugins = fileURLToPath(new URL('../../plugins/', import.meta.url));
const flagshipPlugin = join(plugins, 'content-studio');
const bootstrapFile = join(flagshipPlugin, 'skills', 'using-content-studio', 'SKILL.md');
const BOOTSTRAP_MARKER = '<content-studio-bootstrap>';
const bootstrapCache = new Map();

export const V1_MAPPING = `## OpenCode V1 tool mapping
Load a skill by its bare name with \`skill\` (for example, \`name: "studio-doctor"\`).
Use \`read\`, \`write\`, \`edit\` or \`apply_patch\` for files, \`bash\` for commands,
\`grep\` and \`glob\` for searches, and \`webfetch\` for URLs.
Use \`todowrite\` for tasks and \`task\` with \`subagent_type: "general"\` for delegated work.`;

export const V2_MAPPING = `## OpenCode V2 tool mapping
Load a skill by its bare id with \`skill\` (for example, \`id: "studio-doctor"\`).
Use \`read\`, \`write\`, \`edit\` or \`patch\` with \`patchText\` for files, \`shell\` for commands,
\`grep\` and \`glob\` for searches, and \`webfetch\` or \`websearch\` for web research.
Use \`todowrite\` when available or keep a plan. Delegate with \`subagent\` and \`agent: "general"\`.`;

function stat(path) {
  try {
    return statSync(path, { throwIfNoEntry: false });
  } catch {
    return undefined;
  }
}

export function isContentStudioWorkspace(directory) {
  const hasExplicitDir = typeof directory === 'string' && directory.trim().length > 0;
  const candidates = hasExplicitDir
    ? [directory, process.env.CONTENT_STUDIO_WORKSPACE]
    : [process.env.CONTENT_STUDIO_WORKSPACE, process.cwd()];
  return candidates.some(
    dir => typeof dir === 'string' && dir && stat(join(dir, 'creator.json'))?.isFile(),
  );
}

export function isCoreSelected() {
  return Boolean(stat(join(flagshipPlugin, 'skills'))?.isDirectory());
}

export function resolveSkillDirs() {
  const dir = join(flagshipPlugin, 'skills');
  return stat(dir)?.isDirectory() ? [dir] : [];
}

// Only the two flat catalogue fields need decoding. Preserve the Markdown body.
function readSkill(path) {
  const source = readFileSync(path, 'utf8');
  const block = /^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/.exec(source);
  const fields = {};
  if (block) {
    for (const [, key, value] of block[1].matchAll(/^(name|description):([^\n]*(?:\n[ \t]+[^\n]*)*)/gm)) {
      fields[key] = value.trim().replace(/^[>|][+-]?\s*/, '').replace(/\r?\n\s*/g, ' ')
        .replace(/^(["'])(.*)\1$/, '$2');
    }
  }
  return { ...fields, content: source.slice(block?.[0].length ?? 0) };
}

function bootstrap(mapping) {
  if (!bootstrapCache.has(mapping)) {
    try {
      const body = readSkill(bootstrapFile).content.trim();
      bootstrapCache.set(mapping, `${BOOTSTRAP_MARKER}
Content Studio workspace detected. Follow the loaded \`using-content-studio\` skill now. Do not reload it.

${body}

${mapping}
</content-studio-bootstrap>`);
    } catch {
      bootstrapCache.set(mapping, null);
    }
  }
  return bootstrapCache.get(mapping);
}

// Scope session IDs to one host. Retry transient lookup failures on the next request.
function childChecker(lookup) {
  const children = new Map();
  return async id => {
    if (!id || !lookup) return false;
    if (children.has(id)) return children.get(id);
    try {
      const result = await lookup(id);
      if (!result || result.error || result.response?.ok === false) return false;
      const session = 'data' in result ? result.data : result;
      if (!session || (session.id && session.id !== id)) return false;
      const child = Boolean(session.parentID);
      if (session.id === id) {
        if (children.size >= 512) children.delete(children.keys().next().value);
        children.set(id, child);
      }
      return child;
    } catch {
      return false;
    }
  };
}

function alreadyLoaded(parts) {
  return parts.some(part => part?.type === 'text' && typeof part.text === 'string'
    && part.text.startsWith(BOOTSTRAP_MARKER));
}

export async function ContentStudioPlugin({ client, directory } = {}) {
  const isChild = childChecker(client?.session?.get && (id => client.session.get({ path: { id } })));
  return {
    async config(config) {
      if (Array.isArray(config.skills)) return; // V2 uses skill.transform.
      config.skills ??= {};
      config.skills.paths ??= [];
      const { paths } = config.skills;
      for (const dir of resolveSkillDirs()) {
        if (!paths.includes(dir)) paths.push(dir);
      }
    },

    async 'experimental.chat.messages.transform'(_, output) {
      if (!isCoreSelected() || !isContentStudioWorkspace(directory)) return;
      const first = output.messages?.find(message => message.info?.role === 'user');
      if (!first?.parts?.length || first.info.parentID) return;
      if (await isChild(first.info.sessionID) || alreadyLoaded(first.parts)) return;
      const text = bootstrap(V1_MAPPING);
      if (text) first.parts.unshift({ ...first.parts[0], type: 'text', text });
    },
  };
}

function registerSkills(draft) {
  for (const dir of resolveSkillDirs()) {
    let entries;
    try {
      entries = readdirSync(dir, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const entry of entries) {
      if (!entry.isDirectory() || entry.name.startsWith('.')) continue;
      const id = entry.name;
      const path = join(dir, id, 'SKILL.md');
      if (!stat(path)?.isFile()) continue;
      // A schema error escaping the transform would disable the whole plugin.
      try {
        const { name, description, content } = readSkill(path);
        draft.add({ id, name: name || id, description: description || '', path, content });
      } catch (error) {
        console.error(`[content-studio] Could not register ${id}`, error);
      }
    }
  }
}

async function setup(ctx) {
  if (!ctx?.skill?.transform || !ctx.session?.hook) return;
  try {
    await ctx.skill.transform(registerSkills);
  } catch (error) {
    console.error('[content-studio] Skill registration failed', error);
  }

  if (!isCoreSelected()) return;

  const isChild = childChecker(ctx.session.get && (sessionID => ctx.session.get({ sessionID })));
  async function inject(event) {
    const { messages, sessionID, parentID } = event;
    if (!isCoreSelected() || !messages?.length || parentID || !isContentStudioWorkspace(event.directory ?? ctx.directory)) return;
    if (await isChild(sessionID)) return;
    const first = messages.find(message => message.role === 'user');
    if (first && (!Array.isArray(first.content) || !first.content.length || alreadyLoaded(first.content))) return;
    const text = bootstrap(V2_MAPPING);
    if (!text) return;
    const part = { type: 'text', text };
    if (first) {
      first.content.unshift(part);
    } else {
      // A compacted request can contain only a checkpoint.
      messages.push({ role: 'user', content: [part] });
    }
  }

  for (const name of ['context', 'compaction', 'generate']) {
    try {
      await ctx.session.hook(name, inject);
    } catch (error) {
      console.error(`[content-studio] Could not register ${name}`, error);
    }
  }
}

export default { id: 'content-studio', server: ContentStudioPlugin, setup };
