# Install Content Studio in OpenCode

Choose the configuration for your OpenCode version. Merge the example into
`opencode.json`, keeping any plugins you already use.

## OpenCode V1

```json
{
  "plugin": ["content-studio-marketplace@git+https://github.com/sidart10/content-studio-marketplace.git"]
}
```

V1 adds the bundled skill directories to `skills.paths`.

## OpenCode V2 (2.0.4 or later)

```json
{
  "plugins": ["content-studio-marketplace@git+https://github.com/sidart10/content-studio-marketplace.git"]
}
```

V2 registers skills with the native catalogue. For a local installation, use
the absolute path of the cloned repository in `plugins`. OpenCode looks for
`index.js` in that directory. A path to the JavaScript file or a path starting
with `~` will fail.

## Select skills and verify

The adapter discovers all skills bundled in the flagship `plugins/content-studio/`
plugin automatically.

Restart OpenCode and ask the `skill` tool to list skills. Look for
`studio-doctor`. Start a new conversation in a directory containing
`creator.json` to load the Content Studio workflow automatically. You can also
point `CONTENT_STUDIO_WORKSPACE` to that directory for a single session.
Leave that variable unset when working in unrelated repositories.
