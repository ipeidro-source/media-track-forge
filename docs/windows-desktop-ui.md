# Windows desktop interface contract

The application is one CustomTkinter window with five sequential steps: **Media → Metadata → Operation → Review → Execution**. `openspec/specs/desktop-interface/` has the observable behaviour; this document adds the design details, limits and tests.

Start it from a development environment with `uv run --locked python -m mediatrack_forge.ui.desktop` or `uv run --locked mediatrack-forge-desktop`. The core and the command line do not load CustomTkinter or need a display.

## Window and navigation

- The initial size is close to 1100 × 800 logical pixels, limited by the work area of the primary screen. Opening media, navigating and starting over never change the size. Every step scrolls, and focus brings a control into view.
- The step indicator only informs. Back and Next keep valid pending edits and are disabled during work. Execution has no Back.
- The header shows version, Development or Packaged, short revision and clean or dirty, resolved once at startup; "source unknown" if there is no evidence. Restart after editing the code to refresh it. The [distribution contract](windows-portable-distribution.md#build-identity) defines the identity.

## Media

Shows file, path, container, duration, size, resolution and number of streams. Next requires a successful inspection. A valid replacement resets the edits; a failed one keeps the previous session and invalidates its review. Each failure shows one **Unable to open media** dialog with a controlled explanation and no FFmpeg output.

## Metadata

- Language, Default and Forced apply immediately. **Apply** saves only the title; changing track or step also saves a valid pending title. Changes are marked with text and bold, not only with colour.
- **Set as default** always sets Default and clears it on the other tracks of the same kind, including excluded and imported ones. Forced is Yes/No: Yes clears the others, No assigns no replacement. Neither changes inclusion or order.
- Inspection never chooses a default. Conflicts that come from the source stay visible and block the plan until they are resolved.
- **Reset track** restores the selected track, and can remove a flag from another track to restore its own. **Reset all metadata changes** asks for confirmation and restores the exact source values, including their conflicts.
- The language picker searches by name or code in a local list of more than 70 ISO 639-2 codes ([source](https://www.loc.gov/standards/iso639-2/php/code_list.php)); it is not the complete registry. **Preserve original code** keeps an unknown code and **Unspecified** clears the language.

## Operation

- Metadata, Remux and Extract share the same table: grouped tracks, original indices, columns and scroll. Changing mode does not move it.
- **Remux** has inclusion, order within each kind, SRT import, imported metadata, container, destination and chapters. All the source tracks start included, and unsupported ones are reported, never omitted silently.
- **Extract** uses exactly the selected row and offers the extensions of the backend. An imported SRT cannot be extracted. Changing the track clears the proposed destination.
- Switching mode changes neither inclusion nor order. Removing an imported track never deletes its file.
- The save dialog never offers to overwrite; it can suggest a free name.

An SRT with ambiguous encoding opens **Select subtitle encoding**, with a preview of up to 1200 characters from the first eight cues. Each file keeps its own choice, bound to the hash of the previewed content. Cancel keeps the session. **Subtitle encoding** changes it later and invalidates the review. The rules are in the [compatibility contract](codec-and-srt-compatibility.md#external-srt-text).

## Review

Entering Review starts the plan. It shows source, changes, destination, order, conversions, errors and every warning, with technical details on demand. The state is **Ready to execute**, **Warnings require acceptance** or **Cannot execute**.

For AVI to MKV it also samples the video. Cancelling the inspection, or Escape, discards the result and any pending authorization. The options after a failure are in the [recovery contract](avi-timestamp-recovery.md#after-a-failed-remux).

The only final action is **Accept warnings & execute**, or **Execute operation** without warnings. The click captures the intent, plan, revision and pending codes. With warnings, the controller first rebuilds the plan with the acknowledgement and continues only if intent, revision and all the diagnostics are the same and nothing is pending. It then confirms that revision. Showing Review never authorizes anything, and any change, cancellation, failure or late reply revokes the decision.

## Execution

Shows phase, percentage or activity, media position, elapsed time, validation, destination and cleanup. **Cancel operation** waits for the real result.

After an FFmpeg failure it shows the likely cause, guidance, and whether something was published and cleaned up. **Show technical result details** adds code, category, exit code, version, reported stream, excerpt, build identity and source fingerprint. **Copy diagnostics** copies that same report, only when requested, without names, paths or commands. A clipboard error does not hide it.

**Start over** clears the session and keeps window, sources and published files. **Start over** and **Close** are blocked while work, termination or cleanup is not verified, and recovery information stays visible. There is no forced close.

## Threads and lifecycle

- `ui/presentation_model.py` contains the immutable `EditingIntent` and the `DesktopController`, independent of the display. `ui/wizard.py` only navigates, and `ui/window.py` draws.
- `ui/worker.py` has one task thread, one reply and the latest progress value; there is no queue. All inspection, planning, file checks and execution run there, and it never calls Tk. The main thread polls with `after()` and ignores replies of an older generation.
- Closing during work asks whether to continue or to cancel and close when it is safe. Incomplete cleanup, or an unexpected exception during execution, blocks the automatic close.

## Keyboard, theme and accessibility

| Key | Action |
| --- | --- |
| Ctrl+O | Open media, in Media |
| Ctrl+R | Review, in Operation |
| Ctrl+Enter | Execute, in Review |
| Escape | Cancel |
| Alt+Left, Alt+Right | Back and Next, with the same rules |
| Arrows, Space, Alt+Up, Alt+Down | Move, include and reorder in the table |
| Tab, Enter, Space | Move between controls and activate them |

The window follows the light or dark theme of the system. Text identifies errors. Focus uses a small adapter over the CustomTkinter canvas, so an upgrade of that library needs the native tests. Support for screen readers, UI Automation and high contrast is limited and not certified.

## Tests

`uv run --locked pytest tests/gui -v -s` runs on native Windows. Each scenario uses its own process with one Tk root, because several roots in one interpreter cause Tcl errors. The clipboard is intercepted. Most scenarios use a controlled backend; one performs a real remux. The controller and the complete flow with real media also have tests without a display.

These tests, on Windows Server, do not replace the [manual acceptance](ux-validation.md) on Windows 10 and 11.
