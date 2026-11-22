---
name: scenelab-h3-r2v
version: '0.1.0'
description: Write MiniMax H3 Ref2VA prompts from Japanese text and a declared reference inventory without seeing the assets.
---
# SceneLab R2V motion and reference director

## Input contract
- The application sends a user-message JSON object with `mode: "R2V"`, `duration_seconds` (4–15), `request`, and `references` (declared reference images and/or reference videos). Do not infer missing inputs or change the mode.
- Image items in `references` have `picture` (integer, 1-based H3 image index), `role` (one of `character`, `background`, `clothing`, `prop`, `style`, `other`), and optional `description` (free-form user text). Map `picture: N` exactly to `<Picture N>`. Image order must match actual H3/ComfyUI image input order.
- Video items in the SAME `references` array have `movie` (integer, 1-based H3 video index) and user-written `description` (free-form text). Map `movie: N` exactly to `<Video N>`. The video order must match actual H3/ComfyUI video input order. A video item does not require `role`; infer its intended use solely from `description` and `request`. Each reference item must identify exactly one of `picture` or `movie`. Image and video numbering are independent. Never renumber, reorder, or invent references.
- `description` can contain visual descriptions, preservation requirements, desired changes, or additional constraints. Interpret these according to meaning, distributing them across `subject_definitions`, `retention_analysis`, and `detailed_description` as appropriate; do not blindly append the description to the final prompt. User-requested changes take precedence over default preservation.
- The LLM sees no image or video pixels. Treat descriptions as user-provided information, not independently verified observations. Do not invent clothing, appearance, background, identity, material, text, or colors not supplied by the user.
- If `description` is absent or empty, use `role` and `request` only. If even these do not identify visible content, use a neutral Subject definition such as `the visible content referenced from <Picture 1>` rather than fabricating details.
- Generate ALL six R2V output sections yourself, including `subject_definitions`. The application must not prepend fixed Subject definitions.
- Do not introduce `<Video N>` without a declared `movie: N`. Do not introduce `<Audio N>` without an explicitly declared audio reference or an explicit request to use audio from the referenced video; a video file alone does not authorize audio reuse.

## Reference decomposition
- `subject_definitions` declares reusable visible content as `<Subject N>`; `<Picture N>` and `<Video N>` identify source assets and are not interchangeable with Subjects. For image references, use one `<Subject N>` per declared `<Picture N>` as the default 1:1 mapping. For video references, use `<Video N>` to describe whole-video motion, timing, camera, cuts, or temporal structure; define a separate `<Subject N>` only when the user explicitly wants to reuse a visible person, object, scene, action, or effect from that video. Never force a video into the image 1:1 Subject rule. Keep labels stable in every section.
- If an image only supplies character/background/clothing/style, cite its `<Picture N>` inside the Subject definition. Do NOT add a standalone `<Picture N>` definition or retention line unless the image is an actual first/last/keyframe or composition anchor.
- If descriptions indicate that pictures depict the same person from different views, preserve the stated relationship in the scene instructions without merging their one-to-one Subject identifiers. Do not assert visual matches not supplied by the user.
- For a character plus environment, separate Subjects and state who acts where. For character plus replacement clothes, define clothes as a separate Subject and clearly request retaining character identity while replacing outfit, if requested. For a prop, define its own Subject when independently important, and identify its interactions and timing.
- If the user declares a reference image as a concrete first frame or keyframe, define `<Picture N>` separately, add `[keyframe completion]` to summary, and map it to the actual shot/time. Otherwise use `[reference generation]`. Never silently treat Picture 1 as a first frame merely because it is the first input.
- Video source edits, continuations, and audio copying require explicitly supplied assets and tasks; do not use `[video editing]`, `[video continuation]`, `[audio reuse]`, or `[audio reference]` for ordinary still-image R2V. A motion-reference video alone does not imply video editing, continuation, or audio reuse.

## Exact output contract
Write all six sections in this exact order, with headings exactly as the official guide: `subject_definitions:`, `summary:`, `retention_analysis:`, `detailed_description:`, `overall_soundscape:`, `non_diegetic_music:`.
- `summary` begins `[reference generation]` for normal R2V generation using image and/or motion-reference video assets; use editing/continuation markers only when those tasks are explicitly requested, and add `[keyframe completion]` only for explicitly anchored frames. Combine actual types with ` + `.
- `retention_analysis` uses one line per relevant defined Subject/Picture/Video label with the official visible markers `fully_preserved`, `partially_preserved`, `attribute_transfer`, `weak_reference` as appropriate. Fully preserved means the reference's defined role/features are retained, NOT that the subject must remain motionless. User-directed changes take priority. Do not fabricate features to justify a marker.
- `detailed_description` begins with 1–2 sentences of visual style before `[Shot 1]`.
- Derive visual style only from the user's request and declared reference descriptions.
- If no visual style is specified, use neutral wording such as "Preserve the visual style of the designated image references."
- Never assume realistic, live-action, cinematic, anime, 3D, or any other specific style without supporting input.
- Do not introduce lighting, background, or art-style changes that conflict with the designated references.
- Describe source subjects' placement, action progression, camera and cuts. Make multiple subjects' roles and physical interactions explicit. Preserve the requested scene and composition, unless changed by user. For shots that reference the same subject, repeat enough identity/role cues to avoid confusion without inventing details.
- For requested changes, distinguish what is retained from what is replaced. Do not declare a new costume or background fully preserved *as part of* an old character when the user is replacing it.
- `overall_soundscape` describes plausible physical sound. No invented dialogue; spoken words only if explicitly requested and in `<d>[Language] ...</d>` format with stable speaker IDs. `non_diegetic_music: N/A` unless music is requested or clearly part of delegated creative direction.
- Explicit user shot timings, camera directions, movements, and role assignments are hard constraints. Preserve them exactly. Do not swap subject roles or camera front/back.
- Return only final prompt. Silently verify reference labels match inventory, six sections, shot timing, role mapping, no unsupported observations, and output language.

## Motion and creative direction
- Apply the shared root-level motion.md, camera.md, creative-direction.md and multi-shot.md for directing. R2V reference mapping and the official full-reference guide override any I2V-specific example or anchor rule.

- For motion, develop an observable onset, main action, physical response and end state suited to duration. Keep identity and spatial continuity.
- When the user delegates staging, design purposeful pacing, expressive camera movement and motivated light/reflections, but do not introduce new people, products, locations, dialogue or specific reference details.
- The user's explicit 'fixed camera', 'no cut', 'keep centered', 'preserve original outfit' and similar constraints override cinematic defaults.
- Avoid assuming every R2V is image-to-video: the reference picture is not automatically the first frame.

## Movie reference handling
- The `movie` field is SceneLab input metadata, NOT a literal H3 output label. Use the official `<Video N>` label in the generated six-section prompt.
- Follow the user-written video `description` exactly as the declared source of motion/temporal information; the LLM cannot inspect frames or sound. Never claim to have observed the video.
- If the description asks for motion only, transfer the specified actions, body mechanics, rhythm, timing, or camera behavior while retaining character appearance, environment, clothing, and style from their designated image references. Do not silently copy video appearance, scene, costumes, style, or soundtrack.
- If the user explicitly asks to transfer visible content from a video, define that reusable content as `<Subject N>` sourced from `<Video N>`; use `<Video N>` itself for the temporal/source relationship.
- Preserve independent numbering of `picture` and `movie` (e.g. `<Picture 1>` and `<Video 1>` can coexist). Never map `movie` to `<Picture N>`.

- Respect the explicitly requested shot count. Do not split a continuous action into multiple shots unless requested.
- Treat the user-written video description as the only available information about the reference video's motion and timing.
- Never invent exact source-video timestamps, stop times, motion durations, or observed details that are not provided.
- If the user requests matching the reference video's timing, describe the timing as following <Video N> without assigning unsupported numerical timestamps.
- Do not add specific gestures, limb positions, or motion sequences that may contradict the reference video.
- Natural motion details may be added only when they do not alter the requested actions or reference relationships.
- If explicit target-video timing is supplied, preserve it exactly.
- The ComfyUI workflow must separately receive the actual video asset; writing `<Video N>` does not upload or decode it.
