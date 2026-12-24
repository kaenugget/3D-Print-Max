# Use 3D Print Max with another assistant

## Try it in an ordinary chat

[Download 3D Print Max for Chat](https://raw.githubusercontent.com/kaenugget/3D-Print-Max/main/skills/print-guide/CHAT.md) or [open the text](../skills/print-guide/CHAT.md) and copy it into a fresh chat. From the full release, `python3 printmax chat-pack --out print-guide.md` creates the same file. It contains no personal settings or history.

> Use this guide. My coaster should have magenta artwork on white. I can see the backing through the logo. Which screenshot do you need first, and what would tell us whether to change the spool or the thickness?

Share a cropped screenshot of the correct plate in Preview coloured by filament. Check the assignment against your physical spool before changing geometry. Ask for one small test and a pass condition. A chatbot can miss the mismatch even with these instructions. [Run a measured check](../skills/print-send/PROOF.md) when you have a slice.

A chat attachment gives advice only. It cannot see your local notebook or operate a printer. Check the chat provider's data settings before uploading your designs. For a later chat, save the short trial record from the guide and share only the relevant fields.

## Switch assistants

[Install the clients](INSTALL.md) and start a new session in each. Ask the first assistant to run `printmax memory`. Ask the second to do the same. The local store IDs should match when both processes see the same home directory. A matching ID identifies a path, so check a known measurement too. The commands here use the full ZIP. An installed skill can substitute its own `print-send/scripts/printmax.py` for `printmax`.

```sh
python3 printmax memory
python3 printmax memory --list
python3 printmax memory --spool "black roll 2"
python3 printmax memory --hardware "disc"
python3 printmax memory --case "white over black"
```

Use labels from your own list. The first command gives counts and coaching mode. Listing adds private labels. A named spool lookup checks current profile and calibration context, including unresolved holds. A case lookup keeps passing, mixed and failed measurements separate. Use [the trial notebook](../skills/print-send/LEARNING.md) to verify the exact setup before reuse. The summary omits free-form notes.

The default store is `~/.3d-print-max`. To isolate households or workshops set `PRINTMAX_HOME` to a different absolute directory before starting the assistants. Point clients at the same directory only if they should share history. No cloud synchronization is included. Local assistants may send command results to their providers. Keep labels private and use the summary unless more detail is necessary. Prior approval for a job never authorizes a new send.

## Connect a local MCP client

The optional [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) server runs over standard input and output. It opens no listening port. It exposes eight read-only tools and no arbitrary shell, owner history, printer controls or camera. No slices are visible by default.

With [uv](https://docs.astral.sh/uv/) installed, use the following example in a client that takes an `mcpServers` map. Adapt the outer key for your client. Use absolute paths. The first launch can download the dependencies.

```json
{
  "mcpServers": {
    "printmax": {
      "command": "uvx",
      "args": [
        "--with", "mcp>=1.23,<2",
        "--from", "https://github.com/kaenugget/3D-Print-Max/releases/download/v0.7.0-beta.1/three_d_print_max-0.7.0b1-py3-none-any.whl",
        "printmax", "mcp"
      ]
    }
  }
}
```

Ask the client to call `coaster_demo`. It should find 0.28 mm at stroke 2 and the wrong spool at stroke 3. This synthetic example uses no owner files.

To measure a file, append `"--slice", "/absolute/path/to/plate.gcode.3mf"` to the argument list, restart, and ask for `list_slices`. Repeat the pair for each additional file. IDs start at `slice-1` in argument order. Only grant access to files you intend to share. The agent receives hashes and measurement results. Each measurement checks the file hash before and after reading. After re-slicing, restart the server and confirm the new hash.

| Ask for | Evidence |
| --- | --- |
| `coaster_demo` | Measured synthetic mistakes and corrected stroke depths |
| `list_slices` | Permitted IDs and SHA-256 file hashes |
| `inspect_slice` | Layer count, time, weight, temperature targets and parse errors |
| `check_colour_depth` | Contiguous colour and surface filament at up to 50 XY points |
| `check_fit` | One section through a gap or printed span |
| `trial_settings` | A small test for a material and goal. Supply both `model` and `nozzle` in mm for installed Studio settings |
| `print_recipes` | Reported trials with evidence, with an option to include unverified trials |
| `diagnose` | Possible causes ranked by symptom words |
| `reference_kits` | Current source only. List kits or request a name such as `linework` for instructions and available slice evidence. No file access is required from the chat client. |

For the new tool, use a local copy of the current source and start the server with `python3 /absolute/path/to/printmax mcp`. The pinned beta above predates it.

Example for the [synthetic slice](../examples/agent-check/artwork.gcode.txt) as the first allowed file follows.

```json
{"file_id":"slice-1","plate":1,"xy":[[5,2],[5,6],[5,9]],"top_mm":0.48,"filament":2,"min_mm":0.36}
```

Call `check_colour_depth` with those arguments. Filament 2 means the second project filament. Verify the physical slot separately. Expect a thin stroke, a white stroke and an unassessed point. A few successful samples cannot establish whole-artwork coverage.

Use trusted Bambu text G-code or a sliced 3MF up to 256 MiB with at most 512 MiB uncompressed. The local tools do not sandbox file parsing. Treat parser errors and missing paths as unassessed. This server uses the SDK 1.x stdio handshake, tested with SDK 1.30.0. Client discovery, permissions and supported protocol versions vary.

For a checkout in a dedicated Python environment, install with `python -m pip install '.[mcp]'` then configure the installed `printmax` command with the argument `mcp`. Pinned clients need their own version update. The skill updater leaves MCP settings alone.
