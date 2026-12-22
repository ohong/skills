# Build and verify the editable character

## Prove the headless MCP connection

1. Inspect available MCP tools, configured servers and installed launchers. Check the installed version's documentation or source **before launch**. Identify how it starts Blender, whether it can fall back to a desktop session, and which tools can edit and save a scene. Skip any path that may open a window, needs a sidebar click or depends on the interactive event loop. A hidden or virtual display still runs a graphical process.
2. Prefer an existing background worker or a saved-file MCP backend that starts Blender with `--background`. For example, [bpy-dev/blender-mcp](https://github.com/bpy-dev/blender-mcp/blob/main/readme.md) documents `execute_blender_code_for_cli` with `BLENDER_MCP_CLI_BACKEND=blender`. Its live tool uses a different connection. Check the actual tool schema and required input file. Never assume similarly named servers share this interface.
3. In an isolated workspace, send this probe **through MCP** or obtain equivalent worker evidence from the connector. Check the returned values and any execution errors.

```python
import bpy
print(bpy.app.version_string, bpy.app.background, bpy.data.filepath)
if not bpy.app.background:
    raise RuntimeError("Blender must run in background mode")
```

A tool listing, socket connection or successful shell probe alone proves too little. Confirm the intended scene before editing. Repeat the guard inside each new worker before mutations. For a persistent worker, recheck after a reconnect. For separate processes, pass the last saved working file into the next call and save edits explicitly.

On an unfamiliar setup, use a disposable scene before production. Through MCP, parent a named off-center mesh to an Empty, rotate the Empty and check that the mesh's evaluated world position changes. Restore rest, add a camera and light, and save to a unique absolute path. Reopen headlessly in a fresh process, verify the hierarchy and motion again, then render and inspect a small still. Keep the test separate from the user's scene.

If no supported route works, report the connector, failed step, observed error and missing capability. Preserve any selected concept. Ask before installing dependencies or changing global MCP settings. Do not patch out a background check, launch the GUI, substitute direct scripting for MCP modeling or supply a placeholder file.

### Existing Presidio bridge, when available

The stock add-on can refuse background startup because its GUI timer cannot process commands. The Presidio checkout has a separate launcher that drains the queue on Blender's main thread. This route worked with Blender 5.2.1 LTS, an existing `mcp-for-blender==2.1.9` environment and its bundled add-on 1.8 (protocol 13). Check compatibility again if versions change.

Use this only when the checkout and matching environment already exist. Set `PRESIDIO` to the checkout, `MCP_PYTHON` to that environment's Python and `RUN` to a fresh absolute scratch directory. Check that loopback port 9876 is free. Leave other workers alone. In a dedicated shell, run the following with the variables set.

```sh
set -eu
addon=$(uv run --offline --python "$MCP_PYTHON" python -c 'import blender_mcp, pathlib; print(pathlib.Path(blender_mcp.__file__).parent / "bundled/addon.py")')
test -f "$addon"
mkdir -p "$RUN/scripts/addons"
ln -s "$addon" "$RUN/scripts/addons/blender_mcp.py"
export BLENDER_USER_SCRIPTS="$RUN/scripts" BLENDER_USER_CONFIG="$RUN/config"
export BLENDER_MCP_DISABLE_TELEMETRY=1 BLENDER_MCP_SAFE_MODE=1
exec blender --background --factory-startup -t 2 --python-exit-code 1 \
  --python "$PRESIDIO/scripts/start-blender-mcp.py"
```

Wait for the bridge to report ready. Confirm the listener belongs to this worker. In another shell with the same path variables, save the probe above as `$RUN/probe.py` and call the MCP client.

```sh
PRESIDIO_MCP_RUNTIME="$RUN" uv run --offline --python "$MCP_PYTHON" python \
  "$PRESIDIO/scripts/world-realism/blender-mcp-client.py" \
  --user-prompt "Verify headless Blender" --tool execute_blender_code --code-file "$RUN/probe.py"
```

Check the **connected** add-on protocol in the client log. The globally installed copy can differ. Use the same client with task-specific code files and prompts for edits and saves. Keep safe mode enabled. Stop only the worker you started and confirm it released the port.

## Choose construction from the performance

| Approach | Suits | Tradeoff |
| --- | --- | --- |
| Separate native parts with a meaningful control hierarchy | Mechanical, stacked, hinged, or rigid characters | Easy to edit and art direct; can expose gaps when forced to bend |
| Deforming armature with selected shape keys | Continuous bodies, bending limbs, facial or silhouette changes | Supports smooth deformation; needs topology and weight checks |
| A deliberate hybrid | Rigid eyes or props on a soft body, mixed materials | Supports distinct mechanics; control ownership must remain clear |

Choose the simplest construction that reproduces the selected poses, not a default armature, limb count, or blob generator. Keep geometry native and editable. Flat graphic characters can use native curves, shallow geometry, and articulated parts; a `.blend` does not require a soft 3D aesthetic. Textured facial planes can be rig components, but a whole character on one image billboard is not editable mascot geometry.

Use the connector's native operations or send Blender Python through its MCP execution tool. Prefer data APIs that work without viewport context. Build the silhouette and identity features first. Inspect the resulting mesh vertices, faces or curve splines and a second view that reveals depth. Establish useful scale, forward/up axes, origins, and neutral transforms. Add topology where the selected motion needs deformation. Check extreme poses for collapsed volume, intersecting face parts, broken contact, or detached features before polishing materials.

Use understandable names and semantic controls: controls describe intent, such as attention direction, eye closure, posture, or a characteristic bend. Keep facial expression, gaze, and body pose independently adjustable where the anatomy supports them. Wire each control to its target. For example, place a gaze pivot at the eye center and parent an offset pupil to it, or drive a lid shape key from a blink property. Change one control at a time, update the view layer and inspect the evaluated target transform or deformed vertices alongside the render. Check that unrelated features remain stable and that resetting the control restores rest. Document control ranges and coupled behavior. Do not add unused rig complexity merely to check boxes.

Keep expressive asymmetry available when it serves the character. Set limits so normal control use remains stable. A feature that looks correct in the neutral frame still needs checks at its intended extremes and in useful combinations.

## Preserve actions and editability

Create named examples that teach the asset's performance. Ordinarily retain a quiet loop and two distinct reactions with clear returns to rest. Adapt the set to the brief and explain any change. Include neutral/rest independently of animation playback.

Verify that actions survive saving and reopening, with correct object or armature assignments. Use the installed Blender version's retention and action APIs. Modern Blender supports layered actions and slots; legacy assumptions about `Action.fcurves` or exporter grouping are not universal. Inspect current official documentation when scripting those operations.

Store a short handoff note in a Blender Text datablock: Blender version, scale, axes, main controls, their ranges, action names and frame ranges, frame rate, neutral-state instructions, and material constraints. Include selected design references internally when helpful. This keeps the single `.blend` understandable without a sidecar manual.

Prefer locally editable dependencies. Pack eligible images and resources, then save. Embedded linked libraries can remain linked rather than locally editable; inspect that distinction. Some external media cannot be packed. Remove unnecessary dependencies or replace them with suitable self-contained assets instead of claiming everything is automatically portable.

## Verify the actual final file

Mechanical verification and visual review answer different questions. Perform both, using a temporary validation location for renders and copies.

1. Save through MCP with a useful neutral opening state, camera and lighting. Check the save result, resolved path and file size.
2. Open that exact file in a fresh background worker through MCP or run an independent read-only check as below. Confirm the loaded path, background flag and Blender version. Check the process exit status and the inspection results.
3. Inspect external paths and linked data explicitly. Reopening a moved copy alone can still resolve assets from their original location.
4. Inspect native geometry, expected controls, action assignments, frame ranges, and action retention. Exercise intended control extremes and combinations.
5. Render representative neutral, expression, and action poses from the reopened asset. Visually compare silhouette and identity against the selected concept.
6. Review movement across each retained action, including the loop seam, reaction recovery, and contact/deformation quality. Keyframe counts alone do not prove good animation.
7. Make corrections and save through MCP. Repeat the affected checks on that final file. Keep validation renders outside the deliverables.

For independent inspection, write a temporary check script tailored to the asset. Raise on failed checks. Set render outputs to unique scratch paths and never save the scene from this process. Load the file before running the script so it inspects the delivered data.

```sh
blender --background --factory-startup "$FINAL_BLEND" --python-exit-code 1 --python "$CHECK_SCRIPT"
```

In the script, inspect `bpy.utils.blend_paths(absolute=True, packed=False)` and `bpy.data.libraries`. Check sequence or tile members where applicable. Use `scene.frame_set(frame)` to evaluate each sample and `bpy.ops.render.render(write_still=True)` after setting `scene.render.filepath`. Inspect the actual output images. Sample consecutive frames across transitions and the loop boundary.

Report what ran and what remains unverified. If render or playback inspection is unavailable, state that limit rather than treating file structure as visual proof. Native Blender validation does not establish glTF export correctness, browser speed, or product integration.

The Markdown description explains physical identity, expression, movement, and available controls/clips, in at most 300 words. Keep the detailed technical map inside Blender. Intermediate images, backups, and diagnostic outputs are not deliverables.
