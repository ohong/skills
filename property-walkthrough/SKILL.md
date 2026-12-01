---
name: property-walkthrough
description: Build a walkable property scene in Blender from floor plans, listing photos, scans, or staging references. Use for first-person architectural reconstruction and virtual property tours.
---

# Property walkthrough

Deliver an editable Blender scene and a first-person walkthrough the recipient can open and drive. Use the project's existing viewer and asset conventions. For a new project, choose a target the recipient can run. Record the launch command or editor entry point and target device. A GLB contains assets; the host supplies movement and collision.

1. **Register the evidence.** Read [input registration](references/input-registration.md) for the available source types. Make a room list with reference IDs, adjacencies, scale anchors, camera views, and unresolved geometry. Separate the building as photographed from proposed furnishing. Finish when each requested space has a source or an explicit assumption, and you know which route the visitor should be able to walk.

2. **Build the shell at human scale.** Use Blender Python to construct floors, walls with actual openings, windows, landings, and changes in elevation from a shared coordinate origin. Keep shell, furnishings, lighting, colliders, and review cameras in named collections. Save the editable scene and a repeatable build entry point. Render a top-down plan and match two photographic views where available. Fix mirrored rooms, blocked openings, and scale errors before dressing the space. Pass when the plan overlay and eye-level views agree on the major edges within the accuracy of the inputs.

3. **Walk the graybox.** Put a player spawn on open floor. Use a human-sized collision body and set eye height independently. Give the chosen runtime solid walls, traversable doorways, and a continuous floor across thresholds. Bind movement, looking, and a way to release input or reset. Use [runtime handoff](references/runtime.md) for browser, Unreal, or Blender delivery. Pass when you can start from a fresh load, cross the narrowest intended opening, walk the requested route both ways, and deliberately walk into a wall without passing through it.

4. **Match one representative room.** Lock a reference camera. Place the large objects first, then model the profiles visitors will recognize at eye level. A rounded sofa arm, the thickness of a shelf, or the recess around a window often matters more than surface detail. Match material scale, roughness, and window light. Compare reference and runtime captures side by side from the same view. Correct the largest visible difference and repeat. Carry the proven treatments into the remaining rooms. Pass when each room's distinguishing geometry, placements, and lighting read in its matched view and from the doorway.

5. **Tune the playable scene.** Inspect the brightest window, darkest corner, reflective surfaces, and a turn taken at walking speed. Read [runtime handoff](references/runtime.md) before choosing lighting or export optimizations. Profile the slowest view on the target before changing quality. Change one cost at a time and repeat the same view and route. Record frame time, device, resolution, lighting state, and before/after images. Report a proxy device explicitly if the target is unavailable.

6. **Verify the handoff.** Reopen the delivered scene or import the exported asset into a clean runtime session. Follow the launch instructions as a recipient would. Check scale against the anchor, material dependencies, collision, camera height, scene reset, every intended room connection, and controls on supported devices. Repeat the route after furniture is present. Return the source scene, build inputs, playable entry point, control instructions, comparison captures, and remaining approximations. Label any untested route or device.

## Source

Simba's [apartment walkthrough](https://x.com/SimbasJungles/status/2109295930021208144) demonstrates script-built Blender geometry, an Unreal walkthrough, fixed-camera refinement, and profiling a costly reflection. Use those methods across properties. The furniture-shopping constraint, time-of-day controls, and separate planner belonged to that project; include them when the brief calls for them.
