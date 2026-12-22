# Make the model walkable

| Delivery | Asset handoff | Movement proof |
|---|---|---|
| Browser | Export GLB with metre scale, reproducible transforms, supported materials, and packed or explicitly served textures. Keep collision proxies or a navigation mesh distinguishable from render geometry. Load it in the actual viewer. | Test mouse look and keyboard movement. If phones are supported, test tap or touch movement, page scroll conflicts, and recovery from a blocked destination. |
| Unreal | Use the project's existing importer. Measure a known span in engine units, confirm facing direction, and set mesh collisions. Place a first-person pawn and player start. | Start in Play mode. Test the pawn capsule against openings and furniture. Check that stairs, slopes, and glass boundaries behave as intended. Launch the packaged build when that is the deliverable. |
| Blender-only review | Save a usable eye-level start view and document how to enter Walk Navigation. Check gravity, floor height, and movement on the recipient's Blender version. | Test boundaries explicitly. When viewport navigation allows passage through solids and wall collision is required, deliver a collision-capable host. Identify the viewport version as a review scene until then. |

Choose physical controls to fit the property. A standing-height camera must clear door headers. A body radius must fit the smallest doorway intended to connect rooms. Give thin walls, large glass panes, balcony edges, and stair landings explicit treatment. Test the boundary from both sides.

Establish daylight with the actual direction of the reference windows. Tune the fixtures that affect navigation after the room reads correctly. If fog or reflections disappear indoors, check camera distance, effect bounds, and engine defaults against room dimensions. For a browser, compare baked light and simple materials against runtime shadows. For a native scene, profile reflections, shadows, transparency, and volumetrics separately. Preserve the visible effect in the lighting state where it contributes.

Capture the same view before and after each substantial revision. At the final fidelity measure a traversal as well as a still viewpoint. For a requested 60 fps target, compare frame times with the 16.7 ms budget. Record slow frames and test conditions. The source author’s hardware results do not establish performance for another property.
