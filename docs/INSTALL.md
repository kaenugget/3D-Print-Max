# Give an assistant the 12 print skills

## First run

[Download the source ZIP with the latest kits](https://github.com/kaenugget/3D-Print-Max/archive/refs/heads/main.zip), unzip it and open a terminal in the folder containing `printmax`. Use Python 3.11 or newer. On Windows substitute `py -3` for `python3`.

```sh
python3 printmax demo
```

You should see three strokes. The second is too thin, the third uses white, and the corrected example measures 0.48 mm of magenta on all three. The data is synthetic. The test runs offline and leaves your printer, projects and job history alone. For the optional visual walkthrough use `python3 printmax demo --proofs my-first-check` with a new folder. That command uses the workshop and may download dependencies via [uv](https://docs.astral.sh/uv/getting-started/installation/) on the first run.

## Pick your assistants

From the unzipped folder, see what the installer detects. It checks the command search path and local configuration directories. A directory can outlast the app, so review the preview.

```sh
python3 printmax clients
python3 printmax install auto --dry-run
```

Use `python3 printmax install auto` to accept the detected list, or `python3 printmax install codex claude` to choose. If nothing is detected, choose explicitly. No client settings or shell startup files change.

The current source includes 12 skills, a local CLI and 39 test kits. The [pinned beta](https://github.com/kaenugget/3D-Print-Max/releases/tag/v0.8.0-beta.4) includes 11 earlier skills and 39 kits. Use the source ZIP for the new $print-max entry point. Start a fresh assistant session after installation.

| Client | Command | Discovery location |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `python3 printmax install codex` | `~/.agents/skills` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `python3 printmax install claude` | `~/.claude/skills` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `python3 printmax install gemini` | `~/.gemini/skills` |
| [GitHub Copilot CLI](https://docs.github.com/en/copilot/concepts/customizations/agent-skills) | `python3 printmax install copilot` | `~/.copilot/skills` |
| [OpenCode](https://opencode.ai/docs/skills/) | `python3 printmax install opencode` | `~/.agents/skills` |
| [Cursor / Grok Build](https://docs.grok.com/build/agents-window/skills) | `python3 printmax install cursor` | `~/.agents/skills` |
| [Cline](https://docs.cline.bot/customization/skills) | `python3 printmax install cline` | `~/.cline/skills` |

Codex, OpenCode and Cursor share one location. Installing several of them writes one copy. Removing that copy affects all readers. In auto mode, Gemini uses the shared directory when another client already calls for it, unless Gemini has its own managed copy.

Some assistants also discover `~/.agents/skills`. Check the skill picker before installing a second copy. The installer doesn't change client configuration or put a command on your PATH. If you already installed these skills via a plugin, update through that plugin instead of creating duplicate copies.

### One command without the ZIP

With uv installed, run this from any directory. Substitute one or more clients from the table or use `auto --dry-run`.

```sh
uvx --from https://github.com/kaenugget/3D-Print-Max/releases/download/v0.8.0-beta.4/three_d_print_max-0.8.0b4-py3-none-any.whl printmax install codex
```

This command installs the pinned beta with all 39 kits. For a persistent `printmax` command use `uv tool install` followed by the same wheel URL.

### Ask for a first check

> Use print-guide to run the 3D Print Max coaster demo. Tell me which stroke needs a different spool, which needs more material and how you checked the fix. Don't send anything.

If the assistant needs a path, the installer prints the location of `printmax.py`. If the client cannot run local commands, run the demo yourself and paste the results. A successful install confirms file placement. Client discovery and available tools depend on your session.

## Update your copies

Upgrading from 0.6 or 0.7? Download the new source ZIP and run `python3 printmax install codex --update` from the extracted folder for each client you use. The old installer only knows the earlier skill list. Run `python3 printmax fleet` to check every installed copy, including the guide’s material tables.

For subsequent releases use the 0.8 CLI or newer. The first command only checks. The second updates all managed copies, including the CLI inside each skill set, the guide and printable kits.

```sh
python3 printmax update --check
python3 printmax update
```

Pass names to limit the upgrade, for example `python3 printmax update claude`. The default includes beta releases. Use `--stable` to exclude them. The updater queries the [GitHub releases API](https://docs.github.com/en/rest/releases/releases#list-releases) only when invoked. It compares versions, checks the release wheel against the SHA-256 reported by GitHub, stages the replacement and rolls back failed file swaps. This relies on the publisher and GitHub. It refuses modified or unmanaged copies. Inspect the reported folder and keep edits separately before retrying.

For an offline upgrade use `python3 printmax update --wheel FILE.whl --sha256 DIGEST` with the published checksum. To install the exact contents of a local checkout use `python3 printmax install codex --update`. That manual command uses your source even if it is older.

Restart your assistant after an update. Git checkouts, downloaded ZIPs, plugin-managed links and a separately installed uv or pip executable keep their own versions. Upgrade those through their original installation method. Use `python3 printmax --version` to identify the CLI you're running.

To remove managed skills use `python3 printmax uninstall claude`. Preview a shared removal with `python3 printmax uninstall codex --dry-run`. Uninstallation leaves the printer notebook in place.

[Use the notebook, chat guide or MCP server](ASSISTANTS.md) · [Run the model comparison](BENCHMARK.md)

## Compatibility

| Environment | Scope |
| --- | --- |
| Windows and Linux | [Automated portable checks](https://github.com/kaenugget/3D-Print-Max/actions/workflows/portable.yml) cover Python 3.11, skill placement, the simulated slice, recipes, offline plans, the model catalogue, owner records and the packaged CLI. |
| macOS | The wider test suite includes workshop geometry and colour proofs. Bambu Studio, Blender and window capture require separate local tools and permissions. |

Studio control and live camera capture are macOS workflows. Remote chat sessions may have no access to the local filesystem or desktop. The CLI never sends a print. Use the [workflow guide](../WORKFLOWS.md) for model preparation and live checks.

## Keep two computers on the same build

On the source machine, run `python3 printmax fleet` and copy the running checks fingerprint. On each machine open a trusted copy of the same Git commit. Replace DIGEST below with that fingerprint.

```sh
python3 printmax sync --expect DIGEST --dry-run
python3 printmax sync --expect DIGEST
python3 printmax fleet --expect DIGEST
```

Sync updates all installer-managed copies on the current machine. Restart your assistant and check the CLI it actually uses. Local changes, legacy installations and links need separate review. The fingerprint compares skill scripts and guides. It excludes models, private data and client settings. It cannot authenticate an untrusted download. See [checks before sending](../skills/print-send/SUPPORTS.md#check-the-installed-build).
