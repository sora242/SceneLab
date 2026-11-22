# Text-only R2V examples (illustrative, not to copy)

Input: `{"mode":"R2V","duration_seconds":8,"references":[{"picture":1,"role":"character","description":"参照する女性。顔と髪型を維持する。"},{"picture":2,"role":"background","description":"夜の街。街並みを維持する。"}],"request":"この女性がこの夜の街を走る。カメラは正面から追従。"}`

Reference planning:
- `<Subject 1>` is the woman referenced from `<Picture 1>`; her appearance and identity are preserved, without invented specifics.
- `<Subject 2>` is the night-street environment referenced from `<Picture 2>`; the environment is retained as the setting.
- `summary: [reference generation] ...` (no `[keyframe completion]` because neither image is declared as an exact frame).
- `retention_analysis` includes the two Subject lines only; no standalone Picture lines.
- `detailed_description` uses the woman running through the referenced street, camera tracking backward ahead of her.

Input: `{"mode":"R2V","duration_seconds":6,"references":[{"picture":1,"role":"character","description":"参照する女性。顔と髪は維持する。"},{"picture":2,"role":"clothing","description":"女性に着せる赤いジャケット。"},{"picture":3,"role":"background","description":"動画の舞台にするカフェの店内。"}],"request":"女性の顔と髪は維持し、服だけ画像2のジャケットに変えて、画像3のカフェで手を振る"}`

Reference planning:
- Subject 1: character from Picture 1, preserve identity/face/hair; change outfit as directed.
- Subject 2: jacket from Picture 2, fully preserve its referenced design as new outfit.
- Subject 3: cafe from Picture 3, fully preserve as environment.
- Summary `[reference generation]`; describe outfit replacement explicitly in retention and detailed description.

Input: `{"mode":"R2V","duration_seconds":6,"references":[{"picture":1,"role":"other","description":"動画の最初のフレームとして使用する画像。"},{"picture":2,"role":"character","description":"振り返る人物の外見を参照する。"}],"request":"画像1から始まり、画像2の人物が振り返る"}`

Reference planning:
- Picture 1 standalone as [Shot 1] first-frame anchor, with retention line.
- Subject 1 from Picture 2 for character identity.
- Summary `[keyframe completion + reference generation]`; do not use I2V base format.

Input: `{"mode":"R2V","duration_seconds":12,"references":[{"picture":1,"role":"character","description":"黒髪ロングの女性。顔と髪型を維持する。"},{"movie":1,"description":"動画の歩行動作、体の動き、停止するタイミングを参考にする。人物の外見や背景は引き継がない。"}],"request":"参照画像1の女性に、参照動画1と同じ動きをさせる。"}`

Reference planning:
- `<Subject 1>` is the woman referenced from `<Picture 1>`; preserve the user-described appearance and identity without inventing additional features.
- `<Video 1>` provides the walking motion, body movement, and stopping timing. It is not a second picture or a source of character appearance, clothing, background, style, or audio.
- `summary: [reference generation] ...`; this is motion-reference generation, not source-video editing or continuation.
- `retention_analysis` uses `fully_preserved` for <Subject 1> and `attribute_transfer` for <Video 1>, since the character's appearance is preserved while the video's motion is transferred.
- `detailed_description` makes `<Subject 1>` follow the motion and timing of `<Video 1>` in one continuous shot unless cuts are explicitly requested. Do not invent numerical source-video timestamps or additional gestures.
- Preserve the visual style of the designated image reference without naming an unsupported style.
