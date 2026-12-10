# web

The SvelteKit frontend of Gibbon Finance. What it does and how it is built: [ARCHITECTURE.md](ARCHITECTURE.md).

Run from the repository root:

| Command | Does |
|---|---|
| `just setup` | install the dependencies |
| `just dev-demo` | backend and web app on the synthetic demo data |
| `just types` | regenerate `src/lib/generated/api-types.ts` from the Python models |
| `just check` | all checks, `svelte-check` included |
