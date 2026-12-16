# Give an assistant the eight print skills

## First run

[Download the complete beta](https://github.com/kaenugget/3D-Print-Max/releases/tag/v0.6.0-beta.1), unzip it and open a terminal in the folder containing `printmax`. Use Python 3.11 or newer. On Windows substitute `py -3` for `python3`.

```sh
python3 printmax demo
```

You should see three strokes. The second is too thin, the third uses white, and the corrected example measures 0.48 mm of magenta on all three. The data is synthetic. The test runs offline and leaves your printer, projects and job history alone. For the optional visual walkthrough use `python3 printmax demo --proofs my-first-check` with a new folder. That command uses the workshop and may download dependencies via [uv](https://docs.astral.sh/uv/getting-started/installation/) on the first run.

## Pick one assistant

Run the command for your client from the unzipped folder. It copies the eight skill folders to your personal skill directory. Restart the client or start a fresh session.

| Client | Command | Discovery location |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `python3 printmax install codex` | `~/.agents/skills` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `python3 printmax install claude` | `~/.claude/skills` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `python3 printmax install gemini` | `~/.gemini/skills` |
| [GitHub Copilot CLI](https://docs.github.com/en/copilot/concepts/customizations/agent-skills) | `python3 printmax install copilot` | `~/.copilot/skills` |

Some assistants also discover `~/.agents/skills`. Check the skill picker before installing a second copy. The installer doesn't change client configuration or put a command on your PATH. If you already installed these skills via a plugin, update through that plugin instead of creating duplicate copies.

### One command without the ZIP

With uv installed, run this from any directory. Replace the final word with your client from the table.

```sh
uvx --from https://github.com/kaenugget/3D-Print-Max/releases/download/v0.6.0-beta.1/three_d_print_max-0.6.0b1-py3-none-any.whl printmax install codex
```

This installs the skills and demo. Keep the full archive if you want the 21 printable kits. For a persistent `printmax` command use `uv tool install` followed by the same wheel URL.

### Ask for a first check

> Use print-guide to run the 3D Print Max coaster demo. Tell me which stroke needs a different spool, which needs more material and how you checked the fix. Don't send anything.

If the assistant needs a path, the installer prints the location of `printmax.py`. If the client cannot run local commands, run the demo yourself and paste the results. A successful install confirms file placement. Client discovery and available tools depend on your session.

### Manage your installation

```sh
python3 printmax doctor
python3 printmax install codex --dry-run
python3 printmax install codex --update
python3 printmax uninstall codex
```

Run management commands from the distribution, with the same client name you used to install. Updates and removal check every managed folder against its receipt. Move any manual installation or edited skill to a safe place before retrying. Removal leaves your local print history in place. The CLI can also run directly from a download without installing any skills.

## Compatibility

| Environment | Scope |
| --- | --- |
| Windows and Linux | [Automated portable checks](https://github.com/kaenugget/3D-Print-Max/actions/workflows/portable.yml) cover Python 3.11, skill placement, the simulated slice, recipes, offline plans, the model catalogue, owner records and the packaged CLI. |
| macOS | The wider test suite includes workshop geometry and colour proofs. Bambu Studio, Blender and window capture require separate local tools and permissions. |

Studio control and live camera capture are macOS workflows. Remote chat sessions may have no access to the local filesystem or desktop. The CLI never sends a print. Use the [workflow guide](../WORKFLOWS.md) for model preparation and live checks.
