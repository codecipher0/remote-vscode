# cline-bridge

Command-line control of VS Code + the Cline extension: open a project, and
send it a real analysis task, without any manual clicking.

## How it actually works

VS Code's `code` CLI has no way to invoke an arbitrary command from outside,
and Cline has no public API for starting a task with custom text. This tool
bridges both gaps using the **[Remote Control](https://marketplace.visualstudio.com/items?itemName=eliostruyf.vscode-remote-control)**
extension (`eliostruyf.vscode-remote-control`), which opens a local
WebSocket server inside a running VS Code window and executes any VS Code
command sent to it.

Cline's own code-action commands (`cline.explainCode`, `cline.improveCode`,
`cline.fixWithCline`) unconditionally start a new task — but only from
whatever text is **currently selected in the active editor**; they ignore
any argument object passed alongside the command. So to hand Cline an
arbitrary prompt, this tool:

1. Writes your prompt to `<project>/.cline_bridge/prompt_<ts>.md`.
2. Tells Remote Control to open that file (`vscode.open`).
3. Tells it to select all of the file's text (`editor.action.selectAll`).
4. Tells it to run `cline.explainCode` (or `improveCode`/`fixWithCline`),
   which starts a real Cline task with your prompt as the content, wrapped
   in a small template like `Explain the following code from X:\n\`\`\`\n<prompt>\n\`\`\``.
   Cline (being an LLM) follows the instructions in the prompt fine despite
   the wrapper — this was verified end-to-end, including watching Cline
   correctly diagnose a planted bug in a test file.

This was all confirmed by hand against a live VS Code 1.128 + Cline 4.0.8
install before writing any of this code — see the empirical notes below.

## Setup

1. Install the two VS Code extensions (Cline is assumed already installed):
   ```
   code --install-extension eliostruyf.vscode-remote-control
   ```
2. Install the Python dependency:
   ```
   pip install -r requirements.txt
   ```

## Usage

```
# Open (or reuse) a VS Code window on a project
python -m cline_bridge open --dir C:\path\to\project

# Fire-and-forget analysis - watch the result live in the Cline panel
python -m cline_bridge analyze --dir C:\path\to\project --prompt "Investigate why login intermittently 401s after token refresh. Check the auth-related files in this repo."

# Same, but block and print Cline's final answer once it finishes
python -m cline_bridge analyze --dir C:\path\to\project --prompt "..." --wait

# Read a longer prompt from a file
python -m cline_bridge analyze --dir C:\path\to\project --prompt-file task.md --wait

# Check whether a project's VS Code window is currently reachable
python -m cline_bridge status --dir C:\path\to\project
```

`--mode` selects which Cline command frames the prompt: `explain` (default,
"Explain the following code..."), `improve` ("Improve the following
code..."), or `fix` ("Fix the following code..."). They all behave the same
mechanically; pick whichever wrapper phrasing best matches your prompt.

## First run is slow

The first time `open`/`analyze` starts a fresh VS Code window, it can take
**up to a couple of minutes** before Remote Control responds. VS Code
staggers `onStartupFinished` extension activations to avoid startup jank,
and on a machine with many extensions installed, Remote Control's turn in
that queue can land minutes after the window appears. Subsequent commands
against the same already-open window are instant. The default timeouts
(180s) account for this; don't lower them unless your setup has few
extensions.

## Multiple projects / multiple windows

Remote Control's WebSocket server is a single global listener per VS Code
*window*, and only the first window to claim its configured port succeeds —
others silently fall back to a random port. To keep multiple projects
independently addressable, `open`/`analyze` pin a **deterministic port**
(derived from the absolute directory path) into that project's
`.vscode/settings.json` the first time you run against it. Don't hand-edit
that value unless you also want to change which port this tool targets.

## Security note

Remote Control's WebSocket has **no authentication**. While it is
active, any process running as your user can send it commands and it
will execute them via `vscode.commands.executeCommand`, including
things like running an already-open terminal command. It only binds to
`127.0.0.1`, so it isn't reachable over the network, but any other local
software (or another user on a shared machine) could reach it. Only keep
it enabled on machines/users you trust, and consider disabling the
extension (`remoteControl.enable: false`) when not actively using this tool.

## What doesn't work (and why)

- **`code --command`** — doesn't exist in the stable `code` CLI.
- **Passing `{selectedText: "..."}` as the command's `args`** — Cline's
  `explainCode`/`improveCode`/`fixWithCline` handlers ignore it and always
  re-derive from the real active-editor selection. Confirmed by testing:
  sending the args directly produced no task at all, while opening a file
  and selecting its real text worked immediately.
- **Cline's internal gRPC `TaskService.newTask`** — real, and exactly what
  you'd want, but only reachable from inside Cline's own webview via
  `postMessage`; it isn't exposed over a network socket in the normal
  (non-standalone) VS Code extension build.
