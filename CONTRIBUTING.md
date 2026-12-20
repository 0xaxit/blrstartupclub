# Contributing

Thanks for helping build Indiranagar in 3D. This guide covers setup, code style, the pull request flow and the rules for adding assets.

## Setup

1. Install Node.js 22 or later and pnpm 10 (`corepack enable` gives you pnpm).
2. Install dependencies and create your env file:

   ```bash
   pnpm install
   cp .env.example .env.local
   ```

3. Set `NEXT_PUBLIC_ASSET_BASE` in `.env.local`, or pull the assets into `public/` (see the [README quickstart](README.md#quickstart)).
4. Run `pnpm dev` and open <http://localhost:3000>.

**Use pnpm only.** Do not run npm or yarn, and do not commit a `package-lock.json` or `yarn.lock`. `pnpm-lock.yaml` is the only lock file.

## Code style

The project uses [Ultracite](https://www.ultracite.ai) (oxlint + oxfmt). The rules are summarised in [AGENTS.md](AGENTS.md).

```bash
pnpm exec ultracite fix      # format and apply safe fixes
pnpm exec ultracite check    # what CI runs
pnpm exec tsc --noEmit       # type check (run `pnpm exec next typegen` first on a fresh clone)
pnpm build
```

Run `ultracite fix` on the files you change before you commit. CI runs the check, the type check and the build on every push and pull request.

Python in `blender/` has no enforced formatter yet; match the style of the module you are editing and keep the module docstring (frame, API, budgets) up to date.

## Branches and pull requests

- Branch from `main` with a short, descriptive name: `feat/<topic>`, `fix/<topic>`, `docs/<topic>` or `assets/<topic>`.
- Keep commits small, each with a message that says what changed and why. Start the subject with an imperative verb ("Add metro station props").
- Open a pull request against `main`. Describe the change, how you tested it, and add a screenshot or short clip for anything visual.
- One topic per pull request. Do not mix asset rebuilds with unrelated code changes.
- Pull requests are merged with rebase and merge, so keep the branch rebased on `main` rather than merging `main` into it.
- Never commit secrets, `.env*` files, Playwright output (`.playwright-mcp/`), stray screenshots or the runtime assets under `public/indiranagar/` (they are gitignored on purpose).

## Contributing assets

Runtime assets are built by the Blender pipeline and hosted by the maintainers; see [`blender/README.md`](blender/README.md). Contribute the **source** (the Python module, generator script and any input files) in your pull request. A maintainer rebuilds and uploads the GLBs.

Every asset you add must meet these rules:

1. **You have the right to contribute it.** Either you made it, or it comes from a source whose licence allows redistribution and modification, including commercially. Acceptable licences: CC0, CC BY 4.0, SIL OFL 1.1 (fonts), MIT, Apache-2.0, or public domain. Do not add assets under non-commercial (NC), no-derivatives (ND) or share-alike licences, or under any custom "free for personal use" or store licence, without asking first.
2. **Record its provenance.** Add the source URL, author and licence to [CREDITS.md](CREDITS.md), and say it in the generator script or module docstring. For fonts, add the licence file next to the font.
3. **No trademarks without permission.** Do not add a company's logo, wordmark, product photos or brand artwork unless that company has given permission and you say so in the pull request. Shop signs and posters for background buildings must use fictional brands (see `blender/signs/frontage/shops.json`).
4. **No AI-generated assets without checking terms.** If you used a generative tool (images, meshes, rigs, voices, music), name the tool and confirm its terms allow redistribution under this project's licences.
5. **Stay within the web budgets** listed in `blender/README.md` (eager GLBs under 16 MB total, each landmark under 150k triangles and 3 MB).

By contributing, you agree that your code is released under the MIT licence and your original assets under CC BY 4.0, as described in [LICENSE](LICENSE) and [LICENSE-ASSETS.md](LICENSE-ASSETS.md).

## Reporting bugs and ideas

Use the issue templates. For a bug, include your browser, GPU, the graphics preset and the steps to reproduce it. Brand owners who want a logo removed can open an issue too; see [TRADEMARKS.md](TRADEMARKS.md).
