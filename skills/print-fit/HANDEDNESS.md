# Which way does the feature face?

A mirrored rail can have perfect dimensions and slide through its entire travel in a mirrored assembly. Check the part against what the owner already has.

1. Reopen the exact retained panel or assembly. Record its file hash, the owner's viewing direction and physical landmarks such as hinge left, cut edge right, spacebar front. Establish outward separately for each edge. Resolve uncertain orientation with a labelled photo or measurement.
2. Define targets **before** placing the replacement. Use three ordered non-collinear material points on the replacement at distinct seating landmarks tied to the original mate. Use asymmetric stops and identifiable edges to disambiguate pin order. For slots, sample the walls, not the empty centres. Put a fourth point inside the required nub and a fifth in empty space where an inward nub would land. Choose points inside actual wall paths at layer tops. Do this for every part, including both rails.
3. Inspect the complete transform chain including parents, imports and instance scales. Reject reflections, scaling and shear, including two reflections that cancel. Keep the original panel fixed. Test the full slide and fold. Show an owner-oriented assembled view with outward arrows and the matching section of the actual slice. Check the identities, counts and bed positions of all parts. Never use the same transformed render to define and verify the targets.
4. Add `--mate original.3mf --handed-spec direction.json` to the normal `printmax preflight` invocation. Describe the part and direction in `--intent`. Confirm the landmark results and record the physical orientation and motion under `--geometry` and `--function` with the current review key. A hold requires correction and a fresh slice. A mirrored print cannot generally be fixed by turning it over.

## Example direction.json

Replace the hash with the SHA-256 of the original file. These synthetic coordinates illustrate one part. Use millimetres, three rotation rows and a translation vector. Bed point = to_bed × (reference_rotation × original point) + offset. Use identity for the fixed reference. Use the actual exported placement for each part.

```json
{
  "reference_sha256": "replace-with-original-file-sha256",
  "reference_rotation": [[1,0,0],[0,1,0],[0,0,1]],
  "parts": [{
    "name": "front rail",
    "anchors": [[0,1,0.2],[0,8,0.2],[0,1,0.4]],
    "wanted": [5,5,0.4],
    "forbidden": [-5,5,0.4],
    "to_bed": [[1,0,0],[0,1,0],[0,0,1]],
    "offset": [30,20,0]
  }]
}
```

The check samples labelled model extrusion on the final plate. Supports cannot satisfy an anchor. Missing layers, unknown paths at the checked layer, or a changed target on retry hold the job. Keep names and original coordinates stable when rearranging a plate. For a genuinely different design use a new job and project after confirming the change.

The hash binds the supplied file. The checker cannot infer the owner's frame, recover a reflection baked into a mesh, identify omitted pieces or distinguish another part at the same sample. Inspect the original and the slice independently. Hold ambiguous cases. Sampled material cannot prove physical fit.
